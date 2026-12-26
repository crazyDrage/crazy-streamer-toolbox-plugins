# Shelly

[Shelly](https://www.shelly.com/) plugs, relays, dimmers and lights: in your home network straight at their
addresses (no cloud needed), or through Shelly Cloud. Gen 1 and the newer ones (Plus, Pro, Gen3, Gen4).

## Set up

Connections → Shelly:

1. **Search my network** lists every Shelly it finds (a few seconds); **Add** or **Add all**. Or type one's
   address under **Add by its address** (the Shelly app shows it: the device → settings → Device information).
   Each Shelly shows its **MAC** under its name. If your router gives one a new address, the toolbox finds it
   again by its MAC (when connecting, and every 5 minutes) and changes its address on the list; its name stays,
   and flows that still name the old address keep working. A fixed address in your router still saves that
   search.
2. Each Shelly gets a **name** in the list: type a new one (it is the name in boxes and triggers). The pen
   button gives the Shelly itself that name too (what its app shows).
3. Only if your Shellys have a login: type the password most of them share. A Shelly with another password
   gets its own: the key button on its row (empty: the shared one again). Newer Shellys always use the user
   `admin`; for old (gen 1) ones the user name is a setting.
4. Press Connect (or switch it on). The tab shows each Shelly and how it is reached:
   - **live**: a gen 2+ Shelly in your network keeps a live line open (its websocket). What changes comes at
     once, button pushes too.
   - **answers**: a gen 1 Shelly; the toolbox looks every 2 seconds (a setting; 0 turns it off).
   - **Shelly Cloud**: see below.

### Shelly Cloud

For a Shelly that isn't in your network, as many accounts as you have. In the Shelly app: User settings →
Authorization cloud key. Under **Shelly Cloud** give the account a name and its server (e.g.
`shelly-103-eu.shelly.cloud`), **Add account**, paste its key; then **Get its Shellys** lists them. An account
from 0.2 (the old server field and key) is on the list already. The cloud takes one call a
second and is looked at every 15 seconds, so a Shelly at home is better added from the network. Through the
cloud: Switch, Set light and Get state (not Send command). The key changes when the account's password does.

## Boxes

| Box | What it does |
|---|---|
| Switch | on, off or toggle a plug, relay, dimmer or light; **Switch back after ... seconds** uses the Shelly's own timer (it also happens when the toolbox is closed) |
| Set light | brightness (%), colour (RGB / RGBW), white (kelvin, lights with white), how many seconds the change takes; empty fields stay as they are |
| Get state | `on`, `brightness`, `power` (W), `energy` (kWh used so far), `voltage`, `current`, `temperature` (°C), `position` (covers), `name` and everything the part reports (`status`); what the device doesn't have is 0 |
| Send command | any command, as Shelly's API documents it: newer ones a method (`Cover.GoToPosition` with `{"id": 0, "pos": 50}`), gen 1 a path (`/roller/0` with `{"go": "to_pos", "roller_pos": 50}`); only in flows, only in your network |

**Channel**: `0` is the first output (a switch, else a light). A Shelly with more (a 2PM, a Power Strip) has
`0`, `1`, ... A part can be named too: `light:1`, `input:0`, `cover:0`.

## Triggers

- **Shelly changed**: a Shelly was switched on or off (in its app, by hand, by a timer) or an input changed.
  Data: `device` (its MAC), `name`, `channel` (`switch:0`), `on`, `data`, `address`, `mac` (`AA:BB:..`). At once over a live line; else at the next look.
- **Shelly button pushed**: a button on a gen 2+ Shelly: `single_push`, `double_push`, `triple_push`,
  `long_push`, `btn_down`, `btn_up`. Data: `device`, `name`, `input` (`input:0`), `event`, `data`, `address`,
  `mac`.

Tried 12-26 with a Shelly 1 (gen 1), a Plus Plug S and a Power Strip Gen4: search, live lines, Switch with
Switch back after, Get state, and Shelly changed; 12-27 (0.2.1) a Shelly found again at a new address. Not yet tried: a login, Shelly Cloud, button pushes, lights.
Every box and trigger says **WIP** in its title until it is.
