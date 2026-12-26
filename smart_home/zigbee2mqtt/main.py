"""Zigbee2MQTT for the streamer toolbox: a connection (Connections → Zigbee2MQTT) with as many MQTT servers as he
has, its boxes, and a trigger for when a device changes. README.md says how to set it up."""
from streamer_toolbox.core.interfaces.plugin_context import PluginContext
from streamer_toolbox.core.interfaces.toolbox_plugin import ToolboxPlugin

from .lib.device_changed import DeviceChanged
from .lib.mqtt_server import MAIN
from .lib.mqtt_server_book import MqttServerBook
from .lib.zigbee_bridges import ZigbeeBridges
from .lib.zigbee_connection import ZigbeeConnection


class Zigbee2MqttPlugin(ToolboxPlugin):
    def register(self, ctx: PluginContext) -> None:
        changed = DeviceChanged()

        def password_for(server_id: str):
            # the first server keeps 0.2's password file
            return ctx.secret("password" if server_id == MAIN else f"password_{server_id}", "MQTT password",
                              "Only if your MQTT server has a login")

        def device_changed(server_id: str, device: str, data: dict) -> None:
            changed.fire({"device": bridges.key(server_id, device), "state": str(data.get("state", "")),
                          "action": str(data.get("action", "")), "data": data,
                          "server": bridges.names.get(server_id, server_id)})

        bridges = ZigbeeBridges(password_for, device_changed)
        changed.choices = bridges.device_names
        ctx.add(changed)
        ctx.add(ZigbeeConnection(bridges, MqttServerBook(ctx.settings, ctx.save_settings)))
