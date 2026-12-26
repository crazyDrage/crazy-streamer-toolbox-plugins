from typing import Any

from ..light_values import LightValues
from .home_assistant_box import HomeAssistantBox


class SetLight(HomeAssistantBox):
    name = "set_light"
    label = "Set light"
    help = "Switches a light on with a brightness, a colour or a white"
    domain = "light"
    colors = ("color",)
    hints = {**HomeAssistantBox.hints, "brightness": "0 to 100 (%); empty: as it is",
             "color": "Empty: as it is", "kelvin": "White, e.g. 2700 (warm) to 6500 (cold); empty: none",
             "seconds": "How long the change takes; empty: the light's own"}

    async def run(self, entity: str, brightness: str = "", color: str = "", kelvin: str = "",
                  seconds: str = "") -> None:
        self.need_on()
        api, entity_id = self.entity(entity)
        data: dict[str, Any] = {"entity_id": entity_id}
        level = LightValues.number(brightness, "Brightness", 0, 100)
        if level is not None:
            data["brightness_pct"] = round(level)
        hex_color = LightValues.color(color)
        if hex_color is not None:
            data["rgb_color"] = [int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]
        warmth = LightValues.number(kelvin, "Kelvin", 1000, 10000)
        if warmth is not None:
            data["color_temp_kelvin"] = round(warmth)
        transition = LightValues.number(seconds, "Seconds", 0, 3600)
        if transition is not None:
            data["transition"] = transition
        await api.service("light", "turn_on", data)
