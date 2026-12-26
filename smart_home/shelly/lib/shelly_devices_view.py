from collections.abc import Awaitable
from typing import TYPE_CHECKING, Any

from nicegui import ui

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

from .shelly_device import ShellyDevice

if TYPE_CHECKING:
    from .shelly_connection import ShellyConnection


class ShellyDevicesView:
    """The Shellys on the connection's tab: each with the name he gives it (also onto the Shelly itself if he
    wants), what it is, where, and whether it answers; added by address, by searching the network, or from
    Shelly Cloud."""

    def __init__(self, connection: "ShellyConnection") -> None:
        self._connection = connection
        self._found: list[ShellyDevice] = []
        self._found_where = ""
        self._moved: list[ShellyDevice] = []

    def build(self) -> None:
        ui.label("Your Shellys").classes("text-subtitle2 mt-2")
        self._devices()
        with ui.row().classes("items-center no-wrap gap-2 w-full"):
            address = ui.input("Add by its address", placeholder="192.168.1.30") \
                .props("dense outlined").classes("flex-1")
            ui.button("Add", icon="add", on_click=lambda e: self._busy(e.sender, self._add(address))) \
                .props("no-caps unelevated dense")
        with ui.row().classes("items-center gap-2"):
            ui.button("Search my network", icon="search",
                      on_click=lambda e: self._busy(e.sender, self._search())).props("no-caps outline dense")
            ui.button("Get them from Shelly Cloud", icon="cloud_download",
                      on_click=lambda e: self._busy(e.sender, self._from_cloud())).props("no-caps outline dense")
        self._results()

    @ui.refreshable_method
    def _devices(self) -> None:
        devices = self._connection.book.devices()
        if not devices:
            ui.label("None yet: search your network, or add one by its address (the Shelly app shows it: the "
                     "device → settings → Device information).").classes("text-xs opacity-60")
            return
        for device in devices:
            with ui.row().classes("items-center gap-x-2 gap-y-1 w-full").style("flex-wrap: wrap"):
                ui.icon("cloud" if device.cloud else "wifi").classes("opacity-60")
                name = ui.input("Name", value=device.name).props("dense outlined").classes("w-48")
                name.on("keydown.enter", lambda _, d=device, n=name: self._rename(d, n.value))
                name.on("blur", lambda _, d=device, n=name: self._rename(d, n.value))
                where = "Shelly Cloud" if device.cloud else device.address
                reach = self._connection.reach(device.key) or "not asked yet"
                with ui.column().classes("gap-0 flex-1").style("min-width: 14rem"):
                    ui.label(f"{device.model or '?'} · gen {device.gen} · {where} · {reach}") \
                        .classes("text-xs opacity-70")
                    if device.mac and not device.cloud:
                        ui.label(f"MAC {device.mac_text}").classes("text-xs opacity-50 font-mono") \
                            .tooltip("Stays when your router gives it a new address: the toolbox then finds it "
                                     "again by this")
                if not device.cloud:
                    ui.button(icon="drive_file_rename_outline",
                              on_click=lambda e, d=device, n=name:
                              self._busy(e.sender, self._name_on_device(d, n.value))) \
                        .props("flat dense round").tooltip("Give the Shelly itself this name (what its app shows)")
                ui.button(icon="delete", on_click=lambda e, d=device: self._busy(e.sender, self._remove(d))) \
                    .props("flat dense round color=negative").tooltip("Take it off the list")

    @ui.refreshable_method
    def _results(self) -> None:
        if not self._found_where:
            return
        known = {device.key for device in self._connection.book.devices()}
        new = [device for device in self._found if device.key not in known]
        for device in self._moved:
            ui.label(f"{device.name} moved to {device.address} (was {device.was[-1]}): changed on your list") \
                .classes("text-xs text-positive")
        ui.label(f"{self._found_where}: {len(self._found)} found, {len(new)} not on your list yet") \
            .classes("text-xs opacity-70")
        for device in new:
            with ui.row().classes("items-center no-wrap gap-2 w-full"):
                what = device.name if device.name.startswith(device.model) else f"{device.name} · {device.model}"
                where = "Shelly Cloud" if device.cloud else \
                    f"{device.address}{f' · MAC {device.mac_text}' if device.mac else ''}"
                ui.label(f"{what} · gen {device.gen} · {where}").classes("text-sm flex-1")
                ui.button("Add", icon="add", on_click=lambda e, d=device: self._busy(e.sender, self._add_found(d))) \
                    .props("no-caps dense flat")
        if len(new) > 1:
            ui.button(f"Add all {len(new)}", icon="playlist_add",
                      on_click=lambda e: self._busy(e.sender, self._add_all(new))).props("no-caps dense outline")

    async def _add(self, field: Any) -> None:
        device = await self._connection.add_address(str(field.value or ""))
        field.value = ""
        ui.notify(f"Added {device.name}", type="positive")
        self._refresh()

    async def _search(self) -> None:
        ui.notify("Searching your network (a few seconds) ...")
        self._found = await self._connection.finder.search()
        self._moved = await self._connection.found(self._found)
        self._found_where = "Your network"
        self._refresh()

    async def _from_cloud(self) -> None:
        self._found = await self._connection.cloud_devices()
        self._moved = []
        self._found_where = "Shelly Cloud"
        self._results.refresh()

    async def _add_found(self, device: ShellyDevice) -> None:
        await self._connection.add(device)
        self._refresh()

    async def _add_all(self, devices: list[ShellyDevice]) -> None:
        for device in devices:
            self._connection.book.put(device)
        await self._connection.reload()
        self._refresh()

    async def _rename(self, device: ShellyDevice, name: str) -> None:
        if (name or "").strip() and name.strip() != device.name:
            try:
                await self._connection.rename(device.key, name)
            except (ValueError, NotConnectedError) as e:
                ui.notify(str(e), type="negative")

    async def _name_on_device(self, device: ShellyDevice, name: str) -> None:
        await self._connection.rename(device.key, name or device.name, on_device=True)
        ui.notify(f"The Shelly is now called {name or device.name}", type="positive")

    async def _remove(self, device: ShellyDevice) -> None:
        await self._connection.remove(device.key)
        self._refresh()

    def _refresh(self) -> None:
        self._devices.refresh()
        self._results.refresh()

    @staticmethod
    async def _busy(button: Any, work: Awaitable[None]) -> None:
        """Runs what a button does with the button spinning; an error becomes a red note."""
        button.props("loading")
        try:
            await work
        except (ValueError, NotConnectedError) as e:
            ui.notify(str(e), type="negative")
        finally:
            button.props(remove="loading")


