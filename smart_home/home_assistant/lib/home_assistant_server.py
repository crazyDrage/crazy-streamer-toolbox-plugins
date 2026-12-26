from dataclasses import asdict, dataclass
from typing import Any

MAIN = "main"  # the first server: its token keeps 0.2's file (token), its entities keep their plain ids


@dataclass(frozen=True)
class HomeAssistantServer:
    """One Home Assistant the toolbox talks to (his 12-26: several at the same time): its own name for the
    list, its address, and an id its token file and its entities are known by. The first one is MAIN: its
    entities are named as Home Assistant names them (light.desk), another one's with its id in front
    (office:light.desk), so a flow names the right one."""

    id: str
    name: str
    url: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "HomeAssistantServer":
        return HomeAssistantServer(str(data.get("id") or ""), str(data.get("name") or ""), str(data.get("url") or ""))
