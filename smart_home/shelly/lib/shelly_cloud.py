import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile

from .shelly_device import ShellyDevice
from .shelly_keys import MAIN

GAP = 1.05  # seconds between two calls: Shelly Cloud takes one a second
GENS = {"G1": 1, "G2": 2, "G3": 3, "G4": 4}


class ShellyCloud:
    """Shelly Cloud's Control API, for Shellys that aren't in the home network (or as a second way). The
    server address and the key are in the Shelly app: User settings → Authorization cloud key. The key changes
    when the account's password does. Calls wait for each other: Shelly allows one a second."""

    def __init__(self, key: SecretFile, transport: httpx.AsyncBaseTransport | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        self._key = key
        self._transport = transport
        self._clock = clock
        self._sleep = sleep
        self._lock = asyncio.Lock()
        self._last = -GAP
        self.server = ""
        self.account = MAIN  # its CloudAccount's id: the Shellys it lists carry it

    @property
    def ready(self) -> bool:
        return bool(self.server.strip() and self._key.read_or_empty())

    async def status(self, device: ShellyDevice) -> dict[str, Any]:
        """The device's status as it would say it itself (gen 1: relays, ...; gen 2+: switch:0, ...)."""
        answer = await self.call("/v2/devices/api/get", {"ids": [device.id], "select": ["status"]})
        found = answer[0] if isinstance(answer, list) and answer else {}
        if not found.get("online"):
            raise NotConnectedError(f"{device.name} is offline in Shelly Cloud")
        return found.get("status") or {}

    async def switch(self, device: ShellyDevice, channel: int, on: bool, toggle_after: float | None = None) -> None:
        body: dict[str, Any] = {"id": device.id, "channel": channel, "on": on}
        if toggle_after is not None:
            body["toggle_after"] = toggle_after
        await self.call("/v2/devices/api/set/switch", body)

    async def light(self, device: ShellyDevice, channel: int, **fields: Any) -> None:
        await self.call("/v2/devices/api/set/light", {"id": device.id, "channel": channel, **fields})

    async def devices(self) -> list[ShellyDevice]:
        """Every Shelly in the account (the older all_status call, the one that lists them)."""
        answer = await self.call("/device/all_status", form=True)
        found = (answer.get("data") or {}).get("devices_status") or {} if isinstance(answer, dict) else {}
        devices = []
        for device_id, status in found.items():
            info = status.get("_dev_info") or {} if isinstance(status, dict) else {}
            model = str(info.get("code") or "")
            devices.append(ShellyDevice("", GENS.get(str(info.get("gen")), 1), model or device_id, model,
                                        str(info.get("id") or device_id), cloud=True, account=self.account))
        return devices

    async def call(self, path: str, body: Any = None, form: bool = False) -> Any:
        server = self.server.strip().removeprefix("https://").removeprefix("http://").rstrip("/")
        if not server:
            raise ValueError("Type the Shelly Cloud server under Connections → Shelly (Shelly app: User settings "
                             "→ Authorization cloud key)")
        key = self._key.read()
        async with self._lock:
            wait = self._last + GAP - self._clock()
            if wait > 0:
                await self._sleep(wait)
            self._last = self._clock()
            try:
                async with httpx.AsyncClient(timeout=10, transport=self._transport) as client:
                    if form:
                        answer = await client.post(f"https://{server}{path}", data={"auth_key": key})
                    else:
                        answer = await client.post(f"https://{server}{path}", params={"auth_key": key}, json=body)
            except httpx.HTTPError as e:
                raise NotConnectedError(self._key.hide(f"Shelly Cloud doesn't answer at {server} "
                                                       f"({type(e).__name__})")) from None
        if answer.status_code in (401, 403):
            raise ValueError("Shelly Cloud said no to the key: copy it again from the Shelly app (User settings → "
                             "Authorization cloud key); it changes with the password")
        try:
            data = answer.json()
        except ValueError:
            data = None
        if answer.status_code >= 400 or (isinstance(data, dict) and (data.get("error") or data.get("isok") is False)):
            why = data.get("error") or data.get("errors") if isinstance(data, dict) else answer.text[:200]
            raise ValueError(self._key.hide(f"Shelly Cloud answered {answer.status_code}: {why}"))
        return data
