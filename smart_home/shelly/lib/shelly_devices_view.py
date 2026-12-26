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
                where = self._connection.account_name(device.account) if device.cloud else device.address
                reach = self._connection.reach(device.key) or "not asked yet"
                with ui.column().classes("gap-0 flex-1").style("min-width: 14rem"):
                    ui.label(f"{device.model or '?'} · gen {device.gen} · {where} · {reach}") \
                        .classes("text-xs opacity-70")
                    if device.mac and not device.cloud:
                        ui.label(f"MAC {device.mac_text}").classes("text-xs opacity-50 font-mono") \
                            .tooltip("Stays when your router gives it a new address: the toolbox then finds it "
                                     "again by this")
                if not device.cloud:
                    own = self._connection.has_own_password(device.key)
                    ui.button(icon="key",
                              on_click=lambda _, d=device: self._password(d)) \
                        .props(f"flat dense round {'color=primary' if own else 'color=grey'}") \
                        .tooltip("Its own password (it has one)" if own else
                                 "Its own password, if it doesn't use the shared one")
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
                where = self._connection.account_name(device.account) if device.cloud else \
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

    async def from_cloud(self, account_id: str) -> None:
        self._found = await self._connection.cloud_devices(account_id)
        self._moved = []
        self._found_where = self._connection.account_name(account_id)
        self._results.refresh()

    def _password(self, device: ShellyDevice) -> None:
        """A window for the Shelly's own password: saved, it connects again with it; empty takes it away."""
        with ui.dialog() as dialog, ui.card().classes("w-[26rem] max-w-full gap-2"):
            ui.label(f"{device.name}: its own password").classes("text-lg font-semibold")
            ui.label("Only if this Shelly has another password than the shared one. Empty and Save: it uses the "
                     "shared one again.").classes("text-sm")
            if self._connection.has_own_password(device.key):
                ui.label("It has one (not shown).").classes("text-xs text-positive")
            field = ui.input("Its password", password=True, password_toggle_button=True) \
                .props("dense outlined autocomplete=new-password autofocus").classes("w-full")

            async def save() -> None:
                await self._connection.set_password(device.key, str(field.value or ""))
                dialog.close()
                ui.notify(f"{device.name} uses its own password now" if field.value else
                          f"{device.name} uses the shared password again", type="positive")
                self._refresh()

            field.on("keydown.enter", lambda e: self._busy(e.sender, save()))
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button("Cancel", on_click=dialog.close).props("flat no-caps")
                ui.button("Save", icon="key", on_click=lambda e: self._busy(e.sender, save())) \
                    .props("unelevated no-caps")
        dialog.open()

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

    def refresh(self) -> None:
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


