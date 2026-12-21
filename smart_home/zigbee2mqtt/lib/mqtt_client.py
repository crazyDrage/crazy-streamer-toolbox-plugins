import asyncio
import contextlib
import struct
import uuid
from collections.abc import Callable
from typing import Optional

from .mqtt_packet import CONNACK, PINGRESP, PUBLISH, SUBACK, MqttPacket

REFUSED = {1: "it doesn't speak MQTT 3.1.1", 2: "it refused the client id", 3: "the MQTT server isn't ready",
           4: "wrong user name or password", 5: "this user isn't allowed in"}


class MqttClient:
    """A small MQTT 3.1.1 client on asyncio: connect, subscribe, publish (QoS 0), and every message that
    arrives goes to `on_message(topic, payload)`. It pings by itself; `on_lost()` is called once when the
    server goes away (not after close())."""

    def __init__(self, on_message: Callable[[str, bytes], None],
                 on_lost: Optional[Callable[[], None]] = None) -> None:
        self._on_message = on_message
        self._on_lost = on_lost
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._tasks: list[asyncio.Task] = []
        self._acks: dict[int, asyncio.Future] = {}
        self._next_id = 1
        self._closing = False

    @property
    def connected(self) -> bool:
        return self._writer is not None and not self._closing

    async def connect(self, host: str, port: int, username: str = "", password: str = "",
                      keepalive: int = 30, timeout: float = 5.0) -> None:
        """Connects, or raises ConnectionError with words the streamer understands."""
        try:
            self._reader, self._writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
            client_id = "streamer-toolbox-" + uuid.uuid4().hex[:8]
            self._writer.write(MqttPacket.connect(client_id, username, password, keepalive))
            await self._writer.drain()
            kind, _, body = await asyncio.wait_for(MqttPacket.read(self._reader), timeout)
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError) as e:
            await self._drop()
            raise ConnectionError(f"No MQTT server answers at {host}:{port} ({type(e).__name__})") from None
        if kind != CONNACK or len(body) < 2:
            await self._drop()
            raise ConnectionError(f"{host}:{port} isn't an MQTT server")
        if body[1]:
            await self._drop()
            raise ConnectionError(f"The MQTT server said no: {REFUSED.get(body[1], f'code {body[1]}')}")
        self._closing = False
        self._tasks = [asyncio.create_task(self._read_loop()), asyncio.create_task(self._ping_loop(keepalive))]

    async def subscribe(self, *topics: str, timeout: float = 5.0) -> None:
        packet_id = self._next_id
        self._next_id = self._next_id % 65535 + 1
        done = asyncio.get_running_loop().create_future()
        self._acks[packet_id] = done
        await self._send(MqttPacket.subscribe(packet_id, topics))
        try:
            await asyncio.wait_for(done, timeout)
        finally:
            self._acks.pop(packet_id, None)

    async def publish(self, topic: str, payload: bytes | str, retain: bool = False) -> None:
        data = payload.encode("utf-8") if isinstance(payload, str) else payload
        await self._send(MqttPacket.publish(topic, data, retain))

    async def close(self) -> None:
        if self._writer is None:
            return
        self._closing = True
        with contextlib.suppress(OSError, RuntimeError):
            self._writer.write(MqttPacket.disconnect())
            await self._writer.drain()
        await self._drop()

    async def _send(self, packet: bytes) -> None:
        if not self.connected:
            raise ConnectionError("Not connected to the MQTT server")
        try:
            self._writer.write(packet)
            await self._writer.drain()
        except OSError:
            self._lost()
            raise ConnectionError("The MQTT server went away") from None

    async def _read_loop(self) -> None:
        try:
            while True:
                kind, flags, body = await MqttPacket.read(self._reader)
                if kind == PUBLISH:
                    topic, payload = MqttPacket.published(flags, body)
                    self._on_message(topic, payload)
                elif kind == SUBACK and len(body) >= 2:
                    done = self._acks.get(struct.unpack("!H", body[:2])[0])
                    if done is not None and not done.done():
                        done.set_result(True)
                elif kind == PINGRESP:
                    pass
        except (OSError, asyncio.IncompleteReadError, ValueError):
            self._lost()

    async def _ping_loop(self, keepalive: int) -> None:
        with contextlib.suppress(ConnectionError):
            while True:
                await asyncio.sleep(max(1.0, keepalive / 2))
                await self._send(MqttPacket.ping())

    def _lost(self) -> None:
        if self._closing:
            return
        self._closing = True
        writer, self._writer = self._writer, None
        if writer is not None:
            writer.close()
        for task in self._tasks:
            if task is not asyncio.current_task():
                task.cancel()
        if self._on_lost is not None:
            self._on_lost()

    async def _drop(self) -> None:
        writer, self._writer = self._writer, None
        for task in self._tasks:
            if task is not asyncio.current_task():
                task.cancel()
        self._tasks = []
        if writer is not None:
            writer.close()
            with contextlib.suppress(OSError, RuntimeError):
                await writer.wait_closed()
