from streamer_toolbox.core.actions.fixed_choices import fixed_choices

from .home_assistant_box import HomeAssistantBox

SERVICES = {"on": "turn_on", "off": "turn_off", "toggle": "toggle"}


class SwitchEntity(HomeAssistantBox):
    name = "switch"
    label = "Switch"
    help = "Switches anything Home Assistant can switch (a light, a plug, a fan) on, off, or the other way"

    def more_options(self) -> dict:
        return {"state": fixed_choices(list(SERVICES))}

    async def run(self, entity: str, state: str = "toggle") -> None:
        self.need_on()
        if state not in SERVICES:
            raise ValueError(f"State is on, off or toggle, not {state!r}")
        api, entity_id = self.entity(entity)
        await api.service("homeassistant", SERVICES[state], {"entity_id": entity_id})
