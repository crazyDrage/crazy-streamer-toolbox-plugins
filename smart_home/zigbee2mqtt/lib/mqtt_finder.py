import asyncio
from collections.abc import Callable
from ipaddress import IPv4Network

AT_ONCE = 64
ANSWER = 1.0
MOST = 1024
PORT = 1883


def _own_networks() -> list[IPv4Network]:
    from streamer_toolbox.core.network.own_networks import own_networks  # the toolbox's Network devices tool
    return own_networks()


class MqttFinder:
    """Searches for an MQTT server (Mosquitto, the one in Home Assistant, ...): this PC first, then every
    address of this PC's own networks, on port 1883. Something that takes a connection there is counted; the
    connection itself says if Zigbee2MQTT is behind it."""

    def __init__(self, networks: Callable[[], list[IPv4Network]] = _own_networks, port: int = PORT,
                 answer: float = ANSWER) -> None:
        self._networks = networks
        self._port = port
        self._answer = answer

    async def search(self) -> list[str]:
        hosts = ["localhost", *(str(host) for network in self._networks() for host in network.hosts())][:MOST]
        gate = asyncio.Semaphore(AT_ONCE)

        async def ask(host: str) -> str:
            async with gate:
                try:
                    _, writer = await asyncio.wait_for(asyncio.open_connection(host, self._port), self._answer)
                except (OSError, asyncio.TimeoutError):
                    return ""
                writer.close()
                return host

        return [host for host in await asyncio.gather(*(ask(host) for host in hosts)) if host]
