from dataclasses import asdict, dataclass, replace
from typing import Any


@dataclass(frozen=True)
class ShellyDevice:
    """One Shelly the toolbox knows: in the home network at `address`, or through Shelly Cloud (`cloud`, by its
    device `id`). `gen` 1 is the old HTTP API, 2 and up RPC. `name` is the streamer's own name for it (the
    Shelly app's name at first), `model` what it is."""

    address: str
    gen: int
    name: str
    model: str
    id: str = ""
    cloud: bool = False

    @property
    def key(self) -> str:
        """How boxes and the trigger name it: its address, or cloud:<id>."""
        return f"cloud:{self.id}" if self.cloud else self.address

    @property
    def title(self) -> str:
        return f"{self.name} ({'Shelly Cloud' if self.cloud else self.address})"

    def named(self, name: str) -> "ShellyDevice":
        return replace(self, name=name.strip() or self.name)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "ShellyDevice":
        return ShellyDevice(str(data.get("address") or ""), int(data.get("gen") or 1), str(data.get("name") or ""),
                            str(data.get("model") or ""), str(data.get("id") or ""), bool(data.get("cloud")))
