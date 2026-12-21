from collections.abc import Callable

from streamer_toolbox.core.interfaces.box import Box

from ..zigbee_bridge import ZigbeeBridge


class ZigbeeBox(Box):
    """What the Zigbee2MQTT boxes share: the bridge, `need_on` from the connection, and the device picker."""

    group = "Zigbee2MQTT"
    hints = {"device": "Its name in Zigbee2MQTT"}

    def __init__(self, bridge: ZigbeeBridge, need_on: Callable[[], None]) -> None:
        self.bridge = bridge
        self.need_on = need_on
        self.options = {"device": bridge.device_names, **self.more_options()}

    def more_options(self) -> dict:
        return {}
