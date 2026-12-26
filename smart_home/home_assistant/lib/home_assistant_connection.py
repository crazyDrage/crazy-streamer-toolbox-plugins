import asyncio
from collections.abc import Callable
from typing import Any

from streamer_toolbox.core.connections.connection_base import ConnectionBase
from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.connection_status import ConnectionStatus
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.setting_field import SettingField
from streamer_toolbox.core.interfaces.box import Box

from .boxes.call_service import CallService
from .boxes.get_entity_state import GetEntityState
from .boxes.set_light import SetLight
from .boxes.switch_entity import SwitchEntity
from .home_assistant_finder import HomeAssistantFinder
from .home_assistant_login import HomeAssistantLogin
from .home_assistant_server import MAIN, HomeAssistantServer
from .home_assistant_servers import HomeAssistantServers
from .home_assistant_socket import HomeAssistantSocket
from .server_book import OLD_DEFAULT, ServerBook

LIVE = "yes, changes come at once"


class HomeAssistantConnection(ConnectionBase):
    """Home Assistant over its REST API, with a long-lived access token each (kept in its own file, the
    plugin's keys, never in toolbox.toml). Every device Home Assistant has works: Zigbee, Tuya, Hue, Shelly, ...

    As many Home Assistants as he has (his 12-26), a list on the tab (ServerBook): each with its address and
    token, pasted or made by logging in on its own page (HomeAssistantLogin), found by a search of the network
    (HomeAssistantFinder). Each gets a live line (HomeAssistantSocket) that tells at once when an entity
    changes: `changed(server_id, entity_id, new_state, old_state)`. Connected while one of them answers.

    Tried against a stand-in in the tests, not yet against a real Home Assistant."""

    id = "home_assistant"
    title = "Home Assistant"
    icon = "home"
    kind = "smart_home"
    retry_when_down = True

    def __init__(self, servers: HomeAssistantServers, book: ServerBook,
                 changed: Callable[[str, str, dict | None, dict | None], None] = lambda *change: None,
                 finder: HomeAssistantFinder | None = None, login: HomeAssistantLogin | None = None,
                 make_socket: Callable[..., HomeAssistantSocket] = HomeAssistantSocket) -> None:
        super().__init__({"url": OLD_DEFAULT})  # 0.2's address, read once to start the list
        self.servers = servers
        self.book = book
        self.finder = finder or HomeAssistantFinder()
        self.login = login
        self._changed = changed
        self._make_socket = make_socket
        self._sockets: dict[str, HomeAssistantSocket] = {}
        self._reach: dict[str, str] = {}  # server id → "Home · 2026.12.0", or why not
        self._live_text: dict[str, str] = {}

    def fields(self) -> list[SettingField]:
        return []  # every server has its own address on the list

    def add_gui_settings(self) -> None:
        from .home_assistant_view import HomeAssistantView
        HomeAssistantView(self).build()

    # --- what the tab's list does ---

    def add(self, name: str, url: str) -> HomeAssistantServer:
        server = self.book.add(name, url)
        self.servers.sync(self.book.servers())
        return server

    def change(self, server_id: str, name: str | None = None, url: str | None = None) -> None:
        self.book.change(server_id, name, url)
        self.servers.sync(self.book.servers())

    async def remove(self, server_id: str) -> None:
        self.servers.token(server_id).write("")
        self.book.remove(server_id)
        await self.reload()

    def reach(self, server_id: str) -> str:
        return self._reach.get(server_id, "")

    def live(self, server_id: str) -> str:
        return self._live_text.get(server_id, "")

    async def reload(self) -> None:
        self.servers.sync(self.book.servers())
        if self._settings["enabled"]:
            await self.start()
        else:
            self._set_status(self._status_now())

    # --- the connection ---

    async def test(self, settings: dict[str, Any]) -> ConnectionStatus:
        self._take_old(settings)
        return await self._check()

    async def start(self) -> None:
        await self._close()
        self._take_old(self._settings)
        status = await self._check()
        self._set_status(status)
        if not status.ok:
            return
        for server in self.book.servers():
            if self._reach.get(server.id, "").startswith("answers"):
                sid = server.id
                socket = self._make_socket(self.servers.token(sid),
                                           lambda entity, new, old, sid=sid: self._changed(sid, entity, new, old),
                                           lambda live, why, sid=sid: self._live(sid, live, why))
                self._sockets[sid] = socket
                self._live_text[sid] = "starting"
                socket.start(server.url)
        self._set_status(self._status_now())

    async def stop(self) -> None:
        await self._close()
        self._set_status(ConnectionStatus(ConnectionState.OFF))

    def boxes(self) -> list[Box]:
        return [SwitchEntity(self.servers, self._need_on), SetLight(self.servers, self._need_on),
                GetEntityState(self.servers, self._need_on), CallService(self.servers, self._need_on)]

    async def _check(self) -> ConnectionStatus:
        servers = self.book.servers()
        self.servers.sync(servers)
        if not servers:
            return ConnectionStatus(ConnectionState.ERROR, "No Home Assistant yet: search your network or add one "
                                                           "by its address below")
        answers = await asyncio.gather(*(self._ask(server) for server in servers))
        self._reach = dict(zip((server.id for server in servers), answers, strict=True))
        return self._status_now()

    async def _ask(self, server: HomeAssistantServer) -> str:
        api = self.servers.apis[server.id]
        try:
            await api.call("GET", "/api/", timeout=5)
            config = await api.call("GET", "/api/config", timeout=5)
        except (ValueError, NotConnectedError) as e:
            return str(e)
        home = str(config.get("location_name") or "") if isinstance(config, dict) else ""
        version = str(config.get("version") or "") if isinstance(config, dict) else ""
        return " · ".join(part for part in ("answers", home, version) if part)

    def _status_now(self) -> ConnectionStatus:
        servers = self.book.servers()
        working = [s for s in servers if self._reach.get(s.id, "").startswith("answers")]
        facts = []
        for server in servers:
            reach = self._reach.get(server.id) or "not asked yet"
            live = self._live_text.get(server.id)
            facts.append((server.name, f"{server.url} · {reach}" + (f" · live line: {live}" if live else "")))
        missing = [f"{s.name}: {self._reach[s.id]}" for s in servers if s not in working and s.id in self._reach]
        if not working:
            return ConnectionStatus(ConnectionState.ERROR, "; ".join(missing) or "No Home Assistant answers",
                                    tuple(facts))
        return ConnectionStatus(ConnectionState.CONNECTED, "; ".join(missing), tuple(facts))

    def _live(self, server_id: str, live: bool, why: str) -> None:
        self._live_text[server_id] = LIVE if live else why
        if self._status.state is not ConnectionState.OFF:
            self._set_status(self._status_now())

    async def _close(self) -> None:
        sockets, self._sockets = self._sockets, {}
        await asyncio.gather(*(socket.stop() for socket in sockets.values()))
        self._live_text.clear()

    def _take_old(self, settings: dict[str, Any]) -> None:
        self.book.take_old(str(settings.get("url") or ""), bool(self.servers.token(MAIN).read_or_empty()))

    def _need_on(self) -> None:
        if not self._settings["enabled"]:
            raise NotConnectedError("Home Assistant is switched off under Connections → Home Assistant")
        if not self._status.ok:
            raise NotConnectedError(f"Home Assistant is not connected ({self._status.detail or 'press Connect'})")
