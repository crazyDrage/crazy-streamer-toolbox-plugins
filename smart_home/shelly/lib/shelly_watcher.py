import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

from .shelly_api import ShellyApi
from .shelly_status import ShellyStatus

log = logging.getLogger(__name__)

CLOUD_EVERY = 15.0  # seconds between two looks at a Shelly Cloud device: the cloud takes one call a second


class ShellyWatcher:
    """Tells when a part of a Shelly turned on or off: `changed(key, channel, part)`.

    A Shelly with a live line (ShellySocket) hands its news to `seen` at once. The others (gen 1, Shelly Cloud,
    a line that is down) are looked at every few seconds, the cloud ones less often. The first look at a device
    only learns how things are; a Shelly that doesn't answer is skipped until it does."""

    def __init__(self, api: ShellyApi, changed: Callable[[str, str, dict[str, Any]], None],
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._api = api
        self._changed = changed
        self._clock = clock
        self._last: dict[str, dict[str, bool]] = {}
        self._cloud_at: dict[str, float] = {}
        self._task: asyncio.Task | None = None

    def start(self, seconds: float) -> None:
        self.stop()
        self._last, self._cloud_at = {}, {}
        if seconds > 0:
            self._task = asyncio.create_task(self._watch(seconds))

    def stop(self) -> None:
        if self._task:
            self._task.cancel()
            self._task = None

    def seen(self, key: str, channels: dict[str, dict[str, Any]]) -> None:
        """What a device's parts are now; tells what turned on or off since the last time."""
        now = {part: found["on"] for part, found in channels.items()}
        before = self._last.get(key)
        self._last[key] = now
        if before is None:
            return
        for part, on in now.items():
            if part in before and before[part] != on:
                self._changed(key, part, channels[part])

    async def look(self) -> None:
        """One look at every Shelly without a live line."""
        for key, device in list(self._api.devices.items()):
            if key in self._api.live:
                continue
            if device.cloud:
                try:
                    ready = self._api.cloud_for(device).ready
                except ValueError:
                    continue  # its account was taken off the list
                if not ready or self._clock() < self._cloud_at.get(key, 0.0):
                    continue
                self._cloud_at[key] = self._clock() + CLOUD_EVERY
            try:
                status = await self._api.status(device)
            except (ValueError, NotConnectedError):
                continue
            self.seen(key, ShellyStatus.channels(device.gen, status))

    async def _watch(self, seconds: float) -> None:
        while True:
            try:
                await self.look()
            except Exception:  # a bad answer must not end the watching
                log.exception("Shelly: looking at the devices failed")
            await asyncio.sleep(seconds)
