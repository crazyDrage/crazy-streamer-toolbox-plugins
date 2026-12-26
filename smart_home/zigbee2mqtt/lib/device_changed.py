from streamer_toolbox.core.interfaces.trigger import Trigger


class DeviceChanged(Trigger):
    """Starts a flow when a Zigbee device sends its state: a button pressed, a plug switched, a sensor
    reading. `data` is everything the device sent (an object), `state` its ON / OFF if it has one."""

    event = "device_changed"
    title = "Zigbee device changed (WIP)"
    description = "WIP, not tried with a real Zigbee2MQTT yet. " \
                  "A Zigbee2MQTT device sent its state (a button, a plug, a light, a sensor)"
    fields = ("device", "state", "action", "data", "server")
    icon = "sensors"
    pick = "device"
