"""Isolated appearance-only trial for harsh triangular grass-strip faces.

Every enabled corner needs a registered plane and independent neighbourhood
evidence. Contact edges and the entire surrounding triangle remain unchanged.
"""

import numpy as np

from . import ground_art as ga
from . import ground_finish as gf


def sector(s, left, off, recipe):
    if recipe["side"] not in ("left", "right"):
        raise ValueError("Unknown direction")
    intervals = recipe["windows"]
    fade = recipe["fade_m"]
    near, far = recipe["setback"]
    if not (1 <= fade <= 20 and 0.045 <= near < 0.20 and 2 <= far <= 5 and intervals):
        raise ValueError("Invalid material reach")
    coverage = np.zeros(len(s))
    inside = np.zeros(len(s), bool)
    for a, b in intervals:
        take = (s >= a) & (s <= b)
        if not (0 < a < b and b - a > fade * 2) or np.any(take & inside):
            raise ValueError("Overlapping or short material interval")
        inside |= take
        coverage += gf.smooth(0, fade, np.minimum(s - a, b - s))
    side = left > 0 if recipe["side"] == "left" else left < 0
    valid = side & inside & (off >= near) & (off <= far)
    profile = gf.smooth(near, 0.53, off) * (1 - gf.smooth(1.35, far, off))
    return valid, coverage * profile * valid


def finish(xyz, faces, road, origin, grid, data, recipe, protected):
    if (
        not np.isfinite(xyz).all()
        or protected.dtype != bool
        or len(protected) != len(xyz)
        or faces.ndim != 2
        or faces.shape[1] != 3
        or faces.min() < 0
        or faces.max() >= len(xyz)
    ):
        raise ValueError("Invalid toe surface")
    enu = xyz + np.asarray(origin, dtype=float)
    _, s, left, off = ga.project(road, enu[:, :2])
    zone, weight = sector(s, left, off, recipe)
    active = np.flatnonzero(zone & ~protected)
    if not len(active):
        raise ValueError("Empty bank")
    p = enu[active]
    obs = ga.sample(grid, data, p[:, :2])
    slope = np.stack((obs["u"], obs["v"]), axis=-1).astype(float)
    height = obs["height"] + np.sum(
        slope * (p[:, :2] - np.floor(p[:, :2]) - 0.5), axis=1
    )
    dz = abs(p[:, 2] - height)
    # Avoid curtains, crops without observations and uncertain plant heights.
    supported = obs["ok"] & (dz <= 0.46)
    good = np.zeros(len(xyz), bool)
    good[active] = supported
    overhead, mid = gf.canopy(grid, data, p[:, :2])
    density = gf.smooth(0.24, 0.79, np.maximum(0.76 * mid, overhead))
    weight[active] *= density * (1 - gf.smooth(0.18, 0.46, dz))
    weight[~good] = 0
    # If one corner is unregistered, hold every incident triangle.
    weight[faces[(~good[faces]).any(1)].ravel()] = 0
    normal = np.column_stack([-slope, np.ones(len(p))])
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    values = np.zeros((len(xyz), 4), dtype=np.int8)
    values[active, :3] = np.rint(normal * 127).clip(-127, 127)
    values[:, 3] = np.rint(weight * 127).astype(np.int8)
    used = values[:, 3] > 0
    values[~used] = 0
    draw = faces[used[faces].any(1)]
    if not len(draw) or not good[draw].all():
        raise ValueError("Unproven corner or empty shading change")
    points = xyz[draw].astype(float)
    normals = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    angles = np.degrees(
        np.arctan2(np.linalg.norm(normals[:, :2], axis=1), abs(normals[:, 2]))
    )
    centre = s[draw].mean(axis=1)
    stats = []
    for a, b in recipe["windows"]:
        match = (centre >= a) & (centre <= b)
        stats.append(
            {
                "start": a,
                "end": b,
                "faces": int(match.sum()),
                "over45": int(np.sum(match & (angles > 45))),
                "over65": int(np.sum(match & (angles > 65))),
            }
        )
    return values, {
        "nonzero": int(used.sum()),
        "faces": len(draw),
        "min_setback": float(off[draw].min()),
        "max_setback": float(off[draw].max()),
        "max_height_error": float(dz[used[active]].max()),
        "sites": stats,
    }
