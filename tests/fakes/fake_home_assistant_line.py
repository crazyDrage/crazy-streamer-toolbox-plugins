from collections.abc import Callable

from streamer_toolbox.core.connections.secret_file import SecretFile


class FakeHomeAssistantLine:
    """Stands in for a HomeAssistantSocket in the connection's tests: `started_with` is the address it was
    started with; `come` / `lose` play the line coming and going, `change` an entity changing."""

    def __init__(self, token: SecretFile, on_change: Callable[[str, dict | None, dict | None], None],
                 on_live: Callable[[bool, str], None]) -> None:
        self._on_change = on_change
        self._on_live = on_live
        self.started_with = ""
        self.stopped = 0

    def start(self, url: str) -> None:
        self.started_with = url

    async def stop(self) -> None:
        self.stopped += 1

    def come(self) -> None:
        self._on_live(True, "")

    def lose(self, why: str) -> None:
        self._on_live(False, why)

    def change(self, entity: str, new: dict | None, old: dict | None) -> None:
        self._on_change(entity, new, old)
