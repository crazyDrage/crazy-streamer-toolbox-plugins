from dataclasses import asdict, dataclass
from typing import Any

MAIN = "main"  # the first server: its password keeps 0.2's file, its devices keep their plain names


@dataclass(frozen=True)
class MqttServer:
    """One MQTT server with a Zigbee2MQTT behind it (his 12-26: several at the same time): its own name for
    the list, where it is, its user name and Zigbee2MQTT's base topic, and an id its password file and its
    devices are known by. The first one is MAIN: its devices are named as Zigbee2MQTT names them (Lamp),
    another one's with its id in front (office:Lamp)."""

    id: str
    name: str
    host: str
    port: int = 1883
    username: str = ""
    base_topic: str = "zigbee2mqtt"

    @property
    def where(self) -> str:
        return f"{self.host}:{self.port}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "MqttServer":
        try:
            port = int(data.get("port") or 1883)
        except (TypeError, ValueError):
            port = 1883
        return MqttServer(str(data.get("id") or ""), str(data.get("name") or ""), str(data.get("host") or ""), port,
                          str(data.get("username") or ""), str(data.get("base_topic") or "") or "zigbee2mqtt")
