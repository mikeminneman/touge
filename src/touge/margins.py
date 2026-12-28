"""Locate roadside survey candidates in the fixed road frame, right then left."""

import numpy as np
from scipy.spatial import cKDTree

from .road import frame, holdout

BIN = 0.10  # transverse sampling in metres


def _project(road, points, radius):
    """Cull far returns before computing residuals. Keep the survey's original Z."""
    xy, arc = road["xy"], road["arc"]
    t, n = frame(xy)
    tree = cKDTree(xy)
    # Limit temporary memory for multi-million point crops.
    idx = np.empty(len(points), dtype=np.intp)
    for i in range(0, len(points), 250_000):
        part = slice(i, i + 250_000)
        idx[part] = tree.query(points[part, :2], distance_upper_bound=radius + 1)[1]
    take = np.flatnonzero(idx < len(xy))
    j = idx[take]
    v = points[take, :2] - xy[j]
    ds = (v * t[j]).sum(axis=1)
    y = (v * n[j]).sum(axis=1)
    s = arc[j] + ds
    ok = (s >= arc[0]) & (s <= arc[-1]) & (np.abs(y) < radius) & ~holdout(points[take])
    take, j, ds, y = take[ok], j[ok], ds[ok], y[ok]
    residual = (
        points[take, 2]
        - road["z"][j]
        - np.gradient(road["z"], arc)[j] * ds
        - road["bank"][j] * y
        - road["crown"][j] * y**2
    )
    return take, j, y, residual


def _along(grid, arc, reach):
    """Moving sums, using actual station distances and no reflected end data."""
    c = np.pad(grid.cumsum(axis=0), ((1, 0), (0, 0)))
    start = np.searchsorted(arc, arc - reach)
    end = np.searchsorted(arc, arc + reach, side="right")
    return c[end] - c[start]


def _across(grid, a, b):
    """Sum bins [i+a, i+b) at each bin boundary i, padded with zeros."""
    c = np.pad(grid.cumsum(axis=1), ((0, 0), (1, 0)))
    i = np.arange(grid.shape[1])
    return c[:, (i + b).clip(0, len(i))] - c[:, (i + a).clip(0, len(i))]


def _pick(offset, score, valid):
    # Resolve a diffuse change to its strongest point within 20 cm of onset.
    first = np.min(np.where(valid, offset, np.inf), axis=1)
    ranked = np.where(valid & (offset <= first[:, None] + 0.201), score, 0)
    col = ranked.argmax(axis=1)
    return np.where(np.isfinite(first), offset[col], np.nan), (
        np.arange(len(valid)),
        col,
    )


def _side(arc, line, row, distance, dz, cls, intensity, offset):
    shape = (len(arc), len(offset))
    cell = row * len(offset) + np.floor(distance / BIN).astype(int)

    def histogram(mask, weights=None):
        values = None if weights is None else weights[mask]
        return np.bincount(cell[mask], values, minlength=np.prod(shape)).reshape(shape)

    observations = histogram(cls == 2)
    heights = histogram(cls == 2, dz.clip(-0.40, 0.40))
    count = _along(observations, arc, 1.25)
    residual = _along(heights, arc, 1.25)
    signal = _along(histogram(cls == 2, intensity.astype(float)), arc, 1.25)

    def band(a, b, *, local=False):
        n = _across(observations if local else count, a, b)
        h = _across(heights if local else residual, a, b) / np.maximum(n, 1)
        return n, h

    # Require samples on both sides of a step and a second band beyond. A
    # strong stripe alone cannot turn a patch of asphalt into a curb.
    ni, inside = band(-3, 0)
    no, outside = band(0, 3)
    nf, far = band(2, 5)
    delta = outside - inside
    change = abs(delta)
    gap = offset - line[:, None]
    # Do not jump over a gap or an earlier departure from the road surface
    # to claim a prominent feature on the far side of the shoulder.
    lost = np.maximum.accumulate(
        (gap >= 0) & ((ni < 4) | (abs(inside) > 0.075)), axis=1
    )
    connected = (gap >= 0) & (gap <= 2.0) & ~lost
    # Dense clusters at an isolated scan line cannot establish an edge.
    n1, h1 = band(-3, 0, local=True)
    n2, h2 = band(0, 3, local=True)
    pair = (n1 > 0) & (n2 > 0)
    up = _along(pair & (h2 - h1 > 0.025), arc, 1.25)
    down = _along(pair & (h1 - h2 > 0.025), arc, 1.25)
    repeats = np.where(delta > 0, up, down)
    supported = (ni >= 8) & (no >= 8) & (nf >= 6) & (repeats >= 3)
    edge = (
        connected
        & supported
        & (change >= 0.048)
        & (np.sign(delta) * (far - inside) >= 0.05)
    )
    ii = _across(signal, -3, 0) / np.maximum(ni, 1)
    io = _across(signal, 1, 5) / np.maximum(_across(count, 1, 5), 1)
    contrast = np.clip(abs(io - ii) / np.maximum(ii, 1), 0, 0.6)
    strength = (
        0.5 * np.minimum(change / 0.13, 1)
        + 0.25 * np.minimum(np.minimum(ni, no) / 24, 1)
        + 0.25 * contrast / 0.6
    )
    # Require a sampled bottom between two higher lips. A falling bank
    # or drop in return density alone cannot establish a drainage channel.
    nb, bottom = band(-1, 1)
    nl, lip = band(-5, -2)
    nr, rim = band(2, 5)
    n3, h3 = band(-1, 1, local=True)
    n4, h4 = band(-5, -2, local=True)
    n5, h5 = band(2, 5, local=True)
    dents = (n3 > 0) & (n4 > 0) & (n5 > 0) & (np.minimum(h4, h5) - h3 > 0.025)
    dip = np.minimum(lip, rim) - bottom
    trough = (
        connected
        & (nb >= 6)
        & (nl >= 8)
        & (nr >= 8)
        & (_along(dents, arc, 1.25) >= 3)
        & (abs(lip) < 0.075)
        & (bottom < -0.025)
        & (bottom > -0.30)
        & (dip >= 0.04)
    )
    drain, _ = _pick(offset, dip, trough)
    # The inboard drop into a narrow trough can recover before the far band.
    # Use its measured lip, never the raised outer rim as additional shoulder.
    to_bottom = drain[:, None] - offset
    edge |= connected & supported & (delta <= -0.035) & (to_bottom <= 0.31)
    edge &= ~np.isfinite(to_bottom) | (to_bottom > 0)
    pavement, chosen = _pick(offset, change, edge)
    support = np.where(np.isfinite(pavement), strength[chosen], 0)
    drain[drain > pavement + 0.5] = np.nan

    # A rail or group of posts may form a narrow, repeated band of elevated
    # returns above the verge. Discount bushes, walls and isolated posts.
    raised = (cls != 2) & (dz >= 0.4) & (dz < 1.2)
    hits = histogram(raised)
    high = histogram((cls != 2) & (dz >= 1.2) & (dz < 2.5))
    local = _across(hits, -2, 2)

    def block(grid):
        return _along(_across(grid, -2, 2), arc, 3.0)

    n = block(hits)
    spread = _along(_across(hits, -6, 6), arc, 3.0)
    mean = block(histogram(raised, dz)) / np.maximum(n, 1)
    variance = block(histogram(raised, dz**2)) / np.maximum(n, 1) - mean**2
    ng, base = band(-2, 2)
    rail = (
        (gap > 0)
        & (gap <= 2.5)
        & (~np.isfinite(pavement[:, None]) | (offset >= pavement[:, None] - 0.15))
        & (ng >= 6)
        & (abs(base) <= 0.23)
        & (mean - base >= 0.35)
        & (n >= 7)
        & (_along(local > 0, arc, 3.0) >= 3)
        & (_along(local, arc, 0.75) > 0)
        & (n >= 0.65 * spread)
        & (block(high) <= 0.25 * n)
        & (variance < 0.17**2)
    )
    # Use the centroid of the selected band so a tie across adjacent windows
    # doesn't pull isolated narrow rails toward the traffic lanes.
    center = block(histogram(raised, distance)) / np.maximum(n, 1)
    rail &= (center > line[:, None]) & (
        ~np.isfinite(pavement[:, None]) | (center >= pavement[:, None])
    )
    location, chosen = _pick(offset, n, rail)
    barrier = np.where(np.isfinite(location), center[chosen], np.nan)
    return pavement, drain, barrier, support


def detect(road, points, classes, intensity, lines):
    """Return positive edge offsets in metres and heuristic pavement support.

    All arrays have the shape of lines, with right then left columns.
    NaN means unknown position. Absent pavement evidence gets support 0.
    """
    arc = road["arc"]
    lines = np.asarray(lines, dtype=float)
    if lines.shape != (len(arc), 2) or np.any(lines <= 0) or np.isinf(lines).any():
        raise ValueError("Expected positive right and left distances or NaN")
    if len(points) != len(classes) or len(points) != len(intensity):
        raise ValueError("Every return requires a class and intensity")
    offset = np.arange(0, np.nanmax(lines, initial=0) + 3.2, BIN)
    take, j, y, dz = _project(road, points, offset[-1])
    sides = []
    for side, sign in enumerate((-1, 1)):
        mask = y * sign > 0
        which = take[mask]
        sides.append(
            _side(
                arc,
                lines[:, side],
                j[mask],
                abs(y[mask]),
                dz[mask],
                classes[which],
                intensity[which],
                offset,
            )
        )
    keys = ("pavement", "drain", "barrier", "support")
    return {key: np.column_stack(pair) for key, pair in zip(keys, zip(*sides))}
