from typing import Any

from ..shelly_status import KINDS, ShellyStatus
from .shelly_box import ShellyBox


class GetShellyState(ShellyBox):
    name = "get_state"
    label = "Get state"
    help = ("Reads a Shelly: on or off, brightness, power (W), energy used (kWh), voltage, current, temperature "
            "(°C), a cover's position")
    outputs = {"on": "yes_no", "brightness": "number", "power": "number", "energy": "number", "voltage": "number",
               "current": "number", "temperature": "number", "position": "number", "name": "text",
               "status": "object"}
    hints = {**ShellyBox.hints, "channel": "Which part: 0 is the first output; or one by name, like input:0 "
                                           "or cover:0"}

    async def run(self, device: str, channel: str = "0") -> dict[str, Any]:
        self.need_on()
        shelly = self.api.device(device)
        channels = await self.api.channels(shelly)
        found = channels[ShellyStatus.pick(channels, channel, KINDS)]
        return {"on": found["on"], "brightness": self._number(found["brightness"]),
                "power": self._number(found["power"]), "energy": self._number(found["energy"]),
                "voltage": self._number(found["voltage"]), "current": self._number(found["current"]),
                "temperature": self._number(found["temperature"]),
                "position": self._number(found["position"]), "name": shelly.name, "status": found["raw"]}

    @staticmethod
    def _number(value: Any) -> float:
        """What the device doesn't have is 0, so a flow can always use the dot."""
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0
