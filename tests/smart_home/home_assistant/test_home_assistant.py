import tempfile
import unittest
from pathlib import Path
from typing import Any

import httpx

from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile

from smart_home.home_assistant.lib.boxes.call_service import CallService
from smart_home.home_assistant.lib.boxes.get_entity_state import GetEntityState
from smart_home.home_assistant.lib.boxes.set_light import SetLight
from smart_home.home_assistant.lib.boxes.switch_entity import SwitchEntity
from smart_home.home_assistant.lib.home_assistant_api import HomeAssistantApi
from smart_home.home_assistant.lib.home_assistant_connection import HomeAssistantConnection
from smart_home.home_assistant.lib.home_assistant_servers import HomeAssistantServers
from smart_home.home_assistant.lib.server_book import ServerBook
from tests.fakes.fake_home_assistant import FakeHomeAssistant
from tests.fakes.fake_home_assistant_line import FakeHomeAssistantLine

URL = "http://ha.test:8123"
OFFICE = "http://ha2.test:8123"


class TestHomeAssistant(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        folder = Path(self.folder.name)
        self.token = SecretFile(folder / "home_assistant_token.txt", "Access token")
        self.token.write("good-token")
        self.home, self.office = FakeHomeAssistant(), FakeHomeAssistant("office-token")
        both = httpx.MockTransport(lambda request: (self.office if request.url.host == "ha2.test" else self.home)
                                   ._answer(request))

        def token_for(server_id: str) -> SecretFile:
            return self.token if server_id == "main" else SecretFile(folder / f"token_{server_id}.txt", "Access token")

        self.servers = HomeAssistantServers(token_for, lambda token: HomeAssistantApi(token, both))
        self.saved: dict[str, Any] = {}
        self.changes: list[tuple] = []
        self.lines: list[FakeHomeAssistantLine] = []

        def make_line(*args) -> FakeHomeAssistantLine:
            self.lines.append(FakeHomeAssistantLine(*args))
            return self.lines[-1]

        self.connection = HomeAssistantConnection(
            self.servers, ServerBook(lambda: dict(self.saved), self.saved.update),
            lambda *change: self.changes.append(change), make_socket=make_line)
        self.connection.configure({"url": URL, "enabled": True})  # 0.2's address field: the first server
        await self.connection.start()

    async def asyncTearDown(self) -> None:
        self.folder.cleanup()

    def _box(self, kind: type):
        return next(box for box in self.connection.boxes() if isinstance(box, kind))

    async def test_connect_shows_the_home(self) -> None:
        self.assertTrue(self.connection.status.ok)
        self.assertEqual([("main", "Home Assistant", URL)],
                         [(s.id, s.name, s.url) for s in self.connection.book.servers()])
        self.assertIn(("Home Assistant", f"{URL} · answers · Home · 2026.12.0 · live line: starting"),
                      self.connection.status.facts)

    async def test_a_wrong_token_says_where_to_make_one(self) -> None:
        self.token.write("bad-token")
        status = await self.connection.test({})
        self.assertEqual(ConnectionState.ERROR, status.state)
        self.assertIn("Long-lived access tokens", status.detail)

    async def test_no_token_yet(self) -> None:
        self.token.write("")
        status = await self.connection.test({})
        self.assertIn("No Access token yet", status.detail)

    async def test_unreachable_names_the_address_not_the_token(self) -> None:
        self.home.down = True
        status = await self.connection.test({})
        self.assertIn("doesn't answer at http://ha.test:8123", status.detail)
        self.assertNotIn("good-token", status.detail)

    async def test_an_address_without_http_works(self) -> None:
        await self.connection.remove("main")
        self.token.write("good-token")
        self.connection.add("", "ha.test:8123")
        self.assertTrue((await self.connection.test({})).ok)

    async def test_none_yet(self) -> None:
        await self.connection.remove("main")
        self.assertIn("No Home Assistant yet", (await self.connection.test({})).detail)
        self.assertEqual("", self.token.read_or_empty())

    async def test_two_home_assistants_each_with_its_token_and_entities(self) -> None:
        office = self.connection.add("Office", OFFICE)
        self.assertEqual("office", office.id)
        self.servers.token("office").write("office-token")
        await self.connection.reload()
        self.assertEqual({URL, OFFICE}, {line.started_with for line in self.lines[1:]})
        self.assertIn(("Office", f"{OFFICE} · answers · Home · 2026.12.0 · live line: starting"),
                      self.connection.status.facts)
        names = await self._box(SetLight).options["entity"]()
        self.assertEqual({"light.desk": "Desk (light.desk) · Home Assistant",
                          "office:light.desk": "Desk (light.desk) · Office"}, names)
        await self._box(SwitchEntity).run("office:switch.strip", "on")
        await self._box(SwitchEntity).run("switch.strip", "off")  # the first one's, as before
        self.assertEqual([("homeassistant/turn_on", {"entity_id": "switch.strip"})], self.office.calls)
        self.assertEqual([("homeassistant/turn_off", {"entity_id": "switch.strip"})], self.home.calls)
        await self._box(CallService).run("scene.turn_on", "", {"entity_id": "scene.live"}, server="Office")
        self.assertEqual(("scene/turn_on", {"entity_id": "scene.live"}), self.office.calls[-1])
        with self.assertRaisesRegex(ValueError, "No Home Assistant 'garage'"):
            await self._box(SwitchEntity).run("garage:switch.strip", "on")
        office_line = next(line for line in self.lines if line.started_with == OFFICE)
        office_line.change("light.desk", {"state": "off"}, {"state": "on"})
        self.assertEqual(("office", "light.desk", {"state": "off"}, {"state": "on"}), self.changes[-1])
        self.office.down = True
        await self.connection.reload()
        self.assertTrue(self.connection.status.ok)  # the first one still answers
        self.assertIn("Office: Home Assistant doesn't answer", self.connection.status.detail)

    async def test_switch(self) -> None:
        await self._box(SwitchEntity).run("switch.strip", "on")
        await self._box(SwitchEntity).run("switch.strip")
        self.assertEqual([("homeassistant/turn_on", {"entity_id": "switch.strip"}),
                          ("homeassistant/toggle", {"entity_id": "switch.strip"})], self.home.calls)

    async def test_set_light_sends_only_what_is_filled_in(self) -> None:
        await self._box(SetLight).run("light.desk", brightness="40", color="#FF8800", seconds="2")
        await self._box(SetLight).run("light.desk", kelvin="2700")
        self.assertEqual([("light/turn_on", {"entity_id": "light.desk", "brightness_pct": 40,
                                             "rgb_color": [255, 136, 0], "transition": 2.0}),
                          ("light/turn_on", {"entity_id": "light.desk", "color_temp_kelvin": 2700})],
                         self.home.calls)

    async def test_pickers(self) -> None:
        self.assertEqual({"light.desk": "Desk (light.desk)"}, await self._box(SetLight).options["entity"]())
        self.assertEqual(["light.desk", "switch.strip", "sensor.temp"],
                         list(await self._box(SwitchEntity).options["entity"]()))

    async def test_get_state(self) -> None:
        result = await self._box(GetEntityState).run("switch.strip")
        self.assertEqual({"state": "off", "on": False, "name": "Plug strip",
                          "attributes": {"friendly_name": "Plug strip"}}, result)
        with self.assertRaisesRegex(ValueError, "doesn't know states/light.none"):
            await self._box(GetEntityState).run("light.none")

    async def test_call_service(self) -> None:
        box = self._box(CallService)
        await box.run("fan.set_percentage", "fan.desk", '{"percentage": 50}')
        await box.run("scene.turn_on", "", {"entity_id": "scene.live"})
        self.assertEqual([("fan/set_percentage", {"percentage": 50, "entity_id": "fan.desk"}),
                          ("scene/turn_on", {"entity_id": "scene.live"})], self.home.calls)
        with self.assertRaisesRegex(ValueError, "light.turn_on"):
            await box.run("turn_on")
        self.assertTrue(CallService.flow_only)

    async def test_switched_off_stops_every_box(self) -> None:
        self.connection.configure({"enabled": False})
        for kind in (SwitchEntity, SetLight, GetEntityState):
            with self.assertRaisesRegex(NotConnectedError, "switched off"):
                await self._box(kind).run("light.desk")
        self.assertEqual([], self.home.calls)

    async def test_the_live_line_starts_with_the_address_and_shows_on_the_tab(self) -> None:
        line = self.lines[0]
        self.assertEqual(URL, line.started_with)
        line.come()
        self.assertIn("live line: yes, changes come at once", dict(self.connection.status.facts)["Home Assistant"])
        line.change("light.desk", {"state": "off"}, {"state": "on"})
        self.assertEqual([("main", "light.desk", {"state": "off"}, {"state": "on"})], self.changes)
        line.lose("no live line (ConnectionClosed)")
        self.assertIn("live line: no live line (ConnectionClosed)",
                      dict(self.connection.status.facts)["Home Assistant"])
        self.assertTrue(self.connection.status.ok)  # the boxes still work over REST
        await self.connection.stop()
        self.assertGreaterEqual(line.stopped, 1)
