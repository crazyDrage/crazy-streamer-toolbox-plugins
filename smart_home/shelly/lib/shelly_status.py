from typing import Any

OUTPUTS = ("switch", "light", "rgb", "rgbw", "cct")   # what Switch and Set light can work, in this order
KINDS = (*OUTPUTS, "cover", "input")


class ShellyStatus:
    """A Shelly's status, the same for every generation: "<kind>:<number>" → on, brightness, power (W),
    energy (kWh so far), voltage (V), current (A), temperature (°C), position (covers) and the device's own
    words for it (`raw`).

    Gen 2 and up already name their parts so ("switch:0", "light:0", ...); gen 1 has lists (relays, lights,
    rollers, inputs), which become switch:N, light:N, cover:N and input:N."""

    @staticmethod
    def channels(gen: int, raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return ShellyStatus._gen1(raw) if gen == 1 else ShellyStatus._gen2(raw)

    @staticmethod
    def pick(channels: dict[str, dict[str, Any]], channel: object, kinds: tuple[str, ...] = OUTPUTS) -> str:
        """The part a box means: "0" is the first output numbered 0 (a switch, else a light, ...), "light:1"
        names one. ValueError naming what the device has."""
        wanted = str(channel if channel is not None else "").strip() or "0"
        if ":" in wanted:
            if wanted in channels:
                return wanted
        else:
            for kind in kinds:
                if f"{kind}:{wanted}" in channels:
                    return f"{kind}:{wanted}"
        has = ", ".join(key for key in channels if key.split(":")[0] in kinds) or "nothing of that kind"
        raise ValueError(f"This Shelly has no {wanted!r}; it has {has}")

    @staticmethod
    def _gen2(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for key, value in raw.items():
            if ":" not in key or key.split(":")[0] not in KINDS or not isinstance(value, dict):
                continue
            kind = key.split(":")[0]
            temperature = value.get("temperature")
            energy = value.get("aenergy")
            total = energy.get("total") if isinstance(energy, dict) else None
            found[key] = {
                "on": bool(value.get("state")) if kind == "input" else
                value.get("state") == "open" if kind == "cover" else bool(value.get("output")),
                "brightness": value.get("brightness"),
                "power": value.get("apower"),
                "energy": total / 1000 if isinstance(total, (int, float)) else None,  # Wh → kWh
                "voltage": value.get("voltage"), "current": value.get("current"),
                "temperature": temperature.get("tC") if isinstance(temperature, dict) else None,
                "position": value.get("current_pos"),
                "raw": value}
        return found

    @staticmethod
    def _gen1(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
        meters = raw.get("meters") or []
        tmp = raw.get("tmp")
        temperature = tmp.get("tC") if isinstance(tmp, dict) else raw.get("temperature")
        found: dict[str, dict[str, Any]] = {}

        def power(i: int) -> Any:
            return meters[i].get("power") if i < len(meters) and isinstance(meters[i], dict) else None

        def energy(i: int) -> Any:
            """Gen 1 counts watt-minutes."""
            total = meters[i].get("total") if i < len(meters) and isinstance(meters[i], dict) else None
            return total / 60000 if isinstance(total, (int, float)) else None

        def more(i: int) -> dict[str, Any]:
            return {"energy": energy(i), "voltage": raw.get("voltage"), "current": None}

        for i, relay in enumerate(raw.get("relays") or []):
            found[f"switch:{i}"] = {"on": bool(relay.get("ison")), "brightness": None, "power": power(i),
                                    "temperature": temperature, "position": None, "raw": relay, **more(i)}
        for i, light in enumerate(raw.get("lights") or []):
            found[f"light:{i}"] = {"on": bool(light.get("ison")),
                                   "brightness": light.get("brightness", light.get("gain")), "power": power(i),
                                   "temperature": temperature, "position": None, "raw": light, **more(i)}
        for i, roller in enumerate(raw.get("rollers") or []):
            found[f"cover:{i}"] = {"on": roller.get("state") == "open", "brightness": None, "power": power(i),
                                   "temperature": temperature, "position": roller.get("current_pos"),
                                   "raw": roller, **more(i)}
        for i, line in enumerate(raw.get("inputs") or []):
            found[f"input:{i}"] = {"on": bool(line.get("input")), "brightness": None, "power": None,
                                   "energy": None, "voltage": None, "current": None, "temperature": None,
                                   "position": None, "raw": line}
        return found
