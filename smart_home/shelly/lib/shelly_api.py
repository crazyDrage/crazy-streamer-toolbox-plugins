from typing import Any, Optional

import httpx

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile

from .shelly_device import ShellyDevice
from .shelly_status import ShellyStatus

GEN2_USER = "admin"  # gen 2 and up always log in as admin


class ShellyApi:
    """Talks to Shellys in the home network, each at its own address, without the Shelly cloud.

    Gen 1 has an HTTP API (/relay/0?turn=on) with a basic login; gen 2 and up (Plus, Pro, Gen3, Gen4) RPC
    (POST /rpc with {"method": "Switch.Set", ...}) with a digest login as admin. /shelly answers without a
    login on both and says which one it is. One password for every Shelly that has one; it is kept in its own
    file and taken out of every error text."""

    def __init__(self, password: SecretFile, transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        self._password = password
        self._transport = transport  # the tests' stand-in
        self.username = "admin"      # gen 1's login name (gen 2 is always admin)
        self.devices: dict[str, ShellyDevice] = {}

    async def find(self, address: str, timeout: float = 3.0) -> ShellyDevice:
        """What answers at `address`: its generation, name and model."""
        info = await self._send(address, 1, "GET", "/shelly", timeout=timeout)
        if not isinstance(info, dict) or not ({"gen", "type", "model"} & set(info)):
            raise ValueError(f"What answers at {address} isn't a Shelly")
        gen = int(info.get("gen") or 1)
        if gen >= 2:
            name = str(info.get("name") or "")
            model = str(info.get("model") or info.get("app") or "")
        else:
            model = str(info.get("type") or "")
            try:
                settings = await self._send(address, 1, "GET", "/settings", timeout=timeout)
                name = str(settings.get("name") or "") if isinstance(settings, dict) else ""
            except (ValueError, NotConnectedError):
                name = ""  # only the name is missing: it still works
        return ShellyDevice(address, gen, name or model or address, model)

    def device(self, wanted: object) -> ShellyDevice:
        """A found Shelly by its address or its name."""
        value = str(wanted or "").strip()
        if not value:
            raise ValueError("Pick a Shelly")
        if value in self.devices:
            return self.devices[value]
        for device in self.devices.values():
            if device.name.lower() == value.lower() or device.title == value:
                return device
        known = ", ".join(device.title for device in self.devices.values()) or "none yet"
        raise ValueError(f"No Shelly {value!r} under Connections → Shelly (found: {known})")

    async def device_names(self) -> dict[str, str]:
        """address → "Name (address)", for the pickers."""
        return {address: device.title for address, device in
                sorted(self.devices.items(), key=lambda item: item[1].name.lower())}

    async def channels(self, device: ShellyDevice) -> dict[str, dict[str, Any]]:
        """Every part of the device with its state (ShellyStatus)."""
        if device.gen == 1:
            raw = await self.http(device, "/status")
        else:
            raw = await self.rpc(device, "Shelly.GetStatus")
        return ShellyStatus.channels(device.gen, raw if isinstance(raw, dict) else {})

    async def rpc(self, device: ShellyDevice, method: str, params: Optional[dict[str, Any]] = None) -> Any:
        """Gen 2 and up: one RPC method, its result."""
        answer = await self._send(device.address, device.gen, "POST", "/rpc",
                                  body={"id": 1, "method": method, "params": params or {}})
        if isinstance(answer, dict) and answer.get("error"):
            error = answer["error"]
            message = error.get("message", error) if isinstance(error, dict) else error
            raise ValueError(f"{device.name} said no to {method}: {message}")
        return answer.get("result") if isinstance(answer, dict) else answer

    async def http(self, device: ShellyDevice, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        """Gen 1: one GET, its answer."""
        return await self._send(device.address, device.gen, "GET", "/" + path.lstrip("/"), params=params)

    async def _send(self, address: str, gen: int, method: str, path: str, params: Optional[dict[str, Any]] = None,
                    body: Any = None, timeout: float = 5.0) -> Any:
        base = address.strip().rstrip("/")
        if not base.startswith(("http://", "https://")):
            base = "http://" + base
        password = self._password.read_or_empty()
        auth: Optional[httpx.Auth] = None
        if password:
            auth = httpx.DigestAuth(GEN2_USER, password) if gen >= 2 else httpx.BasicAuth(self.username, password)
        query = {key: self._query_value(value) for key, value in (params or {}).items() if value is not None}
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport, auth=auth) as client:
                answer = await client.request(method, base + path, params=query, json=body)
        except httpx.HTTPError as e:
            raise NotConnectedError(self._password.hide(f"No Shelly answers at {address} ({type(e).__name__})")) \
                from None
        if answer.status_code == 401:
            raise ValueError(f"The Shelly at {address} wants a password: type it under Connections → Shelly"
                             if not password else
                             f"The Shelly at {address} said no to the password (the user is "
                             f"{GEN2_USER if gen >= 2 else self.username})")
        if answer.status_code >= 400:
            raise ValueError(self._password.hide(f"The Shelly at {address} answered {answer.status_code} to "
                                                 f"{path}: {answer.text[:200]}"))
        try:
            return answer.json()
        except ValueError:
            return answer.text

    @staticmethod
    def _query_value(value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)
