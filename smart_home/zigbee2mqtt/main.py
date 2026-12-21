"""Zigbee2MQTT for the streamer toolbox: a connection (Connections → Zigbee2MQTT), its boxes, and a trigger
for when a device changes. README.md says how to set it up."""
from streamer_toolbox.core.interfaces.plugin_context import PluginContext
from streamer_toolbox.core.interfaces.toolbox_plugin import ToolboxPlugin

from .lib.device_changed import DeviceChanged
from .lib.zigbee_bridge import ZigbeeBridge
from .lib.zigbee_connection import ZigbeeConnection


class Zigbee2MqttPlugin(ToolboxPlugin):
    def register(self, ctx: PluginContext) -> None:
        changed = DeviceChanged()

        def device_changed(device: str, data: dict) -> None:
            changed.fire({"device": device, "state": str(data.get("state", "")),
                          "action": str(data.get("action", "")), "data": data})

        bridge = ZigbeeBridge(device_changed)
        changed.choices = bridge.device_names
        password = ctx.secret("password", "MQTT password", "Only if your MQTT server has a login")
        connection = ZigbeeConnection(bridge, password)
        bridge.on_lost = connection.lost
        ctx.add(changed)
        ctx.add(connection)
