"""Thin repeated straw patches by fitting lower green cover at the same roots.

This is an art choice on approved bank proposals, not a species observation.
Preserve each original sightline and clearance cylinder as an upper bound.
"""

import math

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import visual_footprint as foot
from integrations import visual_native as native

MAX_SWAPS = 128
PREMIUM = (
    native.REFERENCES[native.PALETTE[1][0]][1]
    - native.REFERENCES[native.PALETTE[2][0]][1]
)


def allowance(proposals, ceiling):
    """Reserve all bank proposals before charging for any colour substitutions."""
    base = proposals.get("undergrowth", {}).get("lod0_triangles", 0)
    if not 0 <= base <= ceiling <= 16000:
        raise ValueError("Green bank proposals exceed the total triangle budget")
    return min(MAX_SWAPS, (ceiling - base) // PREMIUM)


def _seed(label, row):
    return int(native.digest([label, *row[:2]])[:8], 16) / 2**32


def _choice(row):
    _, hx, hy, top = native.PALETTE[1]
    diagonal = math.hypot(hx + 0.01, hy + 0.01)
    scale = 1.08 + 0.5 * _seed("willow-size", row)
    radius = math.floor(10000 * min(row[3], 0.015 + scale * diagonal)) / 10000
    height = (
        math.floor(10000 * min(row[4], (0.05 + top) * (radius - 0.015) / diagonal))
        / 10000
    )
    return [*row[:3], radius, height, 1, *row[6:]]


def canopy_clearances(plan, proposals):
    """Only shrink the visible clumps. Keep the earlier canopy solution fixed."""
    swaps = plan["checks"].get("green_banks", {})
    if not swaps:
        return np.asarray(plan["sites"])
    changed = {new: old for old, new in swaps.items()}
    originals = {native.digest(r): r for r in proposals["sites"]}
    rows = []
    count = 0
    for site in plan["sites"]:
        key = changed.get(native.digest(site))
        if key:
            original = originals.get(key)
            if not original or original[5] != 2 or _choice(original) != site:
                raise ValueError("Unexpected bank footprint in canopy check")
            site = original
            count += 1
        rows.append(site)
    if count != len(swaps):
        raise ValueError("Missing bank footprint in canopy check")
    return np.asarray(rows)


def _groups(sites, runs):
    """Keep uphill patches independent of the opposite slope and other runs."""
    by_run = {}
    for i, row in enumerate(sites):
        run = row[8]
        if type(run) is not int or not 0 <= run < len(runs):
            raise ValueError("Unknown planting run")
        if runs[run].get("method") == "uphill_bank":
            by_run.setdefault(run, []).append(i)
    return [
        ids[i] for ids in by_run.values() for i in _clustered([sites[j] for j in ids])
    ]


def _clustered(sites):
    a = np.asarray(sites, float)
    tall = np.flatnonzero(a[:, 5] == 2)
    if not len(tall):
        return []
    xy = a[tall, :2]
    others = cKDTree(a[a[:, 5] == 1, :2]).query(xy)[0]
    scores = [_seed("willow-group", sites[i]) for i in tall]
    groups = cKDTree(xy).query_ball_point(xy, 6)
    out = []
    for j, near in enumerate(groups):
        i = int(tall[j])
        # Leave scattered tall accents, except where they cover a green neighbour.
        dense = len(near) >= 5 and scores[j] < max(scores[k] for k in near)
        if dense or (len(near) >= 2 and others[j] <= 2):
            out.append(i)
    return out


def _supported(terrain, corners, roots, allowed):
    """Check every clipped triangle vertex. A tall ridge can cross a box interior."""
    plots = sh.polygons(corners[:, [0, 1, 3, 2]])
    lookup = sh.STRtree(plots)
    pieces = [[] for _ in roots]
    peak = np.zeros(len(roots))
    vertices, faces = terrain
    for start in range(0, len(faces), 32768):
        tri = vertices[faces[start : start + 32768]]
        xy = tri[:, :, :2]
        floor, plant = lookup.query(sh.box(*xy.min(axis=1).T, *xy.max(axis=1).T))
        if not len(floor):
            continue
        parts = sh.intersection(sh.polygons(xy[floor]), plots[plant])
        for i, polygon in zip(plant, parts, strict=True):
            pieces[i].append(polygon)
        pts, part = sh.get_coordinates(parts, return_index=True)
        if not len(pts):
            continue
        a, b, c = tri[floor[part]].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        with np.errstate(divide="ignore", invalid="ignore"):
            height = a[:, 2] - np.sum((pts - a[:, :2]) * n[:, :2], axis=1) / n[:, 2]
        np.maximum.at(peak, plant[part], abs(height - roots[plant[part]]))
    covered = sh.area([sh.union_all(parts) for parts in pieces])
    return np.isclose(covered, sh.area(plots), rtol=1e-7, atol=1e-7) & (peak <= allowed)


def remix(sites, runs, terrain, limit=MAX_SWAPS):
    """Return a subset of smaller footprints. Never move or add placements."""
    if not 0 <= limit <= MAX_SWAPS:
        raise ValueError("Invalid green bank limit")
    if not limit:
        return sites, {}
    choices = []
    for i in _groups(sites, runs):
        row = _choice(sites[i])
        match = native.fit(row, True)
        if match:
            key, scale = match
            choices.append((i, row, scale, native._identity(row, key, True)[1]))
    if not choices:
        return sites, {}
    ids, rows, scales, angles = zip(*choices, strict=True)
    xy = np.array(rows)[:, :2]
    z = np.array(rows)[:, 2]
    corners, h = foot.corners(rows, scales, angles)
    inner = xy[:, None, :] + 0.8 * (corners - xy[:, None, :])
    # The actual template bounds can be slightly larger than catalogue height.
    safe = h - native.SINK + 0.005 <= np.array(rows)[:, 4]
    safe &= (
        np.linalg.norm(corners - xy[:, None, :], axis=2).max(1) + 0.005
        <= np.array(rows)[:, 3]
    )
    safe &= _supported(terrain, corners, z, h - native.SINK)
    safe &= _supported(
        terrain, inner, z, np.array(scales) * native.PALETTE[1][3] - native.SINK
    )
    eligible = sorted(
        np.flatnonzero(safe), key=lambda j: _seed("willow-group", rows[j])
    )
    result = list(sites)
    swaps = {}
    for j in eligible[:limit]:
        i = ids[j]
        swaps[native.digest(sites[i])] = native.digest(rows[j])
        result[i] = rows[j]
    return result, swaps
