"""Home Assistant for the streamer toolbox: a connection (Connections → Home Assistant) with a live line, its
boxes, and a trigger for when an entity changes. README.md says how to set it up."""
from streamer_toolbox.core.interfaces.plugin_context import PluginContext
from streamer_toolbox.core.interfaces.toolbox_plugin import ToolboxPlugin

from .lib.entity_changed import EntityChanged
from .lib.home_assistant_api import HomeAssistantApi
from .lib.home_assistant_connection import HomeAssistantConnection
from .lib.home_assistant_login import HomeAssistantLogin


class HomeAssistantPlugin(ToolboxPlugin):
    def register(self, ctx: PluginContext) -> None:
        token = ctx.secret("token", "Access token", "Home Assistant: your profile → Security → Long-lived "
                                                    "access tokens")
        api = HomeAssistantApi(token)
        changed = EntityChanged()
        changed.choices = api.entities

        def entity_changed(entity: str, new: dict | None, old: dict | None) -> None:
            data = EntityChanged.data(entity, new, old)
            if data is not None:
                changed.fire(data)

        login = HomeAssistantLogin(token)
        ctx.add(login.router())
        ctx.add(changed)
        ctx.add(HomeAssistantConnection(api, token, entity_changed, login=login))
