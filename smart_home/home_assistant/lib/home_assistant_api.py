import time
from typing import Any, Optional

import httpx

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile

KEEP_ENTITIES = 30.0  # seconds the entity list is kept for the pickers


class HomeAssistantApi:
    """Home Assistant's REST API (`/api/...`) with a long-lived access token. The token is kept in its own
    file and taken out of every error text."""

    def __init__(self, token: SecretFile, transport: Optional[httpx.AsyncBaseTransport] = None) -> None:
        self._token = token
        self._transport = transport  # the tests' stand-in
        self.url = ""
        self._entities: dict[str, str] = {}
        self._entities_at = 0.0

    async def call(self, method: str, path: str, body: Any = None, url: str = "", timeout: float = 10.0) -> Any:
        """One call: its JSON answer. ValueError / NotConnectedError with words the streamer understands."""
        base = (url or self.url).strip().rstrip("/")
        if not base:
            raise ValueError("Type Home Assistant's address under Connections → Home Assistant")
        if not base.startswith(("http://", "https://")):
            base = "http://" + base
        headers = {"Authorization": f"Bearer {self._token.read()}"}
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                answer = await client.request(method, base + path, headers=headers, json=body)
        except httpx.HTTPError as e:
            raise NotConnectedError(self._token.hide(f"Home Assistant doesn't answer at {base} "
                                                     f"({type(e).__name__})")) from None
        if answer.status_code == 401:
            raise ValueError("Home Assistant said no to the token: make a new one (your profile → Security → "
                             "Long-lived access tokens)")
        if answer.status_code == 404:
            raise ValueError(f"Home Assistant doesn't know {path.removeprefix('/api/')}")
        if answer.status_code >= 400:
            raise ValueError(self._token.hide(f"Home Assistant answered {answer.status_code}: "
                                              f"{answer.text[:200]}"))
        try:
            return answer.json()
        except ValueError:
            return answer.text

    async def entities(self, domain: str = "") -> dict[str, str]:
        """entity_id → "Name (entity_id)", for the pickers; only one domain ("light") when given."""
        if time.monotonic() - self._entities_at > KEEP_ENTITIES or not self._entities:
            states = await self.call("GET", "/api/states")
            self._entities = {str(s["entity_id"]): self._title(s) for s in states
                              if isinstance(s, dict) and s.get("entity_id")}
            self._entities_at = time.monotonic()
        found = {key: title for key, title in self._entities.items()
                 if not domain or key.startswith(domain + ".")}
        return dict(sorted(found.items(), key=lambda item: item[1].lower()))

    async def service(self, domain: str, service: str, data: dict[str, Any]) -> Any:
        return await self.call("POST", f"/api/services/{domain}/{service}", data)

    async def state(self, entity: str) -> dict[str, Any]:
        return await self.call("GET", f"/api/states/{entity}")

    @staticmethod
    def _title(state: dict[str, Any]) -> str:
        name = (state.get("attributes") or {}).get("friendly_name")
        return f"{name} ({state['entity_id']})" if name else str(state["entity_id"])
