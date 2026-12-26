# Home Assistant

Everything set up in [Home Assistant](https://www.home-assistant.io/): Zigbee (ZHA or Zigbee2MQTT), Tuya /
Smart Life, Hue, Shelly, ... One connection reaches all of it.

## Set up

1. In Home Assistant: your profile (bottom left) → Security → Long-lived access tokens → Create token.
2. Connections → Home Assistant: the address you open Home Assistant at (e.g. `http://homeassistant.local:8123`),
   paste the token and press Save, then Connect.

## Boxes

| Box | What it does |
|---|---|
| Switch | on, off or toggle anything that can be switched (`homeassistant.turn_on` / `turn_off` / `toggle`) |
| Set light | brightness (%), colour, white (kelvin), how many seconds the change takes; empty fields stay as they are |
| Get state | `state`, `on`, `name` and the entity's `attributes` |
| Call service | any service (`scene.turn_on`, `fan.set_percentage`, ...) with data; only in flows |

The entity fields list what Home Assistant has (lights only in Set light).

Tried against a stand-in, not yet with a real Home Assistant. Every box and trigger says **WIP** in its title until it is.
