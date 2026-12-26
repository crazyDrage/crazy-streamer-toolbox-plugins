# Shelly

[Shelly](https://www.shelly.com/) plugs, relays, dimmers and lights in your home network, straight at their
addresses: no Shelly cloud, no Home Assistant. Gen 1 and the newer ones (Plus, Pro, Gen3, Gen4).

## Set up

1. Give each Shelly a fixed address in your router (else it can change), and look it up: Shelly app → the
   device → settings → Device information, or your router's list.
2. Connections → Shelly: type the addresses with a comma between (`192.168.1.30, 192.168.1.31`) and press
   Save, then Connect. The tab lists every Shelly it found with its name from the Shelly app.
3. Only if your Shellys have a login: type the password (the same for all). Newer Shellys always use the user
   `admin`; for old (gen 1) ones the user name is a setting.

## Boxes

| Box | What it does |
|---|---|
| Switch | on, off or toggle a plug, relay, dimmer or light |
| Set light | brightness (%), colour (RGB / RGBW), white (kelvin, lights with white), how many seconds the change takes; empty fields stay as they are |
| Get state | `on`, `brightness`, `power` (W), `temperature` (°C), `position` (covers), `name` and everything the part reports (`status`); what the device doesn't have is 0 |
| Send command | any command, as Shelly's API documents it: newer ones a method (`Cover.GoToPosition` with `{"id": 0, "pos": 50}`), gen 1 a path (`/roller/0` with `{"go": "to_pos", "roller_pos": 50}`); only in flows |

**Channel**: `0` is the first output (a switch, else a light). A device with two (a 2PM) has `0` and `1`. A part
can be named too: `light:1`, `input:0`, `cover:0`.

## Trigger

**Shelly changed** starts a flow when a Shelly is switched on or off (in its app, by hand, by a timer) or an
input changes. Its data: `device` (the address), `name`, `channel` (`switch:0`), `on`, and `data`. The toolbox
looks every 2 seconds (a setting; 0 turns it off), so a short button press can be missed.

Tried against stand-ins, not yet with real Shellys. Every box and trigger says **WIP** in its title until it is.
