from typing import TYPE_CHECKING, Any

from nicegui import ui

from .field_filler import FieldFiller

if TYPE_CHECKING:
    from .zigbee_connection import ZigbeeConnection

PAIR_SECONDS = 254  # Zigbee2MQTT's longest pairing time


class ZigbeeDevicesView:
    """On the connection's tab: search for the MQTT server (a found one goes into MQTT server), the Zigbee
    devices with their names (a new name is Zigbee2MQTT's own rename, so it shows everywhere), and letting
    new devices pair."""

    def __init__(self, connection: "ZigbeeConnection") -> None:
        self._connection = connection
        self._found: list[str] | None = None

    def build(self) -> None:
        with ui.row().classes("items-center gap-2"):
            ui.button("Search for the MQTT server", icon="search",
                      on_click=lambda e: self._busy(e.sender, self._search())).props("no-caps outline dense")
        self._results()
        ui.label("Your Zigbee devices").classes("text-subtitle2 mt-2")
        self._devices()

    @ui.refreshable_method
    def _results(self) -> None:
        if self._found is None:
            return
        if not self._found:
            ui.label("No MQTT server found on port 1883 (is Mosquitto running?).").classes("text-xs opacity-70")
        for host in self._found:
            with ui.row().classes("items-center no-wrap gap-2 w-full"):
                ui.label(f"MQTT server at {host}").classes("text-sm flex-1")
                ui.button("Use", icon="check", on_click=lambda _, h=host: self._use(h)).props("no-caps dense flat")

    @ui.refreshable_method
    def _devices(self) -> None:
        bridge = self._connection.bridge
        if not bridge.connected:
            ui.label("Connect first: then your devices show here.").classes("text-xs opacity-60")
            return
        if not bridge.devices:
            ui.label("No devices yet: press Pair new devices and put the device into pairing (often: hold its "
                     "button, or switch it on and off 5 times).").classes("text-xs opacity-60")
        for name in bridge.devices:
            detail = bridge.details.get(name, {})
            with ui.row().classes("items-center no-wrap gap-2 w-full"):
                field = ui.input("Name", value=name).props("dense outlined").classes("w-56")
                field.on("keydown.enter", lambda _, n=name, f=field: self._rename(n, f))
                field.on("blur", lambda _, n=name, f=field: self._rename(n, f))
                what = " · ".join(part for part in (detail.get("vendor"), detail.get("model"),
                                                    detail.get("description")) if part)
                ui.label(what or "not known to Zigbee2MQTT").classes("text-xs opacity-70 flex-1")
        with ui.row().classes("items-center gap-2"):
            ui.button("Pair new devices (4 minutes)", icon="add_link",
                      on_click=lambda e: self._busy(e.sender, self._pair(PAIR_SECONDS))) \
                .props("no-caps outline dense")
            ui.button("Stop pairing", icon="link_off", on_click=lambda e: self._busy(e.sender, self._pair(0))) \
                .props("no-caps flat dense")
            ui.button(icon="refresh", on_click=lambda: self._devices.refresh()).props("flat dense round") \
                .tooltip("Show the list again (a new device shows once it paired)")

    async def _search(self) -> None:
        ui.notify("Searching (a few seconds) ...")
        self._found = await self._connection.finder.search()
        self._results.refresh()

    def _use(self, host: str) -> None:
        if FieldFiller.fill("MQTT server", host):
            ui.notify("Filled in. Press Connect.", type="positive")

    async def _rename(self, old: str, field: Any) -> None:
        new = str(field.value or "").strip()
        if not new or new == old:
            return
        try:
            await self._connection.bridge.rename(old, new)
        except (ValueError, ConnectionError) as e:
            field.value = old
            ui.notify(str(e), type="negative")
            return
        ui.notify(f"{old} is now {new} (flows that name {old} need the new name)", type="positive")

    async def _pair(self, seconds: int) -> None:
        await self._connection.bridge.permit_join(seconds)
        ui.notify("New devices can pair for 4 minutes" if seconds else "Pairing stopped", type="positive")

    @staticmethod
    async def _busy(button: Any, work: Any) -> None:
        button.props("loading")
        try:
            await work
        except (ValueError, ConnectionError) as e:
            ui.notify(str(e), type="negative")
        finally:
            button.props(remove="loading")
