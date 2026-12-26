import tempfile
import unittest
from ipaddress import IPv4Network
from pathlib import Path
from typing import Any

from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile

from smart_home.shelly.lib.boxes.get_shelly_state import GetShellyState
from smart_home.shelly.lib.boxes.send_shelly_command import SendShellyCommand
from smart_home.shelly.lib.boxes.set_shelly_light import SetShellyLight
from smart_home.shelly.lib.boxes.switch_shelly import SwitchShelly
from smart_home.shelly.lib.cloud_account_book import CloudAccountBook
from smart_home.shelly.lib.device_book import DeviceBook
from smart_home.shelly.lib.shelly_api import ShellyApi
from smart_home.shelly.lib.shelly_cloud import ShellyCloud
from smart_home.shelly.lib.shelly_connection import ShellyConnection
from smart_home.shelly.lib.shelly_finder import ShellyFinder
from smart_home.shelly.lib.shelly_keys import ShellyKeys
from smart_home.shelly.lib.shelly_status import ShellyStatus
from smart_home.shelly.lib.shelly_watcher import ShellyWatcher
from smart_home.shelly.lib.shelly_device import ShellyDevice
from tests.fakes.fake_shellies import GEN1, MACS, PLUG, RGBW, FakeShellies
from tests.fakes.fake_shelly_cloud import CLOUD_ID, KEY, SERVER, FakeShellyCloud
from tests.fakes.fake_shelly_line import FakeShellyLine

ALL = f"{GEN1}, {PLUG}; {RGBW}"
BY_MAC = {address: mac.lower() for address, mac in MACS.items()}  # each Shelly's key: its MAC


class TestShelly(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        folder = Path(self.folder.name)
        self.keys = ShellyKeys(lambda name, label, hint: SecretFile(folder / f"shelly_{name}.txt", label))
        self.password, self.key = self.keys.shared, self.keys.cloud("main")
        self.shellies, self.cloud = FakeShellies(), FakeShellyCloud()
        self.slept: list[float] = []

        async def sleep(seconds: float) -> None:
            self.slept.append(seconds)

        self.api = ShellyApi(self.keys, self.shellies.transport)
        self.saved: dict[str, Any] = {}
        self.book = DeviceBook(lambda: dict(self.saved), self.saved.update)
        self.changes: list[tuple[str, str, bool]] = []
        self.pushes: list[tuple[str, str]] = []
        self.watcher = ShellyWatcher(self.api, lambda key, channel, part:
                                     self.changes.append((key, channel, part["on"])))
        FakeShellyLine.made = []
        self.connection = ShellyConnection(
            self.api, self.book, CloudAccountBook(lambda: dict(self.saved), self.saved.update), self.watcher,
            ShellyFinder(self.api, lambda: [IPv4Network("10.0.0.0/29")]),
            lambda key, event: self.pushes.append((key, event["event"])), FakeShellyLine,
            make_cloud=lambda key: ShellyCloud(key, self.cloud.transport, lambda: 0.0, sleep))
        self.connection.configure({"devices": ALL, "username": "admin", "every": "5", "enabled": True,
                                   "cloud_server": SERVER})
        await self.connection.start()

    async def asyncTearDown(self) -> None:
        await self.connection.stop()
        await self.api.close()
        self.folder.cleanup()

    def _box(self, kind: type):
        return next(box for box in self.connection.boxes() if isinstance(box, kind))

    # --- the list of Shellys ---

    async def test_the_old_address_field_becomes_the_list_with_the_shellys_names(self) -> None:
        self.assertTrue(self.connection.status.ok)
        self.assertEqual({BY_MAC[GEN1]: f"Lamp ({GEN1})", BY_MAC[PLUG]: f"Desk plug ({PLUG})",
                          BY_MAC[RGBW]: f"SNDC-0D4P10WW 7B01 ({RGBW})"},
                         await self._box(SwitchShelly).options["device"]())
        self.assertEqual("shellyplusplugs-aa", self.book.get(PLUG).id)
        self.assertIn(("Lamp", f"SHSW-PM · {GEN1} · A4:CF:12:F4:5B:01 · answers"), self.connection.status.facts)

    async def test_a_name_of_his_own_stays_and_can_go_onto_the_shelly(self) -> None:
        await self.connection.rename(PLUG, "Fan")
        await self.connection.start()
        self.assertEqual("Fan", self.book.get(PLUG).name)
        self.assertEqual("Fan", self.api.device("fan").name)
        await self.connection.rename(PLUG, "Fan", on_device=True)
        await self.connection.rename(GEN1, "Ceiling", on_device=True)
        self.assertEqual([(PLUG, "Sys.SetConfig", {"config": {"device": {"name": "Fan"}}}),
                          (GEN1, "/settings", {"name": "Ceiling"})], self.shellies.calls)
        with self.assertRaisesRegex(ValueError, "can't be empty"):
            await self.connection.rename(PLUG, " ")

    async def test_each_shelly_is_known_by_its_mac(self) -> None:
        plug = self.book.get(PLUG)
        self.assertEqual(("c82e180a7b00", "C8:2E:18:0A:7B:00"), (plug.key, plug.mac_text))
        self.assertEqual(plug, self.api.device(PLUG))  # flows that name its address still find it
        self.assertEqual(plug, self.api.device("C8:2E:18:0A:7B:00"))
        self.assertEqual("48f6eedc8ce0", ShellyDevice.clean_mac("shellypstripg4-48f6eedc8ce0"))
        self.assertEqual("", ShellyDevice.clean_mac("shellyplusplugs-aa"))

    async def test_a_shelly_with_a_new_address_is_found_again_by_its_mac(self) -> None:
        await self.connection.rename(PLUG, "Fan")
        self.shellies.down.add(PLUG)
        self.shellies.moved["10.0.0.5"] = PLUG  # the router gave it another address
        await self.connection.start()
        fan = self.book.get(BY_MAC[PLUG])
        self.assertEqual(("Fan", "10.0.0.5", (PLUG,)), (fan.name, fan.address, fan.was))
        self.assertTrue(self.connection.status.ok)
        self.assertIn("moved here from 10.0.0.2", dict(self.connection.status.facts)["Fan"])
        self.assertIn("10.0.0.5", {line.address for line in FakeShellyLine.made})  # its live line follows it
        await self._box(SwitchShelly).run(PLUG, "on")  # a flow with its old address still works
        self.assertEqual((PLUG, "Switch.Set"), self.shellies.calls[-1][:2])
        self.assertEqual(3, len(self.book.devices()))

    async def test_another_shelly_at_its_address_is_not_taken_for_it(self) -> None:
        self.shellies.moved[PLUG] = RGBW  # the RGBW answers at the plug's old address
        status = await self.connection.test({})
        self.assertIn(f"another Shelly (C8:2E:18:0A:7B:01) answers at {PLUG}", status.detail)
        self.assertEqual("Desk plug", self.book.get(BY_MAC[PLUG]).name)

    async def test_a_search_moves_shellys_on_the_list(self) -> None:
        self.shellies.down.add(GEN1)
        self.shellies.moved["10.0.0.6"] = GEN1
        found = await self.connection.finder.search()
        moved = await self.connection.found(found)
        self.assertEqual([("Lamp", "10.0.0.6")], [(device.name, device.address) for device in moved])
        self.assertEqual("10.0.0.6", self.api.devices[BY_MAC[GEN1]].address)

    async def test_add_and_remove(self) -> None:
        await self.connection.remove(RGBW)
        self.assertEqual([BY_MAC[GEN1], BY_MAC[PLUG]], [device.key for device in self.book.devices()])
        await self.connection.add_address(f"http://{RGBW}/")
        self.assertIn(BY_MAC[RGBW], self.api.devices)
        with self.assertRaisesRegex(NotConnectedError, "No Shelly answers at 10.0.0.9"):
            await self.connection.add_address("10.0.0.9")

    async def test_search_finds_every_shelly_in_the_network(self) -> None:
        found = await self.connection.finder.search()
        self.assertEqual([GEN1, PLUG, RGBW], [device.address for device in found])

    async def test_one_away_still_connects_and_says_which(self) -> None:
        self.shellies.down.add(RGBW)
        status = await self.connection.test({"every": "2"})
        self.assertTrue(status.ok)
        self.assertIn(f"No Shelly answers at {RGBW}", status.detail)
        self.shellies.down |= {GEN1, PLUG}
        self.assertEqual(ConnectionState.ERROR, (await self.connection.test({})).state)

    async def test_none_yet_and_a_bad_refresh(self) -> None:
        with self.assertRaisesRegex(ValueError, "must be a number"):
            await self.connection.edit(BY_MAC[PLUG], "Fan", every="x")
        with self.assertRaisesRegex(ValueError, "between 0 and 3600"):
            await self.connection.edit(BY_MAC[PLUG], "Fan", every="9999")
        for device in self.book.devices():
            self.book.remove(device.key)
        self.assertIn("No Shelly yet", (await self.connection.test({})).detail)

    async def test_addresses_typed_any_way(self) -> None:
        self.assertEqual(["10.0.0.1", "10.0.0.2"],
                         ShellyConnection.addresses("http://10.0.0.1/, 10.0.0.2 10.0.0.1"))

    # --- the boxes ---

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

    async def test_switch_back_by_the_shellys_own_timer(self) -> None:
        box = self._box(SwitchShelly)
        await box.run(PLUG, "toggle", back_after="5")
        await box.run(GEN1, "on", back_after="2.5")
        self.assertEqual([(PLUG, "Switch.Set", {"id": 0, "on": True, "toggle_after": 5.0}),
                          (GEN1, "/relay/0", {"turn": "on", "timer": "2.5"})], self.shellies.calls)
        with self.assertRaisesRegex(ValueError, "Switch back after must be between"):
            await box.run(PLUG, "on", back_after="0")

    async def test_set_light(self) -> None:
        box = self._box(SetShellyLight)
        await box.run(RGBW, brightness="40", color="#FF8800", seconds="1.5")
        self.assertEqual([(RGBW, "RGBW.Set", {"id": 0, "on": True, "brightness": 40, "rgb": [255, 136, 0],
                                              "transition_duration": 1.5})], self.shellies.calls)
        with self.assertRaisesRegex(ValueError, "no white temperature"):
            await box.run(RGBW, kelvin="2700")
        with self.assertRaisesRegex(ValueError, "it has nothing of that kind"):
            await box.run(PLUG, brightness="10")

    async def test_set_light_gen1_and_cloud_fields(self) -> None:
        self.assertEqual({"turn": "on", "mode": "color", "red": 0, "green": 255, "blue": 0, "gain": 50,
                          "transition": 500}, SetShellyLight._gen1(50, [0, 255, 0], None, 0.5))
        self.assertEqual({"turn": "on", "brightness": 20, "temp": 3000}, SetShellyLight._gen1(20, None, 3000, None))
        self.assertEqual({"on": True, "mode": "white", "temperature": 2700, "brightness": 10},
                         SetShellyLight._cloud(10, None, 2000))

    async def test_get_state_with_energy(self) -> None:
        box = self._box(GetShellyState)
        plug = await box.run(PLUG)
        self.assertEqual((False, 12.5, 1.5, 230.5, 31.2, "Desk plug"),
                         (plug["on"], plug["power"], plug["energy"], plug["voltage"], plug["temperature"],
                          plug["name"]))
        lamp = await box.run(GEN1)
        self.assertEqual((True, 7.5, 2.0, 40.1, 0.0), (lamp["on"], lamp["power"], lamp["energy"],
                                                       lamp["temperature"], lamp["brightness"]))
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

    async def test_a_shelly_with_its_own_password(self) -> None:
        self.password.write("shared-pw")
        self.shellies.password = "shared-pw"
        self.shellies.passwords[GEN1] = "lamp-pw"
        with self.assertRaisesRegex(ValueError, "said no to the password"):
            await self._box(SwitchShelly).run(GEN1, "on")
        await self.connection.set_password(BY_MAC[GEN1], "lamp-pw")
        self.assertTrue(self.connection.has_own_password(BY_MAC[GEN1]))
        self.assertFalse(self.connection.has_own_password(BY_MAC[PLUG]))
        await self._box(SwitchShelly).run(GEN1, "on")
        await self._box(SwitchShelly).run(PLUG, "on")  # still the shared one
        self.assertEqual(2, len(self.shellies.calls))
        self.assertIn("answers", dict(self.connection.status.facts)["Lamp"])
        await self.connection.set_password(BY_MAC[GEN1], "")
        self.assertFalse(self.connection.has_own_password(BY_MAC[GEN1]))

    async def test_old_settings_go_onto_each_shelly_once(self) -> None:
        self.assertEqual({5.0}, {device.every for device in self.book.devices()})  # 0.2's Look for changes every
        self.assertEqual({"admin"}, {device.username for device in self.book.devices()})
        self.assertEqual([], self.connection.fields())
        await self.connection.edit(BY_MAC[GEN1], "Lamp", every="1")
        await self.connection.start()  # not again
        self.assertEqual(1.0, self.book.get(GEN1).every)

    async def test_a_shared_password_from_0_2_becomes_each_ones_own(self) -> None:
        self.saved.pop("moved_settings")
        self.password.write("old-pw")
        await self.connection.start()
        self.assertEqual("", self.password.read_or_empty())
        self.assertEqual("old-pw", self.keys.device(BY_MAC[PLUG]).read_or_empty())
        self.assertTrue(all(self.connection.has_own_password(d.key) for d in self.book.devices()))

    async def test_the_edit_window_saves_name_login_and_refresh(self) -> None:
        self.shellies.passwords[GEN1], self.shellies.gen1_user = "lamp-pw", "boss"
        await self.connection.edit(BY_MAC[GEN1], "Ceiling", "boss", "lamp-pw", "3.5", on_device=True)
        lamp = self.book.get(GEN1)
        self.assertEqual(("Ceiling", "boss", 3.5), (lamp.name, lamp.username, lamp.every))
        self.assertEqual("lamp-pw", self.keys.device(lamp.key).read_or_empty())
        self.assertEqual((GEN1, "/settings", {"name": "Ceiling"}), self.shellies.calls[-1])
        await self.connection.edit(BY_MAC[GEN1], "Ceiling", "boss", None, 3.5)  # None: the password stays
        self.assertTrue(self.connection.has_own_password(lamp.key))
        await self.connection.edit(BY_MAC[GEN1], "Ceiling", "boss", "", 3.5)
        self.assertFalse(self.connection.has_own_password(lamp.key))
        with self.assertRaisesRegex(ValueError, "can't be empty"):
            await self.connection.edit(BY_MAC[GEN1], " ")

    async def test_add_by_address_with_its_login(self) -> None:
        await self.connection.remove(BY_MAC[GEN1])
        self.shellies.passwords[GEN1] = "lamp-pw"
        added = await self.connection.add_address(GEN1, "admin", "lamp-pw")
        self.assertEqual("Lamp", added.name)  # its /settings answered with the login
        self.assertEqual("lamp-pw", self.keys.device(added.key).read_or_empty())
        self.assertEqual([], [f for f in Path(self.folder.name).iterdir() if "new_" in f.name and f.read_text()])

    async def test_switched_off_stops_every_box(self) -> None:
        self.connection.configure({"enabled": False})
        for kind in (SwitchShelly, SetShellyLight, GetShellyState):
            with self.assertRaisesRegex(NotConnectedError, "switched off"):
                await self._box(kind).run(PLUG)
        self.assertEqual([], self.shellies.calls)

    # --- live lines and changes ---

    async def test_newer_shellys_get_a_live_line_that_tells_changes_and_pushes(self) -> None:
        lines = {line.address: line for line in FakeShellyLine.made}
        self.assertEqual({PLUG, RGBW}, set(lines))
        self.assertTrue(lines[PLUG].started)
        lines[PLUG].come({"switch:0": {"id": 0, "output": False}, "input:0": {"id": 0, "state": None}})
        self.assertIn(("Desk plug", f"SNPL-00112EU · {PLUG} · C8:2E:18:0A:7B:00 · live"), self.connection.status.facts)
        lines[PLUG].status({"switch:0": {"output": True, "source": "button"}})
        lines[PLUG].event({"component": "input:0", "id": 0, "event": "double_push"})
        lines[PLUG].event({"component": "sys", "event": "config_changed"})
        self.assertEqual([(BY_MAC[PLUG], "switch:0", True)], self.changes)
        self.assertEqual([(BY_MAC[PLUG], "double_push")], self.pushes)
        self.assertTrue((await self._box(GetShellyState).run(PLUG))["on"])  # from the line, not asked
        lines[PLUG].lose("cable")
        self.assertNotIn(BY_MAC[PLUG], self.api.live)
        self.assertIn("live line lost: cable", dict(self.connection.status.facts)["Desk plug"])
        await self.connection.stop()
        self.assertTrue(all(line.stopped for line in lines.values()))

    async def test_the_others_are_looked_at(self) -> None:
        await self.watcher.look(everyone=True)
        self.assertEqual([], self.changes)
        self.shellies.plug_on = True
        await self.watcher.look(everyone=True)
        self.shellies.down.add(GEN1)
        await self.watcher.look(everyone=True)
        self.assertEqual([(BY_MAC[PLUG], "switch:0", True)], self.changes)

    async def test_pushes_seen_by_a_look_gen1_wall_switch_button_and_a_plugs_own_button(self) -> None:
        pushes: list[tuple[str, str, str]] = []
        watcher = ShellyWatcher(self.api, lambda *change: None,
                                pressed=lambda key, event: pushes.append((key, event["component"], event["event"])))

        def gen1(state: int, count: int = 0, event: str = "") -> dict:
            return ShellyStatus.channels(1, {"relays": [{"ison": True, "source": "input"}],
                                             "inputs": [{"input": state, "event": event, "event_cnt": count}]})

        watcher.seen("lamp", gen1(1))
        watcher.seen("lamp", gen1(0))  # his wall switch (edge) flipped
        watcher.seen("lamp", gen1(1))
        watcher.seen("lamp", gen1(1, 4, "S"))  # a button (momentary): the count went up
        watcher.seen("lamp", gen1(1, 5, "L"))
        watcher.seen("lamp", gen1(1, 5, "L"))  # nothing new
        plug = {"switch:0": {"id": 0, "output": False, "source": "init"}}
        watcher.seen("plug", ShellyStatus.channels(2, plug))
        watcher.seen("plug", ShellyStatus.channels(2, {"switch:0": {"id": 0, "output": True, "source": "button"}}))
        watcher.seen("plug", ShellyStatus.channels(2, {"switch:0": {"id": 0, "output": False, "source": "http"}}))
        self.assertEqual([("lamp", "input:0", "switched_off"), ("lamp", "input:0", "switched_on"),
                          ("lamp", "input:0", "single_push"), ("lamp", "input:0", "long_push"),
                          ("plug", "switch:0", "button")], pushes)

    # --- Shelly Cloud ---

    async def test_cloud_lists_switches_and_reads(self) -> None:
        self.key.write(KEY)
        found = await self.connection.cloud_devices("main")
        self.assertEqual([(f"cloud:{CLOUD_ID}", 1, "SHSW-PM")], [(d.key, d.gen, d.model) for d in found])
        await self.connection.add(found[0])
        self.assertIn(("SHSW-PM", "SHSW-PM · Shelly Cloud · Shelly Cloud"), self.connection.status.facts)
        await self._box(SwitchShelly).run(f"cloud:{CLOUD_ID}", "toggle", back_after="3")
        self.assertEqual([("/v2/devices/api/set/switch", {"id": CLOUD_ID, "channel": 0, "on": False,
                                                          "toggle_after": 3.0})], self.cloud.calls)
        self.assertEqual(3.0, (await self._box(GetShellyState).run(f"cloud:{CLOUD_ID}"))["power"])
        self.assertTrue(self.slept, "calls to Shelly Cloud wait for each other: one a second")
        with self.assertRaisesRegex(ValueError, "only switch and light"):
            await self._box(SendShellyCommand).run(f"cloud:{CLOUD_ID}", "Switch.Set")
        self.cloud.offline = True
        with self.assertRaisesRegex(NotConnectedError, "offline in Shelly Cloud"):
            await self._box(GetShellyState).run(f"cloud:{CLOUD_ID}")

    async def test_cloud_without_key_or_with_a_wrong_one(self) -> None:
        with self.assertRaisesRegex(ValueError, "No Shelly Cloud key yet"):
            await self.connection.cloud_devices("main")
        self.key.write("old-key")
        with self.assertRaisesRegex(ValueError, "said no to the key"):
            await self.connection.cloud_devices("main")

    async def test_several_cloud_accounts_each_with_its_key(self) -> None:
        self.key.write(KEY)
        self.cloud.more["shelly-2-us.shelly.cloud"] = ("office-key", "aa00bb11cc22")
        office = self.connection.add_account("Office", "https://shelly-2-us.shelly.cloud/")
        self.assertEqual(("office", "shelly-2-us.shelly.cloud"), (office.id, office.server))
        self.keys.cloud("office").write("office-key")
        found = await self.connection.cloud_devices("office")
        self.assertEqual([("cloud:aa00bb11cc22", "office")], [(d.key, d.account) for d in found])
        await self.connection.add(found[0])
        await self.connection.add((await self.connection.cloud_devices("main"))[0])
        self.assertIn(("SHSW-PM", "SHSW-PM · Office · Shelly Cloud"), self.connection.status.facts)
        self.assertIn(("SHSW-PM", "SHSW-PM · Shelly Cloud · Shelly Cloud"), self.connection.status.facts)
        await self._box(SwitchShelly).run("cloud:aa00bb11cc22", "on")
        await self._box(SwitchShelly).run(f"cloud:{CLOUD_ID}", "off")
        self.assertEqual([("aa00bb11cc22", True), (CLOUD_ID, False)],
                         [(body["id"], body["on"]) for _, body in self.cloud.calls])
        await self.connection.remove_account("office")
        self.assertEqual("", self.keys.cloud("office").read_or_empty())
        with self.assertRaisesRegex(ValueError, "isn't on the list any more"):
            await self._box(SwitchShelly).run("cloud:aa00bb11cc22", "on")
