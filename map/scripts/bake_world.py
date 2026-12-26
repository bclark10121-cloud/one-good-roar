"""Bakes the ride world into data/world/ and data/places.json.

    python tools/map/bake_world.py <folder with campus.json, osm_raw.json, dem.tif>

Map data (c) OpenStreetMap contributors, ODbL 1.0. Heights: USGS 3DEP, public domain.
Out: world meters, x east, z south (z = -north). The file layout is in the 0.1.0 common brief,
plus `edges`, `brick`, `water` and `lift` in world.json, `road` in decks.json and walks.json.
The same input always gives the same files."""
import hashlib, json, math, random, re, sys, zlib
from pathlib import Path
import numpy as np
import downtown
import west
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from exact import Field, pack as to_bytes
from geo import (area, cross, inside, length, line_near, rect_area, resample, seg_near, simplify, simplify_ring, trace, yaw_of, Mask, shrink, signed)

HERE = Path(__file__).resolve().parent
GAME = HERE.parent.parent
OUT = GAME / "data" / "world"
LA0, LO0 = 34.8074, -87.67922
KY = 110940.0
KX = 111320 * math.cos(math.radians(LA0))
BOX = (-984.0, -620.0, 840.0, 1208.0)          # x0, z0, x1, z1: what the height file covers
HSTEP = 2.0
HSCALE = 0.001
WIDTH = dict(footway=2.6, steps=2.6, service=4.5, residential=7.0, unclassified=7.0, tertiary=8.5,
             tertiary_link=6.0, secondary=10.0, trunk=13.0, trunk_link=6.0)
MIN_WALK = 2.0                                 # walks and stairs mapped narrower than this look thin from the saddle
BRICK = [(47.0, 27.0, 17.0), (0.0, 0.0, 9.0)]  # x, z, radius of the plaza paving
# the paving of the memorial court: a half ellipse round the stage. The same numbers as data/landmarks/memorial_court.json
COURT = json.load(open(GAME / "data" / "landmarks" / "memorial_court.json", encoding="utf8"))
WATER = [(47.0, 27.0, 7.0), (0.0, 0.0, 2.5)]   # fountain basins
BOUND_PUSH = 12.0
# the ride also reaches the halls just outside the ring of streets: Coby Hall and the Science Building
LOBES = [[(-62, 262), (-62, 338), (-30, 347), (22, 347), (30, 326), (22, 262)], [(-296, -60), (-296, 62), (-352, 74), (-421, 44), (-421, 8), (-352, -60)]]
# the ground north of Circular Road: the dorms, the recreation center and the parking deck. These streets are in, 12 m past their middle
NORTH_STREETS = [("North Pine Street", (-343.2, -143.6), (-457, -370)), ("Olive Street", (-278, -257), (-323, -348)), ("West Hawthorne Street", (-323, -348), (-228, -399)),
                 ("Willingham Road", (-228, -399), (-113, -235))]
NORTH_ENDS = [[(-323.0, -347.6), (-359.0, -416.0)], [(-457.0, -370.0), (-463.0, -383.0)]]     # and these stretches of Olive and Pine Street, up to behind Mattielou Hall
NORTH_LOBE = [(-349, -80), (-343, -144), (-420, -293), (-457, -370), (-463, -393), (-450, -396), (-386, -429.5), (-372, -427), (-359, -416), (-323, -348), (-228, -399), (-185, -308),
              (-149, -251), (-113, -235), (-169, -190), (-235, -139), (-287, -105)]
WALL_GAP = 1.5
SHADE_SLIDE = 0.34                             # a shadow slides this share of the height of a tree to the east and the south
LIFT = 0.06                                    # walks and brick sit this far above the lawn
FLOOR, FLOOR_ADD = 3.7, 1.2
NEAR_RANGE, FAR_RANGE = 1.28, 12.0             # the same as map_range in shaders/ground.gdshader: 1 cm a step near, 9 cm far
NEAR = (-682.0, -436.0, 264.0, 400.0)          # the near map
NEAR_PX = 0.34375
EDGE_STEP, EDGE_UNIT = 0.5, 0.02
# the Computing and Mathematics Building as rebuilt in 2025 (briefs/0.2.0/H5_MAP.md). Rides pass under its canopy and into the court
NEW_SOLID = {"Computing and Mathematics Building": [
    (-103.6, -149.3), (-92.4, -131.8), (-81.8, -138.6), (-86.3, -145.7), (-89.7, -143.5), (-97.2, -155.3), (-85.4, -162.9), (-73.4, -144.0), (-70.9, -145.6), (-63.9, -134.6),
    (-60.8, -136.5), (-57.7, -137.5), (-52.1, -141.0), (-53.2, -142.7), (-47.2, -146.5), (-64.4, -173.7), (-60.3, -176.3), (-62.7, -180.0), (-67.2, -177.2), (-67.7, -178.0),
    (-72.9, -174.8), (-75.4, -178.8), (-83.9, -173.4), (-80.5, -168.1), (-83.9, -165.9), (-84.7, -167.2), (-110.8, -150.6), (-108.1, -146.4)]}
PAVED = [
    [(-95.5, -136.9), (-100.1, -133.8), (-102.2, -130.3), (-101.9, -126.2), (-100.3, -122.5), (-98.0, -119.9), (-94.5, -118.8), (-90.4, -119.1), (-85.7, -120.6), (-80.4, -123.4),
     (-74.9, -127.0), (-70.0, -131.3), (-65.4, -137.0), (-70.9, -145.6), (-73.4, -144.0), (-77.9, -151.1), (-86.3, -145.7), (-81.8, -138.6), (-92.3, -131.9)],
    [(-97.2, -155.3), (-85.4, -162.9), (-77.9, -151.1), (-89.7, -143.5)]]
NEW_WALKS = [   # width, line. The first goes round the patio from the Stevens Hall walk, the second ties it to the stairs
    (4.2, [(-115.5, -148.9), (-109.6, -141.6), (-104.5, -138.2), (-104.2, -134.6), (-104.5, -130.9), (-104.3, -125.7), (-102.4, -121.2), (-99.3, -117.9), (-94.8, -116.4), (-89.9, -116.7),
           (-84.8, -118.4), (-79.1, -121.3), (-73.5, -125.0), (-68.2, -129.6), (-65.8, -132.5)]),
    (2.6, [(-68.2, -129.6), (-65.9, -124.2)])]
# LaGrange Hall, open since December 2026 and not on the map yet: middle and long way by the school's own map, size from 190 beds on 5 floors
LAGRANGE = dict(name="LaGrange Hall", mid=(-279.0, -139.0), along=(0.849, -0.528), shape=[(-29, -8.25), (-29, 8.25), (-7.5, 8.25), (-7.5, 10.4), (7.5, 10.4), (7.5, 8.25), (29, 8.25), (29, -8.25)])


def at_lagrange(a, o):
    """a meters along the hall, o meters out of its front, as x, z."""
    (x, z), (u, v) = LAGRANGE["mid"], LAGRANGE["along"]
    return (round(x + u * a - v * o, 2), round(z + v * a + u * o, 2))


_L = at_lagrange
NORTH_WALKS = [  # kind, width, line
    ("walk", 3.6, [_L(0, 10.9), _L(0, 13.2)]), ("steps", 3.6, [_L(0, 13.2), _L(0, 21.2)]), ("walk", 3.6, [_L(0, 21.2), _L(0, 31.8)]),
    ("walk", 2.6, [(-324.0, -126.0), _L(-38, 4), _L(-31, 11.9), _L(-7, 12.6), _L(0, 12.6), _L(7, 12.6), _L(33, 13), (-238.5, -146.5), (-217.5, -162.2), (-207.5, -148.4)]),
    ("walk", 4.8, [_L(-10, -12.2), _L(10, -12.2)]), ("walk", 4.8, [_L(-10, -16.8), _L(10, -16.8)]), ("walk", 3.0, [_L(0, -14.5), _L(0, -41.0)]), ("walk", 2.6, [_L(-10, -12.2), _L(-33, -10), _L(-38, 4)])]
# the paved ways of the parking deck. data/garage.json has its corners
GARAGE = json.load(open(GAME / "data" / "garage.json", encoding="utf8"))
DECK_WAYS = [(7.0, [(-177.6, -190.6), (-173.9, -185.6)]), (6.0, [(-188.8, -232.0), (-195.2, -240.6)]),
             (6.0, [(-195.2, -240.6), (-194.0, -243.4), (-190.6, -246.2), (-184.0, -251.4), (-176.0, -257.4), (-164.0, -266.6)])]
# the north way climbs to the second floor: x, z, height, half width. The hill beside it is dug away or filled up over DECK_BANK meters
DECK_GRADE = [(-188.8, -232.0, 28.46, 4.6), (-195.2, -240.6, 28.46, 4.6), (-190.6, -246.2, 28.46, 4.0), (-184.0, -251.4, 28.3, 3.6), (-168.6, -263.1, None, 3.6)]
DECK_BANK = 7.0
PIT_UNDER = 0.4
NEW_NAMES = {"Science Building": "Burford Science and Technology", "Stone Lodge": "Leo's Stone Lodge", "Parking Garage": "Parking Deck"}      # the ids stay, saves and landmarks hold them
TERRACE_WALL = [[(21.5, 138.4), (21.9, 131.0), (22.0, 125.6), (20.9, 122.4)], [(21.2, 142.2), (20.4, 146.6), (19.7, 149.4)]]   # the Commons, on both sides of its front steps
TERRACE_HIGH = 0.55
HABITAT = "George H. Carroll Lion Habitat"
PINE = 83096834                                # the Pine Street bridge and its two walks are one deck
PINE_WALKS = (1494842370, 1494842376)
FOOTBRIDGE = {443809761: "Guillot footbridge", 443853773: "Harrison footbridge", 444428091: "Stevens footbridge"}
SHELTERS = {"David B. Carroll Observatory", "Steven Carroll Observatory"}   # roofs over the walk at the lion yard. Rides pass under
ONE_WAY = 5.5                                  # one side of a divided street (Irvine Avenue, Court Street)
ISLAND = 1.5                                   # radius of grass round a mapped tree in a parking lot
WALK_CLEAR = 0.75                              # nothing solid this near the middle of a walk, except at doors
LEVEL_DECKS = {444428091}                      # runs level into an upper floor of the garage, over Circular Road
PARKING_DECKS = {"Parking Deck", "Tombigbee Cashless Parking Deck"}
DROP_BUILDINGS = {"Popes Tavern"}              # a lot outline drawn round the real museum building


def world(p):
    return (round((p["lon"] - LO0) * KX, 2), round(-(p["lat"] - LA0) * KY, 2))


def way_width(t):
    w = WIDTH[t["highway"]]
    try:
        m = float(t.get("width", ""))
    except ValueError:
        return min(w, ONE_WAY) if t.get("oneway") == "yes" else w
    return max(m, MIN_WALK) if t["highway"] in ("footway", "steps") else m


def in_box(line):
    return any(BOX[0] - 20 < x < BOX[2] + 20 and BOX[1] - 20 < z < BOX[3] + 20 for x, z in line)


def split(name, maps):
    """A near map again as two pictures the game loads: walk and road, shade and stairs. One of them is quick enough to hand to the
    graphics card between two frames, the whole is not. Red and green only."""
    for what, two in (("edges", maps[:2]), ("shade", maps[2:])):
        Image.fromarray(np.dstack([*two, np.zeros_like(two[0])])).save(OUT / name.replace(".png", f"_{what}.png"), optimize=True)


class Bake:
    def __init__(self, src):
        self.src = Path(src)
        self.campus = json.load(open(self.src / "campus.json", encoding="utf8"))
        raw = json.load(open(self.src / "osm_raw.json", encoding="utf8"))["elements"]
        self.ways = [dict(id=e["id"], t=e.get("tags", {}), line=[world(p) for p in e["geometry"]]) for e in raw if e["type"] == "way" and "geometry" in e]
        self.rng = random.Random(1830)
        self.notes = []
        self.read_height()
        self.read_buildings()
        self.read_paths()
        self.make_bounds()
        self.stadium_pad()
        self.town_pads()
        self.ball_pad()
        self.make_decks()
        self.make_stairs()
        self.carve()
        self.set_deck_ends()
        self.make_walls()

    # ----- height -----
    def read_height(self):
        Image.MAX_IMAGE_PIXELS = None
        dem = np.array(Image.open(self.src / "dem.tif")).astype(np.float64)
        ny, nx = dem.shape
        north, west = (34.8130 - LA0) * KY, (-87.690 - LO0) * KX
        dz, dx = .0165 * KY / ny, .020 * KX / nx
        dem = ndi.gaussian_filter(dem, (1.3 / dz, 1.3 / dx), mode="nearest")
        self.nx, self.nz = int((BOX[2] - BOX[0]) / HSTEP) + 1, int((BOX[3] - BOX[1]) / HSTEP) + 1
        self.X, self.Z = np.meshgrid(BOX[0] + np.arange(self.nx) * HSTEP, BOX[1] + np.arange(self.nz) * HSTEP)
        self.H = ndi.map_coordinates(dem, [(north + self.Z) / dz - 0.5, (self.X - west) / dx - 0.5], order=1, mode="nearest")
        self.h0 = float(math.floor(self.H.min()) - 1)
        self.H -= self.h0

    def y(self, p):
        fx = min(max((p[0] - BOX[0]) / HSTEP, 0), self.nx - 1.001)
        fz = min(max((p[1] - BOX[1]) / HSTEP, 0), self.nz - 1.001)
        i, j = int(fx), int(fz)
        u, v, H = fx - i, fz - j, self.H
        return float((H[j, i] * (1 - u) + H[j, i + 1] * u) * (1 - v) + (H[j + 1, i] * (1 - u) + H[j + 1, i + 1] * u) * v)

    # ----- buildings -----
    def read_buildings(self):
        table = json.load(open(HERE / "heights.json", encoding="utf8"))["halls"]
        self.buildings, used, self.old_shape = [], {}, {}       # old_shape: the outline a rebuilt hall had, still the reach of its roof
        for i, b in enumerate(self.campus["buildings"]):
            s = [(p[0], -p[1]) for p in b["shape"]]
            if s[0] == s[-1]:
                s = s[:-1]
            s = [p for k, p in enumerate(s) if p != s[k - 1]]
            if len(s) < 3 or b["type"] in ("roof", "construction") or b["name"] in DROP_BUILDINGS:
                continue
            if not all(BOX[0] < x < BOX[2] and BOX[1] < z < BOX[3] for x, z in s):
                continue
            if area(s) > 0:                    # in x, z a counterclockwise shape seen from above has a minus area
                s.reverse()
            old, ty = b["name"], b["type"]
            cx, cz = sum(p[0] for p in s) / len(s), sum(p[1] for p in s) / len(s)
            club = next((k for at, k in west.ROW_HOUSES if math.dist(at, (cx, cz)) < 3), None)      # a real club: a number and no name
            old = "" if club else old
            size, nm = abs(area(s)), NEW_NAMES.get(old, old)
            in_town = 60 < cx < 620 and 380 < cz < 1130
            if nm in SHELTERS:
                tone, kind = "campus", "shelter"
            elif ty in ("university", "dormitory", "school") or nm == "Memorial Amphitheater":
                tone, kind = "campus", "hall"
            elif nm in PARKING_DECKS:
                tone, kind = "garage", "garage"
            elif ty == "church" or "Church" in nm:
                tone, kind = "town", "church"
            elif ty == "garage" or size < 45:
                tone, kind = "garage", "shed"
            elif ty == "house" or (size < 420 and not in_town and ty == "yes"):
                tone, kind = "house", "house"
            else:
                tone, kind = "town", "shop"
            row = table.get(nm, {})
            mapped = [int(v) for v in re.findall(r"\d+", b["levels"])]
            if mapped and not row.get("over"):
                levels = min(mapped) if nm == "Wesleyan Hall" and size < 300 else max(mapped)
            else:
                levels = row.get("levels") or dict(house=2, shed=1, church=3).get(kind, 2)
            full = size / max(1.0, rect_area(s))
            if "roof" in row:
                roof = row["roof"]
            elif kind in ("church", "shed"):
                roof = "gable"
            elif kind == "house" and full > 0.45:
                roof = "gable" if full > 0.7 and i % 3 == 0 else "hip"
            else:
                roof = "flat"
            slug = re.sub(r"[^a-z0-9]+", "_", old.lower().replace("'", "")).strip("_") or club or f"b{i:04d}"
            used[slug] = used.get(slug, 0) + 1
            if used[slug] > 1:
                slug += f"_{used[slug]}"
            self.buildings.append(dict(id=slug, name=nm, kind=kind, tone=tone, levels=levels, height=round(levels * row.get("floor", FLOOR) + FLOOR_ADD, 1),
                                       base=0.0, roof=roof, shape=[[round(x, 1), round(z, 1)] for x, z in s]))
            if row.get("uphill"):
                self.buildings[-1]["uphill"] = True
            if nm in NEW_SOLID:
                self.old_shape[slug] = self.buildings[-1]["shape"]
                self.buildings[-1]["shape"] = [list(p) for p in NEW_SOLID[nm]]
                assert area(NEW_SOLID[nm]) < 0
            lot = next((h for h in west.DATA["houses"] if h["lot"] == slug), None)
            if lot:                             # a house of Greek Row stands here now. scripts/view/greek_view.gd draws it
                shape = [[round(x, 1), round(z, 1)] for x, z in lot["outline"]]
                self.old_shape[lot["id"]] = self.buildings[-1]["shape"]
                self.buildings[-1] = dict(id=lot["id"], name=lot["name"], kind="house", tone="house", levels=2, height=round(2 * FLOOR + FLOOR_ADD, 1), base=0.0, roof="hip",
                                          shape=shape[::-1] if area(shape) > 0 else shape)
        row = table[LAGRANGE["name"]]
        self.buildings.append(dict(id="lagrange_hall", name=LAGRANGE["name"], kind="hall", tone="campus", levels=row["levels"], height=round(row["levels"] * FLOOR + FLOOR_ADD, 1),
                                   base=0.0, roof=row["roof"], shape=[[round(v, 1) for v in at_lagrange(*p)] for p in LAGRANGE["shape"]],
                                   doors_at=[at_lagrange(0, 10.4), at_lagrange(0, -8.25)]))
        if area(self.buildings[-1]["shape"]) > 0:
            self.buildings[-1]["shape"].reverse()
        self.new_homes = {"lagrange_hall"}
        self.row = {h["id"] for h in west.DATA["houses"]}
        assert sum(b["id"] in {h["id"] for h in west.DATA["houses"]} for b in self.buildings) == 5
        for i in (GARAGE["id"], downtown.DECK["id"]):
            next(b for b in self.buildings if b["id"] == i)["own"] = True      # garage_view.gd draws it and garage.gd holds its walls. The second one is downtown
        self.drop_names()
        self.b_box = np.array([[min(q[0] for q in b["shape"]), min(q[1] for q in b["shape"]), max(q[0] for q in b["shape"]), max(q[1] for q in b["shape"])] for b in self.buildings])

    def drop_names(self):
        """No name of a private business or a home is in the game. An id that says one becomes shop_<number>, unless a piece of the game uses it."""
        used = "".join(f.read_text(encoding="utf8") for d in ("data", "scripts") for f in sorted((GAME / d).rglob("*")) if f.suffix in (".json", ".gd") and "world" not in f.relative_to(GAME).parts
                       and f.name not in ("places.json", "jumps.json"))
        self.renamed, n = {}, 0
        for b in self.buildings:
            if not b["name"] or b["tone"] == "campus" or b["kind"] == "church" or "Church" in b["name"] or b["name"] in downtown.PUBLIC or b["id"] in self.row or b["id"] in (GARAGE["id"], "lagrange_hall"):
                continue
            b["name"] = ""
            n += 1
            if f'"{b["id"]}"' not in used and b["id"] not in downtown.DATA["shops"]:
                self.renamed[b["id"]] = b["id"] = f"shop_{n}"
        self.notes.append(f"names taken off {n} private buildings, new ids {len(self.renamed)}: {self.renamed}")

    def in_building(self, p, pad=0.0):
        """The solid building at p, or within pad of it."""
        k = self.b_box
        for i in np.nonzero((k[:, 0] - pad < p[0]) & (k[:, 2] + pad > p[0]) & (k[:, 1] - pad < p[1]) & (k[:, 3] + pad > p[1]))[0]:
            s = self.buildings[i]["shape"]
            if self.buildings[i]["kind"] == "shelter":
                continue
            if inside(p, s) or (pad and line_near(p, s + s[:1])[0] < pad):
                return self.buildings[i]
        return None

    # ----- paths -----
    def read_paths(self):
        self.habitat = next(w["line"][:-1] for w in self.ways if w["t"].get("name") == HABITAT and w["t"].get("barrier") == "fence")
        st = self.campus["stadium"]
        self.stadium = [[(x, -z) for x, z in st[k]] for k in ("field", "stands_east_pressbox", "stands_west", "student_section_south")]
        self.paths, self.cut_walks = [], []
        self.gone, self.pad_grown = [], self.wider(west.OUTLINE, west.OUT_FREE)     # gone: what the stadium took. Only the seeds of the older trees still know it
        for w in self.ways:
            t = w["t"]
            if t.get("highway") not in WIDTH or not in_box(w["line"]) or t.get("bridge") == "yes" or t.get("layer") == "-1":
                continue
            kind = dict(steps="steps", footway="walk").get(t["highway"], "road")
            row = dict(id=w["id"], kind=kind, type=t["highway"], name=t.get("name", ""), w=way_width(t), side=t.get("footway", ""))
            parts = self.clip(w["line"], kind, w["id"])
            now = west.CHANGED.get(w["id"], w["line"])
            if w["id"] in downtown.PARK_RINGS or kind == "steps" and math.dist(w["line"][0], (357.9, 586.8)) + math.dist(w["line"][-1], (357.9, 586.8)) < 13:
                self.gone += [dict(row, line=part) for part in parts]
                if kind == "steps":
                    self.paths.append(dict(row, w=4.0, line=downtown.POST_STEPS, new=True, west=True, town=True))
                continue
            if w["id"] in west.CHANGED or any(inside(p, s) for p in resample(w["line"], 0.5) for s in self.stadium + [self.pad_grown]):
                self.gone += [dict(row, line=part) for part in parts]
                self.paths += [dict(row, line=part, new=True, west=True) for part in self.clip(now, kind, w["id"], [self.pad_grown])]
                self.notes.append(f"way {w['id']} changed for the stadium, {length(w['line']):.0f} m of {kind}")
            else:
                self.paths += [dict(row, line=part) for part in parts]
        for i, (w, line) in enumerate(NEW_WALKS):
            self.paths.append(dict(id=-1 - i, kind="walk", type="footway", name="", w=w, side="", line=line, new=True))
        for i, (kind, w, line) in enumerate(NORTH_WALKS):
            self.paths.append(dict(id=-101 - i, kind=kind, type="steps" if kind == "steps" else "footway", name="", w=w, side="", line=line, new=True))
        for i, (w, line) in enumerate(DECK_WAYS):
            self.paths.append(dict(id=-201 - i, kind="road", type="service", name="", w=w, side="", line=line, new=True))
        for i, (kind, w, line) in enumerate(west.WALKS):
            self.paths.append(dict(id=-301 - i, kind=kind, type="service" if kind == "road" else "footway", name="", w=w, side="", line=line, new=True, west=True))
        self.floors = [tuple(f) for f in downtown.DATA["floors"]]
        self.aprons = [[tuple(q) for q in d["area"]] for d in downtown.DECK["doors"]]
        more = downtown.paths(self)
        self.take_walks([(w, l) for kind, w, l, m in more if m.get("paved")])
        for i, (kind, w, line, marks) in enumerate(more):
            for part in [line] if marks or kind == "apron" else self.clip(line, kind, -501 - i, []) or [line]:
                self.paths.append(dict(id=-501 - i, kind="road" if kind == "apron" else kind, type=dict(road="service", apron="apron").get(kind, "footway"), name="", w=w, side="", line=part, new=True, west=True, town=True, **marks))
        self.lots = [west.LOTS.get(w["id"], w["line"]) for w in self.ways if w["t"].get("amenity") == "parking" and "building" not in w["t"] and in_box(w["line"]) and len(w["line"]) > 3]
        self.parking = [w["line"] for w in self.ways if w["t"].get("amenity") == "parking" and "building" not in w["t"] and in_box(w["line"]) and len(w["line"]) > 3]

        for i, (w, line) in enumerate(downtown.pockets(self)):
            self.paths.append(dict(id=-10001 - i, kind="walk", type="footway", name="", w=w, side="", line=line, new=True, west=True, town=True, paved=True))

    def paved_mask(self, box, px):
        m = Mask(box, px)
        for p in self.paths:
            if p.get("paved"):
                m.line(p["line"], p["w"], caps=False)
        return m.arr()

    def take_walks(self, paved):
        """The mapped sidewalks that run inside the new paving go. Crossings stay. Mobile Plaza is a walk from wall to wall."""
        f = Mask(downtown.NEAR, 0.25)
        for w, l in paved:
            f.line(l, w + 0.8, caps=False)
        a = f.arr()

        def under(p):
            i, j = int((p[0] - downtown.NEAR[0]) / 0.25), int((p[1] - downtown.NEAR[1]) / 0.25)
            return 0 <= i < a.shape[1] and 0 <= j < a.shape[0] and bool(a[j, i])
        keep, taken = [], 0
        for p in self.paths:
            if p["kind"] == "road" and p["name"] == downtown.PLAZA and p["type"] == "tertiary":
                on = [q for q in resample(p["line"], 1.0) if math.dist(q, downtown.C["mobile"][1]) > 5.5 and math.dist(q, downtown.C["mobile"][2]) > 5.5 and 252 < q[0] < 374]
                off = [q for q in resample(p["line"], 1.0) if q not in on]
                if len(on) > 5:
                    self.gone.append(p)
                    keep.append(dict(p, kind="walk", type="footway", line=simplify(on, 0.02), new=True, west=True, town=True, paved=True))
                    for part in (  [q for q in off if q[0] < on[len(on) // 2][0]], [q for q in off if q[0] > on[len(on) // 2][0]]):
                        if len(part) > 1:
                            keep.append(dict(p, line=simplify(part, 0.02), new=True, west=True, town=True))
                    continue
            if p["kind"] != "walk" or p["side"] == "crossing" or not any(map(under, r := resample(p["line"], 0.5))):
                keep.append(p)
                continue
            parts, cur = [], []
            for q in r:
                if under(q):
                    parts.append(cur)
                    cur = []
                else:
                    cur.append(q)
            parts = [c for c in parts + [cur] if len(c) > 1 and length(c) > 3.0]
            taken += length(p["line"]) - sum(map(length, parts))
            self.gone.append(p)
            keep += [dict(p, line=simplify(c, 0.02), new=True, west=True, town=True) for c in parts]
        self.paths = keep
        self.notes.append(f"mapped sidewalks under the new paving: {taken:.0f} m")

    @staticmethod
    def wider(ring, far):
        """A shape grown by `far` meters, round at its corners."""
        xs, zs = [p[0] for p in ring], [p[1] for p in ring]
        box = (math.floor(min(xs)) - 10, math.floor(min(zs)) - 10, math.ceil(max(xs)) + 10, math.ceil(max(zs)) + 10)
        m = Mask(box, 0.25)
        m.poly(ring)
        m.line(list(ring) + [ring[0]], far * 2)
        return simplify_ring(trace(m.arr(), box, 0.25), 0.15)

    def clip(self, line, kind, wid, stadium=None):
        """Cuts away what runs through a building, the lion yard or the new stadium."""
        if kind == "steps":
            return [line]
        pts, bad = resample(line, 0.5), []
        for p in pts:
            b = self.in_building(p)
            bad.append((b["name"] or b["id"]) if b else "lion yard" if inside(p, self.habitat) else "stadium" if any(inside(p, s) for s in stadium or self.stadium) else "")
        if kind == "walk":
            pts, moved = self.ease_out(pts, bad)
            if not any(bad) and not moved:
                return [line]
        elif not any(bad):
            return [line]
        if kind == "walk" and any(bad):
            first = next(i for i, b in enumerate(bad) if b)
            self.cut_walks.append((wid, sorted({b for b in bad if b}), [round(v, 1) for v in pts[first]], f"{sum(map(bool, bad)) * 0.5:.1f} m"))
        out, cur = [], []
        for p, b in zip(pts, bad):
            if b:
                out.append(cur)
                cur = []
            else:
                cur.append(p)
        out.append(cur)
        return [simplify(c, 0.02) for c in out if len(c) > 1 and length(c) > 1.0]

    def ease_out(self, pts, bad):
        """Moves the middle of a walk off a wall it runs along. The last 1.5 m at each end stays, because that is a door."""
        out, moved = list(pts), False
        for i in range(3, len(pts) - 3):
            if any(bad[i - 3:i + 4]) or not (b := self.in_building(pts[i], WALK_CLEAR)):
                continue
            d, q = line_near(pts[i], b["shape"] + b["shape"][:1])
            if d > 0.01:
                k = WALK_CLEAR / d
                p = (q[0] + (pts[i][0] - q[0]) * k, q[1] + (pts[i][1] - q[1]) * k)
                if not self.in_building(p, WALK_CLEAR - 0.05):
                    out[i], moved = p, True
        return out, moved

    def rideable(self, line):
        """The part of a walk a rider can stand on: the ends at a door or a wall come off."""
        pts = resample(line, 0.25)
        lines = [w["line"] for w in self.walls]

        def shut(p):
            return self.in_building(p, 0.4) or any(math.dist(p, c) < r + 0.4 for *c, r in WATER) or any(line_near(p, l)[0] < 0.4 for l in lines)
        a, b = 0, len(pts)
        while a < b and shut(pts[a]):
            a += 1
        while b > a and shut(pts[b - 1]):
            b -= 1
        if b - a < 3:
            return None
        return line if (a, b) == (0, len(pts)) else simplify(pts[a:b], 0.02)

    # ----- ride bounds -----
    def street(self, *names):
        return [w["line"] for w in self.ways if w["t"].get("name") in names and "highway" in w["t"]]

    def chain(self, name, a, b):
        """Walks the named street from its point nearest a to its point nearest b."""
        edges = {}
        for l in self.street(*([name] if isinstance(name, str) else name)):
            for p, q in zip(l, l[1:]):
                edges.setdefault(p, set()).add(q)
                edges.setdefault(q, set()).add(p)
        s, e = (min(edges, key=lambda n: math.dist(n, k)) for k in (a, b))
        best, todo = {s: (0.0, None)}, [s]
        while todo:
            n = min(todo, key=lambda k: best[k][0])
            todo.remove(n)
            for m in sorted(edges[n]):
                c = best[n][0] + math.dist(n, m)
                if m not in best or c < best[m][0]:
                    best[m] = (c, n)
                    todo.append(m)
        out = [e]
        while best[out[-1]][1]:
            out.append(best[out[-1]][1])
        return out[::-1]

    def make_bounds(self):
        """The four streets as a ring, grown 12 m. The ring runs on to (-349, -80) and up Pine Street to the far end of its bridge, so the bridge can be ridden both over and under."""
        ring = (self.chain("Circular Road", (-349, -80.1), (80, -240.3)) + self.chain("North Wood Avenue", (80, -240.3), (233.3, 81))
                + self.chain("East Irvine Avenue", (233.3, 81), (-119.5, 282.7)) + self.chain("North Pine Street", (-119.5, 282.7), (-343.2, -143.6)))
        ring = [p for i, p in enumerate(ring) if i == 0 or p != ring[i - 1]]
        self.core_sd = self.bounds_grid(self.grow(ring, []))
        self.old_sd = self.bounds_grid(self.grow(ring, LOBES))      # the ride of 0.1 to 0.5
        north = [self.chain(*s) for s in NORTH_STREETS] + NORTH_ENDS
        self.north_sd = self.bounds_grid(self.grow(ring, LOBES + [NORTH_LOBE], north))      # the ride of 0.6
        self.b_sd = self.bounds_grid(self.grow(ring, LOBES + [NORTH_LOBE] + west.LOBES + [self.wider(west.OUTLINE, west.OUT_GROW)], north + [self.chain(*s) for s in west.STREETS], (-700.0, -470.0, 300.0, 440.0)))
        self.west_sd = self.b_sd                                    # the ride of 0.7
        self.west_bounds = self.bounds
        self.b_sd = self.bounds_grid(self.grow(ring, LOBES + [NORTH_LOBE] + west.LOBES + [self.wider(west.OUTLINE, west.OUT_GROW)] + downtown.LOBES,
                                               north + [self.chain(*s) for s in west.STREETS + downtown.STREETS], (-700.0, -470.0, 660.0, 960.0)))

    def bounds_grid(self, ring):
        b = Mask(BOX, 1.0)
        b.poly(ring)
        return signed(b.arr(), 1.0)

    def grow(self, ring, lobes, streets=(), box=(-520.0, -470.0, 300.0, 400.0)):
        px = 0.25
        m = Mask(box, px)
        m.poly(ring)
        m.line(ring + ring[:1], 0.6)
        for l in self.street("East Irvine Avenue"):    # both lanes of the divided part
            if all(p[0] < 234 for p in l):
                m.line(l, 0.6)
        for l in streets:
            m.line(l, 0.6)
        grown = signed(m.arr(), px) > -BOUND_PUSH
        m = Mask(box, px)
        for l in lobes:
            m.poly(l)
        if lobes:                                       # rounds the corners where a lobe meets the ring
            grown = signed(signed(grown | m.arr(), px) > -8.0, px) > 8.0
        grown = ndi.binary_fill_holes(grown)
        lab, _ = ndi.label(grown)
        self.bounds = simplify_ring(trace(lab == lab[int(-box[1] / px), int(-box[0] / px)], box, px), 0.25)
        if area(self.bounds) > 0:
            self.bounds.reverse()
        return self.bounds

    def in_bounds(self, p, pad=0.0):
        return self.at_grid(self.b_sd, p) > pad

    def in_west(self, p, pad=0.0):
        """Inside the ride of 0.7."""
        return self.at_grid(self.west_sd, p) > pad

    def in_core(self, p):
        """Inside the ring of streets. Trees and lamps are seeded with this one, so a wider ride never moves them."""
        return self.at_grid(self.core_sd, p) > 0

    @staticmethod
    def at_grid(a, p):
        i, j = int(p[0] - BOX[0]), int(p[1] - BOX[1])
        return a[j, i] if 0 <= i < a.shape[1] and 0 <= j < a.shape[0] else -1.0

    # ----- decks -----
    def make_decks(self):
        by = {w["id"]: w for w in self.ways if w["t"].get("bridge") == "yes"}
        a, b = by[PINE]["line"]
        l = math.dist(a, b)
        d = ((b[0] - a[0]) / l, (b[1] - a[1]) / l)
        n = (-d[1], d[0])
        off = [(q[0] - a[0]) * n[0] + (q[1] - a[1]) * n[1] for i in PINE_WALKS for q in by[i]["line"]]
        lo, hi = min(off) - 1.2, max(off) + 1.2
        mid = (lo + hi) / 2
        line = [(q[0] + n[0] * mid, q[1] + n[1] * mid) for q in (a, b)]
        self.decks = [dict(name="Pine Street bridge", width=round(hi - lo, 1), road=10.0, line=line)]
        for i, nm in FOOTBRIDGE.items():
            self.decks.append(dict(name=nm, width=max(way_width(by[i]["t"]), 2.6), line=by[i]["line"], level=i in LEVEL_DECKS))

    def deck_ends(self, d):
        ya, yb = self.y(d["line"][0]), self.y(d["line"][-1])
        return (ya, ya) if d.get("level") else (ya, yb)

    def set_deck_ends(self):
        for d in self.decks:
            L, at = length(d["line"]), 0.0
            ya, yb = (y + LIFT for y in self.deck_ends(d))
            d["y"] = [round(ya, 3)]
            for p, q in zip(d["line"], d["line"][1:]):
                at += math.dist(p, q)
                d["y"].append(round(ya + (yb - ya) * at / L, 3))
            r = resample(d["line"], 1.0)
            low = max(ya + (yb - ya) * i / max(1, len(r) - 1) - self.y(p) for i, p in enumerate(r))
            self.notes.append(f"deck {d['name']}: width {d['width']}, length {L:.1f}, y {ya:.2f} to {yb:.2f}, biggest drop under it {low:.2f} m")

    # ----- stairs -----
    def make_stairs(self):
        self.stairs = []
        for p in (p for p in self.paths if p["kind"] == "steps"):
            l = simplify(p["line"], 0.35)
            self.stairs += [dict(a=a, b=b, width=round(p["w"], 1)) for a, b in zip(l, l[1:]) if math.dist(a, b) > 0.4]

    def carve(self):
        """Stairs run straight in the ground too, so the wheels and the drawn steps agree. Ground never pokes through a deck."""
        base = self.H.copy()
        acc, wt, top = (np.zeros_like(base) for _ in range(3))
        for s in self.stairs:
            a, b = s["a"], s["b"]
            ya, yb = self.y(a), self.y(b)
            i0, i1 = int((min(a[0], b[0]) - 5 - BOX[0]) / HSTEP), int((max(a[0], b[0]) + 7 - BOX[0]) / HSTEP)
            j0, j1 = int((min(a[1], b[1]) - 5 - BOX[1]) / HSTEP), int((max(a[1], b[1]) + 7 - BOX[1]) / HSTEP)
            sl = (slice(max(j0, 0), max(j1, 0)), slice(max(i0, 0), max(i1, 0)))
            X, Z = self.X[sl], self.Z[sl]
            dx, dz = b[0] - a[0], b[1] - a[1]
            t = np.clip(((X - a[0]) * dx + (Z - a[1]) * dz) / (dx * dx + dz * dz), 0, 1)
            w = np.clip(1 - (np.hypot(X - a[0] - dx * t, Z - a[1] - dz * t) - s["width"] / 2 - 0.8) / 2.0, 0, 1)
            acc[sl] += w * (ya + (yb - ya) * t)
            wt[sl] += w
            top[sl] = np.maximum(top[sl], w)
        k = wt > 0
        self.H[k] = base[k] * (1 - top[k]) + acc[k] / wt[k] * top[k]
        for d in self.decks:
            L, at = length(d["line"]), 0.0
            ya, yb = self.deck_ends(d)
            for a, b in zip(d["line"], d["line"][1:]):
                l = math.dist(a, b)
                dx, dz = (b[0] - a[0]) / l, (b[1] - a[1]) / l
                s = (self.X - a[0]) * dx + (self.Z - a[1]) * dz
                o = np.abs((self.X - a[0]) * dz - (self.Z - a[1]) * dx)
                m = (s + at > 1.0) & (s + at < L - 1.0) & (s > -1) & (s < l + 1) & (o < d["width"] / 2 + 1.5)
                lim = ya + (yb - ya) * (at + s) / L - 0.12
                self.H[m] = np.minimum(self.H[m], lim[m])
                at += l
        self.grade()
        self.H = np.round(self.H / HSCALE) * HSCALE
        for s in self.stairs:
            s["ya"], s["yb"] = round(self.y(s["a"]) + LIFT, 3), round(self.y(s["b"]) + LIFT, 3)
            s["steps"] = max(3, round(abs(s["yb"] - s["ya"]) / 0.16))
        for b in self.buildings:
            b["base"] = round(min(self.y(p) for p in resample(b["shape"] + b["shape"][:1], 1.0)), 2)

    def grade(self):
        """The hill at the north door of the parking deck. Only ground that was outside the old ride changes."""
        best, want, half = (np.full_like(self.H, v) for v in (1e9, 0.0, 1.0))
        pts = [(x, z, self.y((x, z)) if y is None else y, w) for x, z, y, w in DECK_GRADE]
        for a, b in zip(pts, pts[1:]):
            dx, dz = b[0] - a[0], b[1] - a[1]
            t = np.clip(((self.X - a[0]) * dx + (self.Z - a[1]) * dz) / (dx * dx + dz * dz), 0, 1)
            w = a[3] + (b[3] - a[3]) * t
            d = np.hypot(self.X - a[0] - dx * t, self.Z - a[1] - dz * t) - w
            k = d < best
            best[k], want[k], half[k] = d[k], (a[2] + (b[2] - a[2]) * t)[k], w[k]
        k = np.clip(1 - best / DECK_BANK, 0, 1)
        k = k * k * (3 - 2 * k)
        old = ndi.map_coordinates(self.old_sd, [self.Z - BOX[1] - 0.5, self.X - BOX[0] - 0.5], order=1, mode="nearest")
        k[old > -0.5] = 0
        self.notes.append(f"north door of the deck: biggest cut {((self.H - want) * k).max():.2f} m, biggest fill {((want - self.H) * k).max():.2f} m")
        self.H += (want - self.H) * k

    def stadium_pad(self):
        """Level ground round the new stadium. Inside, the terrain net has a hole (world.json `holes`) and the stadium draws its own floor."""
        s = west.STADIUM
        f = Field((BOX[0] - 1, BOX[1] - 1, BOX[2] + 1, BOX[3] + 1), self.nx, self.nz, 20.0)      # its cells have the points of the height file as their middles
        f.poly(west.OUTLINE)
        t = np.clip((-f.d - s["level"]) / (s["blend"] - s["level"]), 0, 1)
        k = 1 - t * t * (3 - 2 * t)
        old = ndi.map_coordinates(self.north_sd, [self.Z - BOX[1] - 0.5, self.X - BOX[0] - 0.5], order=1, mode="nearest")
        k *= np.clip(-old / 4.0, 0, 1)                                    # the old ride keeps its ground
        want = np.where(f.d > 0, s["rim"], s["outside"])
        out = f.d < 0
        self.notes.append(f"stadium pad: biggest cut {((self.H - want) * k)[out].max():.2f} m, biggest fill {((want - self.H) * k)[out].max():.2f} m outside its outline")
        self.H = np.where(f.d > 0, s["rim"], self.H + (want - self.H) * k)

    def town_pads(self):
        """Level lawn under the metal animals of the arts center."""
        for x, z, r in downtown.DATA["pads"]:
            d = np.hypot(self.X - x, self.Z - z)
            k = np.clip((r + 3.6 - d) / 2.2, 0, 1)
            self.H += (self.y((x, z)) - self.H) * k * k * (3 - 2 * k)

    def ball_pad(self):
        """Level ground under the baseball field (0.9.0). The ground at the stadium's wall stays as it is."""
        s = west.BALL["pad"]
        d, wall = (Field((BOX[0] - 1, BOX[1] - 1, BOX[2] + 1, BOX[3] + 1), self.nx, self.nz, 20.0) for _ in range(2))
        d.poly(west.BALL_PAD)
        wall.poly(west.OUTLINE)
        t = np.clip((-d.d - s["level"]) / (s["blend"] - s["level"]), 0, 1)
        k = (1 - t * t * (3 - 2 * t)) * np.clip((-wall.d - 1.0) / 4.0, 0, 1)
        self.notes.append(f"baseball pad: biggest cut {((self.H - s['y']) * k).max():.2f} m, biggest fill {((s['y'] - self.H) * k).max():.2f} m")
        self.H += (s["y"] - self.H) * k

    def pit_floor(self):
        """The ground inside the parking deck: well under its first floor and under all the ground round it, or a low look finds the gap."""
        c = [tuple(p) for p in GARAGE["corners"]]
        rim = [self.y((p[0] + dx, p[1] + dz)) for p in resample(c + c[:1], 1.0) for dx in (-0.8, 0, 0.8) for dz in (-0.8, 0, 0.8)]
        return round(min(GARAGE["floors"][0] - GARAGE["under"], min(rim) - PIT_UNDER), 2)

    # ----- walls -----
    def make_walls(self):
        self.walls, self.wall_cuts = [], 0
        movers = [(p["line"], p["w"] / 2) for p in self.paths] + [(d["line"], d["width"] / 2) for d in self.decks]
        for w in self.ways:
            t, line = w["t"], w["line"]
            kind = dict(retaining_wall="retaining", fence="fence", wall="wall").get(t.get("barrier"))
            if not kind or not in_box(line):
                continue
            pts, whole = resample(line, 0.25), t.get("name") == HABITAT
            keep = [True] * len(pts)
            for path, half in ([] if whole else movers):
                r = max(WALL_GAP, half + 0.4)
                for a, b in zip(path, path[1:]):
                    hits = [h for c, d in zip(line, line[1:]) if (h := cross(a, b, c, d))]
                    for q in (a, b):           # a path that ends right at a wall means a way through
                        if q in (path[0], path[-1]) and (n := line_near(q, line))[0] < 0.6:
                            hits.append(n[1])
                    for h in hits:
                        for i, q in enumerate(pts):
                            if math.dist(q, h) < r + 3 and seg_near(q, a, b)[0] < r:
                                keep[i] = False
                # a wall that runs along the middle of a walk goes too
                xs, zs = [q[0] for q in path], [q[1] for q in path]
                for i, q in enumerate(pts):
                    if min(xs) - 1 < q[0] < max(xs) + 1 and min(zs) - 1 < q[1] < max(zs) + 1 and line_near(q, path)[0] < WALK_CLEAR:
                        keep[i] = False
            self.wall_cuts += not all(keep)
            parts, cur = [], []
            for q, k in zip(pts, keep):
                if k:
                    cur.append(q)
                else:
                    parts.append(cur)
                    cur = []
            parts.append(cur)
            for c in parts:
                if len(c) < 2 or length(c) < 0.6:
                    continue
                half = len(c) // 2
                c = simplify(c[:half + 1], 0.03)[:-1] + simplify(c[half:], 0.03) if half else c
                h = 3.0 if whole else 1.6 if kind == "fence" else 1.1
                if kind == "retaining":
                    drop = 0.0
                    for a, b in zip(c, c[1:]):
                        l = max(1e-6, math.dist(a, b))
                        n = (-(b[1] - a[1]) / l * 1.5, (b[0] - a[0]) / l * 1.5)
                        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                        drop = max(drop, abs(self.y((m[0] + n[0], m[1] + n[1])) - self.y((m[0] - n[0], m[1] - n[1]))))
                    h = min(3.0, max(0.4, drop + 0.15))
                self.walls.append(dict(kind=kind, height=round(h, 2), line=[[round(x, 2), round(z, 2)] for x, z in c]))

        for l in TERRACE_WALL:
            self.walls.append(dict(kind="stone", height=TERRACE_HIGH, line=[list(p) for p in l]))

    # ----- paving drawn by landmarks -----
    @staticmethod
    def paving():
        """The rims of the memorial court, the patio and the court of the Computing and Mathematics Building."""
        c, (x, z) = COURT["paving"], COURT["ring"]
        spread, n = math.radians(c["spread"]), 40

        def at(a, r):
            return (x + math.sin(COURT["yaw"] + a) * r, z + math.cos(COURT["yaw"] + a) * r)
        turn = [-math.cos(math.pi * i / n) * spread for i in range(n + 1)]
        rim = [at(a, c["inner"] + c["depth"] * math.sqrt(max(0.0, 1 - (a / spread) ** 2)) + c["edge"]) for a in turn] + [at(a, c["inner"]) for a in reversed(turn)]
        return [rim] + PAVED

    def brick_discs(self):
        """Circles that together cover the paving and stay off all stairs: world.gd tells brick from stairs by them."""
        steps = [(p["line"], p["w"] / 2) for p in self.paths if p["kind"] == "steps"]
        out = []
        for rim in self.paving():
            xs, zs = [p[0] for p in rim], [p[1] for p in rim]
            todo = [(x, z) for x in np.arange(min(xs), max(xs) + .5, .5) for z in np.arange(min(zs), max(zs) + .5, .5) if inside((x, z), rim)] + rim
            spots = [(p, min(9.0, min(line_near(p, l)[0] - h for l, h in steps) - 0.3)) for p in todo[::3]]
            while todo:
                (x, z), r = max(spots, key=lambda c: (sum(math.dist(c[0], q) < c[1] - 0.05 for q in todo), c[0]))
                left = [q for q in todo if math.dist((x, z), q) >= r - 0.05]
                if len(left) == len(todo):
                    self.notes.append(f"paving too close to stairs at {left[0]}: {len(left)} points")
                    break
                todo = left
                out.append((round(float(x), 2), round(float(z), 2), round(r, 2)))
        self.notes.append(f"brick circles over the paving: {out}")
        return out

    # ----- masks -----
    def fields(self, box, nx, nz, reach, paved=False):
        """The same as layers(), as exact meters to each edge: walk and brick, road, stairs or brick.
        paved: the paving that a landmark draws itself counts as brick too. The picture maps leave it out, or the shader would cut it away like stairs."""
        lot, lane, walk, sb = (Field(box, nx, nz, reach) for _ in range(4))
        walk.poly(west.OUTLINE)                 # nothing grows on the floor of the stadium
        for p in self.lots:
            lot.poly(p)
        for a in self.aprons:
            lane.poly(a)
        for x, z, r in self.floors:
            walk.disc(x, z, r)
        for t in self.campus["points"]:
            if t["kind"] == "tree":
                lot.hole(t["x"], -t["y"], ISLAND)
        for p in self.paths:
            (lane if p["kind"] == "road" else walk).line(p["line"], p["w"], caps=p["kind"] != "steps" and not p.get("paved") and p["type"] != "apron")
            if p["kind"] == "steps":
                sb.line(p["line"], p["w"], caps=False)
        for rim in self.paving():
            walk.poly(rim)
            if paved:
                sb.poly(rim)
        for x, z, r in BRICK:
            walk.disc(x, z, r)
            sb.disc(x, z, r)
        w, r = walk.d, lane.d
        return np.minimum(w, -r), np.maximum(r, np.minimum(lot.d, -w)), np.minimum(sb.d, -r)

    def tree_shade(self, f, fine):
        """Leafy shade under every tree, slid to the southeast like the shadows of the halls. Sizes come from data/oaks.json."""
        shapes = json.load(open(GAME / "data" / "oaks.json", encoding="utf8"))["shapes"]
        reach, middle = {}, {}
        for k in (0, 1, 2):
            own = [s for s in shapes if s["kind"] == k]
            reach[k] = sum(max(r[1] + r[3] for r in s["rings"]) for s in own) / len(own)
            middle[k] = sum(s["heart"][0] for s in own) / len(own)
        for x, z, kind, size in self.trees:
            rng = random.Random(f"shade {x} {z}")
            slide, far = middle[kind] * size * SHADE_SLIDE, reach[kind] * size * 0.94
            cx, cz = x + slide, z + slide
            f.seg((x, z), (cx, cz), 0.24 * size)
            f.disc(cx, cz, far * 0.62)
            turn = rng.random() * math.tau
            for i in range(8):                          # the big clumps
                a = turn + math.tau * (i + rng.uniform(-.25, .25)) / 8
                r = far * rng.uniform(.27, .36)
                f.disc(cx + math.sin(a) * (far - r), cz + math.cos(a) * (far - r), r)
            if not fine or self.at_grid(self.b_sd, (x, z)) < -40:
                continue
            for i in range(26):                         # leaves on the rim
                a = turn + math.tau * (i + rng.uniform(-.4, .4)) / 26
                r = rng.uniform(.30, .52)
                o = far * rng.uniform(.88, 1.02)
                f.disc(cx + math.sin(a) * o, cz + math.cos(a) * o, r)
            for i in range(int(far * 4)):               # flecks of light in twos and threes, most of them near the rim
                a, o = rng.random() * math.tau, far * math.sqrt(rng.uniform(.12, .86))
                px, pz, r = cx + math.sin(a) * o, cz + math.cos(a) * o, rng.uniform(.26, .46)
                for k in range(rng.choice((1, 2, 2, 3))):
                    f.hole(px, pz, r)
                    a = rng.random() * math.tau
                    px, pz, r = px + math.sin(a) * r * 1.1, pz + math.cos(a) * r * 1.1, r * rng.uniform(.6, .9)

    def layers(self, box, px, shadow=True, old=False, west_too=True, town=True):
        """Walk and brick, road, building shadow, stairs or brick, building. Streets win over the walks that cross them.
        old: without what 0.2 added, so props.py seeds the same trees as before. west_too: False leaves out what 0.7 added."""
        lot, lane, walk, sb, solid, shade = (Mask(box, px) for _ in range(6))
        west_too = west_too and not old
        for p in self.lots if west_too else self.parking:
            lot.poly(p)
        for t in self.campus["points"]:
            if t["kind"] == "tree":
                lot.disc(t["x"], -t["y"], ISLAND, 0)
        for p in self.paths if west_too and town else self.paths + self.gone:
            if old and p.get("new") or p.get("west") and not west_too or p.get("town") and not town:
                continue
            (lane if p["kind"] == "road" else walk).line(p["line"], p["w"], caps=p["kind"] != "steps" and not p.get("paved") and p["type"] != "apron")
            if p["kind"] == "steps":
                sb.line(p["line"], p["w"], caps=False)
        if west_too and town:
            for a in self.aprons:
                lane.poly(a)
            for x, z, r in self.floors:
                walk.disc(x, z, r)
        for m in (walk, sb):
            for rim in [] if old else self.paving():
                m.poly(rim)
            for x, z, r in BRICK:
                m.disc(x, z, r)
        if west_too:
            walk.poly(west.OUTLINE)
            for c in west.STADIUM["casters"] if shadow else []:
                self.push_shade(shade, c["shape"], c["height"], px)
        for b in self.buildings:
            if old and b["id"] in self.new_homes:
                continue
            if b["kind"] != "shelter":
                solid.poly(self.old_shape.get(b["id"], b["shape"]) if old else b["shape"])
            if shadow:
                self.push_shade(shade, b["shape"] if b["id"] in self.row else self.old_shape.get(b["id"], b["shape"]), b["height"], px)
        w, r = walk.arr(), lane.arr()
        return w & ~r, r | (lot.arr() & ~w), shade.arr(), sb.arr() & ~r, solid.arr()

    @staticmethod
    def push_shade(shade, shape, height, px):
        n = min(8.0, height * 0.42) * math.sqrt(.5)
        k = max(1, int(n / px / 1.5))
        for i in range(k + 1):
            shade.poly([(x + n * i / k, z + n * i / k) for x, z in shape])

    def ground_map(self, name, box, px, rng):
        nx, nz = (int(round((box[k + 2] - box[k]) / px)) for k in (0, 1))
        walk, road, sb = self.fields(box, nx, nz, rng)
        shade = Field(box, nx, nz, rng)
        self.tree_shade(shade, px < 0.5)
        over = 3
        halls = np.maximum(shrink(signed(self.layers(box, px / over)[2], px / over), over), -rng)
        maps = (walk, road, np.maximum(shade.d, halls), sb)
        maps = [to_bytes(m, 2 * rng / 255) for m in maps]
        Image.fromarray(np.dstack(maps)).save(OUT / name, optimize=True)
        if px < 0.5:
            split(name, maps)

    # ----- everything out -----
    def write(self):
        from props import make_places, make_props
        OUT.mkdir(parents=True, exist_ok=True)

        def js(name, data, folder=OUT):
            (folder / name).write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf8", newline="\n")

        def pack(name, a):
            (OUT / name).write_bytes(zlib.compress(a.tobytes(), 9))

        def r2(line):
            return [[round(x, 2), round(z, 2)] for x, z in line]

        pack("height.bin", np.round(self.H / HSCALE).astype("<u2"))
        R, G, _, A, S = (m[2::4, 2::4] for m in self.layers(BOX, 0.25, shadow=False))   # the middle of each 1 m cell
        CX, CZ = np.meshgrid(BOX[0] + 0.5 + np.arange(R.shape[1]), BOX[1] + 0.5 + np.arange(R.shape[0]))
        k = np.zeros(R.shape, np.uint8)
        k[R], k[G], k[A] = 1, 2, 4
        brick = BRICK + self.brick_discs()
        for x, z, r in brick:
            k[(np.hypot(CX - x, CZ - z) < r) & A] = 3
        k[S] = 5
        pond = Mask(BOX, 1.0)
        for a in self.campus["areas"]:
            if a["kind"] == "natural=water":
                pond.poly([(p[0], -p[1]) for p in a["shape"]])
        k[pond.arr()] = 6
        for x, z, r in WATER:
            k[np.hypot(CX - x, CZ - z) < r] = 6
        pack("surface.bin", k)

        xs, zs = [p[0] for p in self.west_bounds], [p[1] for p in self.west_bounds]
        near = NEAR
        assert min(xs) > near[0] + 4 and max(xs) < near[2] - 4 and min(zs) > near[1] + 4 and max(zs) < near[3] - 4, (near, min(xs), max(xs), min(zs), max(zs))
        town = tuple(near[k % 2] + round((downtown.NEAR[k] - near[k % 2]) / (NEAR_PX * 32)) * NEAR_PX * 32 for k in range(4))      # on the same pixels and cells as the first one
        assert all(near[0] + 4 < x < near[2] - 4 and near[1] + 4 < z < near[3] - 4 or town[0] + 4 < x < town[2] - 4 and town[1] + 4 < z < town[3] - 4 for x, z in self.bounds), town
        far = (BOX[0], BOX[1], BOX[0] + 1828.0, BOX[1] + 1828.0)
        pr, pl = make_props(self), make_places(self)
        self.trees = pr["trees"]
        self.ground_map("ground_near.png", near, NEAR_PX, NEAR_RANGE)
        self.ground_map("ground_town.png", town, NEAR_PX, NEAR_RANGE)
        self.ground_map("ground_far.png", far, 1828.0 / 2048, FAR_RANGE)
        # exact edges for the ride maths: walk, road, stairs or brick. One byte each, 2 cm a step, 0.5 m cells
        n, m = (int((near[k + 2] - near[k]) / EDGE_STEP) for k in (0, 1))
        edge = np.stack([to_bytes(d, EDGE_UNIT) for d in self.fields(near, n, m, 3.0, True)])
        pack("edges.bin", edge)
        n, m = (int((town[k + 2] - town[k]) / EDGE_STEP) for k in (0, 1))
        edge2 = np.stack([to_bytes(d, EDGE_UNIT) for d in self.fields(town, n, m, 3.0, True)])
        pack("edges_town.bin", edge2)

        self.start = dict(x=40.8, z=50.2, yaw=3.037)   # on the walk that rolls down into the plaza, the whole big fountain in view
        js("world.json", dict(
            v=1, credit="Map data (c) OpenStreetMap contributors, ODbL 1.0. Heights: USGS 3DEP.", h0=self.h0, box=list(BOX),
            height=dict(file="height.bin", nx=self.nx, nz=self.nz, step=HSTEP, scale=HSCALE),
            surface=dict(file="surface.bin", nx=k.shape[1], nz=k.shape[0], step=1.0),
            ground_near=dict(file="ground_near.png", box=list(near)), ground_far=dict(file="ground_far.png", box=list(far)),
            bounds=r2(self.bounds), start=self.start,
            edges=dict(file="edges.bin", box=list(near), nx=edge.shape[2], nz=edge.shape[1], step=EDGE_STEP, unit=EDGE_UNIT, zero=128),
            brick=[list(b) for b in brick], water=[list(w) for w in WATER], lift=LIFT,
            towns=[dict(id="downtown", ground_near=dict(file="ground_town.png", box=list(town)), homes=[list(h) for h in downtown.HOMES],
                        edges=dict(file="edges_town.bin", box=list(town), nx=edge2.shape[2], nz=edge2.shape[1], step=EDGE_STEP, unit=EDGE_UNIT, zero=128))],
            floors=[list(f) for f in self.floors], old_town=[list(q) for q in downtown.BRICKS],
            digs=downtown.deck_digs(),
            pits=[dict(id=GARAGE["id"], corners=GARAGE["corners"], y=self.pit_floor()), dict(id=downtown.DECK["id"], corners=downtown.deck_pit(), y=downtown.DECK["y"])],
            holes=[dict(id=west.STADIUM["id"], outline=[list(p) for p in west.OUTLINE], rim=west.STADIUM["rim"])]))
        js("buildings.json", self.buildings)
        js("stairs.json", [dict(s, a=r2([s["a"]])[0], b=r2([s["b"]])[0]) for s in self.stairs])
        js("walls.json", self.walls)
        js("decks.json", [dict({k: v for k, v in d.items() if k != "level"}, line=r2(d["line"])) for d in self.decks])
        walks = [(p, p["line"] if p["kind"] == "road" or p.get("paved") else self.rideable(p["line"])) for p in self.paths if any(self.in_bounds(q) for q in resample(p["line"], 4.0))]
        js("walks.json", [dict(kind=p["kind"], name=p["name"], width=p["w"], line=r2(l), **({"paved": True} if p.get("paved") else {})) for p, l in walks if l])
        js("paint.json", downtown.paint(self))
        js("props.json", pr)
        js("places.json", pl, GAME / "data")

        print(f"h0 {self.h0}  height {self.nx}x{self.nz}  y {self.H.min():.2f}..{self.H.max():.2f}  near {near}")
        print(f"buildings {len(self.buildings)}  stairs {len(self.stairs)}  walls {len(self.walls)} ({self.wall_cuts} mapped lines opened)  decks {len(self.decks)}  "
              f"bounds {len(self.bounds)} points {abs(area(self.bounds)) / 1e4:.1f} ha  places {len(pl)}")
        print({n: len(v) for n, v in pr.items()})
        for n in self.notes:
            print("  " + n)
        print("walks cut where they run through something, inside the bounds:")
        for c in self.cut_walks:
            if self.in_bounds(c[2]):
                print("  way", *c)
        for f in sorted(OUT.iterdir()):
            if f.suffix in (".json", ".bin", ".png"):
                print(f"  {f.name:18} {f.stat().st_size / 1024:8.0f} KB  {hashlib.md5(f.read_bytes()).hexdigest()[:8]}")

    def check_reach(self):
        """Fills the free ground from the start and lists walks the rider cannot get to."""
        px, xs, zs = 0.25, [p[0] for p in self.bounds], [p[1] for p in self.bounds]
        box = (min(xs) - 2, min(zs) - 2, max(xs) + 2, max(zs) + 2)
        m, inb = Mask(box, px), Mask(box, px)
        for b in self.buildings:
            if b["kind"] != "shelter" and not b.get("own"):
                m.poly(b["shape"])
        for x, z, r in WATER:
            m.disc(x, z, r)
        for w in self.walls:
            m.line(w["line"], px)
        inb.poly(self.bounds)
        lab, _ = ndi.label((ndi.distance_transform_edt(~m.arr()) * px > 0.4) & inb.arr())

        def at(p):
            return int(lab[int((p[1] - box[1]) / px), int((p[0] - box[0]) / px)])
        home, lost = at((self.start["x"], self.start["z"])), {}
        assert home, "the start spot is not free"
        for w in self.paths:
            line = None if w["kind"] == "road" or not any(self.in_bounds(q) for q in resample(w["line"], 4.0)) else self.rideable(w["line"])
            if line:
                for p in resample(line, 1.0):
                    if self.in_bounds(p, 1.0) and at(p) != home:
                        lost.setdefault((w["id"], w["kind"]), []).append(p)
        print("walk points the rider cannot reach:", sum(map(len, lost.values())))
        for k, v in lost.items():
            p = v[len(v) // 2]
            b = self.in_building(p, 0.45)
            d = min(line_near(p, w["line"])[0] for w in self.walls)
            print("  ", *k, len(v), "m at", [round(c, 1) for c in p], "building " + (b["name"] or b["id"]) if b else "", f"wall {d:.2f} m" if d < 1 else "")


if __name__ == "__main__":
    bake = Bake(sys.argv[1] if len(sys.argv) > 1 else GAME.parent.parent / "ideas" / "n68" / "map")
    bake.write()
    bake.check_reach()
