"""Home Assistant for the streamer toolbox: a connection (Connections → Home Assistant) and its boxes.
README.md says how to set it up."""
from streamer_toolbox.core.interfaces.plugin_context import PluginContext
from streamer_toolbox.core.interfaces.toolbox_plugin import ToolboxPlugin

from .lib.home_assistant_api import HomeAssistantApi
from .lib.home_assistant_connection import HomeAssistantConnection


class HomeAssistantPlugin(ToolboxPlugin):
    def register(self, ctx: PluginContext) -> None:
        token = ctx.secret("token", "Access token", "Home Assistant: your profile → Security → Long-lived "
                                                    "access tokens")
        ctx.add(HomeAssistantConnection(HomeAssistantApi(token), token))
