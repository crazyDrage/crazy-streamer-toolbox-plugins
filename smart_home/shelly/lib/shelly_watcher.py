import asyncio
import logging
from collections.abc import Callable
from typing import Any, Optional

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

from .shelly_api import ShellyApi

log = logging.getLogger(__name__)


class ShellyWatcher:
    """Looks at every Shelly every few seconds and calls `changed(device, channel, part)` when a part turned on
    or off. The first look only learns how things are; a Shelly that doesn't answer is skipped until it does."""

    def __init__(self, api: ShellyApi, changed: Callable[[str, str, dict[str, Any]], None]) -> None:
        self._api = api
        self._changed = changed
        self._last: dict[str, dict[str, bool]] = {}
        self._task: Optional[asyncio.Task] = None

    def start(self, seconds: float) -> None:
        self.stop()
        self._last = {}
        if seconds > 0:
            self._task = asyncio.create_task(self._watch(seconds))

    def stop(self) -> None:
        if self._task:
            self._task.cancel()
            self._task = None

    async def look(self) -> None:
        """One look at every Shelly."""
        for address, device in list(self._api.devices.items()):
            try:
                channels = await self._api.channels(device)
            except (ValueError, NotConnectedError):
                continue
            now = {key: part["on"] for key, part in channels.items()}
            before = self._last.get(address)
            self._last[address] = now
            if before is None:
                continue
            for key, on in now.items():
                if key in before and before[key] != on:
                    self._changed(address, key, channels[key])

    async def _watch(self, seconds: float) -> None:
        while True:
            try:
                await self.look()
            except Exception:  # a bad answer must not end the watching
                log.exception("Shelly: looking at the devices failed")
            await asyncio.sleep(seconds)
