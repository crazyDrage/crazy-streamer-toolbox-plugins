from typing import Any

from streamer_toolbox.core.actions.fixed_choices import fixed_choices

from ..light_values import LightValues
from ..shelly_status import ShellyStatus
from .shelly_box import ShellyBox

STATES = ("on", "off", "toggle")
RPC_NAMES = {"switch": "Switch", "light": "Light", "rgb": "RGB", "rgbw": "RGBW", "cct": "CCT"}
LONGEST = 86400.0  # a day


class SwitchShelly(ShellyBox):
    name = "switch"
    label = "Switch"
    help = "Switches a Shelly (a plug, a relay, a dimmer, a light) on, off, or the other way"
    labels = {"back_after": "Switch back after ... seconds"}
    hints = {**ShellyBox.hints, "back_after": "Empty: it stays. The Shelly's own timer does it, so it also happens "
                                              "when the toolbox is closed"}

    def more_options(self) -> dict:
        return {"state": fixed_choices(list(STATES))}

    async def run(self, device: str, state: str = "toggle", channel: str = "0", back_after: str = "") -> None:
        self.need_on()
        if state not in STATES:
            raise ValueError(f"State is on, off or toggle, not {state!r}")
        seconds = LightValues.number(back_after, "Switch back after", 0.5, LONGEST)
        shelly = self.api.device(device)
        channels = await self.api.channels(shelly)
        part = ShellyStatus.pick(channels, channel)
        kind, number = part.split(":")
        on = not channels[part]["on"] if state == "toggle" else state == "on"
        if shelly.cloud:
            if kind == "switch":
                await self.api.cloud_for(shelly).switch(shelly, int(number), on, seconds)
            else:
                fields: dict[str, Any] = {"on": on}
                if seconds is not None:
                    fields["toggle_after"] = seconds
                await self.api.cloud_for(shelly).light(shelly, int(number), **fields)
        elif shelly.gen == 1:
            params: dict[str, Any] = {"turn": state}
            if seconds is not None:
                params["timer"] = seconds
            await self.api.http(shelly, f"/{'relay' if kind == 'switch' else 'light'}/{number}", params)
        elif state == "toggle" and seconds is None:
            await self.api.rpc(shelly, f"{RPC_NAMES[kind]}.Toggle", {"id": int(number)})
        else:
            params = {"id": int(number), "on": on}
            if seconds is not None:
                params["toggle_after"] = seconds
            await self.api.rpc(shelly, f"{RPC_NAMES[kind]}.Set", params)
