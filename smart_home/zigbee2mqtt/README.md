# Zigbee2MQTT

Zigbee devices (lights, plugs, buttons, sensors) through [Zigbee2MQTT](https://www.zigbee2mqtt.io/). Works
for Zigbee bulbs sold for Tuya / Smart Life too (e.g. NOUS P3Z), once they are paired with Zigbee2MQTT
instead of the Tuya hub.

## What you need

- A Zigbee USB stick and Zigbee2MQTT running (on this PC, a Raspberry Pi, or as a Home Assistant add-on).
- The MQTT server it uses (Mosquitto, or the Home Assistant one).

## Set up

Connections → Zigbee2MQTT: the MQTT server's address and port (1883), a user name and the password if it has a
login, and Zigbee2MQTT's base topic (`zigbee2mqtt` unless you changed it). **Search for the MQTT server** looks
on this PC and in your network; **Use** fills it in. Press Connect: it shows how many devices Zigbee2MQTT has.

Once connected, the tab lists your Zigbee devices with what they are. Type a new **name** for one and it is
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
