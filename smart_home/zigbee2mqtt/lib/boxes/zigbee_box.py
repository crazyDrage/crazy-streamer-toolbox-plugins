from collections.abc import Callable

from streamer_toolbox.core.interfaces.box import Box

from ..zigbee_bridge import ZigbeeBridge


class ZigbeeBox(Box):
    """What the Zigbee2MQTT boxes share: the bridge, `need_on` from the connection, and the device picker.

    WIP: none of the boxes is tried with a real Zigbee2MQTT yet,
    so each says so in its title and help line (his 12-26). Take WIP out here once they are."""

    WIP = " (WIP)"
    UNTRIED = "WIP, not tried with a real Zigbee2MQTT yet. "

    group = "Zigbee2MQTT"
    hints = {"device": "Its name in Zigbee2MQTT"}

    def __init__(self, bridge: ZigbeeBridge, need_on: Callable[[], None]) -> None:
        self.bridge = bridge
        self.need_on = need_on
        self.label = (self.label or self.name.replace("_", " ").capitalize()) + self.WIP
        self.help = self.UNTRIED + self.help
        self.options = {"device": bridge.device_names, **self.more_options()}

    def more_options(self) -> dict:
        return {}
