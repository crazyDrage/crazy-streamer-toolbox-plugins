import json

import httpx

GEN1 = "10.0.0.1"   # a Shelly 1PM (gen 1), basic login when `password` is set
PLUG = "10.0.0.2"   # a Plus Plug S (gen 2) with a switch and an input
RGBW = "10.0.0.3"   # a Plus RGBW PM (gen 2)
MACS = {GEN1: "A4CF12F45B01", PLUG: "C82E180A7B00", RGBW: "C82E180A7B01"}


class FakeShellies:
    """Stand-ins for three Shellys at three addresses, as an httpx transport. Keeps every call that changes
    something (`calls`: (address, method or path, params)). `down` holds addresses that don't answer;
    `password` makes every one want a login (basic on gen 1, a digest challenge on gen 2). `moved` maps a new
    address to the one a Shelly had (the router gave it another)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict]] = []
        self.down: set[str] = set()
        self.password = ""
        self.passwords: dict[str, str] = {}  # a Shelly with another password than `password`
        self.gen1_user = "admin"  # the gen 1 Shelly's login name
        self.plug_on = False
        self.moved: dict[str, str] = {}
        self.transport = httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        asked = request.url.host
        host = self.moved.get(asked, asked)
        if asked in self.down or host not in (GEN1, PLUG, RGBW):
            raise httpx.ConnectError("refused")
        path = request.url.path
        if path == "/shelly":
            return httpx.Response(200, json={"type": "SHSW-PM", "mac": MACS[GEN1]} if host == GEN1 else
                                  {"gen": 2, "name": "Desk plug" if host == PLUG else None,
                                   "id": "shellyplusplugs-aa" if host == PLUG else "shellyrgbw-bb",
                                   "mac": MACS[host],
                                   "model": "SNPL-00112EU" if host == PLUG else "SNDC-0D4P10WW"})
        wanted = self.passwords.get(host, self.password)
        if wanted and not self._logged_in(host, request, wanted, self.gen1_user):
            return httpx.Response(401, headers={} if host == GEN1 else {
                "WWW-Authenticate": 'Digest qop="auth", realm="shelly", nonce="60dc59c6", algorithm=SHA-256'})
        if host == GEN1:
            return self._gen1(path, dict(request.url.params))
        body = json.loads(request.content)
        method, params = body["method"], body.get("params") or {}
        if method == "Shelly.GetStatus":
            if host == PLUG:
                return self._result({"switch:0": {"id": 0, "output": self.plug_on, "apower": 12.5,
                                                  "voltage": 230.5, "aenergy": {"total": 1500.0},
                                                  "temperature": {"tC": 31.2}},
                                     "input:0": {"id": 0, "state": False}, "sys": {"uptime": 5}})
            return self._result({"rgbw:0": {"id": 0, "output": True, "brightness": 40, "rgb": [255, 0, 0]}})
        if method == "Bad.Method":
            return httpx.Response(200, json={"id": 1, "error": {"code": 404, "message": "No handler"}})
        self.calls.append((host, method, params))
        return self._result({"was_on": False})

    def _gen1(self, path: str, params: dict) -> httpx.Response:
        if path == "/settings":
            if params:
                self.calls.append((GEN1, path, params))
            return httpx.Response(200, json={"name": "Lamp"})
        if path == "/status":
            return httpx.Response(200, json={"relays": [{"ison": True}], "meters": [{"power": 7.5, "total": 120000}],
                                             "tmp": {"tC": 40.1}, "inputs": [{"input": 0}]})
        self.calls.append((GEN1, path, params))
        return httpx.Response(200, json={"ison": True})

    @staticmethod
    def _logged_in(host: str, request: httpx.Request, password: str, user: str) -> bool:
        login = request.headers.get("Authorization", "")
        if host == GEN1:
            return login == httpx.BasicAuth(user, password)._auth_header
        return login.startswith('Digest username="admin"') and "response=" in login

    @staticmethod
    def _result(result: dict) -> httpx.Response:
        return httpx.Response(200, json={"id": 1, "result": result})
