"""Clip continuous edges to actual terrain triangles, independent of vertex density."""

import numpy as np
import shapely as sh

from integrations import sky_civil_edge_source as src
from touge.acr import _require


def near(v, f, tree, radius):
    for a in range(0, len(f), 32768):
        p = v[f[a : a + 32768]]
        xy = p[:, :, :2]
        boxes = sh.box(*(xy.min(1) - radius).T, *(xy.max(1) + radius).T)
        take = np.unique(tree.query(boxes)[0])
        if len(take):
            yield p[take].astype(float)


def surfaces(stage, mesh):
    # Wide first pass. Recheck coverage on every trial, even after small shifts.
    tree = sh.STRtree(
        sh.linestrings(
            np.concatenate([mesh[i]["xyz"][:, :2, :2] for i in (30, 31, 32, 33, 34)])
        )
    )
    parts = []
    for slot in src.GROUND:
        v, f = src.section(slot)
        parts.extend(near(v["xyz"], f, tree, 1.25))
    yield Surface(np.concatenate(parts))
    v, f = src.collision(stage)
    yield Surface(np.concatenate(list(near(v, f, tree, 1.25))))


def cross(x, y):
    return x[..., 0] * y[..., 1] - x[..., 1] * y[..., 0]


def clip(p, t):
    """Return line index, fractional interval and vertical gap at both ends."""
    d = t[:, 1:] - t[:, :1]
    det = cross(d[:, 0], d[:, 1])
    keep = np.flatnonzero(abs(det) > 1.0e-12)
    t, d, p, det = t[keep], d[keep], p[keep], det[keep, None]
    r = p - t[:, :1]
    b = cross(r, d[:, 1:]) / det
    c = cross(d[:, :1], r) / det
    w = np.stack((1 - b - c, b, c), axis=-1)
    f = w[:, 0]
    g = w[:, 1] - f
    # Clip by all three projected half-planes simultaneously.
    x = -f / np.where(abs(g) > 1e-12, g, 1)
    lo = np.maximum(np.where(g > 1.0e-12, x, 0).max(1), 0)
    hi = np.minimum(np.where(g < -1.0e-12, x, 1).min(1), 1)
    use = (lo + 1.0e-10 < hi) & (~((abs(g) <= 1.0e-12) & (f < -1.0e-9)).any(1))
    delta = r[:, :, 2] - b * d[:, 0, 2, None] - c * d[:, 1, 2, None]
    gap = delta[:, 0]
    rise = delta[:, 1] - gap
    return keep[use], lo[use], hi[use], (gap + lo * rise)[use], (gap + hi * rise)[use]


class Surface:
    def __init__(self, triangles):
        self.xyz = np.asarray(triangles, float)
        xy = self.xyz[:, :, :2]
        self.index = sh.STRtree(sh.box(*xy.min(1).T, *xy.max(1).T))

    def profile(self, lines):
        p = np.asarray(lines, float)
        _require(
            p.ndim == 3 and p.shape[1:] == (2, 3) and np.isfinite(p).all(),
            "Invalid profile",
        )
        xy = p[:, :, :2]
        u, v = self.index.query(sh.box(*xy.min(1).T, *xy.max(1).T))
        take, a, b, x, y = clip(p[u], self.xyz[v])
        return Profile(p, u[take], a, b, x, y)


class Profile:
    def __init__(self, p, i, a, b, x, y):
        self.lines = p
        self.index = i
        self.ends = (a, b, x, y)
        n = len(p)
        self.length = np.linalg.norm(p[:, 0, :2] - p[:, 1, :2], axis=1)
        self.lo = np.full(n, np.inf)
        self.hi = np.full(n, -np.inf)
        np.minimum.at(self.lo, i, np.minimum(x, y))
        np.maximum.at(self.hi, i, np.maximum(x, y))
        self.gap = np.ones(n)
        self.overlap = np.zeros(n)
        self.buried = np.zeros(n)
        self.parts = np.zeros(n, int)
        # Count any common portion once. Mark ambiguous and incomplete spans
        # ineligible while retaining all their measured extrema.
        if len(i):
            order = np.lexsort((-b, a, i))
            k = i[order]
            start = np.r_[True, k[1:] != k[:-1]]
            end = np.r_[k[:-1] != k[1:], True]
            prev = np.maximum.accumulate(2 * k + b[order]) - 2 * k
            prior = np.where(start, 0.0, np.roll(prev, 1))
            lo, hi = a[order], b[order]
            self.gap[k[end]] = 1 - prev[end]
            np.maximum.at(self.gap, k, lo - prior)
            np.maximum.at(self.overlap, k, np.minimum(prior, hi) - lo)
            l = np.maximum(prior, lo)
            w = (l - lo) / (hi - lo)
            first = x[order] + w * (y[order] - x[order])
            last = y[order]
            fraction = np.clip(
                -np.minimum(first, last) / np.maximum(abs(first - last), 1.0e-14), 0, 1
            )
            np.add.at(self.buried, k, np.maximum(0, hi - l) * fraction * self.length[k])
            np.add.at(self.parts, k, 1)
        self.ok = (self.gap < 1.0e-6) & (self.overlap < 1.0e-6) & (self.parts > 0)
