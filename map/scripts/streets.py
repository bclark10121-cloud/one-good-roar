"""Bakes data/streets.json: the middle lines of the bigger streets, for the yellow paint and the center lines.

    python tools/map/streets.py <folder with osm_raw.json>

Map data (c) OpenStreetMap contributors, ODbL 1.0. World meters, x east, z south.
kind: main (yellow, center line), street (center line), oneway (no center line)."""
import json, sys
from pathlib import Path
from bake_world import BOX, GAME, in_box, way_width, world

raw = json.load(open(Path(sys.argv[1]) / "osm_raw.json", encoding="utf8"))["elements"]
out = []
for e in raw:
    t = e.get("tags", {})
    if e["type"] != "way" or "geometry" not in e or t.get("highway") not in ("trunk", "secondary", "tertiary"):
        continue
    line = [world(p) for p in e["geometry"]]
    if not in_box(line):
        continue
    kind = "main" if t["highway"] in ("trunk", "secondary") else "oneway" if t.get("oneway") == "yes" else "street"
    out.append(dict(name=t.get("name", ""), kind=kind, width=way_width(t), line=line))
text = json.dumps(dict(v=1, credit="Map data (c) OpenStreetMap contributors, ODbL 1.0.", streets=out), separators=(",", ":"))
(GAME / "data" / "streets.json").write_text(text, encoding="utf8", newline="\n")
print(len(out), "streets", len(text) // 1024, "KB")
