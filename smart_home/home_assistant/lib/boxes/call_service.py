import json
from typing import Any

from .home_assistant_box import HomeAssistantBox


class CallService(HomeAssistantBox):
    name = "call_service"
    label = "Call service"
    help = "Calls any Home Assistant service (Developer tools → Actions shows them all)"
    flow_only = True
    typed = ("data",)
    outputs = {"changed": "list"}
    hints = {"service": "domain.service, like scene.turn_on or fan.set_percentage",
             "entity": "Empty: none (or put entity_id into the data)",
             "data": 'An object, e.g. {"percentage": 50}; empty: none'}

    async def run(self, service: str, entity: str = "", data: Any = "") -> dict[str, Any]:
        self.need_on()
        domain, _, action = str(service or "").strip().partition(".")
        if not domain or not action:
            raise ValueError(f"Service must look like light.turn_on, not {service!r}")
        if isinstance(data, str):
            try:
                data = json.loads(data) if data.strip() else {}
            except ValueError:
                raise ValueError(f"Data must be an object like {{\"percentage\": 50}}, not {data!r}") from None
        if not isinstance(data, dict):
            raise ValueError("Data must be an object")
        if str(entity or "").strip():
            data = {**data, "entity_id": self.entity_id(entity)}
        answer = await self.api.service(domain, action, data)
        return {"changed": answer if isinstance(answer, list) else []}
