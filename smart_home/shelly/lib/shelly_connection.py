import asyncio
from typing import Any

from nicegui import ui

from streamer_toolbox.core.connections.connection_base import ConnectionBase
from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.connection_status import ConnectionStatus
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile
from streamer_toolbox.core.connections.setting_field import SettingField
from streamer_toolbox.core.interfaces.box import Box

from .boxes.get_shelly_state import GetShellyState
from .boxes.send_shelly_command import SendShellyCommand
from .boxes.set_shelly_light import SetShellyLight
from .boxes.switch_shelly import SwitchShelly
from .shelly_api import ShellyApi
from .shelly_device import ShellyDevice
from .shelly_watcher import ShellyWatcher

MOST_SECONDS = 3600.0


class ShellyConnection(ConnectionBase):
    """Shelly plugs, relays, dimmers and lights in the home network, straight at their addresses (no Shelly
    cloud, no Home Assistant). Gen 1 and gen 2 and up (Plus, Pro, Gen3, Gen4). The password, for Shellys with a
    login, is kept in its own file (the plugin's key), never in toolbox.toml.

    Tried against a stand-in in the tests, not yet against a real Shelly."""

    id = "shelly"
    title = "Shelly"
    icon = "power"
    kind = "smart_home"
    retry_when_down = True

    def __init__(self, api: ShellyApi, password: SecretFile, watcher: ShellyWatcher) -> None:
        super().__init__({"devices": "", "username": "admin", "every": "2"})
        self._api = api
        self._password = password
        self._watcher = watcher

    def fields(self) -> list[SettingField]:
        return [SettingField("devices", "Shelly addresses", hint="Their IP addresses with a comma between, e.g. "
                                                                 "192.168.1.30, 192.168.1.31 (the Shelly app shows "
                                                                 "it under the device's settings → Device "
                                                                 "information)"),
                SettingField("username", "User name (gen 1)", hint="Only for old (gen 1) Shellys with a login; "
                                                                   "newer ones always use admin"),
                SettingField("every", "Look for changes every ... seconds",
                             hint="For the trigger Shelly changed; 0: never")]

    def add_gui_settings(self) -> None:
        from streamer_toolbox.gui.components.secret_input import SecretInput
        SecretInput(self._password, "Password")
        ui.label("Only if your Shellys have a login (all the same password). Saved in its own file, never shown "
                 "again.").classes("text-xs opacity-60")

    async def test(self, settings: dict[str, Any]) -> ConnectionStatus:
        status, _ = await self._find(settings)
        return status

    async def start(self) -> None:
        status, found = await self._find(self._settings)
        self._api.devices = found
        self._set_status(status)
        if status.ok:
            self._watcher.start(self._every(self._settings))

    async def stop(self) -> None:
        self._watcher.stop()
        self._set_status(ConnectionStatus(ConnectionState.OFF))

    def boxes(self) -> list[Box]:
        return [SwitchShelly(self._api, self._need_on), SetShellyLight(self._api, self._need_on),
                GetShellyState(self._api, self._need_on), SendShellyCommand(self._api, self._need_on)]

    async def _find(self, settings: dict[str, Any]) -> tuple[ConnectionStatus, dict[str, ShellyDevice]]:
        addresses = self.addresses(settings.get("devices"))
        if not addresses:
            return ConnectionStatus(ConnectionState.ERROR, "Type your Shellys' addresses"), {}
        try:
            self._every(settings)
        except ValueError as e:
            return ConnectionStatus(ConnectionState.ERROR, str(e)), {}
        self._api.username = str(settings.get("username") or "admin").strip() or "admin"
        answers = await asyncio.gather(*(self._api.find(address) for address in addresses), return_exceptions=True)
        found: dict[str, ShellyDevice] = {}
        missing: list[str] = []
        for address, answer in zip(addresses, answers):
            if isinstance(answer, ShellyDevice):
                found[address] = answer
            elif isinstance(answer, (ValueError, NotConnectedError)):
                missing.append(str(answer))
            else:
                raise answer
        if not found:
            return ConnectionStatus(ConnectionState.ERROR, "; ".join(missing)), {}
        facts = tuple((device.name, f"{device.model} · gen {device.gen} · {device.address}")
                      for device in found.values())
        return ConnectionStatus(ConnectionState.CONNECTED, "; ".join(missing), facts), found

    @staticmethod
    def addresses(text: object) -> list[str]:
        """The addresses typed in, commas, semicolons or spaces between; each once."""
        found: list[str] = []
        for part in str(text or "").replace(";", ",").replace(" ", ",").split(","):
            address = part.strip().removeprefix("http://").removeprefix("https://").rstrip("/")
            if address and address not in found:
                found.append(address)
        return found

    @staticmethod
    def _every(settings: dict[str, Any]) -> float:
        value = str(settings.get("every") or "0").strip().replace(",", ".")
        try:
            seconds = float(value)
        except ValueError:
            raise ValueError(f"Look for changes every ... seconds must be a number, not {value!r}") from None
        if not 0 <= seconds <= MOST_SECONDS:
            raise ValueError(f"Look for changes every ... seconds must be between 0 and {MOST_SECONDS:g}")
        return seconds if seconds == 0 else max(seconds, 0.5)

    def _need_on(self) -> None:
        if not self._settings["enabled"]:
            raise NotConnectedError("Shelly is switched off under Connections → Shelly")
        if not self._status.ok:
            raise NotConnectedError(f"Shelly is not connected ({self._status.detail or 'press Connect'})")
