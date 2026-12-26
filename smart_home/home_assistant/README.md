# Home Assistant

Everything set up in [Home Assistant](https://www.home-assistant.io/): Zigbee (ZHA or Zigbee2MQTT), Tuya /
Smart Life, Hue, Shelly, ... One connection reaches all of it.

## Set up

1. Connections → Home Assistant: the address you open Home Assistant at (e.g. `http://homeassistant.local:8123`).
   **Search my network** looks for it (port 8123); **Use** fills it in.
2. **Log in with Home Assistant** opens its own login page. After logging in, the toolbox makes itself a
   long-lived token (it shows under your profile → Security, where you can take it away). Or by hand: your
   profile → Security → Long-lived access tokens → Create token, paste it and press Save.
3. Press Connect. The tab shows the live line: changes come at once (the trigger below).

## Boxes

| Box | What it does |
|---|---|
| Switch | on, off or toggle anything that can be switched (`homeassistant.turn_on` / `turn_off` / `toggle`) |
| Set light | brightness (%), colour, white (kelvin), how many seconds the change takes; empty fields stay as they are |
| Get state | `state`, `on`, `name` and the entity's `attributes` |
| Call service | any service (`scene.turn_on`, `fan.set_percentage`, ...) with data; only in flows |

The entity fields list what Home Assistant has (lights only in Set light).

## Trigger

**Home Assistant entity changed**: an entity changed its state (a light switched, a door opened, a sensor's
new reading), at once over a live line (Home Assistant's websocket, with the same token). Only the state
itself: an attribute alone doesn't start it. Data: `entity`, `name`, `state`, `old_state`, `attributes`.

Tried against stand-ins (also the login and the live line), not yet with a real Home Assistant. Every box and trigger says **WIP** in its title until it is.
