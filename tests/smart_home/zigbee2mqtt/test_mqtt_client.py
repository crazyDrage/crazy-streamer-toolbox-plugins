import asyncio
import json
import unittest

from smart_home.zigbee2mqtt.lib.mqtt_client import MqttClient
from tests.fakes.fake_mqtt_broker import FakeMqttBroker


class TestMqttClient(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.broker = FakeMqttBroker("me", "secret")
        await self.broker.start()
        self.heard: list[tuple[str, bytes]] = []
        self.lost = 0
        self.client = MqttClient(lambda topic, payload: self.heard.append((topic, payload)), self._lost)

    async def asyncTearDown(self) -> None:
        await self.client.close()
        await self.broker.stop()

    def _lost(self) -> None:
        self.lost += 1

    async def test_publishes_after_a_login(self) -> None:
        await self.client.connect("127.0.0.1", self.broker.port, "me", "secret")
        await self.client.publish("a/b", json.dumps({"x": 1}))
        await asyncio.sleep(0.05)
        self.assertEqual([("a/b", {"x": 1})], self.broker.published)
        self.assertEqual([("me", "secret")], self.broker.logins)

    async def test_a_wrong_password_says_so(self) -> None:
        with self.assertRaisesRegex(ConnectionError, "wrong user name or password"):
            await self.client.connect("127.0.0.1", self.broker.port, "me", "nope")
        self.assertFalse(self.client.connected)

    async def test_no_server_says_where(self) -> None:
        port = self.broker.port
        await self.broker.stop()
        with self.assertRaisesRegex(ConnectionError, f"127.0.0.1:{port}"):
            await self.client.connect("127.0.0.1", port, timeout=1)
        await self.broker.start()

    async def test_hears_what_it_subscribed_to(self) -> None:
        self.broker.retained["z/bridge/devices"] = b"[]"
        await self.client.connect("127.0.0.1", self.broker.port, "me", "secret")
        await self.client.subscribe("z/#")
        self.broker.send("z/lamp", {"state": "ON"})
        await asyncio.sleep(0.05)
        self.assertEqual([("z/bridge/devices", b"[]"), ("z/lamp", b'{"state": "ON"}')], self.heard)

    async def test_says_once_when_the_server_goes_away(self) -> None:
        await self.client.connect("127.0.0.1", self.broker.port, "me", "secret")
        await self.broker.drop_clients()
        await asyncio.sleep(0.05)
        self.assertEqual(1, self.lost)
        self.assertFalse(self.client.connected)
        with self.assertRaises(ConnectionError):
            await self.client.publish("a", "{}")

    async def test_close_is_not_a_loss(self) -> None:
        await self.client.connect("127.0.0.1", self.broker.port, "me", "secret")
        await self.client.close()
        await asyncio.sleep(0.05)
        self.assertEqual(0, self.lost)
