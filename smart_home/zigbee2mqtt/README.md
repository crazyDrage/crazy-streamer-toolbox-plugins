# Zigbee2MQTT

Zigbee devices (lights, plugs, buttons, sensors) through [Zigbee2MQTT](https://www.zigbee2mqtt.io/). Works
for Zigbee bulbs sold for Tuya / Smart Life too (e.g. NOUS P3Z), once they are paired with Zigbee2MQTT
instead of the Tuya hub.

## What you need

- A Zigbee USB stick and Zigbee2MQTT running (on this PC, a Raspberry Pi, or as a Home Assistant add-on).
- The MQTT server it uses (Mosquitto, or the Home Assistant one).

## Set up

Connections → Zigbee2MQTT: a name, the MQTT server's address and port (1883), **Add**; then a user name and the
password if it has a login, and Zigbee2MQTT's base topic (`zigbee2mqtt` unless you changed it). **Search for MQTT
servers** looks on this PC and in your network. As many MQTT servers (each with its Zigbee2MQTT) as you have; the
one from 0.2 is on the list already. Press Connect: each shows how many devices its Zigbee2MQTT has.

A device behind the first server is named as Zigbee2MQTT names it (`Lamp`), one behind another with that
server's id in front (`office:Lamp`): the pickers show which. The trigger's data has `server` too.

Once connected, each server lists its Zigbee devices with what they are. Type a new **name** for one and it is
Zigbee2MQTT's own rename (it shows everywhere; flows that named the old one need the new name).
**Pair new devices** lets new ones join for 4 minutes.

No websocket needed: MQTT already tells every change at once.

## Boxes

| Box | What it does |
|---|---|
| Switch device | on, off or toggle |
| Set light | brightness (%), colour, white (kelvin), how many seconds the change takes; empty fields stay as they are |
| Get device state | `state`, `on`, `brightness` (%) and everything the device sent (`data`) |
| Send to device | any values the device knows (its Exposes page in Zigbee2MQTT); only in flows |

## Trigger

**Zigbee device changed**: a device sent its state. Pick the device; `action` is what a button did
(`single`, `double`, `hold`, ...), `data` everything it sent.

Tried against a stand-in MQTT server, not yet with a real Zigbee2MQTT. Every box and trigger says **WIP** in its title until it is.
