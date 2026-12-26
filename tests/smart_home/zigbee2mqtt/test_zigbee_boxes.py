import asyncio
import unittest

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

from smart_home.zigbee2mqtt.lib.boxes.get_device_state import GetDeviceState
from smart_home.zigbee2mqtt.lib.boxes.send_to_device import SendToDevice
from smart_home.zigbee2mqtt.lib.boxes.set_light import SetLight
from smart_home.zigbee2mqtt.lib.boxes.switch_device import SwitchDevice
from smart_home.zigbee2mqtt.lib.zigbee_bridge import ZigbeeBridge
from smart_home.zigbee2mqtt.lib.zigbee_bridges import ZigbeeBridges
from tests.fakes.fake_mqtt_broker import FakeMqttBroker


class TestZigbeeBoxes(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.broker = FakeMqttBroker()
        await self.broker.start()
        self.bridge = ZigbeeBridge(lambda device, data: None)
        await self.bridge.start("127.0.0.1", self.broker.port, "", "", "zigbee2mqtt", 0.1)
        self.bridges = ZigbeeBridges(lambda server_id: None, lambda *change: None)
        self.bridges.bridges, self.bridges.names = {"main": self.bridge}, {"main": "Home"}
        self.off = False

    async def asyncTearDown(self) -> None:
        await self.bridge.stop()
        await self.broker.stop()

    def _need_on(self) -> None:
        if self.off:
            raise NotConnectedError("off")

    async def _sent(self) -> list:
        await asyncio.sleep(0.05)
        return self.broker.published

    async def test_switch(self) -> None:
        await SwitchDevice(self.bridges, self._need_on).run("Lamp", "off")
        self.assertEqual([("zigbee2mqtt/Lamp/set", {"state": "OFF"})], await self._sent())
        with self.assertRaisesRegex(ValueError, "on, off or toggle"):
            await SwitchDevice(self.bridges, self._need_on).run("Lamp", "blink")

    async def test_set_light_sends_only_what_is_filled_in(self) -> None:
        box = SetLight(self.bridges, self._need_on)
        await box.run("Lamp", brightness="50", color="#ff880080", kelvin="", seconds="1,5")
        await box.run("Lamp", kelvin="2500")
        self.assertEqual([("zigbee2mqtt/Lamp/set", {"state": "ON", "brightness": 127, "color": {"hex": "#FF8800"},
                                                     "transition": 1.5}),
                          ("zigbee2mqtt/Lamp/set", {"state": "ON", "color_temp": 400})], await self._sent())

    async def test_set_light_says_what_is_wrong(self) -> None:
        box = SetLight(self.bridges, self._need_on)
        with self.assertRaisesRegex(ValueError, "Brightness must be between 0 and 100"):
            await box.run("Lamp", brightness="150")
        with self.assertRaisesRegex(ValueError, "colour"):
            await box.run("Lamp", color="red")
        with self.assertRaisesRegex(ValueError, "Pick a device"):
            await box.run("", brightness="10")

    async def test_send_takes_text_or_an_object(self) -> None:
        box = SendToDevice(self.bridges, self._need_on)
        await box.run("Lamp", '{"effect": "blink"}')
        await box.run("Lamp", {"state": "ON"})
        self.assertEqual([("zigbee2mqtt/Lamp/set", {"effect": "blink"}), ("zigbee2mqtt/Lamp/set", {"state": "ON"})],
                         await self._sent())
        with self.assertRaisesRegex(ValueError, "object"):
            await box.run("Lamp", "[1]")
        self.assertTrue(SendToDevice.flow_only)

    async def test_get_state(self) -> None:
        self.broker.device_answers["Lamp"] = {"state": "ON", "brightness": 254, "linkquality": 80}
        result = await GetDeviceState(self.bridges, self._need_on).run("Lamp")
        self.assertEqual({"state": "ON", "on": True, "brightness": 100,
                          "data": {"state": "ON", "brightness": 254, "linkquality": 80}}, result)

    async def test_a_switched_off_connection_stops_every_box(self) -> None:
        self.off = True
        for box in (SwitchDevice, SetLight, GetDeviceState, SendToDevice):
            with self.assertRaises(NotConnectedError):
                await box(self.bridges, self._need_on).run("Lamp")
        self.assertEqual([], await self._sent())
