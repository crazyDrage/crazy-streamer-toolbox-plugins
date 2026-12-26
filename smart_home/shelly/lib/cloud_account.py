from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class CloudAccount:
    """One Shelly Cloud account: its own name for the list, its server (Shelly app: User settings →
    Authorization cloud key, e.g. shelly-103-eu.shelly.cloud) and an id its key file and its Shellys are known
    by. Its key is in ShellyKeys."""

    id: str
    name: str
    server: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "CloudAccount":
        return CloudAccount(str(data.get("id") or ""), str(data.get("name") or ""), str(data.get("server") or ""))
