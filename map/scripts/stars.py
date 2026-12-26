"""Makes data/stars.json: the brightest stars and every star a figure of data/star_figures.json needs.

    python tools/map/stars.py <stars.6.json>        # the file of d3-celestial (BSD 3-Clause), from github.com/ofrohn/d3-celestial, folder data

Each row: [Hipparcos number, right ascension in degrees, declination, brightness (small is bright), tone 0 blue, 1 white, 2 warm]. J2000.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FAINTEST = 4.05         # about 400 stars. Figures bring the faint ones they need
LAT = 34.8
LOWEST = -50.0           # further south never clears the roofs of Florence


def main() -> None:
    rows = json.load(open(sys.argv[1], encoding="utf8"))["features"]
    figures = json.load(open(ROOT / "data/star_figures.json", encoding="utf8"))["figures"]
    need = {s for f in figures for s in f["stars"]}
    out = []
    for r in rows:
        ra, dec = r["geometry"]["coordinates"]
        mag = float(r["properties"]["mag"])
        if r["id"] not in need and (mag > FAINTEST or dec < LOWEST):
            continue
        need.discard(r["id"])
        bv = float(r["properties"]["bv"] or 0.5)
        out.append([r["id"], round(ra % 360.0, 3), round(dec, 3), round(mag, 2), 0 if bv < 0.1 else 2 if bv > 1.0 else 1])
    if need:
        sys.exit("no such star: %s" % sorted(need))
    out.sort(key=lambda s: s[3])
    body = ",\n".join("\t\t" + json.dumps(s) for s in out)
    text = '{\n\t"v": 1,\n\t"note": "Hipparcos number, right ascension and declination in degrees (J2000), magnitude, tone. Made by tools/map/stars.py from d3-celestial.",\n\t"stars": [\n' + body + "\n\t]\n}\n"
    (ROOT / "data/stars.json").write_text(text, encoding="utf8", newline="\n")
    print(len(out), "stars")


main()
