import hashlib
import json

from websockets.asyncio.server import ServerConnection, serve

REALM = "shellyplusplugs-aa"
NONCE = 1234567


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class FakeShellySocketServer:
    """A gen 2 Shelly's websocket (/rpc) on 127.0.0.1, with a login when `password` is set: a frame without a
    right `auth` gets error 401 with the challenge, as the Shelly docs show. Answers Shelly.GetStatus; `tell`
    sends a frame (NotifyStatus, NotifyEvent) to everyone connected."""

    def __init__(self, password: str = "") -> None:
        self.password = password
        self.port = 0
        self._server = None
        self._clients: set[ServerConnection] = set()
        self.logins = 0

    async def start(self) -> None:
        self._server = await serve(self._client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.port}"

    async def tell(self, frame: dict) -> None:
        for client in list(self._clients):
            await client.send(json.dumps(frame))

    async def _client(self, socket: ServerConnection) -> None:
        self._clients.add(socket)
        try:
            async for text in socket:
                frame = json.loads(text)
                if self.password and not self._right(frame.get("auth")):
                    challenge = {"auth_type": "digest", "nonce": NONCE, "realm": REALM, "algorithm": "SHA-256"}
                    await socket.send(json.dumps({"id": frame["id"], "src": REALM, "dst": frame.get("src"),
                                                  "error": {"code": 401, "message": json.dumps(challenge)}}))
                    continue
                self.logins += bool(self.password)
                await socket.send(json.dumps({"id": frame["id"], "src": REALM, "dst": frame.get("src"),
                                              "result": {"switch:0": {"id": 0, "output": False}, "sys": {}}}))
        finally:
            self._clients.discard(socket)

    def _right(self, auth: object) -> bool:
        if not isinstance(auth, dict):
            return False
        ha1 = _sha256(f"admin:{REALM}:{self.password}")
        ha2 = _sha256("dummy_method:dummy_uri")
        want = _sha256(f"{ha1}:{NONCE}:{auth.get('nc')}:{auth.get('cnonce')}:auth:{ha2}")
        return auth.get("username") == "admin" and auth.get("response") == want
