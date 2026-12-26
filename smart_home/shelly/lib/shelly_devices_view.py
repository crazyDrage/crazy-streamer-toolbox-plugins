from typing import TYPE_CHECKING

from nicegui import ui

from .add_shelly_dialog import AddShellyDialog
from .edit_shelly_dialog import EditShellyDialog
from .shelly_device import ShellyDevice

if TYPE_CHECKING:
    from .shelly_connection import ShellyConnection


class ShellyDevicesView:
    """The Shellys on the connection's tab: each with its name, what it is, where, whether it answers, an edit
    button (name, login, refresh: EditShellyDialog) and a delete button; "Add a Shelly" opens AddShellyDialog
    (from the network or from Shelly Cloud). His 12-26: "add an edit button to every device ... for adding a
    device we should add a popup, too"."""

    def __init__(self, connection: "ShellyConnection") -> None:
        self._connection = connection

    def build(self) -> None:
        ui.label("Your Shellys").classes("text-subtitle2 mt-2")
        self._devices()
        ui.button("Add a Shelly", icon="add", on_click=lambda: AddShellyDialog(self._connection, self.refresh).open()) \
            .props("no-caps unelevated")

    def refresh(self) -> None:
        self._devices.refresh()

    @ui.refreshable_method
    def _devices(self) -> None:
        devices = self._connection.book.devices()
        if not devices:
            ui.label("None yet: Add a Shelly finds them in your network or in Shelly Cloud.") \
                .classes("text-xs opacity-60")
            return
        for device in devices:
            with ui.row().classes("items-center no-wrap gap-2 w-full"):
                ui.icon("cloud" if device.cloud else "wifi").classes("opacity-60")
                with ui.column().classes("gap-0 flex-1 min-w-0"):
                    ui.label(device.name).classes("text-sm font-medium break-words")
                    ui.label(self._about(device)).classes("text-xs opacity-70 break-words")
                    if device.mac and not device.cloud:
                        ui.label(f"MAC {device.mac_text}").classes("text-xs opacity-50 font-mono") \
                            .tooltip("Stays when your router gives it a new address: the toolbox then finds it "
                                     "again by this")
                ui.button(icon="edit", on_click=lambda _, d=device: EditShellyDialog(self._connection, d,
                                                                                    self.refresh).open()) \
                    .props("flat dense round").tooltip("Change its name, login and refresh")
                ui.button(icon="delete", on_click=lambda e, d=device: self._remove(e.sender, d)) \
                    .props("flat dense round color=negative").tooltip("Take it off the list")

    def _about(self, device: ShellyDevice) -> str:
        where = self._connection.account_name(device.account) if device.cloud else device.address
        reach = self._connection.reach(device.key) or "not asked yet"
        login = " · own login" if not device.cloud and self._connection.has_own_password(device.key) else ""
        return f"{device.model or '?'} · gen {device.gen} · {where} · {reach}{login}"

    async def _remove(self, button: ui.button, device: ShellyDevice) -> None:
        button.props("loading")
        try:
            await self._connection.remove(device.key)
        finally:
            button.props(remove="loading")
        ui.notify(f"{device.name} is off the list", type="positive")
        self.refresh()
