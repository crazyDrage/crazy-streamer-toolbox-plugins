import asyncio
from collections.abc import Callable
from ipaddress import IPv4Network

import httpx

AT_ONCE = 64
ANSWER = 1.5
MOST = 1024
PORT = 8123
KNOWN = ("homeassistant.local",)  # the name Home Assistant OS gives itself


def _own_networks() -> list[IPv4Network]:
    from streamer_toolbox.core.network.own_networks import own_networks  # the toolbox's Network devices tool
    return own_networks()


class HomeAssistantFinder:
    """Searches the home network for Home Assistant: homeassistant.local, then every address of this PC's own
    networks, on port 8123. Home Assistant shows itself without a login in /manifest.json (the app's name)."""

    def __init__(self, networks: Callable[[], list[IPv4Network]] = _own_networks,
                 transport: httpx.AsyncBaseTransport | None = None, answer: float = ANSWER) -> None:
        self._networks = networks
        self._transport = transport
        self._answer = answer

    async def search(self) -> list[str]:
        """The addresses Home Assistant answers at, like http://192.168.1.20:8123."""
        hosts = [*KNOWN, *(str(host) for network in self._networks() for host in network.hosts())][:MOST]
        gate = asyncio.Semaphore(AT_ONCE)
        async with httpx.AsyncClient(transport=self._transport, trust_env=False, timeout=self._answer) as client:

            async def ask(host: str) -> str:
                url = f"http://{host}:{PORT}"
                async with gate:
                    try:
                        answer = await client.get(url + "/manifest.json")
                        found = answer.status_code == 200 and "Home Assistant" in str(answer.json().get("name"))
                    except (httpx.HTTPError, ValueError, AttributeError):
                        return ""
                return url if found else ""

            found = await asyncio.gather(*(ask(host) for host in hosts))
        return list(dict.fromkeys(url for url in found if url))
