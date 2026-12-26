from collections.abc import Callable
from typing import Any

from .shelly_device import ShellyDevice


class DeviceBook:
    """The Shellys the streamer added, with the names he gave them, kept in the plugin's own settings
    (config/plugins/shelly.json) so an update of the plugin doesn't lose them."""

    def __init__(self, load: Callable[[], dict[str, Any]], save: Callable[[dict[str, Any]], None]) -> None:
        self._load = load
        self._save = save

    def devices(self) -> list[ShellyDevice]:
        saved = self._load().get("devices") or []
        return [ShellyDevice.from_dict(entry) for entry in saved if isinstance(entry, dict)]

    def get(self, key: str) -> ShellyDevice | None:
        return next((device for device in self.devices() if device.key == key), None)

    def put(self, device: ShellyDevice, keep_name: bool = True) -> ShellyDevice:
        """Adds a Shelly, or updates what it is (generation, model, id). A name he gave it stays (a bare
        address as its name, from 0.1's list, is no name)."""
        devices = self.devices()
        old = next((d for d in devices if d.key == device.key), None)
        if old is not None and keep_name and old.name not in ("", old.address):
            device = device.named(old.name)
        self._write([device if d.key == device.key else d for d in devices] if old else [*devices, device])
        return device

    def rename(self, key: str, name: str) -> ShellyDevice:
        found = self.get(key)
        if found is None:
            raise ValueError(f"No Shelly {key!r}")
        if not name.strip():
            raise ValueError("A name can't be empty")
        return self.put(found.named(name), keep_name=False)

    def remove(self, key: str) -> None:
        self._write([device for device in self.devices() if device.key != key])

    def _write(self, devices: list[ShellyDevice]) -> None:
        self._save({**self._load(), "devices": [device.to_dict() for device in devices]})
