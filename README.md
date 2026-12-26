# crazy streamer toolbox plugins

Plugins for the streamer toolbox. Install them in the toolbox under
**Plugins → Get plugins**; this repository's `plugins.toml` is the toolbox's main listing.

| Folder | Plugin | What it does |
|---|---|---|
| `smart_home/zigbee2mqtt` | Zigbee2MQTT | Zigbee lights, plugs, buttons and sensors through Zigbee2MQTT |
| `smart_home/home_assistant` | Home Assistant | everything set up in Home Assistant, with one token |
| `smart_home/shelly` | Shelly | Shelly plugs, relays, dimmers and lights, straight at their addresses |

## Layout

```
<type>/<plugin>/     one plugin: plugin.json, main.py, lib/, README.md
tests/<type>/<plugin>/
tools/build_zips.py  one zip per plugin (dist/<id>.zip), as the toolbox installs it
plugins.toml         the listing: one [[plugin]] block per version
```

How a plugin is written: `docs/PLUGINS.md` in the toolbox. A plugin can't bring Python packages with it, so
what it needs beyond the toolbox (an MQTT client, for example) is its own small code in `lib/`.

## Tests

With the toolbox next to this folder:

```
PYTHONPATH="../streamer-toolbox/src;." ../streamer-toolbox/.venv/Scripts/python.exe -m unittest discover -s tests -t .
```

## A new version

1. Change `version` in the plugin's `plugin.json`.
2. Add a `[[plugin]]` block for it at the end of `plugins.toml` (leave the old ones).
3. Push, then push the tag `<id>-v<version>` (e.g. `zigbee2mqtt-v0.2.0`): the release workflow builds the
   zip and makes the GitHub release the listing points at.

## License

Apache 2.0, like the toolbox.
