from dataclasses import dataclass


@dataclass(frozen=True)
class ShellyDevice:
    """One Shelly the toolbox found at an address: its generation (1 = the old HTTP API, 2 and up = RPC),
    the name set in its app (else its model) and its model."""

    address: str
    gen: int
    name: str
    model: str

    @property
    def title(self) -> str:
        return f"{self.name} ({self.address})"
