import json
from urllib.parse import parse_qs

import httpx

SERVER = "shelly-1-eu.shelly.cloud"
KEY = "cloud-key"
CLOUD_ID = "e8db84d4c3aa"


class FakeShellyCloud:
    """A stand-in for Shelly Cloud's Control API, as an httpx transport: one account (KEY) with one Shelly 1PM
    (gen 1, on) in it; keeps every set call (`calls`: (path, body)). `offline` makes the device offline.
    `more` holds other accounts: server → (key, device id), each with a Shelly 1PM too."""

    def __init__(self) -> None:
        self.more: dict[str, tuple[str, str]] = {}
        self.calls: list[tuple[str, dict]] = []
        self.offline = False
        self.transport = httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        accounts = {SERVER: (KEY, CLOUD_ID), **self.more}
        if request.url.host not in accounts:
            raise httpx.ConnectError("no such server")
        right_key, device_id = accounts[request.url.host]
        path = request.url.path
        if path == "/device/all_status":
            key = parse_qs(request.content.decode()).get("auth_key", [""])[0]
            if key != right_key:
                return httpx.Response(401, json={"isok": False, "errors": {"wrong_auth_key": "bad"}})
            return httpx.Response(200, json={"isok": True, "data": {"devices_status": {device_id: {
                "_dev_info": {"id": device_id, "gen": "G1", "code": "SHSW-PM", "online": True},
                "relays": [{"ison": True}]}}}})
        if request.url.params.get("auth_key") != right_key:
            return httpx.Response(401, json={"error": "UNAUTHORIZED"})
        body = json.loads(request.content)
        if path == "/v2/devices/api/get":
            return httpx.Response(200, json=[{"id": device_id, "gen": "G1", "online": 0 if self.offline else 1,
                                              "status": {"relays": [{"ison": True}], "meters": [{"power": 3.0}]}}])
        self.calls.append((path, body))
        return httpx.Response(200, json={})
