# Home Assistant

Everything set up in [Home Assistant](https://www.home-assistant.io/): Zigbee (ZHA or Zigbee2MQTT), Tuya /
Smart Life, Hue, Shelly, ... One connection reaches all of it.

## Set up

1. Connections → Home Assistant: a name and the address you open Home Assistant at (e.g.
   `http://homeassistant.local:8123`), **Add**. **Search my network** looks for them (port 8123). As many Home
   Assistants as you have, each with its own token; the one from 0.2 is on the list already.
   An entity of the first one is named as Home Assistant names it (`light.desk`), one of another with that
   server's id in front (`office:light.desk`): the pickers show which. Call service has a **server** field for
   a call without an entity. The trigger's data has `server` too.
2. **Log in with this Home Assistant** opens its own login page. After logging in, the toolbox makes itself a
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
