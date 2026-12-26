from streamer_toolbox.core.interfaces.trigger import Trigger


class ShellyChanged(Trigger):
    """Starts a flow when a Shelly is switched on or off (by its app, by hand, by a timer) or one of its inputs
    changes. The toolbox looks every few seconds (Connections → Shelly), so a short button press can be missed.
    `data` is everything the part reports."""

    event = "changed"
    title = "Shelly changed (WIP)"
    description = "WIP, not tried with a real Shelly yet. A Shelly was switched on or off, or an input changed"
    fields = ("device", "name", "channel", "on", "data", "address", "mac")
    icon = "power"
    pick = "device"
