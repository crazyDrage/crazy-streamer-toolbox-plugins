from typing import Any

from .home_assistant_box import HomeAssistantBox


class GetEntityState(HomeAssistantBox):
    name = "get_state"
    label = "Get state"
    help = "Reads an entity's state (on / off, a temperature, ...) and its attributes"
    outputs = {"state": "text", "on": "yes_no", "name": "text", "attributes": "object"}

    async def run(self, entity: str) -> dict[str, Any]:
        self.need_on()
        api, entity_id = self.entity(entity)
        answer = await api.state(entity_id)
        attributes = answer.get("attributes") or {}
        state = str(answer.get("state", ""))
        return {"state": state, "on": state == "on", "name": str(attributes.get("friendly_name", "")),
                "attributes": attributes}
