import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from streamer_toolbox.core.connections.connection_state import ConnectionState
from streamer_toolbox.core.connections.not_connected_error import NotConnectedError
from streamer_toolbox.core.connections.secret_file import SecretFile

from smart_home.zigbee2mqtt.lib.boxes.switch_device import SwitchDevice
from smart_home.zigbee2mqtt.lib.mqtt_server_book import MqttServerBook
from smart_home.zigbee2mqtt.lib.zigbee_bridges import ZigbeeBridges
from smart_home.zigbee2mqtt.lib.zigbee_connection import ZigbeeConnection
from tests.fakes.fake_mqtt_broker import FakeMqttBroker


class TestZigbeeConnection(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.broker = FakeMqttBroker("me", "pa55word")
        self.broker.retained["zigbee2mqtt/bridge/devices"] = json.dumps(
            [{"friendly_name": "Lamp", "type": "Router"}]).encode()
        await self.broker.start()
        self.folder = tempfile.TemporaryDirectory()
        folder = Path(self.folder.name)
        self.password = SecretFile(folder / "zigbee2mqtt_password.txt", "MQTT password")
        self.password.write("pa55word")
        self.changes: list[tuple] = []

        def password_for(server_id: str) -> SecretFile:
            return self.password if server_id == "main" else SecretFile(folder / f"pw_{server_id}.txt", "MQTT password")

        self.bridges = ZigbeeBridges(password_for, lambda *change: self.changes.append(change))
        self.saved: dict = {}
        self.connection = ZigbeeConnection(self.bridges, MqttServerBook(lambda: dict(self.saved), self.saved.update))

    async def asyncTearDown(self) -> None:
        await self.connection.stop()
        await self.broker.stop()
        self.folder.cleanup()

    def _settings(self, **more: str) -> dict:
        return {"host": "127.0.0.1", "port": str(self.broker.port), "username": "me", **more}

    async def test_connect_finds_the_devices(self) -> None:
        status = await self.connection.test(self._settings())
        self.assertEqual(ConnectionState.CONNECTED, status.state)
        self.assertIn(("Zigbee2MQTT", f"127.0.0.1:{self.broker.port} · works · 1 devices"), status.facts)
        self.assertFalse(any(bridge.connected for bridge in self.bridges.bridges.values()))  # test() only looks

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
        self.assertEqual({"Lamp": "Lamp"}, await box.options["device"]())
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

    async def test_two_mqtt_servers_each_with_its_zigbee2mqtt(self) -> None:
        office = FakeMqttBroker()
        office.retained["z2m/bridge/devices"] = json.dumps([{"friendly_name": "Lamp", "type": "Router"},
                                                            {"friendly_name": "Fan", "type": "EndDevice"}]).encode()
        await office.start()
        try:
            self.connection.configure({**self._settings(), "enabled": True})
            await self.connection.start()
            server = self.connection.add("Office", "127.0.0.1", office.port, base_topic="/z2m/")
            self.assertEqual(("office", "z2m"), (server.id, server.base_topic))
            await self.connection.reload()
            self.assertIn(("Office", f"127.0.0.1:{office.port} · works · 2 devices"), self.connection.status.facts)
            box = next(b for b in self.connection.boxes() if isinstance(b, SwitchDevice))
            self.assertEqual({"Lamp": "Lamp · Zigbee2MQTT", "office:Lamp": "Lamp · Office",
                              "office:Fan": "Fan · Office"}, await box.options["device"]())
            await box.run("office:Fan", "on")
            await box.run("Lamp", "off")
            await asyncio.sleep(0.05)
            self.assertEqual([("z2m/Fan/set", {"state": "ON"})], [(t, p) for t, p in office.published])
            self.assertEqual([("zigbee2mqtt/Lamp/set", {"state": "OFF"})],
                             [(t, p) for t, p in self.broker.published if t.endswith("/set")])
            await self.connection.remove("office")
            self.assertEqual(["main"], list(self.bridges.bridges))
        finally:
            await office.stop()
