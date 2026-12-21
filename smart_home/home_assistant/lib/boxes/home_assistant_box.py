from collections.abc import Callable

from streamer_toolbox.core.interfaces.box import Box

from ..home_assistant_api import HomeAssistantApi


class HomeAssistantBox(Box):
    """What the Home Assistant boxes share: the API, `need_on` from the connection, and the entity picker
    (`domain`: only lights, ...)."""

    group = "Home Assistant"
    domain = ""
    hints = {"entity": "Its entity id, like light.desk"}

    def __init__(self, api: HomeAssistantApi, need_on: Callable[[], None]) -> None:
        self.api = api
        self.need_on = need_on
        self.options = {"entity": self.entity_names, **self.more_options()}

    def more_options(self) -> dict:
        return {}

    async def entity_names(self) -> dict[str, str]:
        return await self.api.entities(self.domain)

    @staticmethod
    def entity_id(entity: str) -> str:
        value = str(entity or "").strip()
        if "." not in value:
            raise ValueError(f"Pick an entity (like light.desk), not {value!r}" if value else "Pick an entity")
        return value
