import re
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .mqtt_server import MAIN, MqttServer


class MqttServerBook:
    """The MQTT servers he added, in the plugin's own settings (config/plugins/zigbee2mqtt.json)."""

    def __init__(self, load: Callable[[], dict[str, Any]], save: Callable[[dict[str, Any]], None]) -> None:
        self._load = load
        self._save = save

    def servers(self) -> list[MqttServer]:
        saved = self._load().get("servers") or []
        return [MqttServer.from_dict(entry) for entry in saved if isinstance(entry, dict) and entry.get("id")]

    def get(self, server_id: str) -> MqttServer | None:
        return next((server for server in self.servers() if server.id == server_id), None)

    def add(self, name: str, host: str, port: object = 1883, username: str = "",
            base_topic: str = "zigbee2mqtt") -> MqttServer:
        host = host.strip()
        if not host:
            raise ValueError("Type the MQTT server's address: localhost, an IP or a name")
        servers = self.servers()
        taken = {server.id for server in servers}
        server_id = MAIN if MAIN not in taken else self._free_id(name or host, taken)
        server = MqttServer(server_id, name.strip() or f"MQTT server {len(servers) + 1}", host, self.port(port),
                            username.strip(), base_topic.strip().strip("/") or "zigbee2mqtt")
        if any(known.where == server.where and known.base_topic == server.base_topic for known in servers):
            raise ValueError(f"{server.where} ({server.base_topic}) is on the list already")
        self._write([*servers, server])
        return server

    def change(self, server_id: str, **values: Any) -> MqttServer:
        found = self.get(server_id)
        if found is None:
            raise ValueError(f"No MQTT server {server_id!r}")
        clean = {key: str(value).strip() for key, value in values.items() if value is not None}
        if "port" in clean:
            clean["port"] = self.port(clean["port"])
        if "base_topic" in clean:
            clean["base_topic"] = clean["base_topic"].strip("/") or "zigbee2mqtt"
        for key in ("name", "host"):
            if key in clean and not clean[key]:
                clean.pop(key)  # a name or address can't be empty: the old one stays
        changed = replace(found, **clean)
        self._write([changed if server.id == server_id else server for server in self.servers()])
        return changed

    def remove(self, server_id: str) -> None:
        self._write([server for server in self.servers() if server.id != server_id])

    def take_old(self, settings: dict[str, Any]) -> None:
        """0.2's one MQTT server (the connection's fields) becomes the first on the list (once)."""
        if "servers" in self._load():
            return
        host = str(settings.get("host") or "").strip()
        found = [MqttServer(MAIN, "Zigbee2MQTT", host, self.port(settings.get("port") or 1883),
                            str(settings.get("username") or "").strip(),
                            str(settings.get("base_topic") or "").strip().strip("/") or "zigbee2mqtt")] if host else []
        self._write(found)

    @staticmethod
    def port(value: object) -> int:
        try:
            port = int(str(value or "1883").strip())
        except ValueError:
            raise ValueError("The port must be a number, like 1883") from None
        if not 0 < port < 65536:
            raise ValueError("The port must be between 1 and 65535")
        return port

    @staticmethod
    def _free_id(text: str, taken: set[str]) -> str:
        base = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:20] or "server"
        found, n = base, 2
        while found in taken or found == MAIN:
            found, n = f"{base}_{n}", n + 1
        return found

    def _write(self, servers: list[MqttServer]) -> None:
        self._save({**self._load(), "servers": [server.to_dict() for server in servers]})
