"""The ground downtown (0.8.0): from Irvine Avenue south to Tennessee Street, with Pine Street in the west and Wood Avenue in the east.
bake_world.py and props.py read these. What the other pieces of downtown asked for is in downtown.json."""
import json, math
from pathlib import Path
from geo import inside, line_near, resample, simplify

DATA = json.load(open(Path(__file__).resolve().parent / "downtown.json", encoding="utf8"))
C = {k: [tuple(p) for p in v] for k, v in DATA["corners"].items()}        # street -> its corners with Pine, Court, Seminary and Wood
LOBES = [[(-26, 240), (134, 126), (263, 59), (404, 329), (439, 310), (597, 611), (617, 692), (183, 919), (-12, 547), (103, 486)],
         [(-117, 288), (-26, 240), (103, 486), (29, 568), (-12, 547)]]          # and what lies between Court and Pine Street
STREETS = [("North Pine Street", (-119.5, 282.7), (29.07, 567.76)), ("North Wood Avenue", (233.3, 81), (390.56, 382.1))]
NEAR = (-80.0, 40.0, 632.0, 930.0)             # its near map. bake_world.py shifts it onto the pixels of the first one
HOMES = [(-80.0, 400.0, 632.0, 930.0), (264.0, 40.0, 632.0, 400.0)]     # where the ride needs it: what the campus map does not cover
BRICKS = [C["tuscaloosa"][0], C["tuscaloosa"][3], C["tennessee"][3], C["tennessee"][0]]      # the nine blocks. Every walk in here is red brick
DECK = DATA["deck"]
PLAZA = "East Mobile Street"                   # from Court to Seminary: brick from wall to wall, no cars, strings of lights over it
ALLEY = [(311.0, 670.2), (313, 674), (364, 771), (368.6, 779.8)]      # the painted alley, from Mobile to Tennessee Street
STAIRS = {}                                    # the map's number -> a new line: the steps of the post office, now in the middle of its front
POST_STEPS = [(356.78, 583.77), (363.61, 580.21)]
UNDER_MARQUEE = (5.2, [(362.04, 658.19), (364.7, 663.3)])      # the corner of the theatre stands back under its sign
CHURCH_WALK = (2.5, [(468.39, 597.61), (476.61, 613.4)])
PARK_RINGS = {444644600, 444644605}            # two rings of the park's walks that are round floors now
SIDE = 3.4                                     # paving behind a curb with no wall near
REACH = 9.0                                    # a wall this near is a front: paved right up to it
SHOP_REACH = 16.0                              # and the wall of a shop this near
POCKET, NARROW = 45.0, 1.1                     # lawn of fewer square meters than this, or thinner than twice this, is paved over
MIN_WALK = 2.0

# buildings that keep their real name: public ones and churches. All others downtown are private
PUBLIC = {"Florence-Lauderdale Public Library", "US Post Office", "Florence City Hall", "Pope's Tavern Museum", "Lauderdale County Courthouse",
          "Florence Fire Department Headquarters Station 1", "American Legion Florence - Lauderdale Post #11", "Tombigbee Cashless Parking Deck"}
MARKERS_OUT = {"Regions Bank", "Wheeler Rifles", "Original Site of Fame Recording Studio",
               "Colonel Pickett Place 1833", "Edward and O'Neal Home"}      # homes of two officers of the Confederate army
MARKERS_NEW = {"Southall Drugs": "Roundabout Drugs"}
MARKERS_MOVE = {"Justice John McKinley Federal Building": (356.35, 568.21)}
PLACES = [("court_street_downtown", "Court Street", 200, 606, 30), ("mobile_plaza", "Mobile Plaza", 313, 674, 32), ("wilson_park", "Wilson Park", 354, 464, 42),
          ("shoals_theatre", "Shoals Community Theatre", 366.8, 655.4, 16), ("post_office", "Post Office", 357, 584, 22),
          ("kennedy_douglass", "Kennedy-Douglass Center for the Arts", 342.5, 394.2, 30), ("tombigbee_deck", "Tombigbee Parking Deck", 125, 675, 34),
          ("wood_avenue_homes", "Wood Avenue", 324.7, 283.8, 30)]


def deck_pit(inset=0.02):
    """The ground under the deck: the true rectangle garage.gd makes of its four rounded corners, a little inside the walls."""
    c, sub = DECK["corners"], lambda p, q: (p[0] - q[0], p[1] - q[1])
    mid = [sum(q[k] for q in c) / 4 for k in (0, 1)]
    e, f = sub(c[2], c[1]), sub(c[3], c[0])
    l = math.hypot(e[0] + f[0], e[1] + f[1])
    u = ((e[0] + f[0]) / l, (e[1] + f[1]) / l)
    v = (u[1], -u[0])
    a, d = (math.dist(c[2], c[1]) + math.dist(c[3], c[0])) / 4 - inset, (math.dist(c[0], c[1]) + math.dist(c[3], c[2])) / 4 - inset
    return [[round(mid[k] + u[k] * a * i + v[k] * d * j, 3) for k in (0, 1)] for i, j in ((-1, 1), (-1, -1), (1, -1), (1, 1))]


def deck_digs():
    """Ground that goes in front of a door lower than the street: the way in, and a strip over the sill so no lawn hangs in the door."""
    rows = []
    for d in DECK["doors"]:
        if d["side"] != "Tombigbee":
            continue
        y = round(min(q[2] for q in d["line"]) - 0.6, 2)
        rows.append(dict(corners=d["area"], y=y))
        (a, b, c, _), at = d["area"], d["line"][0]
        n, w = math.dist(b, c), math.dist(a, b)
        way, side = ((b[0] - c[0]) / n, (b[1] - c[1]) / n), ((b[0] - a[0]) / w, (b[1] - a[1]) / w)
        rows.append(dict(corners=[[round(at[k] + side[k] * i + way[k] * j, 2) for k in (0, 1)] for i, j in ((-3.1, 0.7), (3.1, 0.7), (3.1, -0.3), (-3.1, -0.3))], y=y))
    return rows


def is_town(p):
    return p[1] > 240 or p[0] > 264 or (p[0] > 90 and p[1] > 160)


def in_bricks(p):
    return inside(p, BRICKS)


def street_line(b, a, c, word):
    """The middle line of a street between two corners, over every piece of it on the map."""
    names = {w["t"]["name"] for w in b.ways if "highway" in w["t"] and word in w["t"].get("name", "").split(" ") and w["t"]["highway"] not in ("footway", "steps")}
    return b.chain(names, a, c)


def half_at(b, p):
    """Half the width of the street at p."""
    best = min(((line_near(p, w["line"])[0], w["w"]) for w in b.paths if w["kind"] == "road" and w["type"] != "service"), default=(9, 7))
    return best[1] / 2


def sides():
    """Every stretch of street with shops: its name, two corners, and the sides that are paved whatever stands there."""
    rows, names = [], ["tuscaloosa", "tombigbee", "mobile", "tennessee"]
    for r, n in enumerate(names):
        for k in range(3):
            rows.append((n.capitalize(), C[n][k], C[n][k + 1]))
    for k, n in enumerate(["Pine", "Court", "Seminary", "Wood"]):
        for r in range(3):
            rows.append((n, C[names[r]][k], C[names[r + 1]][k]))
    rows.append(("Court", (107.53, 429.95), C["tuscaloosa"][1]))
    return rows


def pave(b):
    """Paving from the curb to the walls of the shops, as straight strips along the street. A strip has three points across, so it stays under 6 m."""
    out, shops = [], set(DATA["shops"])
    areas = [d["area"] for d in DECK["doors"]]
    for word, a, c in sides():
        line = street_line(b, a, c, word)
        pts = resample(line, 1.0)
        for sgn in (-1, 1):
            got = []
            for i, p in enumerate(pts):
                q, r = pts[max(0, i - 2)], pts[min(len(pts) - 1, i + 2)]
                l = math.dist(q, r)
                n = (-(r[1] - q[1]) / l * sgn, (r[0] - q[0]) / l * sgn)
                half = half_at(b, p) if i % 6 == 0 or not got else got[-1]["half"]
                curb = (p[0] + n[0] * half, p[1] + n[1] * half)
                deep, own = None, False
                for s in range(1, int(SHOP_REACH * 4) + 1):
                    h = b.in_building((curb[0] + n[0] * s / 4, curb[1] + n[1] * s / 4))
                    if h:
                        own = h["id"] in shops or h["id"] == DECK["id"]
                        deep = s / 4 if own or s / 4 <= REACH else None
                        break
                here = (curb[0] + n[0] * 1.5, curb[1] + n[1] * 1.5)
                want = deep + 0.3 if deep and (own or in_bricks(here)) else SIDE if in_bricks(here) else None
                if i * 1.0 < 1.0 or i > len(pts) - 2:
                    want = None
                if want and any(inside((curb[0] + n[0] * v, curb[1] + n[1] * v), s) for s in areas for v in (0.5, 1.5, 3.0, 4.5)):
                    want = None                     # the deck paves its own doors
                got.append(dict(curb=curb, n=n, w=want, half=half))
            runs, cur = [], []
            for g in got:
                if g["w"] is None or cur and abs(g["w"] - cur[0]["w"]) > 1.2 and len(cur) >= 4:
                    runs.append(cur)
                    cur = []
                if g["w"] is not None:
                    cur.append(g)
            runs.append(cur)
            runs = [r for r in runs if len(r) >= 2]
            for k, r in enumerate(runs):
                wide = max(g["w"] for g in r)
                if k + 1 < len(runs) and math.dist(r[-1]["curb"], runs[k + 1][0]["curb"]) < 1.6:
                    r = r + runs[k + 1][:1]
                many = math.ceil(wide / 5.6)
                for m in range(many):
                    off, each = wide * (m + 0.5) / many, wide / many
                    l = simplify([(round(g["curb"][0] + g["n"][0] * off, 2), round(g["curb"][1] + g["n"][1] * off, 2)) for g in r], 0.04)
                    out.append((round(each + (0.2 if many > 1 else 0.0), 2), l))
    return out


def paths(b):
    """The new ways: kind, width, line, more marks."""
    rows = [("walk", w, l, dict(paved=True)) for w, l in pave(b)]
    rows.append(("walk", *UNDER_MARQUEE, dict(paved=True)))
    rows.append(("walk", *CHURCH_WALK, {}))
    rows += [("walk", MIN_WALK, [tuple(p) for p in l], {}) for l in DATA["front_walks"]]
    rows.append(("road", 5.0, ALLEY, {}))
    for d, name in zip(DECK["doors"], ("Pine", "Tombigbee")):
        end, was = d["line"][-1][:2], d["line"][-2][:2]
        l = math.dist(end, was)
        way = ((end[0] - was[0]) / l, (end[1] - was[1]) / l)
        wide = math.dist(d["area"][0], d["area"][1])
        far = min((s for s in (x * 0.25 for x in range(4, 80)) if any(w["kind"] == "road" and w["type"] != "service" and line_near((end[0] + way[0] * s, end[1] + way[1] * s), w["line"])[0] < w["w"] / 2 for w in b.paths)), default=6)
        rows.append(("apron", round(wide, 2), [(round(end[0] - way[0] * 0.4, 2), round(end[1] - way[1] * 0.4, 2)), (round(end[0] + way[0] * (far + 0.6), 2), round(end[1] + way[1] * (far + 0.6), 2))], {}))
    return rows


def pockets(b):
    """Paving for the scraps of lawn the strips leave between a walk and a wall of the nine blocks and along the painted alley, as
    short strips that lie as the blocks do. b has every path, lot and building by now."""
    import numpy as np
    from scipy import ndimage as ndi
    px = 0.25
    walk, road, _, _, solid = b.layers(NEAR, px, shadow=False)
    o, ax = BRICKS[0], BRICKS[1]
    l = math.dist(o, ax)
    u, v = ((ax[0] - o[0]) / l, (ax[1] - o[1]) / l), (-(ax[1] - o[1]) / l, (ax[0] - o[0]) / l)
    if (BRICKS[3][0] - o[0]) * v[0] + (BRICKS[3][1] - o[1]) * v[1] < 0:
        v = (-v[0], -v[1])
    wide, deep = l + 12, max((q[0] - o[0]) * v[0] + (q[1] - o[1]) * v[1] for q in BRICKS) + 12
    # a picture that lies as the blocks do
    A, B = np.meshgrid(np.arange(-12, wide, px), np.arange(-12, deep, px))
    X, Z = o[0] + A * u[0] + B * v[0], o[1] + A * u[1] + B * v[1]
    I, J = ((X - NEAR[0]) / px).astype(int), ((Z - NEAR[1]) / px).astype(int)
    pick = lambda m: m[J.clip(0, m.shape[0] - 1), I.clip(0, m.shape[1] - 1)]
    W, R, S = pick(walk), pick(road), pick(solid)
    lawn = ~(W | R | S)
    k = int(NARROW / px)
    disc = np.hypot(*np.mgrid[-k:k + 1, -k:k + 1]) <= k + 0.1
    label, n = ndi.label(lawn)
    size = np.bincount(label.ravel()) * px * px
    scrap = lawn & ((size[label] < POCKET) | ~ndi.binary_opening(lawn, disc))
    alley = np.zeros_like(lawn)
    for p, q in zip(ALLEY, ALLEY[1:]):
        d = (q[0] - p[0], q[1] - p[1])
        t = (((X - p[0]) * d[0] + (Z - p[1]) * d[1]) / (d[0] ** 2 + d[1] ** 2)).clip(0, 1)
        alley |= np.hypot(X - p[0] - d[0] * t, Z - p[1] - d[1] * t) < 3.5
    near = ndi.binary_dilation(pick(b.paved_mask(NEAR, px)) | alley, iterations=3)
    label, n = ndi.label(scrap)
    good = np.zeros(n + 1, bool)
    good[np.unique(label[near & scrap])] = True
    good[0] = False
    scrap &= good[label]
    out, row = [], 6                                    # a strip for every 1.5 m
    for j in range(0, scrap.shape[0], row):
        line = scrap[j:j + row].any(axis=0)
        ends = np.flatnonzero(np.diff(np.concatenate([[0], line.astype(np.int8), [0]])))
        for a, c in ends.reshape(-1, 2):
            if (c - a) * px >= 0.5 or scrap[j:j + row, a:c].sum() > 4:
                f, t, m = a * px - 12 - 0.2, c * px - 12 + 0.2, (j + row / 2) * px - 12
                out.append((row * px + 0.16, [(round(float(o[0] + g * u[0] + m * v[0]), 2), round(float(o[1] + g * u[1] + m * v[1]), 2)) for g in (f, t)]))
    b.notes.append(f"scraps of lawn paved over: {scrap.sum() * px * px:.0f} m2 in {len(out)} strips")
    return out


def not_here(p, kind="trees"):
    """Why nothing may stand at p, or None."""
    for q in DATA["trees_out"] if kind == "trees" else DATA["out"].get(kind, []):
        if math.dist(p, q) < 0.35:
            return "asked for"
    for s in DATA["keep_free"]:
        if inside(p, s) or line_near(p, s + s[:1])[0] < (2.0 if kind == "trees" else 1.0):
            return "a way that stays free"
    if kind == "trees" and any(math.dist(p, t[:2]) < t[2] for t in DATA["tents"]):
        return "a tent of the fair"


def paint(b):
    """White paint that the ground maps cannot hold: stop lines and the marks of the parking spots along the curb. Rows of x, z, x, z and width."""
    from geo import cross
    things = json.load(open(Path(__file__).resolve().parents[2] / "data" / "downtown_street.json", encoding="utf8"))["rows"]
    paws, cars, out = [p[:2] for p in things["paws"]], [c[:2] for c in things["cars"]], []
    zebra = [(p["line"], p["w"]) for p in b.paths if p["side"] == "crossing"]
    roads = [(w["line"], w["w"] / 2, w["type"]) for w in b.paths if w["kind"] == "road"]

    def add(p, q, w):
        if all(line_near(c, [p, q])[0] > 1.3 for c in paws) and b.in_bounds(p, 1.0):
            out.append([round(v, 2) for v in (*p, *q)] + [w])

    for word, a, c in sides():
        line = street_line(b, a, c, word)
        pts = resample(line, 0.5)
        marks = [any(min(line_near(p, l)[0] for l in [z]) < w / 2 + 0.3 for z, w in zebra) for p in pts]
        side = lambda i, sgn: ((lambda q, r: (-(r[1] - q[1]) / math.dist(q, r) * sgn, (r[0] - q[0]) / math.dist(q, r) * sgn))(pts[max(0, i - 4)], pts[min(len(pts) - 1, i + 4)]))
        plaza = word == "Mobile" and a == C["mobile"][1]
        one_way = plaza or half_at(b, pts[len(pts) // 2]) < 3
        if plaza:
            continue
        # a stop line before each corner, on the right hand half of the street
        for ends, sgn in ((range(0, 40), -1), (range(len(pts) - 1, len(pts) - 41, -1), 1)):
            last = max((k for k, i in enumerate(ends) if marks[i]), default=None)
            k = last + 3 if last is not None else 17
            i = list(ends)[min(k, 39)]
            p, n, h = pts[i], side(i, sgn), half_at(b, pts[i])
            add((p[0] + n[0] * (0.25 if not one_way else -h + 0.6), p[1] + n[1] * (0.25 if not one_way else -h + 0.6)), (p[0] + n[0] * (h - 0.55), p[1] + n[1] * (h - 0.55)), 0.42)
        if word not in ("Court", "Seminary", "Tombigbee", "Tuscaloosa"):
            continue
        for sgn in (-1, 1):
            h = half_at(b, pts[len(pts) // 2])
            own = [i for i, p in enumerate(pts) for q in cars if math.dist((p[0] + side(i, sgn)[0] * (h - 1.12), p[1] + side(i, sgn)[1] * (h - 1.12)), q) < 0.3]
            first = (own[0] + 6) % 12 if own else 6            # a mark every 6 m, and a parked car stands between two of them
            row = []
            for i in range(first, len(pts), 12):
                p, n = pts[i], side(i, sgn)
                curb = (p[0] + n[0] * (h - 0.5), p[1] + n[1] * (h - 0.5))
                edge = (p[0] + n[0] * (h - 2.35), p[1] + n[1] * (h - 2.35))
                past = (p[0] + n[0] * (h + 1.2), p[1] + n[1] * (h + 1.2))
                near = any(line_near(q, l)[0] < hw + 0.8 for q in (past,) for l, hw, t in roads) or min(i, len(pts) - i) < 24 or any(marks[max(0, i - 3):i + 4])
                row.append(None if near else (edge, curb))
            for k, m in enumerate(row):
                if m and (k and row[k - 1] or k + 1 < len(row) and row[k + 1]):
                    add(*m, 0.12)
    b.notes.append(f"paint downtown: {sum(r[4] > 0.3 for r in out)} stop lines, {sum(r[4] < 0.3 for r in out)} parking marks")
    bad = [q for q in paws if any(line_near(q, z)[0] < w / 2 + 1.1 for z, w in zebra)]
    b.notes.append(f"paw prints on a crossing: {bad}")
    return out
