import re
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .home_assistant_server import MAIN, HomeAssistantServer

OLD_DEFAULT = "http://homeassistant.local:8123"  # 0.2's address field before anything was typed


class ServerBook:
    """The Home Assistant servers he added, in the plugin's own settings (config/plugins/home_assistant.json)."""

    def __init__(self, load: Callable[[], dict[str, Any]], save: Callable[[dict[str, Any]], None]) -> None:
        self._load = load
        self._save = save

    def servers(self) -> list[HomeAssistantServer]:
        saved = self._load().get("servers") or []
        return [HomeAssistantServer.from_dict(entry) for entry in saved if isinstance(entry, dict) and entry.get("id")]

    def get(self, server_id: str) -> HomeAssistantServer | None:
        return next((server for server in self.servers() if server.id == server_id), None)

    def add(self, name: str, url: str) -> HomeAssistantServer:
        url = self.clean_url(url)
        if not url:
            raise ValueError("Type its address, e.g. http://homeassistant.local:8123")
        servers = self.servers()
        if any(server.url == url for server in servers):
            raise ValueError(f"{url} is on the list already")
        taken = {server.id for server in servers}
        server_id = MAIN if MAIN not in taken else self._free_id(name or url, taken)
        server = HomeAssistantServer(server_id, name.strip() or f"Home Assistant {len(servers) + 1}", url)
        self._write([*servers, server])
        return server

    def change(self, server_id: str, name: str | None = None, url: str | None = None) -> HomeAssistantServer:
        found = self.get(server_id)
        if found is None:
            raise ValueError(f"No Home Assistant {server_id!r}")
        new_name = (name.strip() or found.name) if name is not None else found.name
        new_url = (self.clean_url(url) or found.url) if url is not None else found.url
        changed = replace(found, name=new_name, url=new_url)
        self._write([changed if server.id == server_id else server for server in self.servers()])
        return changed

    def remove(self, server_id: str) -> None:
        self._write([server for server in self.servers() if server.id != server_id])

    def take_old(self, url: str, has_token: bool) -> None:
        """0.2's one Home Assistant (the Address field + the token) becomes the first on the list (once)."""
        if "servers" in self._load():
            return  # taken already (or he made his own list): once only
        url = self.clean_url(url)
        found = [HomeAssistantServer(MAIN, "Home Assistant", url)] if url and (has_token or url != OLD_DEFAULT) else []
        self._write(found)

    @staticmethod
    def clean_url(url: str | None) -> str:
        text = str(url or "").strip().rstrip("/")
        if text and not text.startswith(("http://", "https://")):
            text = "http://" + text
        return text

    @staticmethod
    def _free_id(text: str, taken: set[str]) -> str:
        base = re.sub(r"[^a-z0-9]+", "_", text.lower().removeprefix("http://").removeprefix("https://"))
        base = base.strip("_")[:20] or "server"
        found, n = base, 2
        while found in taken or found == MAIN:
            found, n = f"{base}_{n}", n + 1
        return found

    def _write(self, servers: list[HomeAssistantServer]) -> None:
        self._save({**self._load(), "servers": [server.to_dict() for server in servers]})
