from typing import TYPE_CHECKING, Any

from nicegui import ui

from .mqtt_server import MqttServer

if TYPE_CHECKING:
    from .zigbee_connection import ZigbeeConnection

PAIR_SECONDS = 254  # Zigbee2MQTT's longest pairing time


class ZigbeeDevicesView:
    """On the connection's tab: the MQTT servers (as many as he has, his 12-26), each with where it is, its
    login, whether it works, its Zigbee devices with their names (a new name is Zigbee2MQTT's own rename, so it
    shows everywhere) and letting new devices pair; added by hand or by searching the network."""

    def __init__(self, connection: "ZigbeeConnection") -> None:
        self._connection = connection
        self._found: list[str] | None = None

    def build(self) -> None:
        ui.label("Your MQTT servers (each with its Zigbee2MQTT)").classes("text-subtitle2 mt-2")
        self._list()
        with ui.row().classes("items-center gap-2 w-full").style("flex-wrap: wrap"):
            name = ui.input("Name", placeholder="Home").props("dense outlined").classes("w-32")
            host = ui.input("MQTT server", placeholder="localhost or 192.168.1.20").props("dense outlined") \
                .classes("flex-1").style("min-width: 12rem")
            port = ui.input("Port", value="1883").props("dense outlined").classes("w-20")
            ui.button("Add", icon="add", on_click=lambda: self._add(name, host, port)).props("no-caps unelevated dense")
        ui.button("Search for MQTT servers", icon="search", on_click=lambda e: self._busy(e.sender, self._search())) \
            .props("no-caps outline dense")
        self._results()

    @ui.refreshable_method
    def _list(self) -> None:
        servers = self._connection.book.servers()
        if not servers:
            ui.label("None yet: search for it, or add it by its address (the PC Mosquitto runs on).") \
                .classes("text-xs opacity-60")
        for server in servers:
            with ui.card().classes("w-full gap-1").props("flat bordered"):
                self._server(server)

    def _server(self, server: MqttServer) -> None:
        from streamer_toolbox.gui.components.secret_input import SecretInput
        with ui.row().classes("items-center gap-2 w-full").style("flex-wrap: wrap"):
            ui.icon("hub").classes("opacity-60")
            for key, label, value, width in (("name", "Name", server.name, "w-32"),
                                             ("host", "MQTT server", server.host, "w-44"),
                                             ("port", "Port", str(server.port), "w-20"),
                                             ("username", "User name", server.username, "w-32"),
                                             ("base_topic", "Base topic", server.base_topic, "w-32")):
                field = ui.input(label, value=value).props("dense outlined").classes(width)
                field.on("blur", lambda _, k=key, f=field, s=server.id: self._change(s, k, f.value))
            ui.button(icon="delete", on_click=lambda e, s=server.id: self._busy(e.sender, self._remove(s))) \
                .props("flat dense round color=negative").tooltip("Take it off the list (and its password)")
        ui.label(self._connection.reach(server.id) or "not asked yet: press Connect").classes("text-xs opacity-70")
        SecretInput(self._connection.bridges.password(server.id), "MQTT password (only with a user name)")
        bridge = self._connection.bridges.bridges.get(server.id)
        if bridge is None or not bridge.connected:
            return
        with ui.expansion(f"Its Zigbee devices ({len(bridge.devices)})", icon="lightbulb").classes("w-full"):
            if not bridge.devices:
                ui.label("No devices yet: press Pair new devices and put the device into pairing (often: hold its "
                         "button, or switch it on and off 5 times).").classes("text-xs opacity-60")
            for name in bridge.devices:
                detail = bridge.details.get(name, {})
                with ui.row().classes("items-center no-wrap gap-2 w-full"):
                    field = ui.input("Name", value=name).props("dense outlined").classes("w-56")
                    field.on("keydown.enter", lambda _, n=name, f=field, b=bridge: self._rename(b, n, f))
                    field.on("blur", lambda _, n=name, f=field, b=bridge: self._rename(b, n, f))
                    what = " · ".join(part for part in (detail.get("vendor"), detail.get("model"),
                                                        detail.get("description")) if part)
                    ui.label(what or "not known to Zigbee2MQTT").classes("text-xs opacity-70 flex-1")
            with ui.row().classes("items-center gap-2"):
                ui.button("Pair new devices (4 minutes)", icon="add_link",
                          on_click=lambda e, b=bridge: self._busy(e.sender, self._pair(b, PAIR_SECONDS))) \
                    .props("no-caps outline dense")
                ui.button("Stop pairing", icon="link_off",
                          on_click=lambda e, b=bridge: self._busy(e.sender, self._pair(b, 0))) \
                    .props("no-caps flat dense")
                ui.button(icon="refresh", on_click=lambda: self._list.refresh()).props("flat dense round") \
                    .tooltip("Show the list again (a new device shows once it paired)")

    @ui.refreshable_method
    def _results(self) -> None:
        if self._found is None:
            return
        known = {server.host for server in self._connection.book.servers()}
        if not self._found:
            ui.label("No MQTT server found on port 1883 (is Mosquitto running?).").classes("text-xs opacity-70")
        for host in self._found:
            with ui.row().classes("items-center no-wrap gap-2 w-full"):
                ui.label(f"MQTT server at {host}" + (" (on your list)" if host in known else "")) \
                    .classes("text-sm flex-1")
                if host not in known:
                    ui.button("Add", icon="add", on_click=lambda _, h=host: self._add_found(h)) \
                        .props("no-caps dense flat")

    def _add(self, name: Any, host: Any, port: Any) -> None:
        try:
            server = self._connection.add(str(name.value or ""), str(host.value or ""), port.value)
        except ValueError as e:
            ui.notify(str(e), type="negative")
            return
        name.value = host.value = ""
        ui.notify(f"Added {server.name}: a user name and password if it has a login, then press Connect",
                  type="positive")
        self._refresh()

    def _add_found(self, host: str) -> None:
        try:
            server = self._connection.add("", host)
        except ValueError as e:
            ui.notify(str(e), type="negative")
            return
        ui.notify(f"Added {server.name}: press Connect", type="positive")
        self._refresh()

    def _change(self, server_id: str, key: str, value: Any) -> None:
        try:
            self._connection.change(server_id, **{key: value})
        except ValueError as e:
            ui.notify(str(e), type="negative")

    async def _remove(self, server_id: str) -> None:
        await self._connection.remove(server_id)
        self._refresh()

    async def _search(self) -> None:
        ui.notify("Searching (a few seconds) ...")
        self._found = await self._connection.finder.search()
        self._results.refresh()

    @staticmethod
    async def _rename(bridge: Any, old: str, field: Any) -> None:
        new = str(field.value or "").strip()
        if not new or new == old:
            return
        try:
            await bridge.rename(old, new)
        except (ValueError, ConnectionError) as e:
            field.value = old
            ui.notify(str(e), type="negative")
            return
        ui.notify(f"{old} is now {new} (flows that name {old} need the new name)", type="positive")

    @staticmethod
    async def _pair(bridge: Any, seconds: int) -> None:
        await bridge.permit_join(seconds)
        ui.notify("New devices can pair for 4 minutes" if seconds else "Pairing stopped", type="positive")

    def _refresh(self) -> None:
        self._list.refresh()
        self._results.refresh()

    @staticmethod
    async def _busy(button: Any, work: Any) -> None:
        button.props("loading")
        try:
            await work
        except (ValueError, ConnectionError) as e:
            ui.notify(str(e), type="negative")
        finally:
            button.props(remove="loading")
