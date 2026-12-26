import asyncio
import json
import struct

from smart_home.zigbee2mqtt.lib.mqtt_packet import (CONNACK, CONNECT, DISCONNECT, PINGREQ, PINGRESP, PUBLISH,
                                                     SUBACK, SUBSCRIBE, MqttPacket)


class FakeMqttBroker:
    """A stand-in MQTT server on 127.0.0.1: answers connect / subscribe / ping, keeps what clients publish
    (`published`), sends its retained messages to a new subscriber, and can play a device (`device_answers`:
    a /get for that device is answered with its state) and Zigbee2MQTT's answers to bridge requests
    (`bridge_answers`; a rename to "taken" is refused, as Zigbee2MQTT does for a name in use)."""

    def __init__(self, user: str = "", password: str = "") -> None:
        self._user, self._password = user, password
        self.published: list[tuple[str, object]] = []
        self.retained: dict[str, bytes] = {}
        self.device_answers: dict[str, dict] = {}
        self.bridge_answers = True
        self.logins: list[tuple[str, str]] = []
        self._writers: list[asyncio.StreamWriter] = []
        self._server: asyncio.AbstractServer | None = None
        self.port = 0

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        for writer in self._writers:
            writer.close()
        self._server.close()
        await self._server.wait_closed()

    async def drop_clients(self) -> None:
        for writer in self._writers:
            writer.close()
        self._writers = []

    def send(self, topic: str, data: object) -> None:
        payload = json.dumps(data).encode()
        for writer in self._writers:
            writer.write(MqttPacket.publish(topic, payload))

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                kind, flags, body = await MqttPacket.read(reader)
                if kind == CONNECT:
                    writer.write(MqttPacket.whole(CONNACK, 0, bytes([0, self._login(body)])))
                    self._writers.append(writer)
                elif kind == SUBSCRIBE:
                    writer.write(MqttPacket.whole(SUBACK, 0, body[:2] + b"\x00"))
                    for topic, payload in self.retained.items():
                        writer.write(MqttPacket.publish(topic, payload, retain=True))
                elif kind == PUBLISH:
                    topic, payload = MqttPacket.published(flags, body)
                    self.published.append((topic, json.loads(payload)))
                    device = topic.removesuffix("/get").split("/", 1)[-1]
                    if topic.endswith("/get") and device in self.device_answers:
                        self.send(topic.removesuffix("/get"), self.device_answers[device])
                    if "/bridge/request/" in topic and self.bridge_answers:
                        self._bridge_answer(topic, json.loads(payload))
                elif kind == PINGREQ:
                    writer.write(MqttPacket.whole(PINGRESP, 0, b""))
                elif kind == DISCONNECT:
                    break
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    def _bridge_answer(self, topic: str, request: dict) -> None:
        data = {key: value for key, value in request.items() if key != "transaction"}
        reply = {"data": data, "status": "ok", "transaction": request.get("transaction")}
        if data.get("to") == "taken":
            reply = {"data": {}, "status": "error", "error": "friendly_name 'taken' is already in use",
                     "transaction": request.get("transaction")}
        self.send(topic.replace("/bridge/request/", "/bridge/response/"), reply)

    def _login(self, body: bytes) -> int:
        """The CONNACK code: 0 or 4 (wrong user name or password)."""
        flags = body[7]
        at = 10
        texts = []
        while at < len(body):
            length = struct.unpack("!H", body[at:at + 2])[0]
            texts.append(body[at + 2:at + 2 + length].decode())
            at += 2 + length
        user = texts[1] if flags & 0x80 else ""
        password = texts[2] if flags & 0x40 else ""
        self.logins.append((user, password))
        return 0 if (user, password) == (self._user, self._password) or not self._user else 4
