from nicegui import ui


class FieldFiller:
    """The connection's own fields (Address, ...) are drawn by the toolbox's connection panel, not by the plugin:
    a button of the plugin finds one by its label on the page, to read it or to fill in what a search found.
    Connect then tests and saves it, as when it is typed."""

    @staticmethod
    def _field(label: str) -> ui.input | None:
        for element in ui.context.client.elements.values():
            if isinstance(element, ui.input) and element.props.get("label") == label:
                return element
        return None

    @staticmethod
    def fill(label: str, value: str) -> bool:
        field = FieldFiller._field(label)
        if field is None:
            return False
        field.value = value
        return True

    @staticmethod
    def read(label: str) -> str:
        field = FieldFiller._field(label)
        return str(field.value or "").strip() if field is not None else ""
