from typing import Any, Optional

import httpx

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile

from .shelly_cloud import ShellyCloud
from .shelly_device import ShellyDevice
from .shelly_keys import MAIN, ShellyKeys
from .shelly_status import ShellyStatus

GEN2_USER = "admin"  # gen 2 and up always log in as admin


class ShellyApi:
    """Talks to Shellys in the home network, each at its own address, without the Shelly cloud.

    Gen 1 has an HTTP API (/relay/0?turn=on) with a basic login; gen 2 and up (Plus, Pro, Gen3, Gen4) RPC
    (POST /rpc with {"method": "Switch.Set", ...}) with a digest login as admin. /shelly answers without a
    login on both and says which one it is. One password for the Shellys that share it, and an own one for a
    Shelly that has another (ShellyKeys); each is kept in its own file and taken out of every error text.
    Shellys outside the network go through their Shelly Cloud account (`clouds`, by account id)."""

    def __init__(self, keys: ShellyKeys, transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        self.keys = keys
        self.clouds: dict[str, ShellyCloud] = {}  # by CloudAccount id; the connection keeps it in step
        self._transport = transport  # the tests' stand-in
        self._http: httpx.AsyncClient | None = None  # one for all calls: a new one per call is slow (a search)
        self.devices: dict[str, ShellyDevice] = {}  # by key: the address, or cloud:<id>
        self.live: dict[str, dict] = {}            # key → the status a live line keeps up to date

    async def find(self, address: str, timeout: float = 3.0, password: SecretFile | None = None,
                   username: str = "admin") -> ShellyDevice:
        """What answers at `address`: its generation, name and model (`password`, `username`: the login of the
        Shelly that should be there, for gen 1's /settings)."""
        password = password or self.keys.shared
        info = await self._send(address, 1, "GET", "/shelly", password, timeout=timeout)
        if not isinstance(info, dict) or not ({"gen", "type", "model"} & set(info)):
            raise ValueError(f"What answers at {address} isn't a Shelly")
        gen = int(info.get("gen") or 1)
        if gen >= 2:
            name = str(info.get("name") or "")
            model = str(info.get("model") or info.get("app") or "")
            device_id = str(info.get("id") or info.get("mac") or "")
        else:
            model = str(info.get("type") or "")
            device_id = str(info.get("mac") or "").lower()
            try:
                settings = await self._send(address, 1, "GET", "/settings", password, timeout=timeout,
                                            username=username)
                name = str(settings.get("name") or "") if isinstance(settings, dict) else ""
            except (ValueError, NotConnectedError):
                name = ""  # only the name is missing: it still works
        # without a name of its own: the model and the end of its MAC, so two of a kind can be told apart
        mac = ShellyDevice.clean_mac(info.get("mac")) or ShellyDevice.clean_mac(device_id)
        return ShellyDevice(address, gen, name or f"{model or 'Shelly'} {mac[-4:].upper()}".strip(), model, device_id,
                            mac=mac)

    def device(self, wanted: object) -> ShellyDevice:
        """A Shelly by its key (MAC, cloud:<id>), its name, its MAC as AA:BB:.., or an address it has or had
        (flows from before the MAC, or from before the router gave it a new one)."""
        value = str(wanted or "").strip()
        if not value:
            raise ValueError("Pick a Shelly")
        if value in self.devices:
            return self.devices[value]
        mac = ShellyDevice.clean_mac(value) if ":" in value or len(value) == 12 else ""
        for device in self.devices.values():
            if device.name.lower() == value.lower() or device.title == value or (mac and device.mac == mac):
                return device
        for device in self.devices.values():
            if not device.cloud and device.is_at(value):
                return device
        known = ", ".join(device.name for device in self.devices.values()) or "none yet"
        raise ValueError(f"No Shelly {value!r} under Connections → Shelly (found: {known})")

    async def device_names(self) -> dict[str, str]:
        """key → "Name (address)", for the pickers."""
        return {key: device.title for key, device in
                sorted(self.devices.items(), key=lambda item: item[1].name.lower())}

    async def channels(self, device: ShellyDevice) -> dict[str, dict[str, Any]]:
        """Every part of the device with its state (ShellyStatus): from its live line when it has one, else
        asked now (in the network, or Shelly Cloud)."""
        if device.key in self.live:
            return ShellyStatus.channels(device.gen, self.live[device.key])
        return ShellyStatus.channels(device.gen, await self.status(device))

    async def status(self, device: ShellyDevice) -> dict[str, Any]:
        """The device's own status, asked now."""
        if device.cloud:
            return await self.cloud_for(device).status(device)
        if device.gen == 1:
            raw = await self.http(device, "/status")
        else:
            raw = await self.rpc(device, "Shelly.GetStatus")
        return raw if isinstance(raw, dict) else {}

    def cloud_for(self, device: ShellyDevice) -> ShellyCloud:
        """The Shelly Cloud account a cloud Shelly is in."""
        cloud = self.clouds.get(device.account or MAIN)
        if cloud is None and not device.account and len(self.clouds) == 1:
            cloud = next(iter(self.clouds.values()))
        if cloud is None:
            raise ValueError(f"{device.name}'s Shelly Cloud account isn't on the list any more: add it again under "
                             "Connections → Shelly → Shelly Cloud")
        return cloud

    def password_of(self, device: ShellyDevice) -> SecretFile:
        return self.keys.password_of(device.key)

    async def set_name(self, device: ShellyDevice, name: str) -> None:
        """Gives the Shelly itself the name (what its app shows)."""
        if device.cloud:
            raise ValueError("Shelly Cloud can't rename a Shelly: rename it in the Shelly app")
        if device.gen == 1:
            await self.http(device, "/settings", {"name": name})
        else:
            await self.rpc(device, "Sys.SetConfig", {"config": {"device": {"name": name}}})

    async def rpc(self, device: ShellyDevice, method: str, params: Optional[dict[str, Any]] = None) -> Any:
        """Gen 2 and up: one RPC method, its result."""
        answer = await self._send(device.address, device.gen, "POST", "/rpc", self.password_of(device),
                                  body={"id": 1, "method": method, "params": params or {}}, username=device.username)
        if isinstance(answer, dict) and answer.get("error"):
            error = answer["error"]
            message = error.get("message", error) if isinstance(error, dict) else error
            raise ValueError(f"{device.name} said no to {method}: {message}")
        return answer.get("result") if isinstance(answer, dict) else answer

    async def http(self, device: ShellyDevice, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        """Gen 1: one GET, its answer."""
        return await self._send(device.address, device.gen, "GET", "/" + path.lstrip("/"), self.password_of(device),
                                params=params, username=device.username)

    async def _send(self, address: str, gen: int, method: str, path: str, secret: SecretFile,
                    params: Optional[dict[str, Any]] = None, body: Any = None, timeout: float = 5.0,
                    username: str = "admin") -> Any:
        base = address.strip().rstrip("/")
        if not base.startswith(("http://", "https://")):
            base = "http://" + base
        password = secret.read_or_empty()
        auth: Optional[httpx.Auth] = None
        if password:
            auth = httpx.DigestAuth(GEN2_USER, password) if gen >= 2 else \
                httpx.BasicAuth(username or "admin", password)
        query = {key: self._query_value(value) for key, value in (params or {}).items() if value is not None}
        try:
            answer = await self._client().request(method, base + path, params=query, json=body, auth=auth,
                                                  timeout=timeout)
        except httpx.HTTPError as e:
            raise NotConnectedError(secret.hide(f"No Shelly answers at {address} ({type(e).__name__})")) \
                from None
        if answer.status_code == 401:
            raise ValueError(f"The Shelly at {address} wants a password: Connections → Shelly → its edit button"
                             if not password else
                             f"The Shelly at {address} said no to the password (the user is "
                             f"{GEN2_USER if gen >= 2 else username or 'admin'})")
        if answer.status_code >= 400:
            raise ValueError(secret.hide(f"The Shelly at {address} answered {answer.status_code} to "
                                                 f"{path}: {answer.text[:200]}"))
        try:
            return answer.json()
        except ValueError:
            return answer.text

    def _client(self) -> httpx.AsyncClient:
        if self._http is None or self._http.is_closed:
            self._http = httpx.AsyncClient(transport=self._transport, trust_env=False,
                                           limits=httpx.Limits(max_connections=100, max_keepalive_connections=20))
        return self._http

    async def close(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    @staticmethod
    def _query_value(value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)
