"""Draws the sheets of the map page, campus and downtown, from data/world/ and data/landmarks/.

    python tools/map/bake_map_page.py [campus or downtown] [out.png]        without a name: every sheet

North is up and one meter is the same length everywhere, on both sheets too. The boxes and the names of the pictures are the
`sheets` in data/map_page.json (world x0, z0, x1, z1).
Halls stand up a little: each footprint is drawn again farther up the page as the roof, with its south walls between.
Past the ride bounds the drawing fades into the paper, so the map has no hard edge.
Map data (c) OpenStreetMap contributors, ODbL 1.0.
"""
import json
import math
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates, zoom

ROOT = Path(__file__).resolve().parents[2]
W = ROOT / "data/world"
PX_A_METER = 2.32
SS = 3                      # drawn this many times larger, then scaled down
UP = 0.42                   # a meter of height is this many meters up the page
SHADOW = (0.34, 0.24)       # shadow east and south, meters for each meter of height

GRASS, GRASS2 = (156, 194, 122), (146, 186, 113)
TUFT = (112, 155, 88)
WALK, WALK_LINE = (245, 236, 214), (151, 132, 108)
PLAZA, PLAZA2 = (196, 118, 90), (181, 100, 76)
ROAD, ROAD_LINE = (222, 213, 197), (158, 145, 126)
BAY = (250, 245, 234)
MAIN, MAIN_DASH = (243, 207, 122), (255, 248, 226)
STAIR, STAIR_LINE = (232, 220, 194), (122, 96, 84)
BRICK, BRICK2, BAND = (178, 90, 66), (146, 70, 53), (122, 58, 45)
ROOF, SLATE, SLATE2 = (222, 209, 182), (112, 106, 122), (90, 85, 100)
CREAM, CREAM2 = (240, 228, 202), (212, 197, 168)
TAN, TAN2 = (221, 190, 146), (189, 156, 114)
GLASS = (236, 226, 200)
INK = (59, 42, 51)
LEAF, LEAF_LIT, LEAF_TOP = (79, 127, 74), (102, 152, 90), (131, 176, 108)
WATER, FOAM = (134, 190, 214), (232, 246, 250)
ROCK = (185, 173, 156)
STONE = (246, 240, 225)
PURPLE = (91, 46, 145)
PARK_FOUNTAIN = (354.0, 464.0, 6.2)
SHADE = np.array([0.70, 0.70, 0.78])


def js(path):
    return json.loads(path.read_text(encoding="utf8"))


cfg = js(ROOT / "data/map_page.json")
sheet = next((s for s in cfg["sheets"] if s["id"] in sys.argv[1:2]), cfg["sheets"][0])
X0, Z0, X1, Z1 = sheet["box"]
OUT_W = round((X1 - X0) * PX_A_METER)
PAPER = tuple(int(cfg["paper"][i:i + 2], 16) for i in (1, 3, 5))
OUT_H = round(OUT_W * (Z1 - Z0) / (X1 - X0))
K = OUT_W * SS / (X1 - X0)  # drawing px a meter
SIZE = (OUT_W * SS, OUT_H * SS)
world = js(W / "world.json")
rng = random.Random(68)


def px(p, up=0.0):
    return ((p[0] - X0) * K, (p[1] - up - Z0) * K)


def wide(m):
    return max(1, round(m * K))


def seen(x, z, pad=30.0):
    return X0 - pad < x < X1 + pad and Z0 - pad < z < Z1 + pad


def mask_of(polys):
    m = Image.new("L", SIZE, 0)
    d = ImageDraw.Draw(m)
    for p in polys:
        d.polygon([px(q) for q in p], fill=255)
    return m


def put(img, color, cover):
    """Paints color where cover (0 to 1) says so."""
    c = np.clip(cover, 0.0, 1.0)[..., None]
    img += (np.array(color, np.float32) - img) * c


def line(d, pts, color, m, up=0.0, closed=False, caps=True):
    p = [px(q, up) for q in pts]
    if closed:
        p.append(p[0])
    w = wide(m)
    d.line(p, fill=color, width=w, joint="curve")
    r = w / 2
    if caps and r > 1.2:
        for q in (p[0], p[-1]):
            d.ellipse([q[0] - r, q[1] - r, q[0] + r, q[1] + r], fill=color)


# ---------- the ground ----------

def distances():
    """Walk and road distances in meters, inside above 0, over the whole drawing."""
    xs = (np.arange(SIZE[0], dtype=np.float32) + 0.5) / K + X0
    zs = (np.arange(SIZE[1], dtype=np.float32) + 0.5) / K + Z0
    out = []
    maps = [(world["ground_far"], 24.0), (world["ground_near"], 8.0)] + [(t["ground_near"], 8.0) for t in world.get("towns", [])]
    for ch in (0, 1):
        best = None
        for m, span in maps:                     # the exact maps win where they are
            im, box = Image.open(W / m["file"]), m["box"]
            a = np.asarray(im)[..., ch].astype(np.float32) / 255.0
            u = (xs - box[0]) / (box[2] - box[0]) * a.shape[1] - 0.5
            v = (zs - box[1]) / (box[3] - box[1]) * a.shape[0] - 0.5
            vv, uu = np.meshgrid(v, u, indexing="ij")
            got = (map_coordinates(a, [vv, uu], order=1, mode="nearest") - 0.5) * span
            inside = ((xs > box[0] + 1) & (xs < box[2] - 1))[None, :] & ((zs > box[1] + 1) & (zs < box[3] - 1))[:, None]
            best = got if best is None else np.where(inside, got, best)
        out.append(best)
    return out


def stalls(img, road, lean):
    """Parking bays: short white lines along the straight sides of every lot. A lot is any paving wider than a street."""
    f = 3                                        # worked out on every third pixel, then drawn sharp
    k = K / f
    paved = road[::f, ::f] > 0
    core = distance_transform_edt(paved) > 7.0 * k
    lot = (distance_transform_edt(~core) < 7.6 * k) & paved
    deep = gaussian_filter(distance_transform_edt(lot).astype(np.float32), 1.5 * k)
    gy, gx = np.gradient(deep)
    size = np.hypot(gx, gy) + 1e-6
    c, s = math.cos(lean), math.sin(lean)
    gu, gv = (gx * c - gy * s) / size, (gx * s + gy * c) / size
    yy, xx = np.mgrid[0:SIZE[1], 0:SIZE[0]].astype(np.float32)
    u, v = (xx * c - yy * s) / K, (xx * s + yy * c) / K
    big = [zoom(m.astype(np.float32), f, order=0)[:SIZE[1], :SIZE[0]] for m in (deep, np.abs(gu), np.abs(gv), lot)]
    big = [np.pad(m, ((0, SIZE[1] - m.shape[0]), (0, SIZE[0] - m.shape[1])), mode="edge") for m in big]
    row = (big[0] > 1.0 * k) & (big[0] < 5.2 * k) & (big[3] > 0.5)
    tick = np.where(big[1] > 0.97, np.abs(v % 2.9 - 1.45), np.where(big[2] > 0.97, np.abs(u % 2.9 - 1.45), 9.0))
    put(img, BAY, np.clip((0.17 - tick) * K + 0.5, 0, 1) * row)


def ground():
    h, w = SIZE[1], SIZE[0]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = math.radians(27.6)                       # the campus grid leans this much
    across = (xx / K * math.cos(a) - yy / K * math.sin(a))
    stripe = np.sin(across * math.pi / 9.0) * 6.0 + 0.5
    img = np.empty((h, w, 3), np.float32)
    img[:] = GRASS
    put(img, GRASS2, stripe)
    del yy, xx, across, stripe

    walk, road = distances()
    # little grass marks, only on open lawn
    im = Image.fromarray(img.astype(np.uint8))
    d = ImageDraw.Draw(im)
    for _ in range(5200):
        x, z = rng.uniform(X0, X1), rng.uniform(Z0, Z1)
        i, j = int((x - X0) * K), int((z - Z0) * K)
        if not (0 <= i < w and 0 <= j < h) or walk[j, i] > -1.2 or road[j, i] > -1.2:
            continue
        for lean in (-0.5, 0.05, 0.6):
            d.line([(i, j), (i + lean * K * 0.8, j - K * (0.95 - abs(lean) * 0.4))], fill=TUFT, width=wide(0.2))
    img = np.asarray(im).astype(np.float32)

    ink = 0.42
    put(img, ROAD_LINE, (road + ink) * K + 0.5)
    put(img, ROAD, road * K + 0.5)

    stalls(img, road, a)

    # the big streets are yellow with a broken middle line
    m = Image.new("L", SIZE, 0)
    dash = Image.new("L", SIZE, 0)
    dm, dd = ImageDraw.Draw(m), ImageDraw.Draw(dash)
    for s in js(ROOT / "data/streets.json")["streets"]:
        if s["kind"] != "main":
            continue
        line(dm, s["line"], 255, s["width"] - 0.6)
        run, on = 0.0, True
        for a_, b_ in zip(s["line"], s["line"][1:]):
            n = math.dist(a_, b_)
            t = 0.0
            while t < n:
                e = min(n, t + (4.0 if on else 3.4) - run)
                if on:
                    q = [px([a_[0] + (b_[0] - a_[0]) * f / n, a_[1] + (b_[1] - a_[1]) * f / n]) for f in (t, e)]
                    dd.line(q, fill=255, width=wide(0.55))
                run += e - t
                t = e
                if run >= (4.0 if on else 3.4) - 1e-6:
                    run, on = 0.0, not on
    on_road = np.clip(road * K + 0.5, 0, 1)
    put(img, MAIN, np.asarray(m) / 255.0 * on_road)
    put(img, MAIN_DASH, np.asarray(dash) / 255.0 * on_road)

    put(img, WALK_LINE, ((walk + 0.34) * K + 0.5) * (road < 0.1))
    put(img, WALK, walk * K + 0.5)
    if world.get("old_town"):                    # the brick walks of the nine blocks, and the brown ones of the park
        old = mask_of([world["old_town"]])
        od = ImageDraw.Draw(old)
        for x, z, r in world["floors"]:
            disc(od, x, z, r, 255)
        put(img, PLAZA, (walk * K + 0.5) * (np.asarray(old) / 255.0))
    return img


# ---------- things on the ground ----------

def flat_things(d):
    for x, z, r in world["brick"][:2]:           # the two round plazas
        disc(d, x, z, r + 0.3, INK)
        disc(d, x, z, r, PLAZA)
        for f in (0.86, 0.66):
            ring(d, x, z, r * f, PLAZA2, 0.45)
        for i in range(24):
            a = i * math.tau / 24
            line(d, [[x + math.cos(a) * r * 0.66, z + math.sin(a) * r * 0.66], [x + math.cos(a) * r, z + math.sin(a) * r]], PLAZA2, 0.25)
    street = ROOT / "data/downtown_street.json"
    for p in js(street)["rows"]["paws"] if street.exists() else []:
        if seen(*p[:2]):
            paw(d, *p[:3])
    for w_ in js(W / "walls.json"):
        if seen(*w_["line"][0]) and w_["kind"] != "fence":
            line(d, w_["line"], STAIR_LINE, 0.75)
            line(d, w_["line"], CREAM2, 0.32)
    for s in js(W / "stairs.json"):
        a, b, n = s["a"], s["b"], max(2, s["steps"])
        if not seen(*a):
            continue
        run = max(0.4, math.dist(a, b))
        ux, uz = (b[0] - a[0]) / run, (b[1] - a[1]) / run
        h = s["width"] / 2 + 0.25
        quad = [[a[0] - uz * h, a[1] + ux * h], [b[0] - uz * h, b[1] + ux * h], [b[0] + uz * h, b[1] - ux * h], [a[0] + uz * h, a[1] - ux * h]]
        d.polygon([px(q) for q in quad], fill=STAIR)
        rungs = max(2, min(n, int(run / 1.15)))
        for i in range(rungs + 1):
            t = run * i / rungs
            c = [a[0] + ux * t, a[1] + uz * t]
            line(d, [[c[0] - uz * h, c[1] + ux * h], [c[0] + uz * h, c[1] - ux * h]], STAIR_LINE, 0.3)
        line(d, quad[:2], STAIR_LINE, 0.42)
        line(d, quad[2:], STAIR_LINE, 0.42)
    for k in js(W / "decks.json"):
        half = k["width"] / 2
        road = k.get("road", 0) / 2
        line(d, k["line"], INK, half * 2 + 1.0, caps=False)
        line(d, k["line"], WALK, half * 2, caps=False)
        if road:
            line(d, k["line"], ROAD_LINE, road * 2 + 0.6, caps=False)
            line(d, k["line"], MAIN, road * 2, caps=False)
            (x0, z0), (x1, z1) = k["line"][0], k["line"][-1]
            n = int(math.dist(k["line"][0], k["line"][-1]) / 7.4)
            for i in range(n):
                f, g = (i + 0.2) / n, (i + 0.74) / n
                line(d, [[x0 + (x1 - x0) * f, z0 + (z1 - z0) * f], [x0 + (x1 - x0) * g, z0 + (z1 - z0) * g]], MAIN_DASH, 0.55, caps=False)


def paw(d, x, z, yaw):
    """A print of paint day, a little larger than it is."""
    c, s = math.cos(yaw), math.sin(yaw)
    for color, more in ((STONE, 0.45), (PURPLE, 0.0)):
        for u, v, r in ((0, -0.6, 1.1), (-1.5, 0.8, 0.5), (-0.55, 1.45, 0.55), (0.55, 1.45, 0.55), (1.5, 0.8, 0.5)):
            disc(d, x + c * u + s * v, z - s * u + c * v, r + more, color)


def disc(d, x, z, r, color, squash=1.0, up=0.0):
    c = px((x, z), up)
    d.ellipse([c[0] - r * K, c[1] - r * K * squash, c[0] + r * K, c[1] + r * K * squash], fill=color)


def ring(d, x, z, r, color, m):
    c = px((x, z))
    d.ellipse([c[0] - r * K, c[1] - r * K, c[0] + r * K, c[1] + r * K], outline=color, width=wide(m))


# ---------- halls and trees, from the back of the page to the front ----------

def area2(s):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(s, s[1:] + s[:1]))


def long_box(s):
    """The smallest turned box round a footprint: middle, long way, half length, half width."""
    best = None
    for a, b in zip(s, s[1:] + s[:1]):
        n = math.dist(a, b)
        if n < 0.5:
            continue
        ux, uz = (b[0] - a[0]) / n, (b[1] - a[1]) / n
        p = [q[0] * ux + q[1] * uz for q in s]
        o = [-q[0] * uz + q[1] * ux for q in s]
        w_, h_ = max(p) - min(p), max(o) - min(o)
        if best is None or w_ * h_ < best[0]:
            mp, mo = (max(p) + min(p)) / 2, (max(o) + min(o)) / 2
            mid = (mp * ux - mo * uz, mp * uz + mo * ux)
            best = (w_ * h_, mid, (ux, uz), w_ / 2, h_ / 2) if w_ >= h_ else (w_ * h_, mid, (-uz, ux), h_ / 2, w_ / 2)
    return best[1:]


def hall(img, b):
    s = b["shape"]
    if area2(s) < 0:
        s = s[::-1]                              # now the outside of an edge (dx, dz) is (dz, -dx)
    h = b["height"] * UP
    campus, tone = b["tone"] == "campus", b["tone"]
    wall, wall2 = {"campus": (BRICK, BRICK2), "town": (TAN, TAN2), "garage": (ROOF, CREAM2)}.get(tone, (CREAM, CREAM2))
    d = ImageDraw.Draw(img)
    ink = 0.62 if campus else 0.46
    edges = []
    for a, c in zip(s, s[1:] + s[:1]):
        n = math.dist(a, c)
        if n > 0.05 and -(c[0] - a[0]) / n > 0.02:
            edges.append((max(a[1], c[1]), a, c, n))
    line(d, s, INK, ink, closed=True)
    for _, a, c, n in sorted(edges, key=lambda e: e[0]):
        facing = -(c[0] - a[0]) / n
        quad = [px(a), px(c), px(c, h), px(a, h)]
        d.polygon(quad, fill=wall if facing > 0.72 else wall2)
        if n > 5:
            floors = max(1, min(5, round(b["height"] / 4.0)))
            many = max(1, int(n / 3.4))
            for f in range(floors):
                low = h * (f + 0.30) / floors
                for i in range(many):
                    t0, t1 = (i + 0.28) / many, (i + 0.72) / many
                    q0 = [a[0] + (c[0] - a[0]) * t0, a[1] + (c[1] - a[1]) * t0]
                    q1 = [a[0] + (c[0] - a[0]) * t1, a[1] + (c[1] - a[1]) * t1]
                    tall = h / floors * 0.46
                    d.polygon([px(q0, low), px(q1, low), px(q1, low + tall), px(q0, low + tall)], fill=GLASS if campus else SLATE2)
        d.line([quad[3], quad[0], quad[1], quad[2]], fill=INK, width=wide(ink * 0.8), joint="curve")
    top = [px(q, h) for q in s]
    lo = [int(min(p[i] for p in top)) - 8 for i in (0, 1)]
    hi = [int(max(p[i] for p in top)) + 9 for i in (0, 1)]
    at = [(p[0] - lo[0], p[1] - lo[1]) for p in top]
    size = (hi[0] - lo[0], hi[1] - lo[1])
    clip = Image.new("L", size, 0)
    ImageDraw.Draw(clip).polygon(at, fill=255)
    peaked = b["roof"] != "flat" and len(s) <= 22
    base = SLATE if peaked and tone != "town" else ROOF
    if tone == "house" and peaked:
        base = rng.choice([SLATE, (139, 118, 108), (124, 128, 126)])
    roof = Image.new("RGB", size, base)
    rd = ImageDraw.Draw(roof)
    if peaked:
        mid, way, hl, hw = long_box(s)
        side = (-way[1], way[0]) if way[0] >= 0 else (way[1], -way[0])       # the side toward the south
        keep = hl - hw * (0.95 if b["roof"] in ("hip", "mansard") else 0.0)

        def spot(l, o):
            q = px((mid[0] + way[0] * l + side[0] * o, mid[1] + way[1] * l + side[1] * o), h)
            return q[0] - lo[0], q[1] - lo[1]
        dark = tuple(int(v * 0.82) for v in base)
        rd.polygon([spot(-hl - 1, hw + 1), spot(-keep, 0), spot(keep, 0), spot(hl + 1, hw + 1)], fill=dark)
        w_ = wide(ink * 0.62)
        rd.line([spot(-keep, 0), spot(keep, 0)], fill=INK, width=w_)
        if b["roof"] in ("hip", "mansard"):
            for l, o in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
                rd.line([spot(l * keep, 0), spot(l * hl, o * hw)], fill=INK, width=w_)
    else:
        deep = np.asarray(clip) > 128
        dist = distance_transform_edt(np.pad(deep, 1))[1:-1, 1:-1]
        rim = 1.5 if campus else 0.9
        a = np.asarray(roof).copy()
        a[(dist < rim * K)] = BRICK if campus else wall2
        a[(dist >= rim * K) & (dist < (rim + 0.36) * K)] = INK if campus else wall2
        inner = dist > (rim + 4.0) * K
        roof = Image.fromarray(a)
        rd = ImageDraw.Draw(roof)
        spots = np.argwhere(inner)
        if campus and len(spots):
            for _ in range(min(7, 1 + int(len(spots) / K / K / 160))):         # small boxes on the roof
                y, x = spots[rng.randrange(len(spots))]
                w_, h_ = rng.uniform(1.2, 2.4) * K, rng.uniform(0.9, 1.6) * K
                rd.rectangle([x - w_, y - h_, x + w_, y + h_], fill=STONE, outline=STAIR_LINE, width=wide(0.3))
                rd.rectangle([x - w_, y + h_ * 0.35, x + w_, y + h_], fill=CREAM2, outline=STAIR_LINE, width=wide(0.3))
    img.paste(roof, tuple(lo), clip)
    line(d, s, INK, ink, up=h, closed=True)


CROWN = {0: 4.0, 1: 4.5, 2: 3.8, 3: 2.6, 4: 2.5}


def tree(img, t):
    x, z, kind, scale = t
    d = ImageDraw.Draw(img)
    r = CROWN.get(int(kind), 3.6) * scale * 0.86
    up = r * 0.45
    n = 9 if r > 3 else 7
    turn = rng.uniform(0, 1)
    lobes = [(x, z, r * 0.74)]
    for i in range(n):
        a = (i + turn) * math.tau / n
        lobes.append((x + math.cos(a) * r * 0.66, z + math.sin(a) * r * 0.60, r * rng.uniform(0.33, 0.42)))
    line(d, [[x, z + r * 0.72], [x, z]], INK, 0.9)
    for q in lobes:
        disc(d, q[0], q[1], q[2] + 0.42, INK, up=up)
    for q in lobes:
        disc(d, q[0], q[1], q[2], LEAF, up=up)
    for q in lobes:                              # the lit side is the northwest
        disc(d, q[0] - r * 0.12, q[1] - r * 0.13, q[2] * 0.84, LEAF_LIT, up=up)
    for i in range(3):
        a = 3.5 + i * 0.75
        disc(d, x + math.cos(a) * r * 0.42, z + math.sin(a) * r * 0.42, r * 0.2, LEAF_TOP, up=up)
    c = px((x + r * 0.12, z + r * 0.02), up)
    q = r * K * 0.24
    for f in (0.0, 1.0):
        d.arc([c[0] - q + f * q * 1.5, c[1] - q * 0.2 + f * q, c[0] + q + f * q * 1.5, c[1] + q * 1.4 + f * q], 200, 330, fill=(58, 98, 58), width=wide(0.26))


def fountain(d, x, z, r):
    disc(d, x, z, r + 0.5, INK)
    disc(d, x, z, r + 0.05, STONE)
    disc(d, x, z, r - 0.55, INK)
    disc(d, x, z, r - 0.85, WATER)
    if r > 4:
        for f in (0.62, 0.4):
            ring(d, x, z, r * f, FOAM, 0.32)
        for i in range(8):
            a = i * math.tau / 8
            disc(d, x + math.cos(a) * r * 0.55, z + math.sin(a) * r * 0.55, 0.5, FOAM)
    disc(d, x, z, r * 0.24 + 0.3, INK, up=0.6)
    disc(d, x, z, r * 0.24, STONE, up=0.6)
    for s in (-1, 1):
        c = px((x, z), 2.2)
        q = r * K * 0.34
        d.arc([c[0] - q + s * q, c[1] - q * 0.6, c[0] + q + s * q, c[1] + q * 1.6], 180 if s > 0 else 270, 270 if s > 0 else 360, fill=FOAM, width=wide(0.5))


def bell_tower(d):
    x, z = js(ROOT / "data/landmarks/bell_tower.json")["spot"]
    half, tall = 2.6, 9.6
    d.polygon([px((x - half - 1, z + 1.6)), px((x + half + 1, z + 1.6)), px((x + half + 1, z - 0.8)), px((x - half - 1, z - 0.8))], fill=STONE, outline=INK, width=wide(0.4))
    for s in (-1, 1):
        a = x + s * half
        d.polygon([px((a - 0.85, z + 0.9)), px((a + 0.85, z + 0.9)), px((a + 0.85, z), tall), px((a - 0.85, z), tall)], fill=BRICK if s < 0 else BRICK2, outline=INK, width=wide(0.4))
    d.polygon([px((x - half - 1.1, z), tall), px((x + half + 1.1, z), tall), px((x + half + 1.1, z), tall + 1.5), px((x - half - 1.1, z), tall + 1.5)], fill=STONE, outline=INK, width=wide(0.4))
    d.polygon([px((x - half - 1.5, z), tall + 1.4), px((x + half + 1.5, z), tall + 1.4), px((x, z), tall + 5.0)], fill=SLATE, outline=INK, width=wide(0.45))
    disc(d, x, z, 1.35, INK, up=tall - 1.9)
    disc(d, x, z, 1.0, (242, 182, 50), up=tall - 1.9)


def amphitheater(d):
    x, z = js(ROOT / "data/landmarks/memorial_court.json")["ring"]
    r = 8.6
    disc(d, x, z, r + 0.45, INK)
    disc(d, x, z, r, STONE)
    ring(d, x, z, r * 0.84, CREAM2, 0.4)
    # the columns stand round the north side of the stage, with a beam on top
    spots = [[x + math.cos(a) * r * 0.86, z + math.sin(a) * r * 0.72] for a in [math.pi * (1.0 + i / 8.0) for i in range(9)]]
    for p in spots:
        line(d, [p, [p[0], p[1] - 4.6]], INK, 1.25)
        line(d, [p, [p[0], p[1] - 4.6]], STONE, 0.65)
    beam = [[p[0], p[1] - 4.9] for p in spots]
    line(d, beam, INK, 2.1)
    line(d, beam, STONE, 1.2)
    for k in (1.05, 1.32, 1.58):                 # stone seats on the south side
        for i in range(3):
            a0 = math.pi * (0.22 + 0.2 * i)
            arc = [[x + math.cos(a0 + math.pi * 0.16 * f) * r * k, z + 2.2 + math.sin(a0 + math.pi * 0.16 * f) * r * k * 0.9] for f in (0, 0.5, 1)]
            line(d, arc, INK, 1.5)
            line(d, arc, CREAM, 0.85)


def lions(img, trees):
    c = js(ROOT / "data/landmarks/lion_habitat.json")
    d = ImageDraw.Draw(img)
    yard = js(ROOT / "data/lion_yard.json")
    fence = c["fence"]["line"]
    p = yard["pool"]
    disc(d, *p["at"], p["r"] + 1.1, INK, 0.72)
    disc(d, *p["at"], p["r"] + 0.7, ROCK, 0.72)
    disc(d, *p["at"], p["r"] - 0.1, WATER, 0.7)
    for x, z, w_ in [(*s["at"], s["half"][0]) for s in yard["ledge"]["steps"]] + [s[:3] for s in yard["stones"] if s[2] > 0.8]:
        disc(d, x, z, w_ + 0.35, INK, 0.75, 0.6)
        disc(d, x, z, w_, ROCK, 0.75, 0.6)
    for i, s in enumerate(c["shelters"]):
        hall(img, {"shape": s, "height": 5.0, "tone": "campus", "roof": "hip"})
    hall(img, {"shape": c["den"]["shape"], "height": 8.0, "tone": "campus", "roof": "flat"})
    tree(img, [*yard["oak"]["at"], 0, 1.1])
    for a, b in zip(fence, fence[1:]):
        n = max(1, round(math.dist(a, b) / 2.2))
        for i in range(n + 1):
            q = [a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n]
            line(d, [q, [q[0], q[1] - 1.5]], INK, 0.42)
        line(d, [[a[0], a[1] - 1.4], [b[0], b[1] - 1.4]], INK, 0.42)


def stadium_floor(d):
    """The new stadium from above: the bowl, the field with its lines and the rows of seats. The concourse is a walk in the ground map."""
    s = js(ROOT / "tools/map/west.json")["stadium"]
    d.polygon([px(q) for q in s["pit"]], fill=GRASS2)
    line(d, s["pit"], INK, 0.7, closed=True)
    for t in s["stands"]:
        d.polygon([px(q) for q in t["front"] + t["back"][::-1]], fill=TAN)
        for k in range(1, 6):
            row = [[a[0] + (b[0] - a[0]) * k / 6, a[1] + (b[1] - a[1]) * k / 6] for a, b in zip(t["front"], t["back"])]
            line(d, row, TAN2, 0.5)
        line(d, t["front"] + t["back"][::-1], INK, 0.6, closed=True)
    a, b, c, e = s["field"]                      # two corners of the north end, then the south end
    at = lambda u, v: [a[0] + (b[0] - a[0]) * u + (e[0] - a[0]) * v, a[1] + (b[1] - a[1]) * u + (e[1] - a[1]) * v]
    for v0, v1, color in ((0, 1, GRASS), (0, 1 / 12, PURPLE), (11 / 12, 1, PURPLE)):
        d.polygon([px(q) for q in (at(0, v0), at(1, v0), at(1, v1), at(0, v1))], fill=color)
    for k in range(1, 12):
        line(d, [at(0, k / 12), at(1, k / 12)], STONE, 0.6, caps=False)
    line(d, [a, b, c, e], STONE, 0.9, closed=True)
    line(d, s["outline"], INK, 0.9, closed=True)


def ball_field(d):
    """The baseball field (0.9.0): the turf, the brown track and infield, the lines and the bases. And the greenhouse, a glass roof."""
    b = js(ROOT / "data/ball_park.json")
    at = lambda q: [b["home"][k] + b["third"][k] * q[0] + b["first"][k] * q[1] for k in (0, 1)]
    shape = lambda pts, fill: d.polygon([px(at(q)) for q in pts], fill=fill)
    dirt, far = (166, 122, 96), 27.43
    shape(b["turf"], dirt)
    mid = [sum(q[k] for q in b["turf"]) / len(b["turf"]) for k in (0, 1)]
    shape([[mid[k] + (q[k] - mid[k]) * 0.93 for k in (0, 1)] for q in b["turf"]], GRASS)
    arc = [[13.0 + 28.9 * math.cos(a), 13.0 + 28.9 * math.sin(a)] for a in (math.radians(g) for g in range(-28, 119, 6))]
    shape([[-3.0, -3.0], [32.0, -3.0]] + arc + [[-3.0, 32.0]], dirt)
    shape([[3.4, 3.4], [far - 3.4, 3.4], [far - 3.4, far - 3.4], [3.4, far - 3.4]], GRASS2)
    disc(d, *at([13.04, 13.04]), 2.7, dirt)
    line(d, [at([76, 0]), at([0, 0]), at([0, 74])], STONE, 0.6, caps=False)
    for q in ([0, 0], [far, 0], [far, far], [0, far]):
        disc(d, *at(q), 1.0, STONE)
    line(d, [at(q) for q in b["turf"]], INK, 0.7, closed=True)
    g = js(ROOT / "data/greenhouse.json")
    a, s = g["along"], (g["along"][1], -g["along"][0])
    box = lambda u0, u1: [[g["at"][k] + a[k] * u + s[k] * v for k in (0, 1)] for u, v in ((u0, -g["half"]), (u1, -g["half"]), (u1, g["half"]), (u0, g["half"]))]
    d.polygon([px(q, 2.0) for q in box(*g["glass"])], fill=(120, 142, 150))
    d.polygon([px(q, 2.0) for q in box(*g["room"])], fill=TAN)
    for k in range(0, 7):
        u = g["glass"][0] + (g["glass"][1] - g["glass"][0]) * k / 6
        line(d, [[g["at"][i] + a[i] * u + s[i] * v for i in (0, 1)] for v in (-g["half"], g["half"])], STONE, 0.3, up=2.0, caps=False)
    line(d, box(g["glass"][0], g["room"][1]), INK, 0.6, up=2.0, closed=True)


def shadows(img, halls, trees):
    m = Image.new("L", SIZE, 0)
    d = ImageDraw.Draw(m)
    for b in halls:
        for i in range(9):
            f = b["height"] * i / 8
            d.polygon([px((q[0] + SHADOW[0] * f, q[1] + SHADOW[1] * f)) for q in b["shape"]], fill=255)
    for x, z, kind, scale in trees:
        r = CROWN.get(int(kind), 3.6) * scale * 0.86
        disc(d, x + r * 0.5, z + r * 0.42, r * 0.98, 255, 0.86)
    cover = (np.asarray(m).astype(np.float32) / 255.0)[..., None]
    img *= 1.0 - cover * (1.0 - SHADE.astype(np.float32))


def main():
    if len(sys.argv) < 2:
        for each in cfg["sheets"]:
            subprocess.run([sys.executable, "-B", __file__, each["id"]], check=True)
        return
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / sheet["picture"].removeprefix("res://")
    campus = sheet["id"] == "campus"
    skip = {"george_h_carroll_lion_habitat", "david_b_carroll_observatory", "steven_carroll_observatory", "memorial_amphitheater"}
    halls = [b for b in js(W / "buildings.json") if b["id"] not in skip and any(seen(*q) for q in b["shape"])]
    tower, _, board = js(ROOT / "tools/map/west.json")["stadium"]["casters"]
    halls += [dict(b, tone="campus", roof="flat") for b in (tower, board)] if campus else []
    trees = [t for t in js(W / "props.json")["trees"] if seen(t[0], t[1])]

    img = ground()
    im = Image.fromarray(img.astype(np.uint8))
    flat_things(ImageDraw.Draw(im))
    if campus:
        stadium_floor(ImageDraw.Draw(im))
        ball_field(ImageDraw.Draw(im))
    img = np.asarray(im).astype(np.float32)
    shadows(img, halls, trees)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for x, z, r in world["water"]:
        fountain(d, x, z, r)
    if not campus:
        fountain(d, *PARK_FOUNTAIN)

    row = [(sum(q[1] for q in b["shape"]) / len(b["shape"]) * 0.5 + max(q[1] for q in b["shape"]) * 0.5, 0, b) for b in halls]
    row += [(t[1] + 1.0, 1, t) for t in trees]
    row += [(-127.0, 2, None), (-62.0, 3, None), (8.0, 4, None)] if campus else []
    for _, what, one in sorted(row, key=lambda r: (r[0], r[1])):
        if what == 0:
            hall(im, one)
        elif what == 1:
            tree(im, one)
        elif what == 2:
            bell_tower(d)
        elif what == 3:
            amphitheater(d)
        else:
            lions(im, trees)

    # past the ride bounds the drawing turns to paper
    inside = np.asarray(mask_of([world["bounds"]]).resize((OUT_W, OUT_H), Image.BOX)) > 127
    off = distance_transform_edt(~inside) * (X1 - X0) / OUT_W
    yy, xx = np.mgrid[0:OUT_H, 0:OUT_W].astype(np.float32)
    m = (X1 - X0) / OUT_W
    side = np.clip(np.minimum(xx, OUT_W - 1 - xx) * m / 105.0, 0, 1)
    end = np.clip(np.minimum(yy, OUT_H - 1 - yy) * m / 22.0, 0, 1)
    fade = np.clip(off / 3.0, 0, 1) * 0.42 + np.clip((off - 3) / 75.0, 0, 1) * 0.42
    fade = 1.0 - (1.0 - fade) * side * side * (3 - 2 * side) * end * end * (3 - 2 * end)
    small = np.asarray(im.resize((OUT_W, OUT_H), Image.LANCZOS)).astype(np.float32)
    put(small, PAPER, fade)

    # the line round the ride: broken, purple
    b = world["bounds"]
    over = Image.new("L", SIZE, 0)
    od = ImageDraw.Draw(over)
    walk_ = [b[-1]] + b
    run = 0.0
    for p, q in zip(walk_, walk_[1:]):
        n = math.dist(p, q)
        t = 0.0
        while t < n:
            e = min(n, t + 0.5)
            if run % 9.0 < 5.6:
                line(od, [[p[0] + (q[0] - p[0]) * f / n, p[1] + (q[1] - p[1]) * f / n] for f in (t, e)], 255, 1.5)
            run += e - t
            t = e
    put(small, PURPLE, np.asarray(over.resize((OUT_W, OUT_H), Image.LANCZOS)).astype(np.float32) / 255.0)
    got = Image.fromarray(np.clip(small + 0.5, 0, 255).astype(np.uint8))
    got.save(out, optimize=True)
    print("MAP PAGE ok", out.name, got.size, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
