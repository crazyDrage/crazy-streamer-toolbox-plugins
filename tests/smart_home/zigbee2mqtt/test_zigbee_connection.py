import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile

from smart_home.zigbee2mqtt.lib.boxes.switch_device import SwitchDevice
from smart_home.zigbee2mqtt.lib.zigbee_bridge import ZigbeeBridge
from smart_home.zigbee2mqtt.lib.zigbee_connection import ZigbeeConnection
from tests.fakes.fake_mqtt_broker import FakeMqttBroker


class TestZigbeeConnection(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.broker = FakeMqttBroker("me", "pa55word")
        self.broker.retained["zigbee2mqtt/bridge/devices"] = json.dumps(
            [{"friendly_name": "Lamp", "type": "Router"}]).encode()
        await self.broker.start()
        self.folder = tempfile.TemporaryDirectory()
        self.password = SecretFile(Path(self.folder.name) / "zigbee2mqtt_password.txt", "MQTT password")
        self.password.write("pa55word")
        self.bridge = ZigbeeBridge(lambda device, data: None)
        self.connection = ZigbeeConnection(self.bridge, self.password)
        self.bridge.on_lost = self.connection.lost

    async def asyncTearDown(self) -> None:
        await self.connection.stop()
        await self.broker.stop()
        self.folder.cleanup()

    def _settings(self, **more: str) -> dict:
        return {"host": "127.0.0.1", "port": str(self.broker.port), "username": "me", **more}

    async def test_connect_finds_the_devices(self) -> None:
        status = await self.connection.test(self._settings())
        self.assertEqual(ConnectionState.CONNECTED, status.state)
        self.assertIn(("Devices", "1"), status.facts)
        self.assertFalse(self.bridge.connected)  # test() only looks

    async def test_says_when_zigbee2mqtt_is_not_there(self) -> None:
        status = await self.connection.test(self._settings(base_topic="other"))
        self.assertEqual(ConnectionState.CONNECTED, status.state)
        self.assertIn("didn't answer under 'other'", status.detail)

    async def test_a_wrong_password_is_an_error_without_the_password(self) -> None:
        self.password.write("wrong-one")
        status = await self.connection.test(self._settings())
        self.assertEqual(ConnectionState.ERROR, status.state)
        self.assertIn("wrong user name or password", status.detail)
        self.assertNotIn("wrong-one", status.detail)

    async def test_bad_port(self) -> None:
        status = await self.connection.test(self._settings(port="abc"))
        self.assertIn("port must be a number", status.detail)

    async def test_boxes_work_once_started_and_stop_when_switched_off(self) -> None:
        self.connection.configure({**self._settings(), "enabled": True})
        await self.connection.start()
        self.assertTrue(self.connection.status.ok)
        box = next(b for b in self.connection.boxes() if isinstance(b, SwitchDevice))
        self.assertEqual(["Lamp"], await box.options["device"]())
        await box.run("Lamp", "on")
        self.connection.configure({**self._settings(), "enabled": False})
        with self.assertRaisesRegex(NotConnectedError, "switched off"):
            await box.run("Lamp", "on")

    async def test_a_lost_server_makes_it_try_again(self) -> None:
        self.connection.configure({**self._settings(), "enabled": True})
        await self.connection.start()
        await self.broker.drop_clients()
        await asyncio.sleep(0.05)
        self.assertEqual(ConnectionState.ERROR, self.connection.status.state)
        await self.connection.keep_alive()
        self.assertTrue(self.connection.status.ok)
