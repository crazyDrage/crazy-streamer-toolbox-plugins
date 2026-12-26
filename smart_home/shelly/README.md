# Shelly

[Shelly](https://www.shelly.com/) plugs, relays, dimmers and lights: in your home network straight at their
addresses (no cloud needed), or through Shelly Cloud. Gen 1 and the newer ones (Plus, Pro, Gen3, Gen4).

## Set up

Connections → Shelly:

1. **Add a Shelly** opens a window with two tabs:
   - **In my network**: its address with its login if it has one, or **Search my network** (a few seconds)
     and **Add** / **Add all**.
   - **Shelly Cloud**: see below.
2. Each Shelly on the list has an **edit** button: its **name** (the name in boxes and triggers; tick the box to
   give the Shelly itself that name too), its **login** (gen 1: user name and password; newer ones always use
   `admin`, only the password) and its **refresh**: how often the toolbox looks at it when it has no live line
   (2 seconds; 0 never). The delete button takes it off the list.
3. Each Shelly shows its **MAC**. If your router gives one a new address, the toolbox finds it again by its MAC
   (when connecting, and every 5 minutes) and changes its address on the list; its name stays, and flows that
   still name the old address keep working.
4. Press Connect (or switch it on). The list shows how each one is reached:
   - **live**: a gen 2+ Shelly in your network keeps a live line open (its websocket). What changes comes at
     once, button pushes too.
   - **answers**: a gen 1 Shelly; it is looked at every refresh.
   - **Shelly Cloud**: see below.

0.2's settings for all Shellys (User name (gen 1), Look for changes every, the shared password) went onto each
Shelly once; the connection itself has no settings any more.

### Shelly Cloud

For a Shelly that isn't in your network, as many accounts as you have. In the Shelly app: User settings →
Authorization cloud key. In **Add a Shelly → Shelly Cloud** give the account a name and its server (e.g.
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
- **Shelly button pushed**: a button or switch on a Shelly was used. Data: `device`, `name`, `input`
  (`input:0`), `event`, `data`, `address`, `mac`. The `event`:
  - a wall switch (input set to toggle or edge, as on a Shelly 1) flipped: `switched_on` / `switched_off`;
  - a button (momentary): `single_push`, `double_push`, `triple_push`, `long_push` (gen 2+ also `btn_down`,
    `btn_up`);
  - a Plug's own button: `button` (input `switch:0`).
  Over a live line at once; a gen 1 Shelly at its next refresh (so set its refresh short, e.g. 0.5 seconds),
  or at once with its actions (below).

## A gen 1 Shelly at once: its actions

A gen 1 Shelly can call a web address on each action (Button switched ON / OFF, Button long / short pressed,
Output switched ON / OFF, External switch ON / OFF). The Shelly's edit window (✎ on the tab) lists one address per
action with a copy button: paste it into the Shelly's web page → Settings → Actions (or the Shelly app → Actions)
at the action with the same name and tick it on. Then Shelly button pushed (`switched_on`, `switched_off`,
`long_push`, `single_push`; External switch: input `ext:0`) and Shelly changed (Output: `switch:0`) start at once.
When the next look sees the same push, the flow still starts once.

The address is `http://<this PC>:<port>/connections/shelly/in/<MAC>.<action>?key=<key>`: the toolbox must be
open for other devices (Settings → Other devices), and it needs a toolbox that takes such calls (newer than
v0.7.1). The key is the plugin's `action_key` (Plugins → Shelly); a new one stops the old addresses.

Tried 12-26 with a Shelly 1 (gen 1), a Plus Plug S and a Power Strip Gen4: search, live lines, Switch with
Switch back after, Get state, and Shelly changed; 12-27 (0.2.1) a Shelly found again at a new address. Not yet tried: a login, Shelly Cloud, button pushes, lights.
Every box and trigger says **WIP** in its title until it is.
