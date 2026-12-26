import re
from dataclasses import asdict, dataclass, replace
from typing import Any

HEX12 = re.compile(r"[0-9a-f]{12}")


@dataclass(frozen=True)
class ShellyDevice:
    """One Shelly the toolbox knows: in the home network at `address`, or through Shelly Cloud (`cloud`, by its
    device `id`). `gen` 1 is the old HTTP API, 2 and up RPC. `name` is the streamer's own name for it (the
    Shelly app's name at first), `model` what it is. `mac` (12 hex digits, small) stays when the router gives
    it a new address, so it is found again; `was` keeps its old addresses, which flows may still name."""

    address: str
    gen: int
    name: str
    model: str
    id: str = ""
    cloud: bool = False
    mac: str = ""
    was: tuple[str, ...] = ()
    account: str = ""  # a Shelly Cloud one: the id of its account (CloudAccount)
    username: str = "admin"  # gen 1's login name (gen 2 and up always log in as admin); its password: ShellyKeys
    every: float = 2.0  # seconds between two looks when it has no live line (gen 1, Shelly Cloud); 0: never

    def __post_init__(self) -> None:
        object.__setattr__(self, "mac", self.clean_mac(self.mac) or self.clean_mac(self.id))

    @property
    def key(self) -> str:
        """How boxes and the trigger name it: its MAC (an address can change), cloud:<id>, or its address
        when no MAC is known."""
        if self.cloud:
            return f"cloud:{self.id}"
        return self.mac or self.address

    @property
    def title(self) -> str:
        return f"{self.name} ({'Shelly Cloud' if self.cloud else self.address})"

    @property
    def mac_text(self) -> str:
        """The MAC as the router and the Shelly app show it: AA:BB:CC:DD:EE:FF."""
        return ":".join(self.mac[i:i + 2] for i in range(0, len(self.mac), 2)).upper()

    def named(self, name: str) -> "ShellyDevice":
        return replace(self, name=name.strip() or self.name)

    def moved(self, address: str) -> "ShellyDevice":
        """The same Shelly at a new address; the old one is kept in `was`."""
        if address == self.address:
            return self
        was = tuple(old for old in (*self.was, self.address) if old and old != address)
        return replace(self, address=address, was=was[-5:])

    def is_at(self, address: str) -> bool:
        return bool(address) and (address == self.address or address in self.was)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["was"] = list(self.was)
        return data

    @staticmethod
    def clean_mac(text: object) -> str:
        """12 hex digits, small, from AA:BB:..., aabb..., or a device id that ends in it
        (shellyplusplugs-c82e180a7b00); "" when there is none."""
        text = str(text or "").lower()
        value = re.sub(r"[^0-9a-f]", "", text if ":" in text else text.rsplit("-", 1)[-1])
        return value if HEX12.fullmatch(value) else ""

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "ShellyDevice":
        was = data.get("was") or ()
        return ShellyDevice(str(data.get("address") or ""), int(data.get("gen") or 1), str(data.get("name") or ""),
                            str(data.get("model") or ""), str(data.get("id") or ""), bool(data.get("cloud")),
                            str(data.get("mac") or ""), tuple(str(old) for old in was if old),
                            str(data.get("account") or ""), str(data.get("username") or "admin"),
                            ShellyDevice.seconds(data.get("every", 2.0)))

    @staticmethod
    def seconds(value: object) -> float:
        """A refresh time as typed: 0 (never) or 0.5 to 3600 seconds."""
        text = str(value if value is not None else "").strip().replace(",", ".") or "0"
        try:
            seconds = float(text)
        except ValueError:
            raise ValueError(f"Refresh must be a number of seconds, not {text!r}") from None
        if not 0 <= seconds <= 3600:
            raise ValueError("Refresh must be between 0 and 3600 seconds")
        return seconds if seconds == 0 else max(seconds, 0.5)
