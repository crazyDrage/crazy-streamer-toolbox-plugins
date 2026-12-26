import json

from websockets.asyncio.server import ServerConnection, serve


class FakeHomeAssistantSocket:
    """Home Assistant's /api/websocket on 127.0.0.1: logs in with `token` (or any token in `short_tokens`, which
    may make a long-lived one: `made` keeps its name), lets the client subscribe to state_changed, and `tell`
    sends a state_changed event to everyone subscribed."""

    def __init__(self, token: str = "good-token") -> None:
        self.token = token
        self.short_tokens: set[str] = set()
        self.made: list[str] = []
        self.port = 0
        self._server = None
        self._subscribed: dict[ServerConnection, int] = {}

    async def start(self) -> None:
        self._server = await serve(self._client, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    async def tell(self, entity: str, new: dict | None, old: dict | None) -> None:
        for client, sub in list(self._subscribed.items()):
            await client.send(json.dumps({"id": sub, "type": "event", "event": {
                "event_type": "state_changed", "data": {"entity_id": entity, "new_state": new, "old_state": old}}}))

    async def _client(self, socket: ServerConnection) -> None:
        await socket.send(json.dumps({"type": "auth_required", "ha_version": "2026.12.0"}))
        token = ""
        try:
            async for text in socket:
                frame = json.loads(text)
                if frame.get("type") == "auth":
                    token = frame.get("access_token")
                    if token != self.token and token not in self.short_tokens:
                        await socket.send(json.dumps({"type": "auth_invalid", "message": "Invalid access token"}))
                        return
                    await socket.send(json.dumps({"type": "auth_ok", "ha_version": "2026.12.0"}))
                elif frame.get("type") == "subscribe_events":
                    self._subscribed[socket] = frame["id"]
                    await socket.send(json.dumps({"id": frame["id"], "type": "result", "success": True,
                                                  "result": None}))
                elif frame.get("type") == "auth/long_lived_access_token":
                    self.made.append(frame["client_name"])
                    await socket.send(json.dumps({"id": frame["id"], "type": "result", "success": True,
                                                  "result": "long-lived-token"}))
        finally:
            self._subscribed.pop(socket, None)
