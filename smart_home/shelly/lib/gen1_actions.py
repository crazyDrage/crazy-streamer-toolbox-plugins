"""A gen 1 Shelly's actions (his 12-26): on each, the Shelly calls a web address of the toolbox (its web page →
Settings → Actions, or the Shelly app → Actions). action → (its name there, the part of the Shelly, what it
becomes: a button event for Shelly button pushed, or "on" / "off" for Shelly changed). The button events are
named like the ones the toolbox already sees by looking (ShellyWatcher), so a flow gets the same either way."""

ACTIONS: dict[str, tuple[str, str, str]] = {
    "btn_on": ("Button switched ON url", "input:0", "switched_on"),
    "btn_off": ("Button switched OFF url", "input:0", "switched_off"),
    "longpush": ("Button long pressed url", "input:0", "long_push"),
    "shortpush": ("Button short pressed url", "input:0", "single_push"),
    "out_on": ("Output switched ON url", "switch:0", "on"),
    "out_off": ("Output switched OFF url", "switch:0", "off"),
    "ext_on": ("External switch ON url", "ext:0", "switched_on"),
    "ext_off": ("External switch OFF url", "ext:0", "switched_off"),
}
