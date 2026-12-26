from typing import Any

from .zigbee_box import ZigbeeBox


class GetDeviceState(ZigbeeBox):
    name = "get_state"
    label = "Get device state"
    help = "Asks a Zigbee device for its state (the last one it sent if it doesn't answer)"
    outputs = {"state": "text", "on": "yes_no", "brightness": "number", "data": "object"}

    async def run(self, device: str) -> dict[str, Any]:
        self.need_on()
        bridge, name = self.bridges.pick(device)
        data = await bridge.state(name)
        state = str(data.get("state", ""))
        raw = data.get("brightness")
        brightness = round(raw / 2.54) if isinstance(raw, (int, float)) else 0
        return {"state": state, "on": state.upper() == "ON", "brightness": brightness, "data": data}
