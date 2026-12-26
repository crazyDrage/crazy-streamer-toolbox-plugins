"""Shelly for the streamer toolbox: a connection (Connections → Shelly) with its list of Shellys, its boxes, and
two triggers (a Shelly was switched, a button on one was pushed), and the web addresses a gen 1 Shelly calls on
its actions (ShellyInbox). README.md says how to set it up."""
from typing import Any

from streamer_toolbox.core.interfaces.plugin_context import PluginContext
from streamer_toolbox.core.interfaces.toolbox_plugin import ToolboxPlugin

from .lib.cloud_account_book import CloudAccountBook
from .lib.device_book import DeviceBook
from .lib.gen1_actions import ACTIONS
from .lib.recent_events import RecentEvents
from .lib.shelly_api import ShellyApi
from .lib.shelly_changed import ShellyChanged
from .lib.shelly_connection import ShellyConnection
from .lib.shelly_finder import ShellyFinder
from .lib.shelly_inbox import ShellyInbox
from .lib.shelly_keys import ShellyKeys
from .lib.shelly_pressed import ShellyPressed
from .lib.shelly_watcher import ShellyWatcher


class ShellyPlugin(ToolboxPlugin):
    def register(self, ctx: PluginContext) -> None:
        api = ShellyApi(ShellyKeys(ctx.secret))
        changed, pressed = ShellyChanged(), ShellyPressed()
        changed.choices = pressed.choices = api.device_names

        def about(key: str) -> dict[str, str]:
            device = api.devices.get(key)
            if device is None:
                return {"device": key, "name": key, "address": "", "mac": ""}
            return {"device": key, "name": device.name, "address": device.address, "mac": device.mac_text}

        recent = RecentEvents()  # an action address and the next look tell the same push: it starts flows once

        def shelly_changed(key: str, channel: str, part: dict[str, Any], way: str = "look") -> None:
            if recent.first((key, channel, bool(part["on"])), way):
                changed.fire({**about(key), "channel": channel, "on": part["on"], "data": part["raw"]})

        def shelly_pressed(key: str, event: dict[str, Any], way: str = "look") -> None:
            part, what = str(event.get("component", "")), str(event.get("event", ""))
            if recent.first((key, part, what), way):
                pressed.fire({**about(key), "input": part, "event": what, "data": event})

        def shelly_heard(key: str, action: str) -> None:
            """A gen 1 Shelly called one of its action addresses."""
            _, part, what = ACTIONS[action]
            if what in ("on", "off"):
                shelly_changed(key, part, {"on": what == "on", "raw": {"action": action}}, "address")
            else:
                shelly_pressed(key, {"component": part, "event": what, "action": action}, "address")

        # a toolbox from before api_version 10 takes no web address calls: no action addresses there
        network = ctx.network_address if hasattr(ctx, "network_address") else None
        inbox = ShellyInbox(ctx.secret("action_key", "Key of the Shelly action addresses",
                                       "Made by the toolbox; a new one stops the old addresses"), shelly_heard)

        ctx.add(changed)
        ctx.add(pressed)
        ctx.add(ShellyConnection(api, DeviceBook(ctx.settings, ctx.save_settings),
                                 CloudAccountBook(ctx.settings, ctx.save_settings),
                                 ShellyWatcher(api, shelly_changed, pressed=shelly_pressed), ShellyFinder(api),
                                 shelly_pressed, inbox=inbox, network=network))
