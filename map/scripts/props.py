"""Trees, benches, racks, lamps, markers and place names for bake_world.py."""
import math, re
import numpy as np
from scipy import ndimage as ndi
from geo import Mask, length, line_near, resample, yaw_of

PX = 0.5
TREES_IN, TREES_OUT = 450, 2200
QUADS = [(47, 27, 75), (0, 0, 60), (20, -95, 80), (45, -128, 45), (-35, 185, 40), (-60, -90, 60)]   # x, z, radius: full tree cover here
CLEAR = [(-43.6, -64.2, 15), (47, 27, 20), (-12, 205, 9)]                                           # the amphitheater, the plaza, the Founded 1830 sign

# the view of a hall from its main door: door x, z and the way out. 14 m wide and 40 m long
FRONTS = {"Wesleyan Hall": (20.4, -170.6, .995, .100), "Bibb Graves Hall": (20.7, -21.7, .477, .879), "Rogers Hall": (-34.0, 165.0, .548, .837)}
FRONT_WIDE, FRONT_LONG, FRONT_MAPPED = 14.0, 40.0, 20.0
HOME_GAP = 1.5                         # props stay this far from every building and shelter. The 0.5 m grid can eat 0.4 of it


def in_front(p, long):
    for x, z, dx, dz in FRONTS.values():
        u, v = p[0] - x, p[1] - z
        if -1 < u * dx + v * dz < long and abs(u * dz - v * dx) < FRONT_WIDE / 2:
            return True
    return False


def make_props(b):
    import bake_world as bw
    box = bw.BOX
    walk, road, _, sb, solid = b.layers(box, PX, shadow=False)
    m = Mask(box, PX)
    for w in b.walls:
        m.line(w["line"], 0.3)
    for d in b.decks:
        m.line(d["line"], d["width"])
    for x, z, r in bw.WATER:
        m.disc(x, z, r)
    m.poly(b.habitat)
    for s in b.stadium:
        m.poly(s)
    bx, by, br = b.campus["stadium"]["baseball"]
    m.disc(bx, -by, br)
    for a in b.campus["areas"]:
        if a["kind"] in ("leisure=pitch", "natural=water", "leisure=playground", "landuse=recreation_ground", "leisure=stadium"):
            m.poly([(p[0], -p[1]) for p in a["shape"]])
    hard = solid | m.arr()
    homes = Mask(box, PX)
    for h in b.buildings:
        homes.poly(h["shape"])

    def dist(mask):
        return ndi.distance_transform_edt(~mask).astype(np.float32) * PX
    far, hard_d, walk_d, road_d, home_d = dist(walk | road | sb | hard), dist(hard), dist(walk), dist(road), dist(homes.arr())

    def at(a, p):
        return float(a[min(max(int((p[1] - box[1]) / PX), 0), a.shape[0] - 1), min(max(int((p[0] - box[0]) / PX), 0), a.shape[1] - 1)])

    def within(p):
        return box[0] < p[0] < box[2] and box[1] < p[1] < box[3]

    def nudge(p, ok):
        """The nearest spot within 8 m that passes ok, or None."""
        if ok(p):
            return p
        s = np.arange(-8, 8.1, .5)
        c = [(math.hypot(i, j), (p[0] + float(i), p[1] + float(j))) for i in s for j in s if ok((p[0] + i, p[1] + j))]
        return min(c)[1] if c else None

    rng, points, trees, cell = b.rng, b.campus["points"], [], {}

    def free(p, gap):
        i, j = int(p[0] // 5), int(p[1] // 5)
        return all(math.dist(p, q) >= gap for u in (-1, 0, 1) for v in (-1, 0, 1) for q in cell.get((i + u, j + v), []))

    def add(p, kind, scale):
        trees.append([round(p[0], 1), round(p[1], 1), kind, round(scale, 2)])
        cell.setdefault((int(p[0] // 5), int(p[1] // 5)), []).append(p)

    # the mapped trees first. The drawn walks can be wider than the real ones, so a few step aside
    moved = 0
    for t in points:
        p = (t["x"], -t["y"])
        if t["kind"] != "tree" or not within(p):
            continue
        if in_front(p, FRONT_MAPPED):
            b.notes.append(f"mapped tree left out of a hall front at {p}")
            continue
        q = nudge(p, lambda q: at(far, q) >= 0.7 and at(home_d, q) >= HOME_GAP)
        if q is None:
            b.notes.append(f"mapped tree dropped at {p}")
            continue
        moved += q != p
        add(q, 0, rng.uniform(1.0, 1.3))
    b.notes.append(f"mapped trees {len(trees)}, moved off a walk {moved}")

    court = [l for l in b.street("North Court Street", "Court Street", "Short Court Street")]

    def want(p, inner):
        if inner:
            if any(math.dist(p, c[:2]) < c[2] for c in CLEAR):
                return 0.0
            return 1.0 if any(math.dist(p, q[:2]) < q[2] for q in QUADS) else 0.45
        return 1.0 if any(line_near(p, l)[0] < 14 for l in court) else 0.3
    for inner, count, area in ((True, TREES_IN, (-380, -260, 260, 310)), (False, TREES_OUT, box)):
        n = tries = 0
        while n < count and tries < 400000:
            tries += 1
            p = (rng.uniform(area[0] + 4, area[2] - 4), rng.uniform(area[1] + 4, area[3] - 4))
            if b.in_bounds(p) != inner or at(far, p) < 2.6 or at(hard_d, p) < 3.2 or at(home_d, p) < 3.2 or in_front(p, FRONT_LONG) or not free(p, 5.0) or rng.random() > want(p, inner):
                continue
            magnolia = 0.6 if math.dist(p, (-35, 158)) < 45 else 0.12      # magnolias frame Rogers Hall
            kind = 1 if rng.random() < magnolia else 2 if rng.random() < 0.18 else 0
            add(p, kind, rng.uniform(0.6, 0.85) if kind == 2 else rng.uniform(0.8, 1.35))
            n += 1
        b.notes.append(f"seeded trees {'inside' if inner else 'outside'} the bounds: {n}")

    walks = [p for p in b.paths if p["kind"] == "walk"]

    def spots(kinds, gap):
        """Mapped points of these kinds, set beside the walk and turned to face it."""
        out = []
        for t in points:
            p = (t["x"], -t["y"])
            if t["kind"] not in kinds or not within(p):
                continue
            p = nudge(p, lambda q: at(walk_d, q) >= gap and at(road_d, q) >= 0.5 and at(hard_d, q) >= 0.5 and at(home_d, q) >= HOME_GAP)
            if p is None:
                b.notes.append(f"no free spot for {t['kind']} at {(t['x'], -t['y'])}")
                continue
            q = min((line_near(p, w["line"]) for w in walks), key=lambda r: r[0])[1]
            out.append([round(p[0], 1), round(p[1], 1), yaw_of(q[0] - p[0], q[1] - p[1]), t["name"]])
        return out
    benches = [s[:3] for s in spots(("bench",), 0.5)]
    racks = [s[:3] for s in spots(("bicycle_parking",), 0.8)]
    markers = [s for s in spots(("marker", "yes", "mark", "information", "district"), 0.7) if s[3]]

    lamps = []
    for w in sorted(walks, key=lambda w: -length(w["line"])):
        if w["side"] == "crossing" or length(w["line"]) < 30 or not b.in_bounds(w["line"][len(w["line"]) // 2]):
            continue
        r, side = resample(w["line"], 14.0), 1
        for a, c in list(zip(r, r[1:]))[::2]:
            l = math.dist(a, c)
            if l < 1:
                continue
            for sgn in (side, -side):
                n = (-(c[1] - a[1]) / l * sgn, (c[0] - a[0]) / l * sgn)
                p = (a[0] + n[0] * (w["w"] / 2 + 0.7), a[1] + n[1] * (w["w"] / 2 + 0.7))
                clear = all(math.dist(p, q[:2]) > 18 for q in lamps) and all(math.dist(p, q[:2]) > 2 for q in trees) and all(math.dist(p, q[:2]) > 1.5 for q in benches + racks + markers)
                if clear and at(far, p) >= 0.4 and at(home_d, p) >= HOME_GAP and b.in_bounds(p):
                    lamps.append([round(p[0], 1), round(p[1], 1), yaw_of(-n[0], -n[1])])
                    side = -side
                    break
    return dict(trees=trees, benches=benches, lamps=lamps, racks=racks, markers=markers)


def make_places(b):
    import bake_world as bw
    out, seen = [], set()

    def add(name, x, z, r):
        i = re.sub(r"[^a-z0-9]+", "_", name.lower().replace("'", "")).strip("_")
        if i not in seen:
            seen.add(i)
            out.append(dict(id=i, name=name, x=round(x, 1), z=round(z, 1), r=round(r)))
    # shorter or newer names, from research 01
    better = {"Guillot University Center (GUC)": "Guillot University Center", "Powers Hall (International Student Services)": "Powers Hall",
              "The Commons": "Gunn University Commons", "Flowers Hall": "CB&S Bank Arena"}
    add("Harrison Plaza", 47, 27, 20)
    add("Crocker Fountain", 0, 0, 12)
    add("Smith Bell Tower", 45.5, -128.5, 14)
    add(bw.HABITAT, 82, -4, 24)
    for h in b.buildings:
        if h["name"] and (h["tone"] == "campus" or h["kind"] == "church" or h["name"] in ("Parking Garage", "Pope's Tavern Museum")):
            xs, zs = [p[0] for p in h["shape"]], [p[1] for p in h["shape"]]
            add(better.get(h["name"], h["name"]), (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2, math.hypot(max(xs) - min(xs), max(zs) - min(zs)) / 2 + 6)
    streets = {}
    for w in b.ways:
        t = w["t"]
        if t.get("name") and t.get("highway") in bw.WIDTH and t["highway"] not in ("footway", "steps"):
            streets.setdefault(t["name"], []).extend(p for p in resample(w["line"], 5.0) if bw.BOX[0] < p[0] < bw.BOX[2] and bw.BOX[1] < p[1] < bw.BOX[3])
    for n, pts in sorted(streets.items()):
        if pts:
            near = [p for p in pts if b.in_bounds(p)] or pts
            c = (sum(p[0] for p in near) / len(near), sum(p[1] for p in near) / len(near))
            c = min(near, key=lambda p: math.dist(p, c))
            add(n, c[0], c[1], 18)
    return out
