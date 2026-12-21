import json

import httpx

STATES = [{"entity_id": "light.desk", "state": "on", "attributes": {"friendly_name": "Desk", "brightness": 255}},
          {"entity_id": "switch.strip", "state": "off", "attributes": {"friendly_name": "Plug strip"}},
          {"entity_id": "sensor.temp", "state": "21.5", "attributes": {}}]


class FakeHomeAssistant:
    """A stand-in for Home Assistant's REST API, as an httpx transport: knows a token, three entities, and
    keeps every service call (`calls`). `down = True` makes it unreachable."""

    def __init__(self, token: str = "good-token") -> None:
        self.token = token
        self.calls: list[tuple[str, dict]] = []
        self.down = False
        self.transport = httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("refused")
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            return httpx.Response(401, text="401: Unauthorized")
        path = request.url.path
        if path == "/api/":
            return httpx.Response(200, json={"message": "API running."})
        if path == "/api/config":
            return httpx.Response(200, json={"location_name": "Home", "version": "2026.12.0"})
        if path == "/api/states":
            return httpx.Response(200, json=STATES)
        if path.startswith("/api/states/"):
            found = [s for s in STATES if s["entity_id"] == path.removeprefix("/api/states/")]
            return httpx.Response(200, json=found[0]) if found else httpx.Response(404, json={"message": "no"})
        if path.startswith("/api/services/") and request.method == "POST":
            self.calls.append((path.removeprefix("/api/services/"), json.loads(request.content or b"{}")))
            return httpx.Response(200, json=[])
        return httpx.Response(404, json={"message": "Not found"})
