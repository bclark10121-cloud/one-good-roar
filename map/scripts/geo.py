"""Line and mask maths for bake_world.py. Points are (x, z) in meters."""
import math, sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi


def area(p):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) / 2


def length(line):
    return sum(math.dist(a, b) for a, b in zip(line, line[1:]))


def inside(p, poly):
    c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < (x2 - x1) * (p[1] - y1) / (y2 - y1) + x1:
            c = not c
    return c


def seg_near(p, a, b):
    """Distance from p to segment ab and the nearest point on it."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dz * dz
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / l2))
    q = (a[0] + dx * t, a[1] + dz * t)
    return math.dist(p, q), q


def line_near(p, line):
    return min((seg_near(p, a, b) for a, b in zip(line, line[1:])), key=lambda r: r[0])


def cross(a, b, c, d):
    """The point where segment ab meets cd, or None."""
    r, s = (b[0] - a[0], b[1] - a[1]), (d[0] - c[0], d[1] - c[1])
    k = r[0] * s[1] - r[1] * s[0]
    if abs(k) < 1e-9:
        return None
    t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / k
    u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / k
    return (a[0] + r[0] * t, a[1] + r[1] * t) if 0 <= t <= 1 and 0 <= u <= 1 else None


def resample(line, step):
    """The line as points `step` apart, with both ends."""
    line = [tuple(p) for p in line]
    out, left = [line[0]], step
    for a, b in zip(line, line[1:]):
        l, at = math.dist(a, b), left
        while at < l:
            out.append((a[0] + (b[0] - a[0]) * at / l, a[1] + (b[1] - a[1]) * at / l))
            at += step
        left = at - l
    if math.dist(out[-1], line[-1]) > 0.05:
        out.append(line[-1])
    return out


def simplify(pts, tol):
    if len(pts) < 3:
        return pts
    i, d = max(((i, seg_near(p, pts[0], pts[-1])[0]) for i, p in enumerate(pts[1:-1], 1)), key=lambda r: r[1])
    return [pts[0], pts[-1]] if d <= tol else simplify(pts[:i + 1], tol)[:-1] + simplify(pts[i:], tol)


def simplify_ring(p, tol):
    sys.setrecursionlimit(10000)
    h = len(p) // 2
    return simplify(p[:h + 1], tol)[:-1] + simplify(p[h:] + p[:1], tol)[:-1]


def rect_area(s):
    """Area of the smallest turned rectangle round a shape."""
    best = 1e18
    for a, b in zip(s, s[1:] + s[:1]):
        l = math.dist(a, b)
        if l > 1e-6:
            u = ((b[0] - a[0]) / l, (b[1] - a[1]) / l)
            f = [p[0] * u[0] + p[1] * u[1] for p in s]
            g = [p[1] * u[0] - p[0] * u[1] for p in s]
            best = min(best, (max(f) - min(f)) * (max(g) - min(g)))
    return best


def yaw_of(dx, dz):
    return round(math.atan2(dx, dz), 3)


class Mask:
    """A black and white picture of the ground at `px` meters a pixel."""

    def __init__(self, box, px):
        self.box, self.px = box, px
        self.im = Image.new("L", (int(round((box[2] - box[0]) / px)), int(round((box[3] - box[1]) / px))), 0)
        self.d = ImageDraw.Draw(self.im)

    def p(self, q):
        return ((q[0] - self.box[0]) / self.px - 0.5, (q[1] - self.box[1]) / self.px - 0.5)

    def poly(self, pts):
        if len(pts) > 2:
            self.d.polygon([self.p(q) for q in pts], fill=255)

    def disc(self, x, z, r, fill=255):
        cx, cy = self.p((x, z))
        r /= self.px
        self.d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)

    def line(self, pts, w, caps=True):
        for a, b in zip(pts, pts[1:]):
            l = math.dist(a, b)
            if l > 1e-6:
                nx, nz = -(b[1] - a[1]) / l * w / 2, (b[0] - a[0]) / l * w / 2
                self.poly([(a[0] + nx, a[1] + nz), (b[0] + nx, b[1] + nz), (b[0] - nx, b[1] - nz), (a[0] - nx, a[1] - nz)])
        for q in (pts if caps else pts[1:-1]):
            self.disc(q[0], q[1], w / 2)

    def arr(self):
        return np.asarray(self.im) > 127


def signed(mask, px):
    """Meters to the edge, plus inside, minus outside."""
    a = ndi.distance_transform_edt(mask).astype(np.float32)
    b = ndi.distance_transform_edt(~mask).astype(np.float32)
    return np.where(mask, a - 0.5, 0.5 - b) * px


def shrink(a, k):
    h, w = a.shape[0] // k, a.shape[1] // k
    return a[:h * k, :w * k].reshape(h, k, w, k).mean((1, 3))


def trace(mask, box, px):
    """The outer edge of one filled shape, a point for each pixel side."""
    m, nxt = np.pad(mask, 1), {}
    for j, i in np.argwhere(m & ~np.roll(m, 1, 0)).tolist(): nxt[(i, j)] = (i + 1, j)
    for j, i in np.argwhere(m & ~np.roll(m, -1, 1)).tolist(): nxt[(i + 1, j)] = (i + 1, j + 1)
    for j, i in np.argwhere(m & ~np.roll(m, -1, 0)).tolist(): nxt[(i + 1, j + 1)] = (i, j + 1)
    for j, i in np.argwhere(m & ~np.roll(m, 1, 1)).tolist(): nxt[(i, j + 1)] = (i, j)
    s = c = next(iter(nxt))
    out = []
    while True:
        n = nxt[c]
        out.append((((c[0] + n[0]) / 2 - 1) * px + box[0], ((c[1] + n[1]) / 2 - 1) * px + box[1]))
        c = n
        if c == s:
            return out
