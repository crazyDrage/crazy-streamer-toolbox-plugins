import asyncio
import tempfile
import unittest
from pathlib import Path
from typing import Any

from streamer_toolbox.core.connections.secret_file import SecretFile

from smart_home.shelly.lib.shelly_socket import ShellySocket
from tests.fakes.fake_shelly_socket_server import FakeShellySocketServer


async def until(test, seconds: float = 3.0) -> None:
    end = asyncio.get_running_loop().time() + seconds
    while not test():
        if asyncio.get_running_loop().time() > end:
            raise AssertionError("waited in vain")
        await asyncio.sleep(0.02)


class TestShellySocket(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.password = SecretFile(Path(self.folder.name) / "pw.txt", "Shelly password")
        self.statuses: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self.lives: list[tuple[bool, str]] = []

    async def asyncTearDown(self) -> None:
        await self.line.stop()
        await self.server.stop()
        self.folder.cleanup()

    async def _start(self, password: str = "") -> None:
        self.server = FakeShellySocketServer(password)
        await self.server.start()
        self.line = ShellySocket(self.server.address, self.password, self.statuses.append, self.events.append,
                                 lambda live, why: self.lives.append((live, why)), first_retry=0.05)
        self.line.start()

    async def test_status_then_news_as_it_happens(self) -> None:
        await self._start()
        await until(lambda: self.statuses)
        self.assertEqual((True, ""), self.lives[0])
        self.assertFalse(self.statuses[0]["switch:0"]["output"])
        await self.server.tell({"src": "x", "dst": "streamer_toolbox", "method": "NotifyStatus",
                                "params": {"ts": 1.0, "switch:0": {"output": True}}})
        await self.server.tell({"src": "x", "dst": "streamer_toolbox", "method": "NotifyEvent",
                                "params": {"ts": 2.0, "events": [{"component": "input:0", "id": 0,
                                                                  "event": "single_push", "ts": 2.0}]}})
        await until(lambda: self.events)
        self.assertEqual({"switch:0": {"output": True}}, self.statuses[1])
        self.assertEqual("single_push", self.events[0]["event"])

    async def test_digest_login_with_the_password(self) -> None:
        self.password.write("secret-pw")
        await self._start("secret-pw")
        await until(lambda: self.statuses)
        self.assertEqual(1, self.server.logins)

    async def test_a_wrong_or_missing_password_says_so(self) -> None:
        await self._start("secret-pw")
        await until(lambda: self.lives)
        self.assertEqual((False, "the Shelly wants a password: type it under Connections → Shelly"), self.lives[0])
        await self.line.stop()
        self.lives.clear()
        self.password.write("wrong-pw")
        self.line.start()
        await until(lambda: self.lives)
        self.assertEqual((False, "the Shelly said no to the password"), self.lives[0])
        self.assertEqual([], self.statuses)
