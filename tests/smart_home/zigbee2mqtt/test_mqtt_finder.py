import asyncio
import unittest
from ipaddress import IPv4Network

from smart_home.zigbee2mqtt.lib.mqtt_finder import MqttFinder


class TestMqttFinder(unittest.IsolatedAsyncioTestCase):
    async def test_finds_a_server_on_this_pc_and_in_the_network(self) -> None:
        server = await asyncio.start_server(lambda reader, writer: writer.close(), "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            finder = MqttFinder(lambda: [IPv4Network("127.0.0.0/30")], port=port, answer=0.5)
            found = await finder.search()
        finally:
            server.close()
            await server.wait_closed()
        self.assertIn("127.0.0.1", found)
        self.assertNotIn("127.0.0.2", found)
