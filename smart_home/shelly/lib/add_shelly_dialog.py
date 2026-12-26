from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from nicegui import ui

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

from .cloud_accounts_view import CloudAccountsView
from .shelly_device import ShellyDevice

if TYPE_CHECKING:
    from .shelly_connection import ShellyConnection


class AddShellyDialog:
    """Add a Shelly, in a window (his 12-26: "in this popup we should choose if we add from local or cloud"):
    In my network (by its address with its login, or a search of the network) or Shelly Cloud (its accounts,
    and the Shellys of one to add). `done` redraws the list after each one added."""

    def __init__(self, connection: "ShellyConnection", done: Callable[[], None]) -> None:
        self._connection = connection
        self._done = done
        self._found: list[ShellyDevice] | None = None
        self._moved: list[ShellyDevice] = []
        self._cloud: list[ShellyDevice] | None = None
        self._cloud_name = ""

    def open(self) -> None:
        with ui.dialog() as dialog, ui.card().classes("w-[40rem] max-w-full gap-2"):
            with ui.row().classes("items-center w-full"):
                ui.label("Add a Shelly").classes("text-lg font-semibold flex-1")
                ui.button(icon="close", on_click=dialog.close).props("flat round dense")
            with ui.tabs().classes("w-full").props("dense align=left no-caps") as tabs:
                local = ui.tab("In my network", icon="wifi")
                cloud = ui.tab("Shelly Cloud", icon="cloud")
            with ui.tab_panels(tabs, value=local).classes("w-full"):
                with ui.tab_panel(local).classes("p-0 gap-2"):
                    self._local()
                with ui.tab_panel(cloud).classes("p-0 gap-2"):
                    CloudAccountsView(self._connection, self._get_cloud).build()
                    self._cloud_results()
        dialog.open()

    # --- in my network ---

    def _local(self) -> None:
        ui.label("By its address (the Shelly app: the device → settings → Device information).") \
            .classes("text-xs opacity-70")
        with ui.row().classes("items-center gap-2 w-full").style("flex-wrap: wrap"):
            address = ui.input("Address", placeholder="192.168.1.30").props("dense outlined").classes("flex-1") \
                .style("min-width: 10rem")
            username = ui.input("User name", value="admin").props("dense outlined").classes("w-28") \
                .tooltip("Only gen 1 Shellys with a login; newer ones always use admin")
            password = ui.input("Password", password=True, password_toggle_button=True) \
                .props("dense outlined autocomplete=new-password").classes("w-40").tooltip("Only if it has a login")
            ui.button("Add", icon="add",
                      on_click=lambda e: self._busy(e.sender, self._add(address, username, password))) \
                .props("no-caps unelevated dense")
        ui.separator()
        ui.button("Search my network", icon="search", on_click=lambda e: self._busy(e.sender, self._search())) \
            .props("no-caps outline dense")
        self._results()

    @ui.refreshable_method
    def _results(self) -> None:
        if self._found is None:
            return
        for device in self._moved:
            ui.label(f"{device.name} moved to {device.address} (was {device.was[-1]}): changed on your list") \
                .classes("text-xs text-positive")
        self._list(self._found, "Your network")

    async def _add(self, address: Any, username: Any, password: Any) -> None:
        device = await self._connection.add_address(str(address.value or ""), str(username.value or ""),
                                                    str(password.value or ""))
        address.value = password.value = ""
        ui.notify(f"Added {device.name}", type="positive")
        self._added()

    async def _search(self) -> None:
        ui.notify("Searching your network (a few seconds) ...")
        self._found = await self._connection.finder.search()
        self._moved = await self._connection.found(self._found)
        self._results.refresh()
        if self._moved:
            self._done()

    # --- Shelly Cloud ---

    async def _get_cloud(self, account_id: str) -> None:
        self._cloud = await self._connection.cloud_devices(account_id)
        self._cloud_name = self._connection.account_name(account_id)
        self._cloud_results.refresh()

    @ui.refreshable_method
    def _cloud_results(self) -> None:
        if self._cloud is not None:
            self._list(self._cloud, self._cloud_name)

    # --- both ---

    def _list(self, found: list[ShellyDevice], where: str) -> None:
        known = {device.key for device in self._connection.book.devices()}
        new = [device for device in found if device.key not in known]
        ui.label(f"{where}: {len(found)} found, {len(new)} not on your list yet").classes("text-xs opacity-70")
        for device in new:
            with ui.row().classes("items-center no-wrap gap-2 w-full"):
                what = device.name if device.name.startswith(device.model) else f"{device.name} · {device.model}"
                place = "" if device.cloud else f" · {device.address}" + \
                    (f" · MAC {device.mac_text}" if device.mac else "")
                ui.label(f"{what} · gen {device.gen}{place}").classes("text-sm flex-1")
                ui.button("Add", icon="add", on_click=lambda e, d=device: self._busy(e.sender, self._add_found(d))) \
                    .props("no-caps dense flat")
        if len(new) > 1:
            ui.button(f"Add all {len(new)}", icon="playlist_add",
                      on_click=lambda e: self._busy(e.sender, self._add_all(new))).props("no-caps dense outline")

    async def _add_found(self, device: ShellyDevice) -> None:
        await self._connection.add(device)
        ui.notify(f"Added {device.name}", type="positive")
        self._added()

    async def _add_all(self, devices: list[ShellyDevice]) -> None:
        for device in devices:
            self._connection.book.put(device)
        await self._connection.reload()
        ui.notify(f"Added {len(devices)} Shellys", type="positive")
        self._added()

    def _added(self) -> None:
        self._results.refresh()
        self._cloud_results.refresh()
        self._done()

    @staticmethod
    async def _busy(button: Any, work: Awaitable[None]) -> None:
        button.props("loading")
        try:
            await work
        except (ValueError, NotConnectedError) as e:
            ui.notify(str(e), type="negative")
        finally:
            button.props(remove="loading")
