"""Fit authored fans to the displayed terrain, with conservative visual bounds.

Coordinates internally are local east, north, up metres. The quaternions here
are Unreal ESU in the sward convention. Only pack_row converts to Stage IR.
"""

from functools import lru_cache

import numpy as np
from scipy.spatial.transform import Rotation

from integrations import grass_field, sward_field
from integrations import growth_species as species

ROW = np.dtype(
    [
        ("site", "i4"),
        ("type", "u1"),
        ("role", "U12"),
        ("pivot", "f8"),
        ("quat", "f8", 4),
        ("width", "f8"),
        ("scale", "f8"),
        ("radius", "f8"),
        ("low", "f8"),
        ("high", "f8"),
        ("visible", "f4"),
        ("embed_min", "f4"),
        ("embed_max", "f4"),
    ]
)
TYPES = tuple(sorted(species.PALETTE))
COVER = TYPES.index(species.COVER)
MARGIN = 0.015


@lru_cache(maxsize=1)
def roots():
    """Use all authored stems at all three LODs, not the proxy circle."""
    models, _ = sward_field.load_models()
    table = {}
    for name, levels in models.items():
        points = np.vstack([a["pos"] for a in levels]) * 0.01
        ends = np.unique(points[points[:, 2] < 0], axis=0)
        if len(ends) < 16 or not np.allclose(ends[:, 2], -0.10):
            raise ValueError("Changed stem geometry")
        table[TYPES.index("touge_susuki_" + name.lower())] = ends
    return table


def contact(query, xy, base, transforms, feet):
    """Vertical depth of each actual card foot on the original triangles."""
    tips = feet @ transforms.transpose(0, 2, 1)
    tips[:, :, :2] *= [1, -1]
    sample = xy[:, None] + tips[:, :, :2]
    heights = query(sample.reshape(-1, 2)).reshape(len(xy), len(feet))
    depth = heights - base[:, None] - tips[:, :, 2]
    return depth.min(1), depth.max(1)


def bounds(pivot, normal, width, scale, model):
    """Padded upright cylinder around the entire rotated mesh, even on banks."""
    r = width * model.radius_m
    upper = scale * model.height_m
    lower = scale * model.bottom_m
    c = normal[:, 2].clip(0, 1)
    s = np.linalg.norm(normal[:, :2], axis=1)
    end = np.maximum(upper, -lower)
    radius = np.minimum(np.hypot(r, end), r + end * s) + MARGIN
    return (
        radius,
        pivot + lower * c - r * s - MARGIN,
        pivot + upper * c + r * s + MARGIN,
    )


def fit(query, xy, terrain, rows, yaw, stem_table=None):
    """Settle each proposal into its own support. Never alter a terrain vertex."""
    stem_table = roots() if stem_table is None else stem_table
    ok = np.zeros(len(xy), bool)
    for kind in np.unique(rows["type"]):
        model = species.PALETTE[TYPES[kind]]
        ids = np.flatnonzero(rows["type"] == kind)
        for start in range(0, len(ids), 6200):
            idx = ids[start : start + 6200]
            p = xy[idx]
            w, z = rows["width"][idx], rows["scale"][idx]
            floor = terrain[idx, 0]
            if model.native:
                # Only the installed brush pivot and box are known. Do not
                # claim alpha-tip or stem tests for opaque game references.
                slope = terrain[idx, 1:3]
                valid = np.linalg.norm(slope, axis=1) <= 0.54
                rot = grass_field.tangent(np.zeros_like(slope), yaw[idx])
                pivot = floor - model.sink_m
                shallow = deep = np.full(len(idx), model.sink_m)
            else:
                ring = np.array([[1, 0], [0, 1], [-1, 0], [0, -1]])
                length = 0.66 * w
                samples = p[:, None] + length[:, None, None] * ring
                heights = query(samples.reshape(-1, 2)).reshape(-1, 4)
                valid = np.isfinite(heights).all(1)
                grad = (
                    np.nan_to_num(heights - floor[:, None])
                    @ ring
                    / (2 * length[:, None])
                )
                valid &= np.linalg.norm(grad, axis=1) < np.tan(np.deg2rad(55))
                rot = grass_field.tangent(grad, yaw[idx])
                shallow, deep = contact(
                    query, p, floor, rot * np.c_[w, w, z][:, None, :], stem_table[kind]
                )
                sink = np.maximum(0.011 - shallow, 0.001)
                pivot = floor - sink
                shallow += sink
                deep += sink
                valid &= (
                    (sink <= 0.068)
                    & (shallow >= 0.006)
                    & (deep <= np.minimum(0.23, 0.40 * z))
                )
                if kind == COVER:
                    valid &= deep < 0.14
            valid &= np.isfinite(pivot + shallow + deep)
            ok[idx] = valid
            rows["quat"][idx] = Rotation.from_matrix(rot).as_quat()
            rows["pivot"][idx] = pivot
            rows["embed_min"][idx] = shallow
            rows["embed_max"][idx] = deep
            radius, low, high = bounds(pivot, rot[:, :, 2], w, z, model)
            rows["radius"][idx] = radius
            rows["low"][idx] = low
            rows["high"][idx] = high
    return ok


def pack_row(row, xy, origin_z):
    """Stage IR uses E, absolute LAS height, south, not the internal ESU frame."""
    east, north = xy
    qx, qy, qz, qw = row["quat"]
    w, sz = row["width"], row["scale"]
    role = str(row["role"])
    key = TYPES[row["type"]]
    # No row numbers or tile-relative seeds. Identities survive new exclusions.
    name = f"growth-{round(east * 1e5)}_{round(north * 1e5)}"
    values = [east, origin_z + row["pivot"], -north, -qx, -qz, -qy, qw, w, sz, w]
    return [
        name,
        key,
        *[round(float(v), 8) for v in values],
        round(float(row["radius"]), 7),
        round(float(row["high"] - row["pivot"]), 7),
        "shrub" if key == species.WILLOW else "grass",
        role,
    ]
