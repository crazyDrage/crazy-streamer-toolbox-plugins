"""Shelly for the streamer toolbox: a connection (Connections → Shelly), its boxes, and a trigger for when a
Shelly is switched. README.md says how to set it up."""
from typing import Any

from streamer_toolbox.core.interfaces.plugin_context import PluginContext
from streamer_toolbox.core.interfaces.toolbox_plugin import ToolboxPlugin

from .lib.shelly_api import ShellyApi
from .lib.shelly_changed import ShellyChanged
from .lib.shelly_connection import ShellyConnection
from .lib.shelly_watcher import ShellyWatcher


class ShellyPlugin(ToolboxPlugin):
    def register(self, ctx: PluginContext) -> None:
        password = ctx.secret("password", "Shelly password", "Only if your Shellys have a login")
        api = ShellyApi(password)
        changed = ShellyChanged()
        changed.choices = api.device_names

        def shelly_changed(address: str, channel: str, part: dict[str, Any]) -> None:
            device = api.devices.get(address)
            changed.fire({"device": address, "name": device.name if device else address, "channel": channel,
                          "on": part["on"], "data": part["raw"]})

        ctx.add(changed)
        ctx.add(ShellyConnection(api, password, ShellyWatcher(api, shelly_changed)))
