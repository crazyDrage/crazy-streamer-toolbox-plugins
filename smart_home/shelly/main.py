"""Shelly for the streamer toolbox: a connection (Connections → Shelly) with its list of Shellys, its boxes, and
two triggers (a Shelly was switched, a button on one was pushed). README.md says how to set it up."""
from typing import Any

from streamer_toolbox.core.interfaces.plugin_context import PluginContext
from streamer_toolbox.core.interfaces.toolbox_plugin import ToolboxPlugin

from .lib.device_book import DeviceBook
from .lib.shelly_api import ShellyApi
from .lib.shelly_changed import ShellyChanged
from .lib.shelly_cloud import ShellyCloud
from .lib.shelly_connection import ShellyConnection
from .lib.shelly_finder import ShellyFinder
from .lib.shelly_pressed import ShellyPressed
from .lib.shelly_watcher import ShellyWatcher


class ShellyPlugin(ToolboxPlugin):
    def register(self, ctx: PluginContext) -> None:
        password = ctx.secret("password", "Shelly password", "Only if your Shellys have a login")
        cloud_key = ctx.secret("cloud_key", "Shelly Cloud key", "Shelly app: User settings → Authorization cloud key")
        api = ShellyApi(password, ShellyCloud(cloud_key))
        changed, pressed = ShellyChanged(), ShellyPressed()
        changed.choices = pressed.choices = api.device_names

        def about(key: str) -> dict[str, str]:
            device = api.devices.get(key)
            if device is None:
                return {"device": key, "name": key, "address": "", "mac": ""}
            return {"device": key, "name": device.name, "address": device.address, "mac": device.mac_text}

        def shelly_changed(key: str, channel: str, part: dict[str, Any]) -> None:
            changed.fire({**about(key), "channel": channel, "on": part["on"], "data": part["raw"]})

        def shelly_pressed(key: str, event: dict[str, Any]) -> None:
            pressed.fire({**about(key), "input": str(event.get("component", "")),
                          "event": str(event.get("event", "")), "data": event})

        ctx.add(changed)
        ctx.add(pressed)
        ctx.add(ShellyConnection(api, password, cloud_key, DeviceBook(ctx.settings, ctx.save_settings),
                                 ShellyWatcher(api, shelly_changed), ShellyFinder(api), shelly_pressed))
