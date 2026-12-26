from streamer_toolbox.core.actions.fixed_choices import fixed_choices

from .zigbee_box import ZigbeeBox

STATES = {"on": "ON", "off": "OFF", "toggle": "TOGGLE"}


class SwitchDevice(ZigbeeBox):
    name = "switch"
    label = "Switch device"
    help = "Switches a Zigbee light or plug on, off, or the other way"

    def more_options(self) -> dict:
        return {"state": fixed_choices(list(STATES))}

    async def run(self, device: str, state: str = "toggle") -> None:
        self.need_on()
        if state not in STATES:
            raise ValueError(f"State is on, off or toggle, not {state!r}")
        bridge, name = self.bridges.pick(device)
        await bridge.send(name, {"state": STATES[state]})
