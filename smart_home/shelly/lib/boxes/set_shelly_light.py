from typing import Any

from ..light_values import LightValues
from ..shelly_status import ShellyStatus
from .shelly_box import ShellyBox
from .switch_shelly import RPC_NAMES

LIGHTS = ("light", "rgb", "rgbw", "cct")


class SetShellyLight(ShellyBox):
    name = "set_light"
    label = "Set light"
    help = "Switches a Shelly light or dimmer on with a brightness, a colour or a white"
    colors = ("color",)
    hints = {**ShellyBox.hints, "brightness": "0 to 100 (%); empty: as it is",
             "color": "Only RGB / RGBW lights; empty: as it is",
             "kelvin": "White, e.g. 2700 (warm) to 6500 (cold); only lights with white; empty: as it is",
             "seconds": "How long the change takes; empty: the light's own"}

    async def run(self, device: str, brightness: str = "", color: str = "", kelvin: str = "", seconds: str = "",
                  channel: str = "0") -> None:
        self.need_on()
        level = LightValues.number(brightness, "Brightness", 0, 100)
        rgb = LightValues.rgb(color)
        warmth = LightValues.number(kelvin, "Kelvin", 1000, 10000)
        transition = LightValues.number(seconds, "Seconds", 0, 3600)
        shelly = self.api.device(device)
        part = ShellyStatus.pick(await self.api.channels(shelly), channel, LIGHTS)
        kind, number = part.split(":")
        if shelly.cloud:
            await self.api.cloud_for(shelly).light(shelly, int(number), **self._cloud(level, rgb, warmth))
            return
        if shelly.gen == 1:
            await self.api.http(shelly, f"/light/{number}", self._gen1(level, rgb, warmth, transition))
            return
        if rgb is not None and kind not in ("rgb", "rgbw"):
            raise ValueError(f"{shelly.name}'s {part} has no colour")
        if warmth is not None and kind != "cct":
            raise ValueError(f"{shelly.name}'s {part} has no white temperature")
        params: dict[str, Any] = {"id": int(number), "on": True}
        if level is not None:
            params["brightness"] = round(level)
        if rgb is not None:
            params["rgb"] = rgb
        if warmth is not None:
            params["ct"] = round(warmth)
        if transition is not None:
            params["transition_duration"] = transition
        await self.api.rpc(shelly, f"{RPC_NAMES[kind]}.Set", params)

    @staticmethod
    def _cloud(level: float | None, rgb: list[int] | None, warmth: float | None) -> dict[str, Any]:
        """Shelly Cloud's light call: a colour is colour mode, a white is white mode (2700 to 7000 K)."""
        fields: dict[str, Any] = {"on": True}
        if rgb is not None:
            fields.update(mode="color", red=rgb[0], green=rgb[1], blue=rgb[2])
        elif warmth is not None:
            fields.update(mode="white", temperature=round(min(max(warmth, 2700), 7000)))
        if level is not None:
            fields["brightness"] = round(level)
        return fields

    @staticmethod
    def _gen1(level: float | None, rgb: list[int] | None, warmth: float | None,
              transition: float | None) -> dict[str, Any]:
        """Gen 1 (Bulb, Duo, Dimmer, RGBW2): /light/N with a colour is colour mode, its brightness the gain."""
        params: dict[str, Any] = {"turn": "on"}
        if rgb is not None:
            params.update(mode="color", red=rgb[0], green=rgb[1], blue=rgb[2])
        if level is not None:
            params["gain" if rgb is not None else "brightness"] = round(level)
        if warmth is not None:
            params["temp"] = round(warmth)
        if transition is not None:
            params["transition"] = round(transition * 1000)
        return params
