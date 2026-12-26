from collections.abc import Callable
from typing import Any

from streamer_toolbox.core.connections.secret_file import SecretFile


class FakeShellyLine:
    """Stands in for a ShellySocket in the connection's tests: every line made is kept in `made`, and a test
    plays the Shelly with `come` (the line is up, with a status), `status`, `event` and `lose`."""

    made: list["FakeShellyLine"] = []

    def __init__(self, address: str, password: SecretFile, on_status: Callable[[dict[str, Any]], None],
                 on_event: Callable[[dict[str, Any]], None], on_live: Callable[[bool, str], None]) -> None:
        self.address = address
        self._on_status = on_status
        self._on_event = on_event
        self._on_live = on_live
        self.started = False
        self.stopped = False
        FakeShellyLine.made.append(self)

    def start(self) -> None:
        self.started = True

    async def stop(self) -> None:
        self.stopped = True

    def come(self, status: dict[str, Any]) -> None:
        self._on_live(True, "")
        self._on_status(status)

    def status(self, changed: dict[str, Any]) -> None:
        self._on_status(changed)

    def event(self, event: dict[str, Any]) -> None:
        self._on_event(event)

    def lose(self, why: str = "gone") -> None:
        self._on_live(False, why)
