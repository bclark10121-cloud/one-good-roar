"""Sets out the paw prints and the street things of downtown (D5, 0.8.0). Run from the game folder:

    python tools/map/street_things.py

Reads the hand written half of data/downtown_street.json ("set": distances, counts, where not to stand) and writes the
other half ("rows"). Everything comes from the middle lines of data/streets.json, the 1 m map of what is underfoot, the
building outlines and the trees. Run it again after a new bake of the ground: the shade on the paws is read from the
ground maps too. Also writes ../one-good-roar-out/d5/ground.json and stops_d5.json.

    python tools/map/street_things.py paws

only reads the shade again, and moves a print that lies on a crossing a few meters along its lane
and takes a thing off new paving for cars. That is the one to run
since the ground of 0.8.0 has the wishes of ground.json in it: the benches and racks to take are gone from props.json.

World meters, x east, z south. A thing is [x, z, yaw]. Yaw 0 looks to +z, as everywhere in the game.
Map data (c) OpenStreetMap contributors, ODbL 1.0."""
import json, math, random, re, sys, zlib
from pathlib import Path
import numpy as np
from PIL import Image

GAME = Path(__file__).resolve().parents[2]
OUT = GAME.parent / "one-good-roar-out"
WORLD = GAME / "data" / "world"
FILE = GAME / "data" / "downtown_street.json"
ROAD, WALK, SOLID = 2, 1, 5

load = lambda p: json.loads(Path(p).read_text(encoding="utf8"))
data = load(FILE)
S = data["set"]
info = load(WORLD / "world.json")
near, far = info["ground_near"], info["ground_far"]
town = [t["ground_near"] for t in info.get("towns", [])]
grid = np.frombuffer(zlib.decompress((WORLD / info["surface"]["file"]).read_bytes()), np.uint8).reshape(info["surface"]["nz"], -1)
homes = [h for h in load(WORLD / "buildings.json") if h["kind"] != "shelter"]
props = load(WORLD / "props.json")
streets = load(GAME / "data" / "streets.json")["streets"]
rnd = random.Random(S["seed"])

add = lambda a, b, k=1.0: (a[0] + b[0] * k, a[1] + b[1] * k)
sub = lambda a, b: (a[0] - b[0], a[1] - b[1])
dot = lambda a, b: a[0] * b[0] + a[1] * b[1]
gap = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])
yaw_of = lambda d: math.atan2(d[0], d[1])
right = lambda d: (-d[1], d[0])         # the right hand of somebody who looks along d


def on_seg(p, a, b):
    ab = sub(b, a)
    t = max(0.0, min(1.0, dot(sub(p, a), ab) / max(dot(ab, ab), 1e-9)))
    return add(a, ab, t)


def under(p):
    return int(grid[int(p[1] - info["box"][1]), int(p[0] - info["box"][0])])


def inside(p, ring):
    r = False
    for a, b in zip(ring, ring[-1:] + ring[:-1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            r = not r
    return r


def to_wall(p):
    """Meters to the nearest building, 0 inside one."""
    best = 99.0
    for h in homes:
        s = h["shape"]
        if abs(s[0][0] - p[0]) > 90 or abs(s[0][1] - p[1]) > 90:
            continue
        if inside(p, s):
            return 0.0
        best = min(best, min(gap(p, on_seg(p, a, b)) for a, b in zip(s, s[1:] + s[:1])))
    return best


class Line:
    """A street between two corners, cut out of the map lines that carry its name."""

    def __init__(self, pts, half, kind="street"):
        self.p, self.half, self.kind = [tuple(q) for q in pts], half, kind
        self.at = [0.0]
        for a, b in zip(self.p, self.p[1:]):
            self.at.append(self.at[-1] + gap(a, b))
        self.long = self.at[-1]

    def spot(self, s):
        """The place s meters along and the way there."""
        k = max(0, min(len(self.p) - 2, next((i for i in range(len(self.at) - 1) if self.at[i + 1] >= s), len(self.p) - 2)))
        a, b = self.p[k], self.p[k + 1]
        d = (sub(b, a)[0] / gap(a, b), sub(b, a)[1] / gap(a, b))
        return add(a, d, s - self.at[k]), d

    def way(self, s, wide=3.0):
        """The way over a few meters, so a bend turns softly."""
        a, b = self.spot(max(0.0, s - wide))[0], self.spot(min(self.long, s + wide))[0]
        return (sub(b, a)[0] / gap(a, b), sub(b, a)[1] / gap(a, b))


# every piece of road the game draws in a street's width, for the test what stands on one
segs = [(tuple(a), tuple(b), s["width"] / 2) for s in streets for a, b in zip(s["line"], s["line"][1:])
        if max(a[0], b[0]) > -160 and min(a[0], b[0]) < 640 and max(a[1], b[1]) > 60 and min(a[1], b[1]) < 960]


def off_road(p):
    """Meters from the nearest street edge, minus on it."""
    return min(gap(p, on_seg(p, a, b)) - w for a, b, w in segs)


def street(name, a, b):
    """The line of a street from corner a to corner b, over all the pieces the map has of it."""
    net = {}
    for s in streets:
        if s["name"].split(" ")[-2:-1] + s["name"].split(" ")[-1:] and name in s["name"]:
            for p, q in zip(s["line"], s["line"][1:]):
                p, q = tuple(p), tuple(q)
                net.setdefault(p, []).append((q, s)), net.setdefault(q, []).append((p, s))
    start, end = (min(net, key=lambda p: gap(p, c)) for c in (a, b))
    dist, back, todo = {start: 0.0}, {}, [start]
    while todo:
        p = min(todo, key=dist.get)
        todo.remove(p)
        for q, s in net[p]:
            if dist[p] + gap(p, q) < dist.get(q, 1e9):
                dist[q], back[q] = dist[p] + gap(p, q), (p, s)
                todo.append(q)
    pts, p, w = [end], end, []
    while p != start:
        p, s = back[p]
        pts.append(p), w.append(s["width"])
    return Line(pts[::-1], max(set(w), key=w.count) / 2)


C = {k: [tuple(p) for p in v] for k, v in S["corners"].items()}   # street -> Pine, Court, Seminary, Wood
COL = ["pine", "court", "seminary", "wood"]
stops = []
for f in sorted(OUT.glob("stops_d*.json")):
    if f.name != "stops_d5.json":
        got = load(f)
        stops += [(r["x"], r["z"]) for r in (got if isinstance(got, list) else got.get("stops", []))]
keep = [tuple(k) for k in S["keep_off"]]
rows = {}

# ---------------------------------------------------------------- paws

shade_maps = []
for g in (near, *town, far):
    if (WORLD / g["file"]).exists():
        shade_maps.append((g["box"], np.asarray(Image.open(WORLD / g["file"]))[..., 2].astype(float)))


def shade_at(p):
    """What the ground shader reads for the shadow of a building or the shade of a tree, 0 to 255. Over 128 is dark."""
    for box, m in shade_maps:
        u = (p[0] - box[0]) / (box[2] - box[0]) * m.shape[1] - .5
        v = (p[1] - box[1]) / (box[3] - box[1]) * m.shape[0] - .5
        if 0 <= u < m.shape[1] - 1 and 0 <= v < m.shape[0] - 1:
            i, j = int(u), int(v)
            a, b = u - i, v - j
            return (m[j, i] * (1 - a) + m[j, i + 1] * a) * (1 - b) + (m[j + 1, i] * (1 - a) + m[j + 1, i + 1] * a) * b
    return 0.0


P = S["paws"]
paws, tracks = [], []


def shade_row(at, toes):
    """The last value of a paw: 0 in the light, 1 in the shade, else the shade at 9 x 9 points."""
    h = P["quad"] / 2
    c, sn = math.cos(toes), math.sin(toes)
    place = lambda u, v: (at[0] + c * u + sn * v, at[1] - sn * u + c * v)
    dark = [[shade_at(place(-h + i * h / 4, -h + j * h / 4)) for i in range(9)] for j in range(9)]
    lo, hi = min(map(min, dark)), max(map(max, dark))
    return "0" if hi <= 128 else "1" if lo > 128 else "".join("%02x" % round(v) for r in dark for v in r)


def save(rows):
    """Writes the file: the hand written half as it is, and one line for every kind of row."""
    data["rows"] = rows
    text = json.dumps({k: v for k, v in data.items() if k != "rows"}, indent="\t", ensure_ascii=False)
    rowtext = ",\n".join('\t\t"%s": %s' % (k, json.dumps(v, separators=(",", ":"))) for k, v in rows.items())
    text = re.sub(r"\[\s+([^\[\]{}]*?)\s+\]", lambda m: "[" + re.sub(r"\s*\n\s*", " ", m.group(1)) + "]", text)
    FILE.write_text(text[:-2] + ',\n\t"rows": {\n' + rowtext + "\n\t}\n}\n", encoding="utf8", newline="\n")
    load(FILE)


if sys.argv[1:] == ["paws"]:
    ways = [(tuple(a), tuple(b), w["width"] / 2) for w in load(WORLD / "walks.json") if w["kind"] == "walk" for a, b in zip(w["line"], w["line"][1:])]
    clear = lambda p: all(gap(p, on_seg(p, a, b)) > h + 1.1 for a, b, h in ways)
    moved = 0
    for row in data["rows"]["paws"]:
        at, d = tuple(row[:2]), (math.sin(row[2]), math.cos(row[2]))
        if not clear(at):
            others = [q[:2] for q in data["rows"]["paws"] if q is not row]
            at = next((q for q in (add(at, d, s * k) for k in (x * .25 for x in range(1, 33)) for s in (1, -1))
                       if clear(q) and all(gap(q, o) > P["least"] for o in others)), at)
            moved += at != tuple(row[:2])
            print("paw at", row[:2], "to", [round(v, 2) for v in at], "" if clear(at) else "STILL ON A CROSSING")
        row[0], row[1], row[5] = round(at[0], 2), round(at[1], 2), shade_row(at, row[2])
    around = [(math.cos(k * math.pi / 4) * .8, math.sin(k * math.pi / 4) * .8) for k in range(8)]
    for kind in ("lamps", "meters", "pots", "benches", "racks"):
        for row in [r for r in data["rows"][kind] if all(under(add(r, q)) == ROAD for q in around)]:
            data["rows"][kind].remove(row)
            print("taken off the way in of a deck:", kind, row[:2])
    save(data["rows"])
    print("paws %d, moved %d, in half shade %d" % (len(data["rows"]["paws"]), moved, sum(len(r[5]) > 1 for r in data["rows"]["paws"])))
    sys.exit()


def lay_paws(track, line, off, s0, s1):
    """A row of paws in a lane, `off` meters to the right of the middle line, toes back to the start of the line."""
    many = round((s1 - s0) / P["gap"]) + 1
    n = 0
    for k in range(many):
        s = s0 + (s1 - s0) * k / (many - 1) + (rnd.uniform(-1, 1) * P["jitter"] if 0 < k < many - 1 else 0)
        p, _ = line.spot(s)
        d = line.way(s)
        at = add(p, right(d), off + rnd.uniform(-1, 1) * P["side"])
        toes = yaw_of((-d[0], -d[1])) + math.radians(rnd.uniform(-1, 1) * P["turn"])
        h = P["quad"] / 2
        if any(gap(at, q[:2]) < P["least"] for q in paws) or any(gap(at, on_seg(at, a, b)) < w + h and not own(a, b, line) for a, b, w in segs):
            continue                   # in a crossing, or on top of the row of the other lane
        row = [round(at[0], 2), round(at[1], 2), round(toes, 3), rnd.randrange(3) if not paws else (paws[-1][3] + rnd.randint(1, 2)) % 3, len(tracks)]
        row.append(shade_row(at, toes))
        paws.append(row)
        n += 1
    tracks.append(dict(id=track, court=track.startswith("court"), many=n))


def own(a, b, line):
    """Is this piece of street the one the paws lie on?"""
    m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    return any(gap(m, on_seg(m, p, q)) < .3 for p, q in zip(line.p, line.p[1:]))


def piece(s, a, b):
    line = s["line"]
    i, j = (min(range(len(line)), key=lambda k: gap(line[k], c)) for c in (a, b))
    return line[i:j + 1] if i < j else line[j:i + 1][::-1]


court = [s for s in streets if s["name"] == "North Court Street"]
one = sorted((s for s in court if s["kind"] == "oneway"), key=lambda s: sum(p[0] for p in s["line"]) / len(s["line"]))
top, low = C["irvine"][1], C["tuscaloosa"][1]
fork = (107.53, 429.95)
for s, name in ((one[0], "court_west"), (one[-1], "court_east")):
    ln = Line(piece(s, (-1.33, 231.04), fork), s["width"] / 2)
    lay_paws(name, ln, 0.0, P["start"], ln.long - 6)
two = street("Court", fork, low)
for off, name in ((-1, "court_north"), (1, "court_south")):
    lay_paws(name, two, off * two.half / 2, 14 if off < 0 else 22, 62 if off < 0 else 70)
pine = street("Pine", C["irvine"][0], C["tuscaloosa"][0])
for off, name in ((-1, "pine_north"), (1, "pine_south")):
    lay_paws(name, pine, off * pine.half / 2, P["start"] if off < 0 else P["start"] + P["gap"] / 2, pine.long - P["end"] - (0 if off < 0 else P["gap"] / 2))
irv = sorted((s for s in streets if s["name"] == "East Irvine Avenue" and s["kind"] == "oneway"), key=lambda s: sum(p[1] - p[0] * -.52 for p in s["line"]) / len(s["line"]))
for s, name in ((irv[0], "irvine_north"), (irv[-1], "irvine_south")):
    ln = Line(piece(s, C["irvine"][1], C["irvine"][0]), s["width"] / 2)
    lay_paws(name, ln, 0.0, P["start"], ln.long - P["start"])
rows["tracks"], rows["paws"] = tracks, paws

# ---------------------------------------------------------------- where a thing may stand

placed = []            # x, z, radius of all that stops a ride


def free(p, r, wall=1.6, walk=True, tree=1.5, room=1.3):
    if off_road(p) < r + .12 or to_wall(p) < r + wall:
        return False
    for k in range(8):
        q = add(p, (math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)), r + .55)
        if under(q) == ROAD and off_road(q) > .6:
            return False               # the mouth of an alley or a lot
        if walk and under(add(p, (math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)), r + .1)) == WALK:
            return False
    if any(gap(p, q[:2]) < r + q[2] + room for q in placed):
        return False
    if any(gap(p, q) < r + S["stop_room"] for q in stops) or any(gap(p, k[:2]) < r + k[2] for k in keep):
        return False
    if any(gap(p, (t[0], t[1])) < r + tree for t in props["trees"] + props["markers"]):
        return False
    return True


def put(kind, p, yaw, r, extra=None, spots=None):
    rows.setdefault(kind, []).append([round(p[0], 2), round(p[1], 2), round(yaw, 3)] + (extra or []))
    for q in spots or [p]:
        placed.append((q[0], q[1], r))


# ---------------------------------------------------------------- the hanging lights of Mobile Street

L = S["lights"]
mob = street("Mobile", C["mobile"][1], C["mobile"][2])
poles = {}
for side in (-1, 1):
    want = [L["end"] + (mob.long - 2 * L["end"]) * k / 8 for k in range(9)]
    for k, s in enumerate(want):
        for d in sorted((x * .5 for x in range(-12, 13)), key=abs):
            p, w = mob.spot(s + d)
            q = add(p, right(w), side * (mob.half + L["off"]))
            if free(q, .16, wall=1.2, walk=False, tree=.8, room=1.0):
                poles.setdefault(side, []).append(q)
                put("poles", q, yaw_of(sub(p, q)), .16, [1 if k in (0, 8) else 0])
                break
        else:
            print("  no room for light pole", side, k)
rows["strings"] = []
for a, b in zip(poles[-1], poles[1]):
    rows["strings"].append([round(v, 2) for v in (*a, *b)])
for k in range(len(poles[-1]) - 1):
    a, b = (poles[-1][k], poles[1][k + 1]) if k % 2 == 0 else (poles[1][k], poles[-1][k + 1])
    rows["strings"].append([round(v, 2) for v in (*a, *b)])

# ---------------------------------------------------------------- corners: signals and pots

names = ["tuscaloosa", "tombigbee", "mobile", "tennessee"]
lines = {}
for r in names:
    for k in range(3):
        if (r, k) not in lines and C[r][k] != C[r][k + 1]:
            lines[(r, k)] = street(r.capitalize(), C[r][k], C[r][k + 1])
for c in range(4):
    for k in range(3):
        lines[(COL[c], k)] = street(COL[c].capitalize(), C[names[k]][c], C[names[k + 1]][c])


def arms(r, c):
    """The ways out of a corner: name, unit vector, half width."""
    out = {}
    k = names.index(r)
    for key, ln, rev in ((("w"), lines.get((r, c - 1)), True), (("e"), lines.get((r, c)) if c < 3 else None, False),
                         (("n"), lines.get((COL[c], k - 1)) if k else None, True), (("s"), lines.get((COL[c], k)) if k < 3 else None, False)):
        if ln:
            d = ln.way(ln.long - 8 if rev else 8, 6)
            out[key] = ((-d[0], -d[1]) if rev else d, ln.half)
    mean = lambda x, y: ((x[0] - y[0]) / 2, (x[1] - y[1]) / 2)
    for a, b in (("w", "e"), ("n", "s")):
        for x, y in ((a, b), (b, a)):
            if x not in out:
                out[x] = ((-out[y][0][0], -out[y][0][1]), out[y][1])
    return out


for r, c in S["signals"]["corners"]:
    a = arms(r, COL.index(c))
    mid = C[r][COL.index(c)]
    # a pole on two corners across from each other. Its arm hangs over the lanes that come toward it
    for x, y in (("n", "e"), ("s", "w")):
        best = None
        for off in (1.0, 1.4, 1.8, 2.4, 3.0):
            p = add(add(mid, a[x][0], a[y][1] + off), a[y][0], a[x][1] + off)
            if free(p, .2, wall=.9, walk=False, tree=.8):
                best = p
                break
        if best is None:
            print("  no room for a signal", r, c, x + y)
            continue
        way = (-a[y][0][0], -a[y][0][1])
        put("signals", best, yaw_of(way), .2, [round(a[x][1] * 1.35 + off, 2)])

for r in names:
    for c in range(4):
        a = arms(r, c)
        mid = C[r][c]
        for x in "ns":
            for y in "we":
                for o1, o2 in ((1.5, 3.4), (3.4, 1.5), (2.2, 5.0), (5.0, 2.2), (4.2, 4.2)):
                    p = add(add(mid, a[x][0], a[y][1] + o1), a[y][0], a[x][1] + o2)
                    if free(p, .4, wall=1.8):
                        put("pots", p, rnd.uniform(-3, 3), .4)
                        break

# ---------------------------------------------------------------- along the curb

in_park = lambda p: inside(p, [tuple(q) for q in S["park"]])
heart = [tuple(q) for q in S["heart"]]
rows["takes_benches"], rows["takes_racks"] = [], []
moved = {(b[0], b[1]): (b[2], b[3]) for b in S["moved"]}
for kind, r in (("benches", .55), ("racks", .5)):
    for b in props[kind]:
        p = (b[0], b[1])
        if not inside(p, heart) or in_park(p):
            continue
        rows["takes_" + kind].append([b[0], b[1]])
        p = moved.get(p, p)
        side = (math.cos(b[2]) * .5, -math.sin(b[2]) * .5)
        if all(free(add(p, side, k), .35, wall=.55, walk=False, tree=.8, room=1.0) for k in (-1, 0, 1)):
            put(kind, p, b[2], .35, spots=[add(p, side, k) for k in (-1, 1)])

A = S["along"]
cars = []
for key, ln in sorted(lines.items(), key=lambda kv: (kv[0][0] != "court", kv[0])):
    for side in (-1, 1):
        n = 0
        s = A["corner"] + (0 if side < 0 else A["lamp_gap"] / 2)
        while s < ln.long - A["corner"]:                  # lamps, one side and then the other
            for d in (0, 2, -2, 4, -4):
                p, w = ln.spot(s + d)
                q = add(p, right(w), side * (ln.half + A["lamp_off"]))
                if key[0] == "mobile" and key[1] == 1:
                    break                                 # the poles with the strings stand there
                if free(q, .2):
                    put("lamps", q, yaw_of((-right(w)[0] * side, -right(w)[1] * side)), .2, [1 if (n + (side > 0)) % 2 == 0 else 0])
                    n += 1
                    break
            s += A["lamp_gap"]
        if key[0] in S["cars"]["streets"]:
            s = A["corner"] + rnd.uniform(0, 6)
            while s < ln.long - A["corner"]:              # where a car could stand: straight curb, no driveway, no paw
                p, w = ln.spot(s)
                q = add(p, right(w), side * (ln.half - S["cars"]["off"]))
                curb = [add(add(p, w, k), right(w), side * (ln.half + 1.3)) for k in (-3.4, -1.5, 0, 1.5, 3.4)]
                if all(under(c) != ROAD for c in curb) and all(gap(q, x[:2]) > 5.5 for x in paws) and all(gap(q, x) > 4.5 for x in stops):
                    cars.append((key, side, s, q, w if side > 0 else (-w[0], -w[1])))
                s += 6.2
rnd.shuffle(cars)
cars.sort(key=lambda c: S["cars"]["streets"].index(c[0][0]) // 2)
taken, per = [], {}
for key, side, s, q, w in cars:
    body = [add(q, w, k) for k in (-1.25, 0, 1.25)]
    if any(gap(c, x[:2]) < .92 + x[2] + .9 for c in body for x in placed):
        continue                       # no narrow slot between a car and a lamp
    if len(taken) >= S["cars"]["many"] or per.get((key, side), 0) >= S["cars"]["most_a_side"]:
        continue
    per[(key, side)] = per.get((key, side), 0) + 1
    n = len(taken)
    taken.append(q)
    placed += [(*c, .92) for c in body]
    rows.setdefault("cars", []).append([round(q[0], 2), round(q[1], 2), round(yaw_of(w), 3), n % 3, (n * 5 + 1) % 6])

for key, ln in sorted(lines.items()):
    if key[0] in A["meter_streets"]:
        for side in (-1, 1):                              # twin head meters, one for two cars
            s = A["corner"] + 3
            while s < ln.long - A["corner"]:
                p, w = ln.spot(s)
                q = add(p, right(w), side * (ln.half + A["meter_off"]))
                if not (key[0] == "mobile" and key[1] == 1) and free(q, .1, tree=.8, room=1.1):
                    put("meters", q, yaw_of((-right(w)[0] * side, -right(w)[1] * side)), .1)
                s += A["meter_gap"]
    if key[0] in A["bench_streets"]:
        for side in (-1, 1):
            for s in (ln.long * .33, ln.long * .7):
                p, w = ln.spot(s)
                q = add(p, right(w), side * (ln.half + A["bench_off"]))
                if len([b for b in rows["benches"] if gap(b, q) < 14]) == 0 and all(free(add(q, w, k), .35) for k in (-.5, .5)):
                    put("benches", q, yaw_of((right(w)[0] * side, right(w)[1] * side)), .35, spots=[add(q, w, k) for k in (-.5, .5)])

# ---------------------------------------------------------------- the painted alley

Y = S["alley"]
al = Line([tuple(p) for p in Y["line"]], 2.5)


def ray(p, d, most=9.0):
    """The first wall from p in the way d: meters, the wall."""
    best = None
    for h in homes:
        for a, b in zip(h["shape"], h["shape"][1:] + h["shape"][:1]):
            e = sub(b, a)
            den = d[0] * e[1] - d[1] * e[0]
            if abs(den) < 1e-9:
                continue
            t = ((a[0] - p[0]) * e[1] - (a[1] - p[1]) * e[0]) / den
            u = ((a[0] - p[0]) * d[1] - (a[1] - p[1]) * d[0]) / den
            if 0 < t < most and 0 <= u <= 1 and (best is None or t < best[0]):
                best = (t, tuple(a), tuple(b))
    return best


rows["alley_strings"], hooks, s, side = [], [], Y["start"], 1
while s < al.long - 4:
    p, w = al.spot(s)
    hit = ray(p, tuple(v * side for v in right(w)))
    if hit:
        hooks.append(tuple(round(v, 2) for v in add(p, right(w), side * (hit[0] - .1))))
        side = -side
    s += Y["string_gap"] if hit else 1.5
for a, b in zip(hooks, hooks[1:]):
    if gap(a, b) < 16:
        rows["alley_strings"].append([*a, *b])
rows["murals"] = []
for name, s, side in Y["pictures"]:
    done = False
    for d in sorted((x * .5 for x in range(-24, 25)), key=abs):
        p, w = al.spot(s + d)
        r = tuple(v * side for v in right(w))
        a, b = ray(add(p, w, -Y["wide"] / 2 - .4), r), ray(add(p, w, Y["wide"] / 2 + .4), r)
        m = ray(p, r)
        if a and b and m and abs(a[0] - b[0]) < .5 and abs(a[0] - m[0]) < .3:
            q = add(p, r, m[0])
            e = sub(add(add(p, w, Y["wide"] / 2), r, b[0]), add(add(p, w, -Y["wide"] / 2), r, a[0]))
            n = (e[1] / math.hypot(*e), -e[0] / math.hypot(*e))
            n = n if dot(n, r) < 0 else (-n[0], -n[1])
            rows["murals"].append([name, round(q[0], 2), round(q[1], 2), round(yaw_of(n), 4)])
            done = True
            break
    if not done:
        print("  no wall for", name)
save(rows)

(OUT / "stops_d5.json").write_text("[]\n", encoding="utf8")
(OUT / "d5").mkdir(exist_ok=True)
need = [dict(x=b[0], z=b[1], words="props.json bench: take it out. street.gd draws a black one here.") for b in rows["takes_benches"]]
need += [dict(x=b[0], z=b[1], words="props.json rack: take it out. street.gd draws a black one here.") for b in rows["takes_racks"]]
p, _ = al.spot(al.long * .5)
need += [dict(x=round(p[0], 1), z=round(p[1], 1), line=Y["line"], width=5.0, words="The painted alley: paved and open for riders from Mobile Street to Tennessee Street."),
         dict(x=313.0, z=674.0, words="Mobile Street from Court to Seminary is a plaza with hanging lights: brick or pale paving from wall to wall reads best. The poles stand 0.55 m off the 5.5 m wide street."),
         dict(x=52.0, z=338.0, words="Paw prints lie in the lanes of Court Street (both one way halves and both lanes down to Tuscaloosa), Pine Street and Irvine Avenue. No crossing bars, arrows or stop lines under them: rows.paws of downtown_street.json, 1.1 m round each. After the new ground maps run tools/map/street_things.py once more: it reads the shade on the paws from the maps."),
         dict(x=200.0, z=606.0, words="Lamps, meters, pots and benches stand 0.5 to 1.7 m behind the curb of the nine blocks. Pave from curb to wall.")]
(OUT / "d5" / "ground.json").write_text("[\n " + ",\n ".join(json.dumps(r) for r in need) + "\n]\n", encoding="utf8")
print("paws %d (Court %d), in half shade %d" % (len(paws), sum(t["many"] for t in tracks if t["court"]), sum(len(q[5]) > 1 for q in paws)))
print(", ".join("%s %d" % (k, len(v)) for k, v in rows.items()), "%d KB" % (FILE.stat().st_size // 1024))
