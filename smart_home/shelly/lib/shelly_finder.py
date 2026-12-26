import asyncio
from collections.abc import Callable
from ipaddress import IPv4Network

from streamer_toolbox.core.connections.not_connected_error import NotConnectedError

from .shelly_api import ShellyApi
from .shelly_device import ShellyDevice

AT_ONCE = 64     # addresses asked at the same time
ANSWER = 1.5     # seconds an address gets to answer
MOST = 1024      # addresses searched at most


def _own_networks() -> list[IPv4Network]:
    from streamer_toolbox.core.network.own_networks import own_networks  # the toolbox's Network devices tool
    return own_networks()


class ShellyFinder:
    """Searches the home network for Shellys: every address of this PC's own networks is asked for /shelly,
    which every Shelly (gen 1 and newer) answers without a login. Only when he presses Search; a /24 network
    takes a few seconds."""

    def __init__(self, api: ShellyApi, networks: Callable[[], list[IPv4Network]] = _own_networks,
                 answer: float = ANSWER) -> None:
        self._api = api
        self._networks = networks
        self._answer = answer

    async def search(self) -> list[ShellyDevice]:
        addresses = [str(host) for network in self._networks() for host in network.hosts()][:MOST]
        if not addresses:
            raise ValueError("This PC isn't in a home network the toolbox can search")
        gate = asyncio.Semaphore(AT_ONCE)

        async def ask(address: str) -> ShellyDevice | None:
            async with gate:
                try:
                    return await self._api.find(address, timeout=self._answer)
                except (ValueError, NotConnectedError):
                    return None

        found = await asyncio.gather(*(ask(address) for address in addresses))
        return [device for device in found if device is not None]
