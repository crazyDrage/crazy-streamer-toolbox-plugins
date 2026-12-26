from collections.abc import Callable

from streamer_toolbox.core.connections.secret_file import SecretFile

from .home_assistant_api import HomeAssistantApi
from .home_assistant_server import MAIN, HomeAssistantServer


class HomeAssistantServers:
    """The Home Assistants the boxes and the trigger talk to, each with its own API (and token): which one an
    entity is in, and every entity of all of them for the pickers. An entity of the first one (MAIN) is named
    as Home Assistant names it (light.desk); one of another server has its id in front (office:light.desk)."""

    def __init__(self, token_for: Callable[[str], SecretFile],
                 make_api: Callable[[SecretFile], HomeAssistantApi] = HomeAssistantApi) -> None:
        self._token_for = token_for
        self._make_api = make_api
        self.apis: dict[str, HomeAssistantApi] = {}
        self.names: dict[str, str] = {}

    def token(self, server_id: str) -> SecretFile:
        return self._token_for(server_id)

    def sync(self, servers: list[HomeAssistantServer]) -> None:
        """Follows the list (an API each, kept while its server is on it)."""
        self.apis = {server.id: self.apis.get(server.id) or self._make_api(self._token_for(server.id))
                     for server in servers}
        for server in servers:
            self.apis[server.id].url = server.url
        self.names = {server.id: server.name for server in servers}

    @staticmethod
    def key(server_id: str, entity: str) -> str:
        return entity if server_id == MAIN else f"{server_id}:{entity}"

    def pick(self, key: object) -> tuple[HomeAssistantApi, str]:
        """The API and the entity id of an entity as a box names it."""
        server_id, entity = self.split(key)
        return self.apis[server_id], entity

    def split(self, key: object) -> tuple[str, str]:
        value = str(key or "").strip()
        if not value:
            raise ValueError("Pick an entity")
        server_id, colon, entity = value.partition(":")
        if colon:
            if server_id not in self.apis:
                raise ValueError(f"No Home Assistant {server_id!r} under Connections → Home Assistant "
                                 f"(there: {', '.join(self.names.values()) or 'none'})")
            return server_id, entity
        return self.server(""), value

    def server(self, wanted: object) -> str:
        """A server's id by its id or name; "": the first one (MAIN, or the only one)."""
        value = str(wanted or "").strip()
        if not self.apis:
            raise ValueError("No Home Assistant yet: add one under Connections → Home Assistant")
        if not value:
            return MAIN if MAIN in self.apis else next(iter(self.apis))
        if value in self.apis:
            return value
        for server_id, name in self.names.items():
            if name.lower() == value.lower():
                return server_id
        raise ValueError(f"No Home Assistant {value!r} (there: {', '.join(self.names.values())})")

    async def server_names(self) -> dict[str, str]:
        return dict(self.names)

    async def entities(self, domain: str = "") -> dict[str, str]:
        """Every entity of every server that answers, for the pickers: key → "Name (entity_id)", with the
        server's name when there are several."""
        found: dict[str, str] = {}
        several = len(self.apis) > 1
        for server_id, api in self.apis.items():
            try:
                titles = await api.entities(domain)
            except Exception:  # noqa: BLE001 - one server away: the others still fill the picker
                continue
            for entity, title in titles.items():
                found[self.key(server_id, entity)] = f"{title} · {self.names[server_id]}" if several else title
        return found
