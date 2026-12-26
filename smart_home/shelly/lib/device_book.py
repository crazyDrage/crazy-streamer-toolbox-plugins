from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .shelly_device import ShellyDevice


class DeviceBook:
    """The Shellys the streamer added, with the names he gave them, kept in the plugin's own settings
    (config/plugins/shelly.json) so an update of the plugin doesn't lose them. A Shelly is known by its MAC, so
    one the router gave a new address stays the same entry, name and all."""

    def __init__(self, load: Callable[[], dict[str, Any]], save: Callable[[dict[str, Any]], None]) -> None:
        self._load = load
        self._save = save

    def devices(self) -> list[ShellyDevice]:
        saved = self._load().get("devices") or []
        return [ShellyDevice.from_dict(entry) for entry in saved if isinstance(entry, dict)]

    def get(self, key: str) -> ShellyDevice | None:
        """By its key, or by an address it has (or had)."""
        devices = self.devices()
        return next((d for d in devices if d.key == key), None) or \
            next((d for d in devices if not d.cloud and d.is_at(key)), None)

    def put(self, device: ShellyDevice, keep_name: bool = True) -> ShellyDevice:
        """Adds a Shelly, or updates what it is (generation, model, id, address). A name he gave it stays (a
        bare address as its name, from 0.1's list, is no name); a new address keeps the old one in `was`."""
        devices = self.devices()
        old = self._same(devices, device)
        if old is not None:
            if keep_name and old.name not in ("", old.address):
                device = device.named(old.name)
            # what he set for it stays: its login name and refresh (his edit window)
            device = replace(device, address=old.address, was=old.was, username=old.username,
                             every=old.every).moved(device.address)
            if device == old:
                return old  # nothing new: no need to write the file again
            devices = [device if d is old else d for d in devices]
        else:
            devices = [*devices, device]
        self._write(devices)
        return device

    def update(self, key: str, **values: object) -> ShellyDevice:
        """Changes what he set for a Shelly (name, username, every); its key stays."""
        found = self.get(key)
        if found is None:
            raise ValueError(f"No Shelly {key!r}")
        changed = replace(found, **values)
        self._write([changed if d == found else d for d in self.devices()])
        return changed

    def move_old(self, username: str, every: object) -> bool:
        """0.2's settings for every Shelly at once (the user name for gen 1, Look for changes every) go onto
        each Shelly (once). True when it happened now."""
        if self._load().get("moved_settings"):
            return False
        devices = [replace(d, username=d.username if d.username != "admin" else (username.strip() or "admin"),
                           every=ShellyDevice.seconds(every)) for d in self.devices()]
        self._save({**self._load(), "devices": [d.to_dict() for d in devices], "moved_settings": True})
        return True

    def rename(self, key: str, name: str) -> ShellyDevice:
        found = self.get(key)
        if found is None:
            raise ValueError(f"No Shelly {key!r}")
        if not name.strip():
            raise ValueError("A name can't be empty")
        return self.put(found.named(name), keep_name=False)

    def remove(self, key: str) -> None:
        found = self.get(key)
        self._write([device for device in self.devices() if device != found])

    @staticmethod
    def _same(devices: list[ShellyDevice], device: ShellyDevice) -> ShellyDevice | None:
        """The entry that is this Shelly: the same key, or (an entry from before the MAC was known) the same
        address."""
        found = next((d for d in devices if d.key == device.key), None)
        if found is None and not device.cloud:
            found = next((d for d in devices if not d.cloud and not d.mac and d.address == device.address), None)
        return found

    def _write(self, devices: list[ShellyDevice]) -> None:
        self._save({**self._load(), "devices": [device.to_dict() for device in devices]})
