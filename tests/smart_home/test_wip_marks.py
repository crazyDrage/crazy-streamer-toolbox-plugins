import tempfile
import unittest
from pathlib import Path

from streamer_toolbox.core.connections.secret_file import SecretFile

from smart_home.home_assistant.lib.entity_changed import EntityChanged
from smart_home.home_assistant.lib.home_assistant_connection import HomeAssistantConnection
from smart_home.home_assistant.lib.home_assistant_servers import HomeAssistantServers
from smart_home.home_assistant.lib.server_book import ServerBook
from smart_home.shelly.lib.cloud_account_book import CloudAccountBook
from smart_home.shelly.lib.device_book import DeviceBook
from smart_home.shelly.lib.shelly_api import ShellyApi
from smart_home.shelly.lib.shelly_changed import ShellyChanged
from smart_home.shelly.lib.shelly_connection import ShellyConnection
from smart_home.shelly.lib.shelly_finder import ShellyFinder
from smart_home.shelly.lib.shelly_keys import ShellyKeys
from smart_home.shelly.lib.shelly_pressed import ShellyPressed
from smart_home.shelly.lib.shelly_watcher import ShellyWatcher
from smart_home.zigbee2mqtt.lib.device_changed import DeviceChanged
from smart_home.zigbee2mqtt.lib.mqtt_server_book import MqttServerBook
from smart_home.zigbee2mqtt.lib.zigbee_bridges import ZigbeeBridges
from smart_home.zigbee2mqtt.lib.zigbee_connection import ZigbeeConnection


class TestWipMarks(unittest.TestCase):
    """His 12-26: none of the plugins is tried with a real device yet, so every box and trigger says WIP."""

    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.secret = SecretFile(Path(self.folder.name) / "secret.txt", "secret")

    def tearDown(self) -> None:
        self.folder.cleanup()

    def _shelly(self) -> ShellyConnection:
        api = ShellyApi(ShellyKeys(lambda *_: self.secret))
        return ShellyConnection(api, DeviceBook(dict, lambda values: None), CloudAccountBook(dict, lambda values: None),
                                ShellyWatcher(api, lambda *_: None), ShellyFinder(api))

    def test_every_box_and_trigger_says_wip(self) -> None:
        connections = [self._shelly(),
                       HomeAssistantConnection(HomeAssistantServers(lambda _: self.secret),
                                               ServerBook(dict, lambda values: None)),
                       ZigbeeConnection(ZigbeeBridges(lambda _: self.secret, lambda *_: None),
                                        MqttServerBook(dict, lambda values: None))]
        boxes = [box for connection in connections for box in connection.boxes()]
        self.assertEqual(12, len(boxes))
        for box in boxes:
            self.assertTrue(box.label.endswith(" (WIP)"), box.label)
            self.assertTrue(box.help.startswith("WIP, not tried with a real "), box.help)
        for trigger in (ShellyChanged, ShellyPressed, DeviceChanged, EntityChanged):
            self.assertTrue(trigger.title.endswith(" (WIP)"), trigger.title)
            self.assertTrue(trigger.description.startswith("WIP"), trigger.description)

    def test_a_second_box_list_is_not_marked_twice(self) -> None:
        connection = self._shelly()
        connection.boxes()
        self.assertEqual(["Switch (WIP)", "Set light (WIP)", "Get state (WIP)", "Send command (WIP)"],
                         [box.label for box in connection.boxes()])
