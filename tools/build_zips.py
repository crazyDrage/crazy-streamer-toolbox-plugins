"""Makes one zip per plugin for a release: dist/<id>.zip with the plugin folder at its top (<id>/plugin.json),
which is how the toolbox's installer wants it. A plugin is any <type>/<plugin>/plugin.json folder.

    python tools/build_zips.py              every plugin
    python tools/build_zips.py zigbee2mqtt  only that one
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {"__pycache__", ".idea", ".DS_Store"}


def plugins() -> dict[str, Path]:
    return {json.loads(path.read_text(encoding="utf-8"))["id"]: path.parent for path in sorted(ROOT.glob("*/*/plugin.json"))}


def build(plugin_id: str, folder: Path, out: Path) -> Path:
    out.mkdir(exist_ok=True)
    target = out / f"{plugin_id}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(folder.rglob("*")):
            if file.is_file() and not SKIP & set(file.relative_to(folder).parts):
                archive.write(file, Path(plugin_id) / file.relative_to(folder))
    return target


def main(wanted: list[str]) -> None:
    found = plugins()
    for plugin_id in wanted or found:
        if plugin_id not in found:
            sys.exit(f"No plugin {plugin_id!r}; there are: {', '.join(found)}")
        target = build(plugin_id, found[plugin_id], ROOT / "dist")
        version = json.loads((found[plugin_id] / "plugin.json").read_text(encoding="utf-8"))["version"]
        print(f"{target.relative_to(ROOT)}  {version}  sha256 {hashlib.sha256(target.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main(sys.argv[1:])
