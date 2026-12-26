import tempfile
import unittest
from pathlib import Path

from streamer_toolbox.core.connections.secret_file import SecretFile

from smart_home.shelly.lib.cloud_account_book import CloudAccountBook
from smart_home.shelly.lib.device_book import DeviceBook
from smart_home.shelly.lib.recent_events import RecentEvents
from smart_home.shelly.lib.shelly_api import ShellyApi
from smart_home.shelly.lib.shelly_connection import ShellyConnection
from smart_home.shelly.lib.shelly_finder import ShellyFinder
from smart_home.shelly.lib.shelly_keys import ShellyKeys
from smart_home.shelly.lib.shelly_watcher import ShellyWatcher
from smart_home.shelly.lib.shelly_device import ShellyDevice
from smart_home.shelly.lib.shelly_inbox import ShellyInbox


class TestShellyActions(unittest.TestCase):
    """His 12-26: a gen 1 Shelly calls a web address of the toolbox on its actions (button switched on, long
    pressed, output switched on, ...)."""

    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.heard: list[tuple[str, str]] = []
        self.on = True
        self.inbox = ShellyInbox(SecretFile(Path(self.folder.name) / "key.txt", "key"),
                                 lambda shelly, action: self.heard.append((shelly, action)), lambda: self.on)

    def tearDown(self) -> None:
        self.folder.cleanup()

    def test_each_action_has_its_address_with_the_shellys_mac_and_the_key(self) -> None:
        device = ShellyDevice("10.0.0.2", 1, "Lamp", "SHSW-1", mac="A4:CF:12:F4:5B:01")
        address = self.inbox.address("http://192.168.1.20:8850", device.key, "btn_on")
        key = self.inbox.key()
        self.assertEqual(address, f"http://192.168.1.20:8850/connections/shelly/in/a4cf12f45b01.btn_on?key={key}")
        self.assertEqual(self.inbox.key(), key)  # made once, then kept
        self.assertEqual(self.inbox.refusal(key), "")
        self.assertIn("wrong key", self.inbox.refusal("old"))
        self.on = False
        self.assertIn("switched off", self.inbox.refusal(key))

    def test_a_call_reaches_the_plugin_as_shelly_and_action(self) -> None:
        self.inbox.received("a4cf12f45b01.longpush", "")
        self.inbox.received("a4cf12f45b01.explode", "")  # not an action: nothing
        self.inbox.received("longpush", "")
        self.assertEqual(self.heard, [("a4cf12f45b01", "longpush")])

    def test_the_edit_window_gets_eight_addresses_or_says_why_not(self) -> None:
        device = ShellyDevice("10.0.0.2", 1, "Lamp", "SHSW-1", mac="a4cf12f45b01")

        def connection(network) -> ShellyConnection:
            api = ShellyApi(ShellyKeys(lambda *_: SecretFile(Path(self.folder.name) / "p.txt", "p")))
            return ShellyConnection(api, DeviceBook(dict, lambda values: None),
                                    CloudAccountBook(dict, lambda values: None), ShellyWatcher(api, lambda *_: None),
                                    ShellyFinder(api), inbox=self.inbox, network=network)

        why, addresses = connection(lambda: "http://192.168.1.20:8850").action_addresses(device)
        self.assertEqual((why, len(addresses)), ("", 8))
        self.assertEqual(addresses[0][0], "Button switched ON url")
        self.assertTrue(addresses[6][1].startswith(
            "http://192.168.1.20:8850/connections/shelly/in/a4cf12f45b01.ext_on?key="))
        why, addresses = connection(lambda: "").action_addresses(device)
        self.assertIn("Other devices", why)
        self.assertEqual(addresses, [])
        self.assertIn("newer toolbox", connection(None).action_addresses(device)[0])

    def test_the_same_push_told_by_the_address_and_the_next_look_starts_flows_once(self) -> None:
        now = [0.0]
        recent = RecentEvents(lambda: now[0])
        push = ("a1", "input:0", "single_push")
        self.assertTrue(recent.first(push, "address"))
        now[0] = 1.5
        self.assertFalse(recent.first(push, "look"))  # the look saw the same push
        self.assertTrue(recent.first(push, "address"))  # a second push
        self.assertTrue(recent.first(("a1", "switch:0", True), "look"))
        self.assertTrue(recent.first(("a1", "switch:0", True), "look"))  # on, off, on again: two events
        now[0] = 9.0
        self.assertTrue(recent.first(push, "look"))  # too long ago: its own event


if __name__ == "__main__":
    unittest.main()
