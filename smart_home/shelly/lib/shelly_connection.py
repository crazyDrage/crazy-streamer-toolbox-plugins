import asyncio
import logging
import time
from collections.abc import Callable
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
from .device_book import DeviceBook
from .shelly_api import ShellyApi
from .shelly_device import ShellyDevice
from .shelly_finder import ShellyFinder
from .shelly_socket import ShellySocket
from .shelly_status import ShellyStatus
from .shelly_watcher import ShellyWatcher

log = logging.getLogger(__name__)

MOST_SECONDS = 3600.0
SEARCH_GAP = 120.0    # seconds: a Shelly that went away makes a network search at most this often
LOOK_MOVED = 300.0    # seconds between two looks whether every Shelly still answers at its address
PUSHES = {"single_push", "double_push", "triple_push", "long_push", "btn_down", "btn_up", "long_single_push",
          "single_long_push"}
LIVE = "live"


class ShellyConnection(ConnectionBase):
    """Shelly plugs, relays, dimmers and lights: in the home network straight at their addresses, or through
    Shelly Cloud. Gen 1 and gen 2 and up (Plus, Pro, Gen3, Gen4). The Shellys and the names he gave them are
    a list on the tab (DeviceBook): searched in the network, added by address, or taken from Shelly Cloud.

    Gen 2+ Shellys in the network get a live line (ShellySocket): what changes comes at once, and button
    pushes too. The others are looked at every few seconds (ShellyWatcher). The password and the cloud key are
    kept in their own files (the plugin's keys), never in toolbox.toml.

    Each Shelly is known by its MAC: when the router gives one a new address, the network is searched for its
    MAC and the list (and its live line) follows it to the new address.

    Tried against stand-ins in the tests, not yet against a real Shelly."""

    id = "shelly"
    title = "Shelly"
    icon = "power"
    kind = "smart_home"
    retry_when_down = True

    def __init__(self, api: ShellyApi, password: SecretFile, cloud_key: SecretFile, book: DeviceBook,
                 watcher: ShellyWatcher, finder: ShellyFinder,
                 pressed: Callable[[str, dict[str, Any]], None] = lambda key, event: None,
                 make_socket: Callable[..., ShellySocket] = ShellySocket,
                 clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__({"devices": "", "username": "admin", "every": "2", "cloud_server": ""})
        self.api = api
        self.book = book
        self.finder = finder
        self._password = password
        self._cloud_key = cloud_key
        self._watcher = watcher
        self._pressed = pressed
        self._make_socket = make_socket
        self._sockets: dict[str, ShellySocket] = {}
        self._full: dict[str, dict[str, Any]] = {}
        self._reach: dict[str, str] = {}  # key → LIVE, "answers", "Shelly Cloud", or why not
        self._clock = clock
        self._searched_at: float | None = None
        self._mover: asyncio.Task | None = None

    def fields(self) -> list[SettingField]:
        return [SettingField("username", "User name (gen 1)", hint="Only for old (gen 1) Shellys with a login; "
                                                                   "newer ones always use admin"),
                SettingField("every", "Look for changes every ... seconds",
                             hint="Shellys without a live line (gen 1, Shelly Cloud), for the trigger Shelly "
                                  "changed; 0: never"),
                SettingField("cloud_server", "Shelly Cloud server",
                             hint="Only for Shelly Cloud: Shelly app → User settings → Authorization cloud key "
                                  "shows it, e.g. shelly-103-eu.shelly.cloud")]

    def add_gui_settings(self) -> None:
        from streamer_toolbox.gui.components.secret_input import SecretInput

        from .shelly_devices_view import ShellyDevicesView
        SecretInput(self._password, "Password")
        ui.label("Only if your Shellys have a login (all the same password). Saved in its own file, never shown "
                 "again.").classes("text-xs opacity-60")
        ShellyDevicesView(self).build()
        with ui.expansion("Shelly Cloud (for Shellys outside your network)", icon="cloud").classes("w-full"):
            SecretInput(self._cloud_key, "Authorization cloud key")
            ui.label("Shelly app → User settings → Authorization cloud key: copy the key here and the server into "
                     "Shelly Cloud server above. The cloud takes one call a second, so it is slower than your "
                     "network; Shellys at home are better added from the network.").classes("text-xs opacity-60")

    # --- what the tab's device list does ---

    async def add_address(self, address: str) -> ShellyDevice:
        address = address.strip().removeprefix("http://").removeprefix("https://").rstrip("/")
        if not address:
            raise ValueError("Type its address, e.g. 192.168.1.30")
        return await self.add(await self.api.find(address))

    async def add(self, device: ShellyDevice) -> ShellyDevice:
        added = self.book.put(device)
        await self.reload()
        return added

    async def rename(self, key: str, name: str, on_device: bool = False) -> None:
        device = self.book.rename(key, name)
        if on_device:
            await self.api.set_name(device, device.name)
        self.api.devices[device.key] = device
        self._set_status(self._status_now())

    async def remove(self, key: str) -> None:
        self.book.remove(key)
        await self.reload()

    async def found(self, devices: list[ShellyDevice]) -> list[ShellyDevice]:
        """What a network search found: Shellys on the list that answer at another address now move there.
        Returns the ones that moved."""
        moved = self._moved_to(devices)
        if moved:
            await self.reload()
        return moved

    async def cloud_devices(self) -> list[ShellyDevice]:
        self.api.cloud.server = str(self._settings.get("cloud_server") or "")
        return await self.api.cloud.devices()

    def reach(self, key: str) -> str:
        return self._reach.get(key, "")

    async def reload(self) -> None:
        """After the list changed: connected again with it, if it is switched on."""
        self.api.devices = {device.key: device for device in self.book.devices()}
        if self._settings["enabled"]:
            await self.start()

    # --- the connection ---

    async def test(self, settings: dict[str, Any]) -> ConnectionStatus:
        return await self._check(settings)

    async def start(self) -> None:
        await self._close()
        self._take_old_list()
        status = await self._check(self._settings)
        self.api.devices = {device.key: device for device in self.book.devices()}
        self._set_status(status)
        if not status.ok:
            return
        for device in self.api.devices.values():
            if not device.cloud and device.gen >= 2 and self._answers(device.key):
                self._open(device)
        self._watcher.start(self._every(self._settings))
        self._mover = asyncio.create_task(self._look_moved())

    async def stop(self) -> None:
        await self._close()
        self._set_status(ConnectionStatus(ConnectionState.OFF))

    def boxes(self) -> list[Box]:
        return [SwitchShelly(self.api, self._need_on), SetShellyLight(self.api, self._need_on),
                GetShellyState(self.api, self._need_on), SendShellyCommand(self.api, self._need_on)]

    async def _check(self, settings: dict[str, Any]) -> ConnectionStatus:
        try:
            self._every(settings)
        except ValueError as e:
            return ConnectionStatus(ConnectionState.ERROR, str(e))
        self.api.username = str(settings.get("username") or "admin").strip() or "admin"
        self.api.cloud.server = str(settings.get("cloud_server") or "")
        devices = self.book.devices()
        if not devices:
            return ConnectionStatus(ConnectionState.ERROR, "No Shelly yet: search your network or add one by its "
                                                           "address below")
        local = [device for device in devices if not device.cloud]
        away = await self._ask(local)
        if away and self._may_search():
            for device in self._moved_to(await self._search()):
                self._reach[device.key] = f"answers (moved here from {device.was[-1]})"
        for device in devices:
            if device.cloud:
                self._reach[device.key] = "Shelly Cloud" if self.api.cloud.ready else \
                    "Shelly Cloud isn't set up (server and key below)"
        return self._status_now()

    async def _ask(self, local: list[ShellyDevice]) -> list[ShellyDevice]:
        """Asks each Shelly at its address; returns those that have a MAC and don't answer there (or another
        Shelly does)."""
        answers = await asyncio.gather(*(self.api.find(device.address) for device in local), return_exceptions=True)
        away = []
        for device, answer in zip(local, answers, strict=True):
            if isinstance(answer, ShellyDevice):
                if device.mac and answer.mac and answer.mac != device.mac:
                    self._reach[device.key] = f"another Shelly ({answer.mac_text}) answers at {device.address}"
                    away.append(device)
                else:  # its key is its MAC from now on, if it was its address before
                    self._reach[self.book.put(answer).key] = "answers"
            elif isinstance(answer, (ValueError, NotConnectedError)):
                self._reach[device.key] = str(answer)
                if device.mac:
                    away.append(device)
            else:
                raise answer
        return away

    def _answers(self, key: str) -> bool:
        return self._reach.get(key, "").startswith("answers")

    def _may_search(self) -> bool:
        """A Shelly that is just unplugged would make a search on every retry: one every SEARCH_GAP is enough."""
        return self._searched_at is None or self._clock() - self._searched_at >= SEARCH_GAP

    async def _search(self) -> list[ShellyDevice]:
        self._searched_at = self._clock()
        try:
            return await self.finder.search()
        except (ValueError, NotConnectedError) as e:
            log.info("Shelly: searching for moved Shellys failed: %s", e)
            return []

    def _moved_to(self, found: list[ShellyDevice]) -> list[ShellyDevice]:
        """Shellys on the list found (by their MAC) at another address: the list follows them."""
        known = {device.mac: device for device in self.book.devices() if device.mac and not device.cloud}
        moved = []
        for device in found:
            old = known.get(device.mac)
            if old is not None and not device.cloud and device.address and device.address != old.address:
                moved.append(self.book.put(device))
                log.info("Shelly: %s moved from %s to %s", old.name, old.address, device.address)
        return moved

    async def _look_moved(self) -> None:
        """Now and then: does every Shelly still answer at its address? One that went away is searched for by
        its MAC; if it is found elsewhere, everything is connected again with its new address."""
        while True:
            await asyncio.sleep(LOOK_MOVED)
            try:
                local = [device for device in self.book.devices() if not device.cloud]
                away = await self._ask(local)
                if away and self._may_search() and self._moved_to(await self._search()):
                    self._mover = None  # reload() starts a new look; this one ends here
                    await self.reload()
                    return
                self._set_status(self._status_now())
            except Exception:  # looking must not end on a bad answer
                log.exception("Shelly: looking for moved Shellys failed")

    def _status_now(self) -> ConnectionStatus:
        devices = self.book.devices()
        working = [d for d in devices if self._answers(d.key) or self._reach.get(d.key) in (LIVE, "Shelly Cloud")]
        facts = tuple((d.name, f"{d.model or '?'} · {'cloud' if d.cloud else d.address}"
                               f"{f' · {d.mac_text}' if d.mac and not d.cloud else ''} · "
                               f"{self._reach.get(d.key) or 'not asked yet'}") for d in devices)
        missing = [f"{d.name}: {self._reach[d.key]}" for d in devices if d not in working and d.key in self._reach]
        if not working:
            return ConnectionStatus(ConnectionState.ERROR, "; ".join(missing) or "No Shelly answers", facts)
        return ConnectionStatus(ConnectionState.CONNECTED, "; ".join(missing), facts)

    def _open(self, device: ShellyDevice) -> None:
        key = device.key
        socket = self._make_socket(device.address, self._password,
                                   lambda status: self._status_in(key, status),
                                   lambda event: self._event_in(key, event),
                                   lambda live, why: self._live(key, live, why))
        self._sockets[key] = socket
        socket.start()

    def _status_in(self, key: str, changed: dict[str, Any]) -> None:
        full = self._full.setdefault(key, {})
        for part, value in changed.items():
            if value is None:
                full.pop(part, None)
            elif isinstance(value, dict) and isinstance(full.get(part), dict):
                full[part] = {**full[part], **value}
            else:
                full[part] = value
        device = self.api.devices.get(key)
        if device is not None and key in self.api.live:
            self._watcher.seen(key, ShellyStatus.channels(device.gen, full))

    def _event_in(self, key: str, event: dict[str, Any]) -> None:
        if str(event.get("event")) in PUSHES:
            self._pressed(key, event)

    def _live(self, key: str, live: bool, why: str) -> None:
        if live:
            self.api.live[key] = self._full.setdefault(key, {})
            self._reach[key] = LIVE
        else:
            self.api.live.pop(key, None)
            self._full.pop(key, None)
            if self._reach.get(key) == LIVE:
                self._reach[key] = f"answers (live line lost: {why})"
        if self._status.state is not ConnectionState.OFF:
            self._set_status(self._status_now())

    async def _close(self) -> None:
        self._watcher.stop()
        mover, self._mover = self._mover, None
        if mover is not None and mover is not asyncio.current_task():
            mover.cancel()
        sockets, self._sockets = self._sockets, {}
        await asyncio.gather(*(socket.stop() for socket in sockets.values()))
        self.api.live.clear()
        self._full.clear()
        self._reach.clear()

    def _take_old_list(self) -> None:
        """0.1's addresses typed into one field become the list (once)."""
        old = str(self._settings.get("devices") or "").strip()
        if old and not self.book.devices():
            for address in self.addresses(old):
                self.book.put(ShellyDevice(address, 1, address, ""))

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
