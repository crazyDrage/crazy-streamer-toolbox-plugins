import asyncio
import tempfile
import unittest
from ipaddress import IPv4Network
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

from streamer_toolbox.core.connections.secret_file import SecretFile

from smart_home.home_assistant.lib.entity_changed import EntityChanged
from smart_home.home_assistant.lib.home_assistant_finder import HomeAssistantFinder
from smart_home.home_assistant.lib.home_assistant_login import HomeAssistantLogin
from smart_home.home_assistant.lib.home_assistant_socket import HomeAssistantSocket
from tests.fakes.fake_home_assistant_socket import FakeHomeAssistantSocket


async def until(test, seconds: float = 3.0) -> None:
    end = asyncio.get_running_loop().time() + seconds
    while not test():
        if asyncio.get_running_loop().time() > end:
            raise AssertionError("waited in vain")
        await asyncio.sleep(0.02)


class TestHomeAssistantLive(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.token = SecretFile(Path(self.folder.name) / "token.txt", "Access token")
        self.server = FakeHomeAssistantSocket()
        await self.server.start()

    async def asyncTearDown(self) -> None:
        await self.server.stop()
        self.folder.cleanup()

    async def test_the_live_line_tells_each_change(self) -> None:
        self.token.write("good-token")
        changes, lives = [], []
        line = HomeAssistantSocket(self.token, lambda *c: changes.append(c), lambda *live: lives.append(live), 0.05)
        line.start(self.server.url)
        await until(lambda: lives)
        await self.server.tell("light.desk", {"state": "on"}, {"state": "off"})
        await until(lambda: changes)
        await line.stop()
        self.assertEqual((True, ""), lives[0])
        self.assertEqual(("light.desk", {"state": "on"}, {"state": "off"}), changes[0])

    async def test_a_wrong_token_says_so(self) -> None:
        self.token.write("bad-token")
        lives = []
        line = HomeAssistantSocket(self.token, lambda *c: None, lambda *live: lives.append(live), 0.05)
        line.start(self.server.url)
        await until(lambda: lives)
        await line.stop()
        self.assertEqual((False, "Home Assistant said no to the token"), lives[0])

    def test_socket_address(self) -> None:
        self.assertEqual("ws://ha:8123/api/websocket", HomeAssistantSocket.socket_url("ha:8123/"))
        self.assertEqual("wss://x.ui.nabu.casa/api/websocket",
                         HomeAssistantSocket.socket_url("https://x.ui.nabu.casa"))

    def test_only_a_change_of_state_starts_a_flow(self) -> None:
        on = {"state": "on", "attributes": {"friendly_name": "Desk", "brightness": 10}}
        self.assertEqual({"entity": "light.desk", "name": "Desk", "state": "on", "old_state": "off",
                          "attributes": on["attributes"]}, EntityChanged.data("light.desk", on, {"state": "off"}))
        self.assertIsNone(EntityChanged.data("light.desk", on, {"state": "on"}))
        self.assertIsNone(EntityChanged.data("light.desk", on, None))

    async def test_log_in_makes_a_long_lived_token(self) -> None:
        self.server.short_tokens.add("short-token")
        posted = []

        def token_endpoint(request: httpx.Request) -> httpx.Response:
            posted.append(parse_qs(request.content.decode()))
            return httpx.Response(200, json={"access_token": "short-token", "expires_in": 1800})

        logged_in = []
        tokens = []

        def token_for(server_id: str):
            tokens.append(server_id)
            return self.token

        login = HomeAssistantLogin(token_for, lambda: logged_in.append(True), httpx.MockTransport(token_endpoint))
        page = urlparse(login.begin("office", self.server.url, "http://127.0.0.1:8850"))
        query = parse_qs(page.query)
        self.assertEqual("/auth/authorize", page.path)
        self.assertEqual(["http://127.0.0.1:8850/"], query["client_id"])
        self.assertEqual(["http://127.0.0.1:8850/api/plugins/home_assistant/login"], query["redirect_uri"])
        with self.assertRaisesRegex(ValueError, "wasn't started here"):
            await login.finish("code-1", "someone-elses-state")
        await login.finish("code-1", query["state"][0])
        self.assertEqual("long-lived-token", self.token.read())
        self.assertEqual(["office"], tokens)  # the token of the server he logged in to
        self.assertEqual([{"grant_type": ["authorization_code"], "code": ["code-1"],
                           "client_id": ["http://127.0.0.1:8850/"]}], posted)
        self.assertTrue(self.server.made[0].startswith("Streamer toolbox "))
        self.assertEqual([True], logged_in)
        with self.assertRaisesRegex(ValueError, "wasn't started here"):
            await login.finish("code-1", query["state"][0])  # a state counts once

    async def test_search_finds_home_assistant_by_its_manifest(self) -> None:
        def answer(request: httpx.Request) -> httpx.Response:
            if request.url.host == "10.0.0.2" and request.url.path == "/manifest.json":
                return httpx.Response(200, json={"name": "Home Assistant", "short_name": "Home Assistant"})
            if request.url.host == "10.0.0.1":
                return httpx.Response(200, json={"name": "A router"})
            raise httpx.ConnectError("nobody")

        finder = HomeAssistantFinder(lambda: [IPv4Network("10.0.0.0/29")], httpx.MockTransport(answer))
        self.assertEqual(["http://10.0.0.2:8123"], await finder.search())
