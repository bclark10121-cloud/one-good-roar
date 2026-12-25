"""Exact distances to lines, rings and shapes on a grid, for bake_world.py. Plus is inside, in meters.
Each shape only touches the cells within `reach` of it, so edges stay truly straight at any size of cell."""
import math
import numpy as np


class Field:
    """The union of the shapes added to it."""

    def __init__(self, box, nx, nz, reach):
        self.reach = reach
        self.x = (box[0] + (np.arange(nx) + 0.5) * (box[2] - box[0]) / nx).astype(np.float64)
        self.z = (box[1] + (np.arange(nz) + 0.5) * (box[3] - box[1]) / nz).astype(np.float64)
        self.d = np.full((nz, nx), -reach, np.float32)

    def _put(self, x0, z0, x1, z1, sd, low=False):
        r = self.reach
        i0, i1 = np.searchsorted(self.x, (x0 - r, x1 + r))
        j0, j1 = np.searchsorted(self.z, (z0 - r, z1 + r))
        if i0 < i1 and j0 < j1:
            sl = (slice(j0, j1), slice(i0, i1))
            got = sd(self.x[None, i0:i1], self.z[j0:j1, None])
            self.d[sl] = np.minimum(self.d[sl], -got) if low else np.maximum(self.d[sl], got)

    def disc(self, x, z, r):
        self._put(x - r, z - r, x + r, z + r, lambda X, Z: r - np.hypot(X - x, Z - z))

    def hole(self, x, z, r):
        self._put(x - r, z - r, x + r, z + r, lambda X, Z: r - np.hypot(X - x, Z - z), True)

    def seg(self, a, b, half, caps=True):
        l = math.dist(a, b)
        if l < 1e-6:
            return
        ux, uz = (b[0] - a[0]) / l, (b[1] - a[1]) / l

        def sd(X, Z):
            s, o = (X - a[0]) * ux + (Z - a[1]) * uz, np.abs((X - a[0]) * uz - (Z - a[1]) * ux)
            past = np.maximum(-s, s - l)
            if caps:
                return half - np.hypot(o, np.maximum(past, 0))
            return np.minimum(half - o, -past)
        self._put(min(a[0], b[0]) - half, min(a[1], b[1]) - half, max(a[0], b[0]) + half, max(a[1], b[1]) + half, sd)

    def line(self, pts, w, caps=True):
        for a, b in zip(pts, pts[1:]):
            self.seg(a, b, w / 2, caps)
        if not caps:
            for x, z in pts[1:-1]:
                self.disc(x, z, w / 2)

    def poly(self, pts):
        pts = [tuple(p) for p in pts]
        if pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) < 3:
            return
        xs, zs = [p[0] for p in pts], [p[1] for p in pts]

        def sd(X, Z):
            best, odd = np.full((Z.shape[0], X.shape[1]), 1e9), np.zeros((Z.shape[0], X.shape[1]), bool)
            for (ax, az), (bx, bz) in zip(pts, pts[1:] + pts[:1]):
                dx, dz = bx - ax, bz - az
                l2 = dx * dx + dz * dz
                if l2 < 1e-9:
                    continue
                t = np.clip(((X - ax) * dx + (Z - az) * dz) / l2, 0, 1)
                best = np.minimum(best, (X - ax - dx * t) ** 2 + (Z - az - dz * t) ** 2)
                if az != bz:
                    odd ^= ((az > Z) != (bz > Z)) & (X < (bx - ax) * (Z - az) / (bz - az) + ax)
            best = np.sqrt(best)
            return np.where(odd, best, -best)
        self._put(min(xs), min(zs), max(xs), max(zs), sd)


def pack(d, unit, zero=128):
    return np.clip(np.round(d / unit + zero), 0, 255).astype(np.uint8)
