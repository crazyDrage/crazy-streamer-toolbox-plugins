from streamer_toolbox.core.interfaces.trigger import Trigger


class EntityChanged(Trigger):
    """Starts a flow when an entity in Home Assistant changes its state (a light switched, a door opened, a
    sensor's new reading). It comes at once over the live line. Only a change of the state itself: an
    attribute alone (a brightness, a sensor's battery) doesn't start it, so a flow isn't started every second."""

    event = "entity_changed"
    title = "Home Assistant entity changed (WIP)"
    description = ("WIP, not tried with a real Home Assistant yet. An entity changed its state (a light, a door, "
                   "a sensor)")
    fields = ("entity", "name", "state", "old_state", "attributes", "server")
    icon = "home"
    pick = "entity"

    @staticmethod
    def data(entity: str, new: dict | None, old: dict | None) -> dict | None:
        """What a flow gets for one state_changed of Home Assistant; None when it doesn't start one (the entity
        came or went, or only an attribute changed)."""
        if not new or not old or new.get("state") == old.get("state"):
            return None
        attributes = new.get("attributes") or {}
        return {"entity": entity, "name": str(attributes.get("friendly_name") or entity),
                "state": str(new.get("state")), "old_state": str(old.get("state")), "attributes": attributes}
