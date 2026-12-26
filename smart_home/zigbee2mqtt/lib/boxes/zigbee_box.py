from collections.abc import Callable

from streamer_toolbox.core.interfaces.box import Box

from ..zigbee_bridges import ZigbeeBridges


class ZigbeeBox(Box):
    """What the Zigbee2MQTT boxes share: the bridges (a device names its MQTT server, ZigbeeBridges), `need_on`
    from the connection, and the device picker.

    WIP: none of the boxes is tried with a real Zigbee2MQTT yet,
    so each says so in its title and help line (his 12-26). Take WIP out here once they are."""

    WIP = " (WIP)"
    UNTRIED = "WIP, not tried with a real Zigbee2MQTT yet. "

    group = "Zigbee2MQTT"
    hints = {"device": "Its name in Zigbee2MQTT (behind another MQTT server: office:Lamp)"}

    def __init__(self, bridges: ZigbeeBridges, need_on: Callable[[], None]) -> None:
        self.bridges = bridges
        self.need_on = need_on
        self.label = (self.label or self.name.replace("_", " ").capitalize()) + self.WIP
        self.help = self.UNTRIED + self.help
        self.options = {"device": bridges.device_names, **self.more_options()}

    def more_options(self) -> dict:
        return {}
