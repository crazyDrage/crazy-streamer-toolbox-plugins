from collections.abc import Callable
from typing import Any

from streamer_toolbox.core.connections.secret_file import SecretFile

from .mqtt_server import MAIN, MqttServer
from .zigbee_bridge import ZigbeeBridge


class ZigbeeBridges:
    """The Zigbee2MQTTs the boxes and the trigger talk to, one ZigbeeBridge per MQTT server: which one a device
    is behind, and every device of all of them for the pickers. A device of the first one (MAIN) is named as
    Zigbee2MQTT names it (Lamp); one behind another server has its id in front (office:Lamp).

    changed(server_id, device, data) for every state a device sends; lost(server_id) when a server went away."""

    def __init__(self, password_for: Callable[[str], SecretFile],
                 changed: Callable[[str, str, dict[str, Any]], None],
                 make_bridge: Callable[..., ZigbeeBridge] = ZigbeeBridge) -> None:
        self._password_for = password_for
        self._changed = changed
        self._make_bridge = make_bridge
        self.lost: Callable[[str], None] = lambda server_id: None
        self.bridges: dict[str, ZigbeeBridge] = {}
        self.names: dict[str, str] = {}

    def password(self, server_id: str) -> SecretFile:
        return self._password_for(server_id)

    def sync(self, servers: list[MqttServer]) -> list[ZigbeeBridge]:
        """Follows the list (a bridge each, kept while its server is on it); returns the bridges that went."""
        gone = [bridge for server_id, bridge in self.bridges.items() if server_id not in {s.id for s in servers}]
        bridges = {}
        for server in servers:
            bridge = self.bridges.get(server.id)
            if bridge is None:
                sid = server.id
                bridge = self._make_bridge(lambda device, data, sid=sid: self._changed(sid, device, data))
                bridge.on_lost = lambda sid=sid: self.lost(sid)
            bridges[server.id] = bridge
        self.bridges = bridges
        self.names = {server.id: server.name for server in servers}
        return gone

    @staticmethod
    def key(server_id: str, device: str) -> str:
        return device if server_id == MAIN else f"{server_id}:{device}"

    def pick(self, key: object) -> tuple[ZigbeeBridge, str]:
        """The bridge and the device's own name of a device as a box names it."""
        value = str(key or "").strip()
        if not value:
            raise ValueError("Pick a device")
        server_id, colon, device = value.partition(":")
        if colon and server_id in self.bridges:
            return self.bridges[server_id], device
        if not self.bridges:
            raise ValueError("No MQTT server yet: add one under Connections → Zigbee2MQTT")
        first = MAIN if MAIN in self.bridges else next(iter(self.bridges))
        return self.bridges[first], value  # a name with ":" in it, behind the first server

    async def device_names(self) -> dict[str, str]:
        several = len(self.bridges) > 1
        found = {}
        for server_id, bridge in self.bridges.items():
            for device in bridge.devices:
                found[self.key(server_id, device)] = f"{device} · {self.names[server_id]}" if several else device
        return found
