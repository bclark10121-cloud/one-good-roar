"""Trees, benches, racks, lamps, markers and place names for bake_world.py."""
import math, random, re
import numpy as np
import downtown
import west
from scipy import ndimage as ndi
from geo import Mask, inside, length, line_near, resample, yaw_of

PX = 0.5
TREES_IN, TREES_OUT = 450, 2200
QUADS = [(47, 27, 75), (0, 0, 60), (20, -95, 80), (45, -128, 45), (-35, 185, 40), (-60, -90, 60)]   # x, z, radius: full tree cover here
CLEAR = [(-43.6, -64.2, 15), (47, 27, 20), (-12, 205, 9)]                                           # the amphitheater, the plaza, the Founded 1830 sign

# the view of a hall from its main door: door x, z and the way out. 14 m wide and 40 m long
FRONTS = {"Wesleyan Hall": (20.4, -170.6, .995, .100), "Bibb Graves Hall": (20.7, -21.7, .477, .879), "Rogers Hall": (-34.0, 165.0, .548, .837)}
FRONT_WIDE, FRONT_LONG, FRONT_MAPPED = 14.0, 40.0, 20.0
HOME_GAP = 1.5                         # props stay this far from every building and shelter. The 0.5 m grid can eat 0.4 of it


# the halls that got their real fronts in 0.2: door x, z and yaw. Trees come out after seeding, so no other tree moves
DOORS = [(13.8, 43.8, 2.0554), (87.1, -56.9, -1.6828), (-12.35, 312.35, 2.037), (-356.65, 9.7, 0.449), (17.4, -81.4, -0.1244), (16.6, 139.25, 1.4701),
         (-95.7, -119.5, 0.30)]   # the last one: the canopy corner, seen from the south
FELLED = [(-83.2, -124.0), (-94.7, -112.2), (-88.6, -115.0), (-101.1, -118.2)]    # open lawn in the photos of the Computing and Mathematics Building
DOOR_WIDE, DOOR_LONG = 11.0, 26.0
LAMP_MOVES = [((-48.4, -50.2), (-50.7, -51.9))]      # it hid the soldier of the memorial court
BENCH_MOVES = [((-88.3, -20.4), (-87.6, -20.1))]       # its end stood on the middle of some steps
BENCHES_OUT = [(-37.0, -74.3)]                       # a wooden one among the dark benches that the amphitheater draws itself
# what stops a ride, as circles in meters: [to the side, forward, radius]. The shapes are drawn by props_view.gd
SOLID = dict(benches=[[x, 0.0, 0.28] for x in (-0.62, -0.31, 0.0, 0.31, 0.62)], lamps=[[0.0, 0.0, 0.2]],
             racks=[[x, 0.0, 0.28] for x in (-0.87, -0.58, -0.29, 0.0, 0.29, 0.58, 0.87)], markers=[[x, 0.0, 0.1] for x in (-0.4, -0.2, 0.0, 0.2, 0.4)])


def in_front(p, long):
    for x, z, dx, dz in FRONTS.values():
        u, v = p[0] - x, p[1] - z
        if -1 < u * dx + v * dz < long and abs(u * dz - v * dx) < FRONT_WIDE / 2:
            return True
    return False


# 0.6.0, the ground to the north
NEW_BENCHES = [(-293.8, -153.3, 0.556), (-285.3, -158.5, 0.556)]     # on the patio behind LaGrange Hall, their backs to the hill
TREES_NORTH = 46
HALL_GAP = 5.0                          # and trees this far from a hall that came later
NORTH_OPEN = [(-269, -121, 11), (-290, -160, 15), (-190, -243, 13)]      # the front and the patio of LaGrange Hall, the north door of the deck


def more_trees(b, trees, small, free, at):
    """More trees for the ground that opened in 0.6.0. They have their own dice, so no older tree moves."""
    rng, out, tries = random.Random(606), [], 0
    while len(out) < TREES_NORTH and tries < 60000:
        tries += 1
        p = (rng.uniform(-476, -110), rng.uniform(-432, -100))
        if b.at_grid(b.north_sd, p) <= 1.5 or b.at_grid(b.old_sd, p) > -1.5 or at(free, p) < 4.2 or any(math.dist(p, c[:2]) < c[2] for c in NORTH_OPEN):
            continue
        if any(math.dist(p, t[:2]) < 9.5 for t in trees + out) or any(math.dist(p, q[:2]) < 3 for q in small):
            continue
        kind = rng.choices((0, 1, 2), (6, 2, 2))[0]
        out.append([round(p[0], 1), round(p[1], 1), kind, round(rng.uniform(0.6, 0.85) if kind == 2 else rng.uniform(0.85, 1.25), 2)])
    b.notes.append(f"trees added to the ground in the north: {len(out)}")
    return out


def west_trees(b, trees, small, free, paved, at):
    """A few trees for the ground that opened in 0.7.0, with dice of their own, and those round the stage of Greek Row."""
    rng, out, tries = random.Random(707), [], 0
    for x, z, kind, scale in west.LAWN_TREES:
        assert at(paved, (x, z)) > 2.0 and not_west((x, z)) is None and all(math.dist((x, z), t[:2]) > 5 for t in trees), (x, z, at(paved, (x, z)), not_west((x, z)))
        out.append([x, z, kind, scale])
    while len(out) < west.TREES + len(west.LAWN_TREES) and tries < 60000:
        tries += 1
        p = (rng.uniform(-600, -200), rng.uniform(-360, 380))
        if not b.in_west(p, 2.5) or b.at_grid(b.north_sd, p) > -2.5 or at(free, p) < 4.4 or not_west(p):
            continue
        if any(math.dist(p, t[:2]) < 13 for t in trees + out) or any(math.dist(p, q[:2]) < 3 for q in small):
            continue
        kind = rng.choices((0, 1, 2), (6, 2, 2))[0]
        out.append([round(p[0], 1), round(p[1], 1), kind, round(rng.uniform(0.6, 0.85) if kind == 2 else rng.uniform(0.85, 1.2), 2)])
    b.notes.append(f"trees added to the ground in the west: {len(out)}")
    return out


def town_props(b, rows, box, dist, at):
    """Downtown (0.8.0): what stands on the new paving goes, and what its pieces asked for comes. Older ground stays as it is."""
    walk, road, _, sb, solid = b.layers(box, PX, shadow=False)
    paved = dist(walk | road | sb | solid)
    street = dist(road)
    for t in [t for t in rows["trees"] if any(math.dist(t[:2], q) < 0.35 for q in downtown.DATA["trees_out"])]:
        rows["trees"].remove(t)
    for m in list(rows["markers"]):
        if m[3] in downtown.MARKERS_OUT:
            rows["markers"].remove(m)
        m[3] = downtown.MARKERS_NEW.get(m[3], m[3])
        m[:2] = downtown.MARKERS_MOVE.get(m[3], m[:2])

    def beside(p, gap, far):
        """The nearest spot at least gap meters off all paving, or p itself when there is none within far."""
        spots = ((p[0] + r * 0.25 * math.cos(k * math.tau / 24), p[1] + r * 0.25 * math.sin(k * math.tau / 24)) for r in range(int(far * 4) + 1) for k in range(24 if r else 1))
        return next(([round(q[0], 1), round(q[1], 1)] for q in spots if at(paved, q) >= gap), list(p[:2]))
    for m in rows["markers"]:
        if downtown.is_town(m) and b.in_bounds(m[:2]) and m[3] not in downtown.MARKERS_MOVE and at(paved, m) < 0.8:
            m[:2] = beside(m, 0.9, 6.0)
    gone = {}
    for name, list_ in rows.items():
        gap = 1.5 if name == "trees" else 0.4
        for q in list(list_):
            if b.in_west(q[:2], -4) or not downtown.is_town(q):
                continue
            why = downtown.not_here(q[:2], name) or (at(paved, q) < gap and (name in ("trees", "lamps") or at(street, q) < 0.3) and "paving")
            if why:
                list_.remove(q)
                gone.setdefault((name, why), []).append(q[:2])
    trees = rows["trees"]
    for x, z, kind, scale in downtown.DATA["trees_add"]:
        for t in [t for t in trees if math.dist(t[:2], (x, z)) < 5]:
            trees.remove(t)
        trees.append([*beside((x, z), 1.5, 5.0), kind, scale])
    b.notes.append("downtown, taken out: " + ", ".join(f"{len(v)} {n} ({w})" for (n, w), v in gone.items()))


def not_west(p, gap=0.0):
    """Why no tree, bench or lamp may stand at p in the west, or None."""
    if any(math.dist(p, q) < 0.5 for q in west.FELLED):
        return "felled"
    if inside(p, west.BALL_PAD) or inside(p, west.BALL["way_in"]):
        return "ball park"
    ring = west.OUTLINE + west.OUTLINE[:1]
    if inside(p, west.OUTLINE) or line_near(p, ring)[0] < west.OUT_FREE + 1.0:
        return "stadium"
    for d in west.STADIUM["doors"]:
        if west.in_front(p, d["mid"], math.degrees(math.atan2(*d["out"])), 26.0, d["wide"] / 2 + 2.0):
            return "gate"
    for h in west.DATA["houses"]:
        s = h["outline"]
        if inside(p, s) or line_near(p, s + s[:1])[0] < 4.0 or west.in_front(p, h["front"], h["yaw"], 9.0, 6.0):
            return h["id"]
    g = west.DATA["stage"]
    s = g["outline"]
    if inside(p, s) or line_near(p, s + s[:1])[0] < 3.0 or west.in_front(p, g["front"], g["yaw"], 13.0, 8.0):
        return "stage"


def make_props(b):
    import bake_world as bw
    box = bw.BOX
    walk, road, _, sb, solid = b.layers(box, PX, shadow=False, old=True)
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
        if h["id"] not in b.new_homes:
            homes.poly(b.old_shape.get(h["id"], h["shape"]))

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
            if b.in_core(p) != inner or at(far, p) < 2.6 or at(hard_d, p) < 3.2 or at(home_d, p) < 3.2 or in_front(p, FRONT_LONG) or not free(p, 5.0) or rng.random() > want(p, inner):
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
    by_length = sorted(walks, key=lambda w: -length(w["line"]))
    # the core first and in the same order as ever, then the walks by the halls outside it
    for w, held in [(w, b.in_core) for w in by_length if not w.get("new")] + [(w, lambda p: b.at_grid(b.north_sd, p) > 0) for w in by_length if not w.get("west")] + [(w, b.in_west) for w in by_length if not w.get("town")] + [(w, lambda p: b.in_bounds(p) and not b.in_west(p, -4) and not downtown.in_bricks(p)) for w in by_length if not w.get("paved")]:
        if w["side"] == "crossing" or length(w["line"]) < 30 or not held(w["line"][len(w["line"]) // 2]):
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
                if clear and at(far, p) >= 0.4 and at(home_d, p) >= HOME_GAP and held(p):
                    lamps.append([round(p[0], 1), round(p[1], 1), yaw_of(-n[0], -n[1])])
                    side = -side
                    break
    for p in lamps:
        for was, now in LAMP_MOVES:
            if math.dist(p[:2], was) < 0.3:
                assert at(far, now) >= 0.4 and at(home_d, now) >= HOME_GAP, now
                p[:2] = now
                b.notes.append(f"lamp moved from {was} to {now}")
    kept = [t for t in trees if not any(0 < (t[0] - x) * math.sin(yaw) + (t[1] - z) * math.cos(yaw) < DOOR_LONG
            and abs((t[0] - x) * math.cos(yaw) - (t[1] - z) * math.sin(yaw)) < DOOR_WIDE / 2 for x, z, yaw in DOORS)]
    b.notes.append(f"trees taken out in front of the new halls: {len(trees) - len(kept)}")
    # what 0.2 built on the old lawn: nothing may stand on it
    walk2, road2, _, sb2, solid2 = b.layers(box, PX, shadow=False, west_too=False)
    new = dist((walk2 | road2 | sb2 | solid2) & ~(walk | road | sb | solid))
    was, kept = len(kept), [t for t in kept if at(new, t) >= 1.6 and not any(math.dist(t[:2], q) < 0.3 for q in FELLED)]
    b.notes.append(f"trees taken out of the new walks and lawn: {was - len(kept)}")
    halls = [h["shape"] + h["shape"][:1] for h in b.buildings if h["id"] in b.new_homes]
    kept = [t for t in kept if all(line_near(t[:2], s)[0] > HALL_GAP for s in halls)]
    for name, rows in (("benches", benches), ("lamps", lamps), ("racks", racks), ("markers", markers)):
        for q in [q for q in rows if at(new, q) < 0.5]:
            rows.remove(q)
            b.notes.append(f"{name} taken off new paving at {q}")
    # last, because the lamps are placed around every bench
    for was, now in BENCH_MOVES:
        p = min(benches, key=lambda q: math.dist(q[:2], was))
        assert math.dist(p[:2], was) < 0.3 and at(far, now) >= 0.4 and at(home_d, now) >= HOME_GAP, now
        p[:2] = now
        b.notes.append(f"bench moved from {was} to {now}")
    for q in BENCHES_OUT:
        was = len(benches)
        benches = [p for p in benches if math.dist(p[:2], q) > 0.3]
        assert len(benches) == was - 1, q
        b.notes.append(f"bench taken out at {q}")
    trees = kept
    trees += more_trees(b, trees, benches + lamps + racks + markers, dist(walk2 | road2 | sb2 | solid2 | hard), at)
    benches += [list(p) for p in NEW_BENCHES]
    # the west of 0.7, after everything older has its place
    walk3, road3, _, sb3, solid3 = b.layers(box, PX, shadow=False, town=False)
    paved = dist(walk3 | road3 | sb3 | solid3)
    for name, rows, gap in (("trees", trees, 1.6), ("benches", benches, 0.4), ("lamps", lamps, 0.6), ("racks", racks, 0.4), ("markers", markers, 0.4)):
        for q in [q for q in rows if b.at_grid(b.north_sd, q[:2]) < 0 and b.in_west(q[:2], -30) and (not_west(q[:2]) if name == "trees" or inside(q[:2], b.pad_grown) else at(paved, q) < gap)]:
            rows.remove(q)
            b.notes.append(f"{name} taken out of the west at {q[:2]}: {not_west(q[:2]) or 'paving'}")
    for q in [q for q in trees if b.at_grid(b.north_sd, q[:2]) < 0 and b.in_west(q[:2], -30) and at(paved, q) < 1.4]:
        trees.remove(q)
        b.notes.append(f"tree taken off new paving in the west at {q[:2]}")
    trees += west_trees(b, trees, benches + lamps + racks + markers, dist(walk3 | road3 | sb3 | solid3 | hard), paved, at)
    trees = [t for t in trees if not any(math.dist(t[:2], q) < 0.3 for q in west.FELLED)]      # one of them stands on older ground
    town_props(b, dict(trees=trees, benches=benches, lamps=lamps, racks=racks, markers=markers), box, dist, at)
    return dict(trees=trees, benches=benches, lamps=lamps, racks=racks, markers=markers, solid=SOLID)


# The sights of 0.6.0: id, name, x, z, r. The names are the ones on the school's own map. They stand where data/landmarks/ puts them.
SIGHTS = [
    ("fountain_luckey_crocker", "Dr. Luckey Crocker Fountain", 51.2, -19.5, 9),
    ("pride_of_lions", "Pride of Lions Sculpture", 51, -62, 9),
    ("victory_flame", "Victory Flame", -36, -24.2, 7),
    ("carroll_statue", "George H. Carroll Statue", 66.3, 7.9, 5),
    ("street_clock", "Opler Street Clock", -215, -122, 10),
    ("keenum_sundial", "Joe Keenum Sundial", 64, -110, 7),
    ("huckaba_sundial", "Dr. Huckaba Sundial", 57, 79, 4),
    ("alumni_garden", "Alumni Garden", 57.8, 82.5, 10),
    ("holshouser_garden", "Joy Holshouser Memorial Garden", 51.5, 55.5, 8),
    ("wilbanks_garden", "Wilbanks Memorial Garden", -80.5, -38, 9),
]


WEST_SIGHTS = [
    ("new_stadium", "The new stadium", -490, -221, 95),
    ("flowers_hall", "Flowers Hall", -440, -72, 24),
    ("greek_row", "Greek Row", -497, 234, 20),
]


def make_places(b):
    import bake_world as bw
    out, seen = [], set()

    def add(name, x, z, r, i=None):
        i = i or re.sub(r"[^a-z0-9]+", "_", name.lower().replace("'", "")).strip("_")
        if i not in seen:
            seen.add(i)
            out.append(dict(id=i, name=name, x=round(x, 1), z=round(z, 1), r=round(r)))
    # shorter or newer names, from research 01
    better = {"Guillot University Center (GUC)": "Guillot University Center", "Powers Hall (International Student Services)": "Powers Hall",
              "The Commons": "Wendell W. Gunn University Commons",
              "Bennett Infirmary": "Human Performance Lab", "Flowers Hall Annex": "Hal Self Field House", "Towers Cafeteria": "Mane Market", "Wesley Foundation Student Center": "Wesley Foundation", "Florence-Lauderdale Public Library": "Library"}
    keep = {"Flowers Hall": "cb_s_bank_arena", "The Commons": "gunn_university_commons", "Burford Science and Technology": "science_building", "Leo's Stone Lodge": "stone_lodge", "Parking Deck": "parking_garage", "Bennett Infirmary": "bennett_infirmary", "Flowers Hall Annex": "flowers_hall_annex", "Towers Cafeteria": "towers_cafeteria", "Wesley Foundation Student Center": "wesley_foundation_student_center", "Florence-Lauderdale Public Library": "florence_lauderdale_public_library"}      # saves hold these ids, so a new name never changes one
    add("Harrison Plaza", 47, 27, 20)
    add("Crocker Fountain", 0, 0, 12)
    add("Smith Bell Tower", 45.5, -128.5, 14)
    add(bw.HABITAT, 82, -4, 24)
    for h in b.buildings:
        if h["name"] == "Student Counseling Center":
            continue        # it moved into Rice Hall: west.json has its new spot
        if h["name"] and (h["tone"] == "campus" or h["kind"] == "church" or h["name"] in ("Parking Deck", "Pope's Tavern Museum", "Florence-Lauderdale Public Library")):
            xs, zs = [p[0] for p in h["shape"]], [p[1] for p in h["shape"]]
            add(better.get(h["name"], h["name"]), (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2, math.hypot(max(xs) - min(xs), max(zs) - min(zs)) / 2 + 6, keep.get(h["name"]))
    streets = {}
    for w in b.ways:
        t = w["t"]
        if t.get("name") and t.get("highway") in bw.WIDTH and t["highway"] not in ("footway", "steps"):
            streets.setdefault(t["name"], []).extend(p for p in resample(w["line"], 5.0) if bw.BOX[0] < p[0] < bw.BOX[2] and bw.BOX[1] < p[1] < bw.BOX[3])
    for n, pts in sorted(streets.items()):
        if pts:
            near = [p for p in pts if b.at_grid(b.north_sd, p) > 0] or [p for p in pts if b.in_west(p)] or [p for p in pts if b.in_bounds(p)] or pts
            c = (sum(p[0] for p in near) / len(near), sum(p[1] for p in near) / len(near))
            c = min(near, key=lambda p: math.dist(p, c))
            add(n, c[0], c[1], 18)
    for i, n, x, z, r in SIGHTS + WEST_SIGHTS + west.DATA["places"] + downtown.PLACES:
        add(n, x, z, r, i)
    return out
