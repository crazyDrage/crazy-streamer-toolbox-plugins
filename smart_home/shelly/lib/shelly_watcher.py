import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

from .shelly_api import ShellyApi
from .shelly_status import ShellyStatus

log = logging.getLogger(__name__)

CLOUD_EVERY = 15.0  # seconds at least between two looks at a Shelly Cloud device: the cloud takes one call a second
TICK = 0.5          # seconds between two rounds; each Shelly is looked at when its own time has come
GEN1_PUSHES = {"S": "single_push", "SS": "double_push", "SSS": "triple_push", "L": "long_push",
               "SL": "short_long_push", "LS": "long_short_push"}


class ShellyWatcher:
    """Tells when a part of a Shelly turned on or off: `changed(key, channel, part)`, and when one of its
    buttons or switches was used: `pressed(key, event)`.

    A Shelly with a live line (ShellySocket) hands its news to `seen` at once. The others (gen 1, Shelly Cloud,
    a line that is down) are looked at every few seconds: each at its own pace (ShellyDevice.every, his "refresh"
    of 12-26; 0 never), the cloud ones not more often than every 15 seconds. The first look at a device only
    learns how things are; a Shelly that doesn't answer is skipped until it does.

    Pushes from a look (his 12-26: "Button pushed never triggers ... for my switch"): a gen 1 Shelly has no live
    line, so its input is watched. A wall switch (edge, toggle) flipped is switched_on / switched_off; a button
    (momentary) counts its pushes (event_cnt) and says which (S, SS, L, ...: single_push, ...). A gen 2+ input
    in switch mode the same; a Plug's own button shows as the output changed by "button"."""

    def __init__(self, api: ShellyApi, changed: Callable[[str, str, dict[str, Any]], None],
                 clock: Callable[[], float] = time.monotonic,
                 pressed: Callable[[str, dict[str, Any]], None] = lambda key, event: None) -> None:
        self._api = api
        self._changed = changed
        self._pressed = pressed
        self._clock = clock
        self._last: dict[str, dict[str, bool]] = {}
        self._counts: dict[str, dict[str, int]] = {}
        self._next: dict[str, float] = {}
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self.stop()
        self._last, self._counts, self._next = {}, {}, {}
        self._task = asyncio.create_task(self._watch())

    def stop(self) -> None:
        if self._task:
            self._task.cancel()
            self._task = None

    def seen(self, key: str, channels: dict[str, dict[str, Any]]) -> None:
        """What a device's parts are now; tells what turned on or off, and what was pushed, since the last time."""
        now = {part: found["on"] for part, found in channels.items()}
        counts = {part: found["raw"].get("event_cnt") for part, found in channels.items()
                  if part.startswith("input:") and isinstance(found.get("raw"), dict)
                  and isinstance(found["raw"].get("event_cnt"), int)}
        before, counted = self._last.get(key), self._counts.get(key, {})
        self._last[key], self._counts[key] = now, counts
        if before is None:
            return
        for part, on in now.items():
            raw = channels[part].get("raw") or {}
            flipped = part in before and before[part] != on
            if part in counts and part in counted and counts[part] > counted[part]:
                event = str(raw.get("event") or "")
                self._pressed(key, {"component": part, "event": GEN1_PUSHES.get(event, event or "push"),
                                    "count": counts[part]})
            elif flipped and part.startswith("input:"):
                self._pressed(key, {"component": part, "event": "switched_on" if on else "switched_off"})
            elif flipped and raw.get("source") == "button":
                self._pressed(key, {"component": part, "event": "button"})
            if flipped:
                self._changed(key, part, channels[part])

    async def look(self, everyone: bool = False) -> None:
        """One look at every Shelly without a live line whose time has come (`everyone`: all of them now)."""
        now = self._clock()
        for key, device in list(self._api.devices.items()):
            if key in self._api.live or device.every <= 0:
                continue
            if not everyone and now < self._next.get(key, 0.0):
                continue
            pace = max(device.every, CLOUD_EVERY) if device.cloud else device.every
            self._next[key] = now + pace
            if device.cloud:
                try:
                    if not self._api.cloud_for(device).ready:
                        continue
                except ValueError:
                    continue  # its account was taken off the list
            try:
                status = await self._api.status(device)
            except (ValueError, NotConnectedError):
                continue
            self.seen(key, ShellyStatus.channels(device.gen, status))

    async def _watch(self) -> None:
        while True:
            try:
                await self.look()
            except Exception:  # a bad answer must not end the watching
                log.exception("Shelly: looking at the devices failed")
            await asyncio.sleep(TICK)
