import inspect
import json
import secrets
import time
from collections.abc import Callable
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from websockets.asyncio.client import connect

from streamer_toolbox.core.connections.secret_file import SecretFile

from .home_assistant_socket import HomeAssistantSocket

ROUTE = "/login"          # under /api/plugins/home_assistant
KEEP = 600.0              # seconds a started login may take
LIFESPAN = 3650           # days the token made at the end is good for (Home Assistant's own maximum is higher)


class HomeAssistantLogin:
    """Logging in with the Home Assistant login page instead of copying a token by hand.

    The streamer presses Log in: Home Assistant's own page opens (address + `/auth/authorize`), with the
    toolbox's address as the app (client_id) and where it comes back (redirect_uri, same host, as Home
    Assistant wants). He logs in there; Home Assistant sends the browser back with a code, the toolbox trades
    it for a short token (/auth/token) and with that makes itself a long-lived token over the live line
    (auth/long_lived_access_token). That one is kept like a pasted token; it shows under his profile →
    Security, where he can take it away again. With several Home Assistants each login is for one of them
    (its id): its token file gets the token."""

    def __init__(self, token_for: Callable[[str], SecretFile], logged_in: Callable[[], object] = lambda: None,
                 transport: httpx.AsyncBaseTransport | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._token_for = token_for
        self._logged_in = logged_in
        self._transport = transport
        self._clock = clock
        self._pending: dict[str, tuple[str, str, str, float]] = {}  # state → (server id, address, client_id, until)

    def begin(self, server_id: str, home_assistant: str, origin: str,
              prefix: str = "/api/plugins/home_assistant") -> str:
        """The address of Home Assistant's login page for this toolbox (seen by the browser at `origin`)."""
        base = home_assistant.strip().rstrip("/")
        if not base:
            raise ValueError("Type Home Assistant's address first (or search for it)")
        if not base.startswith(("http://", "https://")):
            base = "http://" + base
        client_id = origin.rstrip("/") + "/"
        state = secrets.token_urlsafe(16)
        self._pending = {key: value for key, value in self._pending.items() if value[3] > self._clock()}
        self._pending[state] = (server_id, base, client_id, self._clock() + KEEP)
        query = urlencode({"client_id": client_id, "redirect_uri": origin.rstrip("/") + prefix + ROUTE,
                           "state": state})
        return f"{base}/auth/authorize?{query}"

    async def finish(self, code: str, state: str) -> None:
        pending = self._pending.pop(state, None)
        if pending is None or pending[3] < self._clock():
            raise ValueError("This login wasn't started here or took too long: press Log in again")
        server_id, base, client_id, _ = pending
        try:
            async with httpx.AsyncClient(transport=self._transport, trust_env=False, timeout=10) as client:
                answer = await client.post(base + "/auth/token", data={
                    "grant_type": "authorization_code", "code": code, "client_id": client_id})
        except httpx.HTTPError as e:
            raise ValueError(f"Home Assistant doesn't answer at {base} ({type(e).__name__})") from None
        if answer.status_code != 200:
            raise ValueError(f"Home Assistant didn't take the login ({answer.status_code}): press Log in again")
        short = str(answer.json().get("access_token") or "")
        self._token_for(server_id).write(await self._long_lived(base, short))
        done = self._logged_in()
        if inspect.isawaitable(done):
            await done  # connects again with the new token

    async def _long_lived(self, base: str, short: str) -> str:
        name = f"Streamer toolbox {time.strftime('%Y-%m-%d %H:%M')}"  # a token's name must be new
        async with connect(HomeAssistantSocket.socket_url(base), open_timeout=10, proxy=None) as socket:
            async for text in socket:
                frame = json.loads(text)
                if frame.get("type") == "auth_required":
                    await socket.send(json.dumps({"type": "auth", "access_token": short}))
                elif frame.get("type") == "auth_invalid":
                    raise ValueError("Home Assistant said no to the login: press Log in again")
                elif frame.get("type") == "auth_ok":
                    await socket.send(json.dumps({"id": 1, "type": "auth/long_lived_access_token",
                                                  "client_name": name, "lifespan": LIFESPAN}))
                elif frame.get("type") == "result" and frame.get("id") == 1:
                    if not frame.get("success") or not isinstance(frame.get("result"), str):
                        raise ValueError(f"Home Assistant didn't make a token: "
                                         f"{(frame.get('error') or {}).get('message')}")
                    return frame["result"]
        raise ValueError("Home Assistant closed the line before it made a token")

    def router(self) -> APIRouter:
        router = APIRouter()

        @router.get(ROUTE, response_class=HTMLResponse)
        async def came_back(code: str = "", state: str = "", error: str = "") -> HTMLResponse:
            try:
                if error or not code:
                    raise ValueError(f"Home Assistant didn't log in ({error or 'no code'})")
                await self.finish(code, state)
                return self._page("Logged in", "The toolbox has its own token now. Close this tab: the "
                                               "Home Assistant connection is connecting.")
            except ValueError as e:
                return self._page("Not logged in", str(e))

        return router

    @staticmethod
    def _page(title: str, text: str) -> HTMLResponse:
        from html import escape
        return HTMLResponse(f"<!doctype html><title>{escape(title)}</title><body style='font-family:sans-serif;"
                            f"background:#1d1d1d;color:#eee;padding:2em'><h2>{escape(title)}</h2>"
                            f"<p>{escape(text)}</p></body>")
