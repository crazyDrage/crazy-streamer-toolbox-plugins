import asyncio
import json
import logging
import secrets
from collections.abc import Callable
from typing import Any

from websockets.asyncio.client import connect

from streamer_toolbox.core.connections.secret_file import SecretFile

from .rpc_digest import RpcDigest

log = logging.getLogger(__name__)

SOURCE = "streamer_toolbox"  # the start of our frames' `src`; the Shelly only sends news after one frame with it
FIRST_RETRY = 5.0
LAST_RETRY = 60.0


class ShellySocket:
    """A live line to one gen 2+ Shelly (ws://<address>/rpc): the Shelly tells at once what changed
    (NotifyStatus) and what happened (NotifyEvent: a button pushed), instead of the toolbox asking every few
    seconds. The first frame asks for the full status; when the Shelly wants a login it answers 401 and the
    frame goes again with the digest (RpcDigest). A lost line is tried again, waiting longer each time.

    on_status(status): the whole status at first, then the parts that changed. on_event(event): one event
    ({"component": "input:0", "event": "single_push", ...}). on_live(live, why): the line came or went."""

    def __init__(self, address: str, password: SecretFile, on_status: Callable[[dict[str, Any]], None],
                 on_event: Callable[[dict[str, Any]], None], on_live: Callable[[bool, str], None],
                 first_retry: float = FIRST_RETRY) -> None:
        self.address = address
        self._password = password
        self._on_status = on_status
        self._on_event = on_event
        self._on_live = on_live
        self._first_retry = first_retry
        self._task: asyncio.Task | None = None
        self.live = False
        # a name of its own: a Shelly sends its news to one line per name, so a second toolbox (or an old line
        # still hanging on) with the same name would take them away (found 12-26 with his Power Strip)
        self.source = f"{SOURCE}_{secrets.token_hex(4)}"

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
        self._set_live(False, "stopped")

    async def _run(self) -> None:
        wait = self._first_retry
        while True:
            try:
                await self._talk()
                why = "the Shelly closed the line"
                wait = self._first_retry
            except asyncio.CancelledError:
                raise
            except PermissionError as e:
                why = str(e)
                wait = LAST_RETRY  # a wrong password won't get better by asking often
            except Exception as e:  # noqa: BLE001 - unreachable, refused, a broken frame: try again later
                why = self._password.hide(f"no live line ({type(e).__name__})")
            self._set_live(False, why)
            await asyncio.sleep(wait)
            wait = min(wait * 2, LAST_RETRY)

    async def _talk(self) -> None:
        async with connect(f"ws://{self.address}/rpc", open_timeout=5, proxy=None) as socket:
            await socket.send(json.dumps({"id": 1, "src": self.source, "method": "Shelly.GetStatus"}))
            async for text in socket:
                frame = json.loads(text)
                if frame.get("id") == 1 and frame.get("error"):
                    await socket.send(json.dumps(self._login(frame["error"])))
                elif frame.get("id") == 2 and frame.get("error"):
                    raise PermissionError("the Shelly said no to the password" if frame["error"].get("code") == 401
                                          else f"the Shelly said {frame['error'].get('message')}")
                elif frame.get("id") in (1, 2) and "result" in frame:
                    self._set_live(True, "")
                    self._on_status(frame["result"] or {})
                elif frame.get("method") in ("NotifyStatus", "NotifyFullStatus"):
                    self._on_status({key: value for key, value in (frame.get("params") or {}).items() if key != "ts"})
                elif frame.get("method") == "NotifyEvent":
                    for event in (frame.get("params") or {}).get("events") or []:
                        if isinstance(event, dict):
                            self._on_event(event)

    def _login(self, error: dict[str, Any]) -> dict[str, Any]:
        if error.get("code") != 401:
            raise ValueError(f"the Shelly said {error.get('message')}")
        password = self._password.read_or_empty()
        if not password:
            raise PermissionError("the Shelly wants a password: type it under Connections → Shelly")
        return {"id": 2, "src": self.source, "method": "Shelly.GetStatus",
                "auth": RpcDigest.auth(password, RpcDigest.challenge(error))}

    def _set_live(self, live: bool, why: str) -> None:
        if live != self.live or not live:
            self.live = live
            self._on_live(live, why)
