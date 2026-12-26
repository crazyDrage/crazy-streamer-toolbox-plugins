import tempfile
import unittest
from pathlib import Path

from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile

from smart_home.shelly.lib.boxes.get_shelly_state import GetShellyState
from smart_home.shelly.lib.boxes.send_shelly_command import SendShellyCommand
from smart_home.shelly.lib.boxes.set_shelly_light import SetShellyLight
from smart_home.shelly.lib.boxes.switch_shelly import SwitchShelly
from smart_home.shelly.lib.shelly_api import ShellyApi
from smart_home.shelly.lib.shelly_connection import ShellyConnection
from smart_home.shelly.lib.shelly_watcher import ShellyWatcher
from tests.fakes.fake_shellies import GEN1, PLUG, RGBW, FakeShellies

ALL = f"{GEN1}, {PLUG}; {RGBW}"


class TestShelly(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.password = SecretFile(Path(self.folder.name) / "shelly_password.txt", "Shelly password")
        self.shellies = FakeShellies()
        self.api = ShellyApi(self.password, self.shellies.transport)
        self.changes: list[tuple[str, str, bool]] = []
        self.watcher = ShellyWatcher(self.api, lambda address, channel, part:
                                     self.changes.append((address, channel, part["on"])))
        self.connection = ShellyConnection(self.api, self.password, self.watcher)
        self.connection.configure({"devices": ALL, "username": "admin", "every": "0", "enabled": True})
        await self.connection.start()

    async def asyncTearDown(self) -> None:
        await self.connection.stop()
        self.folder.cleanup()

    def _box(self, kind: type):
        return next(box for box in self.connection.boxes() if isinstance(box, kind))

    async def test_connect_finds_every_generation_with_its_name(self) -> None:
        self.assertTrue(self.connection.status.ok)
        self.assertEqual({GEN1: f"Lamp ({GEN1})", PLUG: f"Desk plug ({PLUG})", RGBW: f"SNDC-0D4P10WW ({RGBW})"},
                         await self._box(SwitchShelly).options["device"]())
        self.assertIn(("Lamp", f"SHSW-PM · gen 1 · {GEN1}"), self.connection.status.facts)

    async def test_one_away_still_connects_and_says_which(self) -> None:
        self.shellies.down.add(RGBW)
        status = await self.connection.test({"devices": ALL})
        self.assertTrue(status.ok)
        self.assertIn(f"No Shelly answers at {RGBW}", status.detail)
        self.shellies.down |= {GEN1, PLUG}
        status = await self.connection.test({"devices": ALL})
        self.assertEqual(ConnectionState.ERROR, status.state)

    async def test_no_addresses_and_a_bad_every(self) -> None:
        self.assertIn("addresses", (await self.connection.test({"devices": " "})).detail)
        self.assertIn("must be a number", (await self.connection.test({"devices": PLUG, "every": "x"})).detail)

    async def test_addresses_typed_any_way(self) -> None:
        self.assertEqual(["10.0.0.1", "10.0.0.2"],
                         ShellyConnection.addresses("http://10.0.0.1/, 10.0.0.2 10.0.0.1"))

    async def test_switch_on_each_generation(self) -> None:
        box = self._box(SwitchShelly)
        await box.run(PLUG, "on")
        await box.run("desk plug", "toggle")
        await box.run(GEN1, "off")
        await box.run(RGBW, "on")
        self.assertEqual([(PLUG, "Switch.Set", {"id": 0, "on": True}), (PLUG, "Switch.Toggle", {"id": 0}),
                          (GEN1, "/relay/0", {"turn": "off"}), (RGBW, "RGBW.Set", {"id": 0, "on": True})],
                         self.shellies.calls)
        with self.assertRaisesRegex(ValueError, "no '1'; it has switch:0"):
            await box.run(PLUG, "on", "1")
        with self.assertRaisesRegex(ValueError, "No Shelly 'Kitchen'"):
            await box.run("Kitchen", "on")

    async def test_set_light(self) -> None:
        box = self._box(SetShellyLight)
        await box.run(RGBW, brightness="40", color="#FF8800", seconds="1.5")
        self.assertEqual([(RGBW, "RGBW.Set", {"id": 0, "on": True, "brightness": 40, "rgb": [255, 136, 0],
                                              "transition_duration": 1.5})], self.shellies.calls)
        with self.assertRaisesRegex(ValueError, "no white temperature"):
            await box.run(RGBW, kelvin="2700")
        with self.assertRaisesRegex(ValueError, "it has nothing of that kind"):
            await box.run(PLUG, brightness="10")

    async def test_set_light_gen1_colour_mode(self) -> None:
        self.assertEqual({"turn": "on", "mode": "color", "red": 0, "green": 255, "blue": 0, "gain": 50,
                          "transition": 500}, SetShellyLight._gen1(50, [0, 255, 0], None, 0.5))
        self.assertEqual({"turn": "on", "brightness": 20, "temp": 3000}, SetShellyLight._gen1(20, None, 3000, None))

    async def test_get_state(self) -> None:
        box = self._box(GetShellyState)
        plug = await box.run(PLUG)
        self.assertEqual((False, 12.5, 31.2, "Desk plug"), (plug["on"], plug["power"], plug["temperature"],
                                                            plug["name"]))
        lamp = await box.run(GEN1)
        self.assertEqual((True, 7.5, 40.1, 0.0), (lamp["on"], lamp["power"], lamp["temperature"],
                                                  lamp["brightness"]))
        self.assertFalse((await box.run(PLUG, "input:0"))["on"])

    async def test_send_command(self) -> None:
        box = self._box(SendShellyCommand)
        answer = await box.run(PLUG, "Switch.Set", '{"id": 0, "on": true, "toggle_after": 60}')
        await box.run(GEN1, "/relay/0", {"turn": "on", "timer": 10})
        self.assertEqual({"was_on": False}, answer["answer"])
        self.assertEqual([(PLUG, "Switch.Set", {"id": 0, "on": True, "toggle_after": 60}),
                          (GEN1, "/relay/0", {"turn": "on", "timer": "10"})], self.shellies.calls)
        with self.assertRaisesRegex(ValueError, "said no to Bad.Method: No handler"):
            await box.run(PLUG, "Bad.Method")
        with self.assertRaisesRegex(ValueError, "gen 1 Shelly"):
            await box.run(GEN1, "Switch.Set")
        self.assertTrue(SendShellyCommand.flow_only)

    async def test_password_gen1_basic_gen2_digest(self) -> None:
        self.shellies.password = "secret-pw"
        with self.assertRaisesRegex(ValueError, "wants a password"):
            await self._box(SwitchShelly).run(PLUG, "on")
        self.password.write("secret-pw")
        await self._box(SwitchShelly).run(PLUG, "on")
        await self._box(SwitchShelly).run(GEN1, "on")
        self.assertEqual(2, len(self.shellies.calls))
        self.password.write("wrong-pw")
        with self.assertRaises(ValueError) as caught:
            await self._box(SwitchShelly).run(GEN1, "on")
        self.assertIn("said no to the password", str(caught.exception))
        self.assertNotIn("wrong-pw", str(caught.exception))

    async def test_watcher_tells_what_was_switched(self) -> None:
        await self.watcher.look()
        self.assertEqual([], self.changes)
        self.shellies.plug_on = True
        await self.watcher.look()
        self.shellies.down.add(GEN1)
        await self.watcher.look()
        self.assertEqual([(PLUG, "switch:0", True)], self.changes)

    async def test_switched_off_stops_every_box(self) -> None:
        self.connection.configure({"devices": ALL, "enabled": False})
        for kind in (SwitchShelly, SetShellyLight, GetShellyState):
            with self.assertRaisesRegex(NotConnectedError, "switched off"):
                await self._box(kind).run(PLUG)
        self.assertEqual([], self.shellies.calls)
