"""Surface evidence on a common metre lattice, independent of renderer and road.

All XY are projected east/north metres, Z is the original survey height in metres.
Class 2 points estimate ground. Class 1 includes structures, parked cars etc.
Returns support a *question* about cover, never a tree or material by themselves.
"""

from dataclasses import dataclass
from itertools import pairwise

import numpy as np
from scipy.spatial import cKDTree

BLOCK = 32
CHUNK = 1_000_000


@dataclass(frozen=True)
class Grid:
    origin: np.ndarray
    table: np.ndarray

    @classmethod
    def along(cls, xy, margin=35):
        """Allocate only the blocks reached along the guide, with a filter halo."""
        if not 0 < margin <= 200:
            raise ValueError("Invalid survey margin")
        xy = np.asarray(xy)
        if xy.ndim != 2 or xy.shape[1] != 2 or not len(xy) or not np.isfinite(xy).all():
            raise ValueError("Expected finite EN guide")
        blocks = np.unique(np.floor(xy / BLOCK).astype(np.int64), axis=0)
        n = int(np.ceil(margin / BLOCK))
        start = blocks.min(0) - n
        shape = blocks.max(0) + n - start + 1
        if int(shape[0]) * int(shape[1]) > 8_000_000:
            raise ValueError("Check the projected frame and units")
        present = np.zeros(shape, bool)
        for i, j in blocks - start:
            present[i - n : i + n + 1, j - n : j + n + 1] = True
        table = np.full(shape, -1, dtype=np.int32)
        table[present] = np.arange(present.sum()) * BLOCK**2
        return cls(start, table)

    @property
    def size(self):
        return int((self.table >= 0).sum()) * BLOCK**2

    def index(self, xy):
        """One owner per half-open 1 m cell, including negative northings."""
        x, y = np.floor(np.asarray(xy)[:, :2]).astype(np.int64).T
        i, j = x // BLOCK - self.origin[0], y // BLOCK - self.origin[1]
        a, b = self.table.shape
        good = (i >= 0) & (i < a) & (j >= 0) & (j < b)
        first = self.table[i.clip(0, a - 1), j.clip(0, b - 1)]
        idx = first + (x % BLOCK) * BLOCK + (y % BLOCK)
        return np.where(good & (first >= 0), idx, -1)

    def centres(self, ids):
        block = np.argwhere(self.table >= 0)[ids // BLOCK**2] + self.origin
        local = np.column_stack((ids // BLOCK % BLOCK, ids % BLOCK))
        return BLOCK * block + local + 0.5


def chunks(size):
    for start in range(0, size, CHUNK):
        yield slice(start, min(start + CHUNK, size))


def ground_model(p, labels, where, cells):
    """Summarize ground returns so each cell has one vote in fit_plane."""
    ids = np.nonzero(labels == 2)[0]
    n = np.bincount(where[ids], minlength=cells)
    xyz = np.stack(
        [np.bincount(where[ids], weights=p[ids, i], minlength=cells) for i in range(3)],
        axis=1,
    ) / np.maximum(1, n[:, None])
    return n, xyz


def fit_plane(offset, present):
    """Fit z = base + u*east + v*north centred on the cell centre."""
    w = present.astype(np.float64)
    count = w.sum(axis=1)
    w /= np.maximum(1, count[:, None])
    means = (w[:, :, None] * offset).sum(1)
    delta = offset - means[:, None, :]
    gram = (delta.transpose(0, 2, 1) * w[:, None, :]) @ delta
    xx, yy, xy = gram[:, 0, 0], gram[:, 1, 1], gram[:, 0, 1]
    xz, yz = gram[:, 0, 2], gram[:, 1, 2]
    det = xx * yy - xy * xy
    ok = (count >= 4) & (det >= 0.03) & (np.linalg.norm(means[:, :2], axis=1) <= 0.85)
    u = (yy * xz - xy * yz) / np.maximum(det, 0.03)
    v = (xx * yz - xy * xz) / np.maximum(det, 0.03)
    rms = np.sqrt(np.maximum(0, gram[:, 2, 2] - u * xz - v * yz))
    base = means[:, 2] - u * means[:, 0] - v * means[:, 1]
    ok &= (rms <= 0.32) & (np.hypot(u, v) <= 3)
    return np.column_stack((base, u, v, rms)), ok


def empty_field(n):
    return np.zeros(
        n,
        dtype=[
            ("owner", "<u2"),
            ("hits", "<u4"),
            ("ground", "<u4"),
            ("low", "<u4"),
            ("middle", "<u4"),
            ("upper", "<u4"),
            ("ok", "?"),
            ("height", "<f4"),
            ("u", "<f4"),
            ("v", "<f4"),
            ("rms", "<f4"),
        ],
    )


def observe(grid, field, p, labels, owner):
    """Fold one *full* source. Never sum overlapping surveys.

    Each 1m cell is awarded to a single source on a total ordering. Prefer a
    supported plane, then more samples, then the earlier canonical source id.
    Planes use neighbours within their own source, even across block edges.
    """
    if not 0 < owner < 65536 or len(p) != len(labels) or p.shape[1:] != (3,):
        raise ValueError("Invalid source, positions or labels")
    bins = np.empty(len(p), dtype=np.int32)
    for s in chunks(len(p)):
        if not np.isfinite(p[s]).all():
            raise ValueError("Survey position is not finite")
        bins[s] = grid.index(p[s])
    selected = np.flatnonzero((bins >= 0) & ((labels == 1) | (labels == 2)))
    if not len(selected):
        raise ValueError("Survey misses the requested frame")
    hits = np.bincount(bins[selected], minlength=grid.size)
    del selected
    used = np.flatnonzero(hits)
    lookup = np.full(grid.size + 1, -1, dtype=np.int32)
    lookup[used] = np.arange(len(used))
    local = lookup[bins]
    del bins
    ground, mean = ground_model(p, np.where(local >= 0, labels, 0), local, len(used))
    model = np.zeros((len(used), 4))
    ok = np.zeros(len(used), bool)
    kernel = np.array([(i, j) for i in [-1, 0, 1] for j in [-1, 0, 1]])
    centres = grid.centres(used)
    for start in range(0, len(used), 32768):
        s = slice(start, start + 32768)
        here = centres[s]
        halo = (here[:, None] + kernel).reshape(-1, 2)
        rows = lookup[grid.index(halo)].reshape(-1, 9)
        valid = (rows >= 0) & (ground[rows] > 0)
        offset = mean[rows]
        offset[:, :, :2] -= here[:, None]
        offset[~valid] = 0
        model[s], ok[s] = fit_plane(offset, valid)

    counts = np.zeros((3, len(used)), dtype=np.uint32)
    for s in chunks(len(p)):
        idx = local[s]
        keep = (idx >= 0) & (labels[s] == 1) & ok[idx]
        row = idx[keep]
        pos = p[s][keep]
        dz = (
            pos[:, 2]
            - model[row, 0]
            - ((pos[:, :2] - centres[row]) * model[row, 1:3]).sum(axis=1)
        )
        for series, a, b in zip(counts, (0.15, 0.8, 4), (0.8, 4, 45), strict=True):
            series += np.bincount(
                row[(dz >= a) & (dz < b)], minlength=len(used)
            ).astype(np.uint32)
    prior = field[used]
    earlier = (owner < prior["owner"]) & (hits[used] == prior["hits"])
    better = (hits[used] > prior["hits"]) | earlier
    take = (ok & ~prior["ok"]) | ((ok == prior["ok"]) & better)
    out = used[take]
    field["owner"][out] = owner
    field["hits"][out] = hits[out]
    field["ground"][out] = ground[take]
    field["ok"][out] = ok[take]
    for i, key in enumerate(("height", "u", "v", "rms")):
        field[key][out] = np.where(ok[take], model[take, i], 0)
    for i, key in enumerate(("low", "middle", "upper")):
        field[key][out] = counts[i, take]
    return {"points": len(p), "cells": len(used), "supported": int(ok.sum())}


def sample(grid, field, xy):
    """Nearest containing square, unknown outside the cache or at invalid cells."""
    index = grid.index(xy)
    obs = field[index.clip(0)].copy()
    obs[index < 0] = np.zeros(1, field.dtype)
    return obs


def project(road, xy):
    """Find the nearer adjacent chord and interpolate widths on the fitted line.

    Used only for appearance falloffs. Forward stations are dense (~50 cm).
    A nearest guide label never overrides an independent XY exclusion.
    """
    path = road["xy"]
    nearest = cKDTree(path).query(xy)[1]
    j = nearest.clip(1, len(path) - 2)
    out = []
    for i in (j - 1, j):
        chord = path[i + 1] - path[i]
        delta = xy - path[i]
        length2 = (chord * chord).sum(axis=1)
        if not np.all(length2 > 0):
            raise ValueError("Collapsed guide")
        t = np.clip((delta * chord).sum(axis=1) / length2, 0, 1)
        gap = np.linalg.norm(delta - t[:, None] * chord, axis=1)
        left = (delta[:, 1] * chord[:, 0] - delta[:, 0] * chord[:, 1]) / np.sqrt(
            length2
        )
        side = (left > 0).astype(int)
        first = road["edges"][i, side]
        width = first + t * (road["edges"][i + 1, side] - first)
        s = road["s"]
        out.append((gap, s[i] + t * (s[i + 1] - s[i]), left, gap - width))
    first, second = out
    swap = second[0] < first[0]
    return tuple(np.where(swap, b, a) for a, b in zip(first, second, strict=True))


def stations(road, spacing=1.0, offsets=(0.75, 1.5, 2.5, 4, 6, 9, 12, 16)):
    """Coverage address on *each* side of the fitted road, including both ends."""
    s = road["s"]
    if not (0 < spacing <= 5 and len(s) >= 3 and len(offsets) and min(offsets) > 0):
        raise ValueError("Invalid cross section sampling")
    axis = np.append(np.arange(s[0], s[-1], spacing), s[-1])
    tangent = np.gradient(road["xy"], axis=0)
    length = np.linalg.norm(tangent, axis=1)
    if not (length > 0).all():
        raise ValueError("Cannot form cross sections on a collapsed guide")
    normal = tangent[:, ::-1] * [-1, 1] / length[:, None]

    def at(a):
        return np.column_stack([np.interp(axis, s, col) for col in a.T])

    n = at(normal)
    n /= np.linalg.norm(n, axis=1)[:, None]
    y = (at(road["edges"])[:, :, None] + np.asarray(offsets)) * np.array([[-1], [1]])
    xy = at(road["xy"])[:, None, None] + y[:, :, :, None] * n[:, None, None]
    return axis, xy, n


def transect(road, grid, data):
    """Keep raw counts, heights, signed outward slope and ambiguous returns."""
    axis, xy, normal = stations(road)
    flat = xy.reshape(-1, 2)
    _, registered, left, setback = project(road, flat)
    shape = xy.shape[:-1]
    actual = registered.reshape(shape)
    across = (left.reshape(shape) > 0) == np.array([[False], [True]])
    ambiguous = (
        (np.abs(actual - axis[:, None, None]) > 2)
        | ~across
        | (setback.reshape(shape) < 0)
    )
    obs = sample(grid, data, flat).reshape(shape)
    u = obs["u"] * normal[:, 0, None, None] + obs["v"] * normal[:, 1, None, None]
    slope = np.degrees(np.arctan(u * np.array([[-1], [1]])))
    supported = obs["ok"] & ~ambiguous
    return axis, xy, obs, slope, supported, ambiguous


def windows(s, axis, span=100):
    """Half-open guide intervals with a closed final endpoint, including tails."""
    if not (
        span > 0
        and s[0] == axis[0]
        and s[-1] == axis[-1]
        and (np.diff(s) > 0).all()
        and (np.diff(axis) > 0).all()
    ):
        raise ValueError("Invalid guide intervals")
    edges = np.append(np.arange(s[0], s[-1], span), s[-1])
    for i, (a, b) in enumerate(pairwise(edges)):

        def rows(x, a=a, b=b, i=i):
            return (x >= a) & ((x <= b) if i == len(edges) - 2 else (x < b))

        yield float(a), float(b), rows(axis), rows(s)


def inspect(road, grid, data, span=100):
    axis, _, obs, slope, supported, ambiguous = transect(road, grid, data)
    results = []
    for a, b, sample_rows, fit_rows in windows(road["s"], axis, span):
        row = {
            "from": a,
            "to": b,
            "fitted": int(fit_rows.sum()),
            "flagged": int(road["flags"][fit_rows].sum()),
            "interpolated": int(road["missing"][fit_rows].sum()),
        }
        for j, side in enumerate(("right", "left")):
            selection = (sample_rows, j)
            good = supported[selection]
            rise = slope[selection]
            sites = obs[selection]
            row[side] = {
                "samples": int(good.size),
                "unknown": int((~good).sum()),
                "ambiguous": int(ambiguous[selection].sum()),
                "steep": int((good & (rise >= 40)).sum()),
                "downhill": int((good & (rise <= -30)).sum()),
                "upper": int((good & (sites["upper"] >= 3)).sum()),
                "middle": int((good & (sites["middle"] >= 3)).sum()),
                "low": int((good & (sites["low"] >= 3)).sum()),
            }
        results.append(row)
    return results
