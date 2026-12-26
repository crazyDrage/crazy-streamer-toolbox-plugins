from collections.abc import Callable

from streamer_toolbox.core.interfaces.box import Box

from ..home_assistant_api import HomeAssistantApi
from ..home_assistant_servers import HomeAssistantServers


class HomeAssistantBox(Box):
    """What the Home Assistant boxes share: the servers (an entity names its server, HomeAssistantServers),
    `need_on` from the connection, and the entity picker (`domain`: only lights, ...).

    WIP: none of the boxes is tried with a real Home Assistant yet,
    so each says so in its title and help line (his 12-26). Take WIP out here once they are."""

    WIP = " (WIP)"
    UNTRIED = "WIP, not tried with a real Home Assistant yet. "

    group = "Home Assistant"
    domain = ""
    hints = {"entity": "Its entity id, like light.desk (another server's: office:light.desk)"}

    def __init__(self, servers: HomeAssistantServers, need_on: Callable[[], None]) -> None:
        self.servers = servers
        self.need_on = need_on
        self.label = (self.label or self.name.replace("_", " ").capitalize()) + self.WIP
        self.help = self.UNTRIED + self.help
        self.options = {"entity": self.entity_names, **self.more_options()}

    def more_options(self) -> dict:
        return {}

    async def entity_names(self) -> dict[str, str]:
        return await self.servers.entities(self.domain)

    def entity(self, entity: object) -> tuple[HomeAssistantApi, str]:
        """The server's API and the entity id of what the box was given."""
        api, value = self.servers.pick(entity)
        return api, self.entity_id(value)

    @staticmethod
    def entity_id(entity: str) -> str:
        value = str(entity or "").strip()
        if "." not in value:
            raise ValueError(f"Pick an entity (like light.desk), not {value!r}" if value else "Pick an entity")
        return value
