from streamer_toolbox.core.actions.fixed_choices import fixed_choices

from ..shelly_status import ShellyStatus
from .shelly_box import ShellyBox

STATES = ("on", "off", "toggle")
RPC_NAMES = {"switch": "Switch", "light": "Light", "rgb": "RGB", "rgbw": "RGBW", "cct": "CCT"}


class SwitchShelly(ShellyBox):
    name = "switch"
    label = "Switch"
    help = "Switches a Shelly (a plug, a relay, a dimmer, a light) on, off, or the other way"

    def more_options(self) -> dict:
        return {"state": fixed_choices(list(STATES))}

    async def run(self, device: str, state: str = "toggle", channel: str = "0") -> None:
        self.need_on()
        if state not in STATES:
            raise ValueError(f"State is on, off or toggle, not {state!r}")
        shelly = self.api.device(device)
        part = ShellyStatus.pick(await self.api.channels(shelly), channel)
        kind, number = part.split(":")
        if shelly.gen == 1:
            await self.api.http(shelly, f"/{'relay' if kind == 'switch' else 'light'}/{number}", {"turn": state})
        elif state == "toggle":
            await self.api.rpc(shelly, f"{RPC_NAMES[kind]}.Toggle", {"id": int(number)})
        else:
            await self.api.rpc(shelly, f"{RPC_NAMES[kind]}.Set", {"id": int(number), "on": state == "on"})
