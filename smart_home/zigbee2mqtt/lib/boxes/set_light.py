from typing import Any

from ..light_values import LightValues
from .zigbee_box import ZigbeeBox


class SetLight(ZigbeeBox):
    name = "set_light"
    label = "Set light"
    help = "Switches a Zigbee light on with a brightness, a colour or a white"
    colors = ("color",)
    hints = {**ZigbeeBox.hints, "brightness": "0 to 100 (%); empty: as it is",
             "color": "Empty: as it is", "kelvin": "White, e.g. 2700 (warm) to 6500 (cold); empty: none",
             "seconds": "How long the change takes; empty: the light's own"}

    async def run(self, device: str, brightness: str = "", color: str = "", kelvin: str = "",
                  seconds: str = "") -> None:
        self.need_on()
        data: dict[str, Any] = {"state": "ON"}
        level = LightValues.number(brightness, "Brightness", 0, 100)
        if level is not None:
            data["brightness"] = round(level * 2.54)
        hex_color = LightValues.color(color)
        if hex_color is not None:
            data["color"] = {"hex": hex_color}
        warmth = LightValues.number(kelvin, "Kelvin", 1000, 10000)
        if warmth is not None:
            data["color_temp"] = round(1_000_000 / warmth)
        transition = LightValues.number(seconds, "Seconds", 0, 3600)
        if transition is not None:
            data["transition"] = transition
        bridge, name = self.bridges.pick(device)
        await bridge.send(name, data)
