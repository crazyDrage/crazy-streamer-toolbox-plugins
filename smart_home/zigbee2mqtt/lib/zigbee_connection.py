import asyncio
from typing import Any

from streamer_toolbox.core.connections.connection_base import ConnectionBase
from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.connection_status import ConnectionStatus
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.setting_field import SettingField
from streamer_toolbox.core.interfaces.box import Box

from .boxes.get_device_state import GetDeviceState
from .boxes.send_to_device import SendToDevice
from .boxes.set_light import SetLight
from .boxes.switch_device import SwitchDevice
from .mqtt_finder import MqttFinder
from .mqtt_server import MqttServer
from .mqtt_server_book import MqttServerBook
from .zigbee_bridge import ZigbeeBridge
from .zigbee_bridges import ZigbeeBridges


class ZigbeeConnection(ConnectionBase):
    """Zigbee2MQTT through the MQTT server it uses (often Mosquitto, or the one in Home Assistant). As many
    MQTT servers (each with its Zigbee2MQTT) as he has (his 12-26), a list on the tab (MqttServerBook); each
    password, if the server has one, is kept in its own file (the plugin's keys), never in toolbox.toml.
    Connected while one of them works.

    Tried against a stand-in MQTT server in the tests, not yet against a real Zigbee2MQTT."""

    id = "zigbee2mqtt"
    title = "Zigbee2MQTT"
    icon = "lightbulb"
    kind = "smart_home"
    retry_when_down = True

    def __init__(self, bridges: ZigbeeBridges, book: MqttServerBook, finder: MqttFinder | None = None) -> None:
        super().__init__({"host": "", "port": "1883", "username": "", "base_topic": "zigbee2mqtt"})  # 0.2's
        self.bridges = bridges
        self.book = book
        self.finder = finder or MqttFinder()
        self._reach: dict[str, str] = {}  # server id → "works · 3 devices", or why not
        bridges.lost = self.lost

    def fields(self) -> list[SettingField]:
        return []  # every server has its own on the list

    def add_gui_settings(self) -> None:
        from .zigbee_devices_view import ZigbeeDevicesView
        ZigbeeDevicesView(self).build()

    # --- what the tab's list does ---

    def add(self, name: str, host: str, port: object = 1883, username: str = "",
            base_topic: str = "zigbee2mqtt") -> MqttServer:
        server = self.book.add(name, host, port, username, base_topic)
        self.bridges.sync(self.book.servers())
        return server

    def change(self, server_id: str, **values: Any) -> None:
        self.book.change(server_id, **values)

    async def remove(self, server_id: str) -> None:
        self.bridges.password(server_id).write("")
        self.book.remove(server_id)
        await self.reload()

    def reach(self, server_id: str) -> str:
        return self._reach.get(server_id, "")

    async def reload(self) -> None:
        if self._settings["enabled"]:
            await self.start()
        else:
            await self._sync()

    def lost(self, server_id: str = "") -> None:
        """An MQTT server went away: the toolbox tries again by itself (retry_when_down) when none is left."""
        if not self._settings["enabled"]:
            return
        name = self.bridges.names.get(server_id, "the MQTT server")
        self._reach[server_id] = f"lost {name}, trying again"
        status = self._status_now()
        self._set_status(status if status.ok else ConnectionStatus(ConnectionState.ERROR,
                                                                   f"Lost {name}, trying again", status.facts))

    # --- the connection ---

    async def test(self, settings: dict[str, Any]) -> ConnectionStatus:
        try:
            self.book.take_old(settings)
        except ValueError as e:
            return ConnectionStatus(ConnectionState.ERROR, str(e))
        servers = self.book.servers()
        if not servers:
            return self._none_yet()
        probes = [ZigbeeBridge(lambda device, data: None) for _ in servers]
        try:
            answers = await asyncio.gather(*(self._connect(probe, server) for probe, server in
                                             zip(probes, servers, strict=True)))
        finally:
            await asyncio.gather(*(probe.stop() for probe in probes))
        self._reach = dict(zip((server.id for server in servers), answers, strict=True))
        return self._status_now()

    async def start(self) -> None:
        try:
            self.book.take_old(self._settings)
        except ValueError as e:
            self._set_status(ConnectionStatus(ConnectionState.ERROR, str(e)))
            return
        await self._sync()
        servers = self.book.servers()
        if not servers:
            self._set_status(self._none_yet())
            return
        answers = await asyncio.gather(*(self._connect(self.bridges.bridges[server.id], server)
                                         for server in servers))
        self._reach = dict(zip((server.id for server in servers), answers, strict=True))
        self._set_status(self._status_now())

    async def stop(self) -> None:
        await asyncio.gather(*(bridge.stop() for bridge in self.bridges.bridges.values()))
        self._set_status(ConnectionStatus(ConnectionState.OFF))

    def boxes(self) -> list[Box]:
        return [SwitchDevice(self.bridges, self._need_on), SetLight(self.bridges, self._need_on),
                GetDeviceState(self.bridges, self._need_on), SendToDevice(self.bridges, self._need_on)]

    async def _sync(self) -> None:
        for gone in self.bridges.sync(self.book.servers()):
            await gone.stop()

    async def _connect(self, bridge: ZigbeeBridge, server: MqttServer) -> str:
        password = self.bridges.password(server.id)
        try:
            answered = await bridge.start(server.host, server.port, server.username,
                                          password.read_or_empty() if server.username else "", server.base_topic)
        except ConnectionError as e:
            return password.hide(str(e))
        if not answered:
            return f"works, but Zigbee2MQTT didn't answer under '{server.base_topic}' (is it running?)"
        return f"works · {len(bridge.devices)} devices"

    def _status_now(self) -> ConnectionStatus:
        servers = self.book.servers()
        working = [s for s in servers if self._reach.get(s.id, "").startswith("works")]
        facts = tuple((s.name, f"{s.where} · {self._reach.get(s.id) or 'not asked yet'}") for s in servers)
        problems = [f"{s.name}: {self._reach[s.id]}" for s in servers
                    if s.id in self._reach and not self._reach[s.id].startswith("works · ")]
        if not working:
            return ConnectionStatus(ConnectionState.ERROR, "; ".join(problems) or "No MQTT server works", facts)
        return ConnectionStatus(ConnectionState.CONNECTED, "; ".join(problems), facts)

    @staticmethod
    def _none_yet() -> ConnectionStatus:
        return ConnectionStatus(ConnectionState.ERROR, "No MQTT server yet: search for it or add it below")

    def _need_on(self) -> None:
        if not self._settings["enabled"]:
            raise NotConnectedError("Zigbee2MQTT is switched off under Connections → Zigbee2MQTT")
        if not any(bridge.connected for bridge in self.bridges.bridges.values()):
            raise NotConnectedError(f"Zigbee2MQTT is not connected ({self._status.detail or 'press Connect'})")
