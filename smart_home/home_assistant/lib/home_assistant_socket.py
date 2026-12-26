import asyncio
import json
import logging
from collections.abc import Callable

from websockets.asyncio.client import connect

from streamer_toolbox.core.connections.secret_file import SecretFile

log = logging.getLogger(__name__)

FIRST_RETRY = 5.0
LAST_RETRY = 60.0


class HomeAssistantSocket:
    """A live line to Home Assistant (/api/websocket): it tells at once when an entity changes (the event
    state_changed), so a flow can start on it. Logs in with the same token as the REST calls. A lost line is
    tried again, waiting longer each time.

    on_change(entity_id, new_state, old_state): the states as Home Assistant sends them (None when the entity
    came or went). on_live(live, why): the line came or went."""

    def __init__(self, token: SecretFile, on_change: Callable[[str, dict | None, dict | None], None],
                 on_live: Callable[[bool, str], None], first_retry: float = FIRST_RETRY) -> None:
        self._token = token
        self._on_change = on_change
        self._on_live = on_live
        self._first_retry = first_retry
        self._task: asyncio.Task | None = None
        self.url = ""
        self.live = False

    def start(self, url: str) -> None:
        self.url = url
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
        self._set_live(False, "stopped")

    @staticmethod
    def socket_url(url: str) -> str:
        base = url.strip().rstrip("/")
        if not base.startswith(("http://", "https://")):
            base = "http://" + base
        return "ws" + base.removeprefix("http") + "/api/websocket"

    async def _run(self) -> None:
        wait = self._first_retry
        while True:
            try:
                await self._talk()
                why, wait = "Home Assistant closed the line", self._first_retry
            except asyncio.CancelledError:
                raise
            except PermissionError as e:
                why, wait = str(e), LAST_RETRY
            except Exception as e:  # noqa: BLE001 - unreachable, restarting, a broken frame: try again later
                why = self._token.hide(f"no live line ({type(e).__name__})")
            self._set_live(False, why)
            await asyncio.sleep(wait)
            wait = min(wait * 2, LAST_RETRY)

    async def _talk(self) -> None:
        async with connect(self.socket_url(self.url), open_timeout=10, proxy=None, max_size=None) as socket:
            async for text in socket:
                frame = json.loads(text)
                kind = frame.get("type")
                if kind == "auth_required":
                    await socket.send(json.dumps({"type": "auth", "access_token": self._token.read()}))
                elif kind == "auth_invalid":
                    raise PermissionError("Home Assistant said no to the token")
                elif kind == "auth_ok":
                    await socket.send(json.dumps({"id": 1, "type": "subscribe_events",
                                                  "event_type": "state_changed"}))
                elif kind == "result" and frame.get("id") == 1:
                    if not frame.get("success"):
                        raise PermissionError(f"Home Assistant didn't let the toolbox listen: "
                                              f"{(frame.get('error') or {}).get('message')}")
                    self._set_live(True, "")
                elif kind == "event":
                    data = (frame.get("event") or {}).get("data") or {}
                    if data.get("entity_id"):
                        self._on_change(str(data["entity_id"]), data.get("new_state"), data.get("old_state"))

    def _set_live(self, live: bool, why: str) -> None:
        if live != self.live or not live:
            self.live = live
            self._on_live(live, why)
