import asyncio
import itertools
import json
from collections.abc import Callable
from typing import Any, Optional

from .mqtt_client import MqttClient

NOT_A_DEVICE = ("/set", "/get", "/availability")


class ZigbeeBridge:
    """Zigbee2MQTT as the toolbox sees it, over one MQTT connection: its devices (from
    `<base>/bridge/devices`, which Zigbee2MQTT keeps on the server), the last state each device sent, and
    sending a device new values (`<base>/<device>/set`).

    `changed(device, data)` is called for every state a device sends."""

    def __init__(self, changed: Callable[[str, dict[str, Any]], None]) -> None:
        self._changed = changed
        self.on_lost: Optional[Callable[[], None]] = None  # the MQTT server went away
        self._client: Optional[MqttClient] = None
        self._base = "zigbee2mqtt"
        self.devices: list[str] = []
        self.details: dict[str, dict[str, Any]] = {}  # friendly_name → model, vendor, description, ieee_address
        self.states: dict[str, dict[str, Any]] = {}
        self._answers: dict[str, asyncio.Future] = {}
        self._transactions = itertools.count(1)
        self._listed = asyncio.Event()
        self._waiting: dict[str, list[asyncio.Future]] = {}

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.connected

    async def start(self, host: str, port: int, username: str, password: str, base: str,
                    wait_for_devices: float = 3.0) -> bool:
        """Connects and listens. True when Zigbee2MQTT's device list arrived within `wait_for_devices`
        seconds (False: the MQTT server is there, Zigbee2MQTT didn't answer under that base topic).
        ConnectionError when the MQTT server isn't reachable."""
        await self.stop()
        self._base = base.strip().strip("/") or "zigbee2mqtt"
        self._listed = asyncio.Event()
        self._client = MqttClient(self._message, self._went_away)
        await self._client.connect(host, port, username, password)
        await self._client.subscribe(f"{self._base}/#")
        try:
            await asyncio.wait_for(self._listed.wait(), wait_for_devices)
        except asyncio.TimeoutError:
            return False
        return True

    async def stop(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            await client.close()

    async def send(self, device: str, data: dict[str, Any]) -> None:
        await self._need_client().publish(f"{self._base}/{self._device(device)}/set", json.dumps(data))

    async def state(self, device: str, timeout: float = 3.0) -> dict[str, Any]:
        """The device's state: asks it again (`/get`) and waits up to `timeout` seconds for the answer; the
        last one it sent when it doesn't answer (a sleeping sensor never does)."""
        device = self._device(device)
        answer = asyncio.get_running_loop().create_future()
        self._waiting.setdefault(device, []).append(answer)
        try:
            await self._need_client().publish(f"{self._base}/{device}/get", json.dumps({"state": ""}))
            return await asyncio.wait_for(answer, timeout)
        except asyncio.TimeoutError:
            if device in self.states:
                return self.states[device]
            raise ValueError(f"{device} didn't answer and hasn't sent anything yet") from None
        finally:
            waiting = self._waiting.get(device, [])
            if answer in waiting:
                waiting.remove(answer)

    async def request(self, name: str, payload: dict[str, Any], timeout: float = 10.0) -> dict[str, Any]:
        """A request to Zigbee2MQTT itself (bridge/request/<name>, e.g. device/rename, permit_join) and its
        answer's data. ValueError with Zigbee2MQTT's own words when it says no."""
        transaction = f"toolbox-{next(self._transactions)}"
        answer = asyncio.get_running_loop().create_future()
        self._answers[transaction] = answer
        try:
            await self._need_client().publish(f"{self._base}/bridge/request/{name}",
                                              json.dumps({**payload, "transaction": transaction}))
            reply = await asyncio.wait_for(answer, timeout)
        except asyncio.TimeoutError:
            raise ValueError(f"Zigbee2MQTT didn't answer {name} (is it running?)") from None
        finally:
            self._answers.pop(transaction, None)
        if reply.get("status") != "ok":
            raise ValueError(f"Zigbee2MQTT said no: {reply.get('error') or reply}")
        return reply.get("data") or {}

    async def rename(self, old: str, new: str) -> None:
        if not new.strip():
            raise ValueError("A name can't be empty")
        await self.request("device/rename", {"from": self._device(old), "to": new.strip()})

    async def permit_join(self, seconds: int) -> None:
        """New devices may join for `seconds` (0: not anymore)."""
        await self.request("permit_join", {"time": int(seconds)})

    async def device_names(self) -> list[str]:
        return list(self.devices)

    def _device(self, device: str) -> str:
        name = str(device or "").strip()
        if not name:
            raise ValueError("Pick a device")
        return name

    def _went_away(self) -> None:
        if self.on_lost is not None:
            self.on_lost()

    def _need_client(self) -> MqttClient:
        if self._client is None or not self._client.connected:
            raise ConnectionError("Not connected to the MQTT server")
        return self._client

    def _message(self, topic: str, payload: bytes) -> None:
        if not topic.startswith(self._base + "/"):
            return
        rest = topic[len(self._base) + 1:]
        if rest == "bridge/devices":
            self._list(payload)
            return
        if rest.startswith("bridge/response/"):
            self._answered(payload)
            return
        if rest.startswith("bridge/") or rest.endswith(NOT_A_DEVICE):
            return
        try:
            data = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return
        if not isinstance(data, dict):
            return
        self.states[rest] = data
        for answer in self._waiting.pop(rest, []):
            if not answer.done():
                answer.set_result(data)
        self._changed(rest, data)

    def _list(self, payload: bytes) -> None:
        try:
            devices = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return
        if isinstance(devices, list):
            found = [device for device in devices if isinstance(device, dict) and device.get("friendly_name")
                     and device.get("type") != "Coordinator"]
            self.devices = sorted(str(device["friendly_name"]) for device in found)
            self.details = {str(device["friendly_name"]): self._detail(device) for device in found}
            self._listed.set()

    @staticmethod
    def _detail(device: dict[str, Any]) -> dict[str, Any]:
        definition = device.get("definition") or {}
        return {"model": str(definition.get("model") or device.get("model_id") or ""),
                "vendor": str(definition.get("vendor") or ""),
                "description": str(definition.get("description") or ""),
                "ieee_address": str(device.get("ieee_address") or ""), "supported": bool(device.get("supported"))}

    def _answered(self, payload: bytes) -> None:
        try:
            reply = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return
        answer = self._answers.get(str(reply.get("transaction"))) if isinstance(reply, dict) else None
        if answer is not None and not answer.done():
            answer.set_result(reply)
