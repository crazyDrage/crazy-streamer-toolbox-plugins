import asyncio
import json
import unittest

from smart_home.zigbee2mqtt.lib.zigbee_bridge import ZigbeeBridge
from tests.fakes.fake_mqtt_broker import FakeMqttBroker

DEVICES = [{"friendly_name": "Coordinator", "type": "Coordinator"},
           {"friendly_name": "Desk lamp", "type": "Router"}, {"friendly_name": "room/button", "type": "EndDevice"}]


class TestZigbeeBridge(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.broker = FakeMqttBroker()
        await self.broker.start()
        self.changed: list[tuple[str, dict]] = []
        self.bridge = ZigbeeBridge(lambda device, data: self.changed.append((device, data)))

    async def asyncTearDown(self) -> None:
        await self.bridge.stop()
        await self.broker.stop()

    async def _start(self, wait: float = 1.0) -> bool:
        return await self.bridge.start("127.0.0.1", self.broker.port, "", "", "zigbee2mqtt", wait)

    async def test_lists_the_devices_without_the_coordinator(self) -> None:
        self.broker.retained["zigbee2mqtt/bridge/devices"] = json.dumps(DEVICES).encode()
        self.assertTrue(await self._start())
        self.assertEqual(["Desk lamp", "room/button"], await self.bridge.device_names())

    async def test_without_zigbee2mqtt_it_still_connects(self) -> None:
        self.assertFalse(await self._start(0.2))
        self.assertTrue(self.bridge.connected)

    async def test_sends_to_the_set_topic(self) -> None:
        await self._start(0.1)
        await self.bridge.send("Desk lamp", {"state": "ON"})
        await asyncio.sleep(0.05)
        self.assertEqual([("zigbee2mqtt/Desk lamp/set", {"state": "ON"})], self.broker.published)

    async def test_hears_devices_but_not_its_own_requests(self) -> None:
        await self._start(0.1)
        self.broker.send("zigbee2mqtt/room/button", {"action": "single"})
        self.broker.send("zigbee2mqtt/Desk lamp/set", {"state": "ON"})
        self.broker.send("zigbee2mqtt/Desk lamp/availability", {"state": "online"})
        self.broker.send("zigbee2mqtt/bridge/state", {"state": "online"})
        self.broker.send("other/thing", {"state": "ON"})
        await asyncio.sleep(0.05)
        self.assertEqual([("room/button", {"action": "single"})], self.changed)

    async def test_state_asks_the_device(self) -> None:
        self.broker.device_answers["Desk lamp"] = {"state": "OFF", "brightness": 127}
        await self._start(0.1)
        self.assertEqual({"state": "OFF", "brightness": 127}, await self.bridge.state("Desk lamp"))
        self.assertIn(("zigbee2mqtt/Desk lamp/get", {"state": ""}), self.broker.published)

    async def test_state_falls_back_to_the_last_one(self) -> None:
        await self._start(0.1)
        self.broker.send("zigbee2mqtt/sensor", {"temperature": 21})
        await asyncio.sleep(0.05)
        self.assertEqual({"temperature": 21}, await self.bridge.state("sensor", timeout=0.1))
        with self.assertRaisesRegex(ValueError, "didn't answer"):
            await self.bridge.state("nobody", timeout=0.1)

    async def test_a_lost_server_is_reported(self) -> None:
        lost = []
        self.bridge.on_lost = lambda: lost.append(True)
        await self._start(0.1)
        await self.broker.drop_clients()
        await asyncio.sleep(0.05)
        self.assertEqual([True], lost)
        self.assertFalse(self.bridge.connected)

    async def test_keeps_what_each_device_is(self) -> None:
        devices = [*DEVICES[:1], {"friendly_name": "Desk lamp", "type": "Router", "ieee_address": "0x01",
                                  "supported": True, "definition": {"model": "LED1545G12", "vendor": "IKEA",
                                                                    "description": "TRADFRI bulb"}}]
        self.broker.retained["zigbee2mqtt/bridge/devices"] = json.dumps(devices).encode()
        await self._start()
        self.assertEqual({"model": "LED1545G12", "vendor": "IKEA", "description": "TRADFRI bulb",
                          "ieee_address": "0x01", "supported": True}, self.bridge.details["Desk lamp"])

    async def test_rename_and_pairing_are_requests_to_zigbee2mqtt(self) -> None:
        await self._start(0.1)
        await self.bridge.rename("Desk lamp", " Ceiling ")
        await self.bridge.permit_join(254)
        sent = [(topic, {k: v for k, v in data.items() if k != "transaction"})
                for topic, data in self.broker.published]
        self.assertEqual([("zigbee2mqtt/bridge/request/device/rename", {"from": "Desk lamp", "to": "Ceiling"}),
                          ("zigbee2mqtt/bridge/request/permit_join", {"time": 254})], sent)
        with self.assertRaisesRegex(ValueError, "Zigbee2MQTT said no: friendly_name 'taken' is already in use"):
            await self.bridge.rename("Desk lamp", "taken")
        with self.assertRaisesRegex(ValueError, "can't be empty"):
            await self.bridge.rename("Desk lamp", " ")

    async def test_a_request_without_an_answer_says_so(self) -> None:
        self.broker.bridge_answers = False
        await self._start(0.1)
        with self.assertRaisesRegex(ValueError, "didn't answer permit_join"):
            await self.bridge.request("permit_join", {"time": 0}, timeout=0.2)
