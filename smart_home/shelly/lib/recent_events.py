import time
from collections.abc import Callable, Hashable

SAME_SECONDS = 4.0  # what the other way told within this time is the same event


class RecentEvents:
    """One button push or switch can reach the toolbox twice: a gen 1 Shelly calls its action address at once,
    and the toolbox's next look at it sees the same change. What one way told is dropped when the other way told
    the same within a few seconds, so a flow starts once (his 12-26). The same way twice is always two events (a
    lamp switched on, off and on again)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._seen: dict[Hashable, tuple[float, str]] = {}

    def first(self, what: Hashable, way: str) -> bool:
        """True when `what` (e.g. (shelly, part, event)) is new: the other `way` ("address" / "look") didn't
        tell it in the last few seconds."""
        now = self._clock()
        self._seen = {k: seen for k, seen in self._seen.items() if now - seen[0] < SAME_SECONDS}
        told = self._seen.get(what)
        if told is not None and told[1] != way:
            del self._seen[what]  # matched once: a third telling is new again
            return False
        self._seen[what] = (now, way)
        return True
