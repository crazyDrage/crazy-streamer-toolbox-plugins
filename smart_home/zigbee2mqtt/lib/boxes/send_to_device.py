import json
from typing import Any

from .zigbee_box import ZigbeeBox


class SendToDevice(ZigbeeBox):
    name = "send"
    label = "Send to device"
    help = "Sends a device any values Zigbee2MQTT knows for it (its page in Zigbee2MQTT → Exposes)"
    flow_only = True
    typed = ("data",)
    hints = {**ZigbeeBox.hints, "data": 'An object, e.g. {"state": "ON", "effect": "blink"}'}

    async def run(self, device: str, data: Any = '{"state": "ON"}') -> None:
        self.need_on()
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                raise ValueError(f"Data must be an object like {{\"state\": \"ON\"}}, not {data!r}") from None
        if not isinstance(data, dict) or not data:
            raise ValueError("Data must be an object with at least one value")
        bridge, name = self.bridges.pick(device)
        await bridge.send(name, data)
