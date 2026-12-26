"""Home Assistant for the streamer toolbox: a connection (Connections → Home Assistant) with as many Home
Assistants as he has, each with a live line, its boxes, and a trigger for when an entity changes. README.md says
how to set it up."""
from streamer_toolbox.core.interfaces.plugin_context import PluginContext
from streamer_toolbox.core.interfaces.toolbox_plugin import ToolboxPlugin

from .lib.entity_changed import EntityChanged
from .lib.home_assistant_connection import HomeAssistantConnection
from .lib.home_assistant_login import HomeAssistantLogin
from .lib.home_assistant_server import MAIN
from .lib.home_assistant_servers import HomeAssistantServers
from .lib.server_book import ServerBook

HINT = "Home Assistant: your profile → Security → Long-lived access tokens"


class HomeAssistantPlugin(ToolboxPlugin):
    def register(self, ctx: PluginContext) -> None:
        def token_for(server_id: str):
            # the first server keeps 0.2's token file
            return ctx.secret("token" if server_id == MAIN else f"token_{server_id}", "Access token", HINT)

        servers = HomeAssistantServers(token_for)
        changed = EntityChanged()
        changed.choices = servers.entities

        def entity_changed(server_id: str, entity: str, new: dict | None, old: dict | None) -> None:
            data = EntityChanged.data(servers.key(server_id, entity), new, old)
            if data is not None:
                changed.fire({**data, "server": servers.names.get(server_id, server_id)})

        connection: HomeAssistantConnection | None = None

        async def logged_in() -> None:
            if connection is not None:
                await connection.reload()

        login = HomeAssistantLogin(token_for, logged_in)
        connection = HomeAssistantConnection(servers, ServerBook(ctx.settings, ctx.save_settings), entity_changed,
                                             login=login)
        ctx.add(login.router())
        ctx.add(changed)
        ctx.add(connection)
