from streamer_toolbox.core.interfaces.trigger import Trigger


class ShellyPressed(Trigger):
    """Starts a flow when a button on a Shelly is pushed: single_push, double_push, triple_push, long_push,
    btn_down, btn_up (a Shelly i4, a Plus 1 with a button, a BLU button through a gateway). Only Shellys with a
    live line (gen 2 and newer, in the home network) tell this; it comes at once."""

    event = "pressed"
    title = "Shelly button pushed (WIP)"
    description = ("WIP, not tried with a real Shelly yet. A button on a Shelly was pushed (gen 2 and newer, in "
                   "your network)")
    fields = ("device", "name", "input", "event", "data", "address", "mac")
    icon = "radio_button_checked"
    pick = "device"
