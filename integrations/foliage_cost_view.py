"""Driver-frustum estimates for measured plant bounds and original alpha cards."""

from __future__ import annotations

import json
import math

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from touge.acr import _require

ASPECT = 16 / 9
NEAR = 0.15
FOVS = (55, 81, 90)
# A cubemap uses a single direction per face texel, bounded error at the poles.
RES = 24
COLUMNS = (
    "roots",
    "components",
    "triangles",
    "lod0_triangles",
    "fade_roots",
    "authored_screen",
    "alpha_screen",
    "stock_box_screen",
    "close_roots",
)


def _unit(v):
    length = np.linalg.norm(v, axis=-1, keepdims=True)
    _require(np.min(length) > 0, "Coincident route samples")
    return v / length


def cameras(axis, step):
    """Match growth-audit eye height, heading, down tilt and timed reference."""
    i = np.arange(0, len(axis) - 1, step)
    p = axis[i, 3:6].copy()
    f = _unit(axis[np.minimum(i + 5, len(axis) - 1), 3:6] - p)
    right = _unit(np.cross(f, [0.0, 0.0, 1.0]))
    forward = _unit(f - 0.044 * np.cross(right, f))
    up = np.cross(right, forward)
    p[:, 2] += 1.33
    return axis[i, :3:2], p, np.stack((right, up, forward), axis=1)


def bins(direction):
    """Map a vector to one of three two-sided cube faces."""
    axis = np.argmax(abs(direction), axis=1)
    row = np.arange(len(direction))
    d = direction[row, axis]
    u = direction[row, (axis + 1) % 3] / d
    v = direction[row, (axis + 2) % 3] / d
    ix = np.clip(((u + 1) * (RES * 0.5)).astype(np.int32), 0, RES - 1)
    iy = np.clip(((v + 1) * (RES * 0.5)).astype(np.int32), 0, RES - 1)
    return (axis * RES + ix) * RES + iy


def directions():
    i = np.arange(3 * RES * RES)
    a = i // (RES * RES)
    d = np.ones((len(i), 3))
    d[i, (a + 1) % 3] = ((i // RES) % RES + 0.5) * (2 / RES) - 1
    d[i, (a + 2) % 3] = (i % RES + 0.5) * (2 / RES) - 1
    return _unit(d)


def _coverage(alpha, uv, steps=16):
    # Equal-area subtriangle centroids, including both orientations.
    i, j = np.mgrid[:steps, :steps].reshape(2, -1)
    pair = np.column_stack((i, j))
    st = np.concatenate(
        (
            (pair[i + j < steps] + 1 / 3) / steps,
            (pair[i + j < steps - 1] + 2 / 3) / steps,
        )
    )
    weights = np.column_stack((1 - st.sum(1), st))
    xy = weights @ uv
    h, w = alpha.shape
    x = np.clip((xy[..., 0] * w).astype(int), 0, w - 1)
    y = np.clip((xy[..., 1] * h).astype(int), 0, h - 1)
    return (alpha[y, x] >= 26).mean(axis=1)


def card_table(paths, models):
    """Precompute pre-mask and surviving projected area for each authored LOD.

    Each triangle is counted once from either side. Original stock card
    shapes are unavailable and are kept out of the alpha result.
    """
    ratios = np.zeros((len(models), 4, 3 * RES * RES, 2), np.float32)
    area = {}
    atlases = {}
    dirs = directions()
    for i, (key, meta) in enumerate(models.items()):
        if key not in paths:
            continue
        source = paths[key]
        root = source.parent
        if root not in atlases:
            with Image.open(root / "color.dds") as im:
                _require(im.mode == "RGBA", "Expected opacity map")
                atlases[root] = np.asarray(im)[:, :, 3].copy()
        area[key] = []
        for level, info in enumerate(meta["lods"]):
            item = json.loads((source / f"grass-{level}.json").read_bytes())
            tri = np.asarray(item["indices"], int).reshape(-1, 3)
            _require(len(tri) == info["triangles"], "LOD triangle mismatch")
            xyz = np.asarray(item["pos"], float)[tri] / 100
            uv = np.asarray(item["uv"], float)[tri]
            normals = 0.5 * np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
            fill = _coverage(atlases[root], uv)
            card = np.linalg.norm(normals, axis=1)
            _require(np.min(card) > 0, "Degenerate vegetation card")
            area[key].append(
                {
                    "area_m2": float(card.sum()),
                    "masked_fraction": float(card @ fill / card.sum()),
                }
            )
            abs_area = np.abs(dirs @ normals.T)
            ratios[i, level, :, 0] = abs_area.sum(axis=1)
            ratios[i, level, :, 1] = abs_area @ fill
    return ratios, area


def lod_index(diameter, thresholds):
    """Select the first level whose projected diameter clears its gate."""
    return (diameter[:, None] < thresholds).sum(axis=1)


def _frames(sets, eye, base):
    selected = [ids[tree.query_ball_point(eye, end)] for ids, tree, end in sets]
    i = np.concatenate(selected)
    delta = base.centre[i] - eye
    return i, delta


def _groups(data):
    # Each index contains only instances sharing one end distance. Unbounded
    # inherited tree components use the full input, never an arbitrary cutoff.
    out = []
    for end in np.unique(data.cull[:, 1]):
        ids = np.flatnonzero(data.cull[:, 1] == end)
        out.append((ids, cKDTree(data.centre[ids]), end if end else np.inf))
    return out


def project(data, axis, lookup, step=5):
    addr, eyes, frames = cameras(axis, step)
    groups = _groups(data)
    result = np.zeros((len(eyes), len(FOVS), 2, len(data.layers), len(COLUMNS)), float)
    length = 2 * len(data.layers)
    for k, (eye, view) in enumerate(zip(eyes, frames, strict=True)):
        all_ids, world = _frames(groups, eye, data)
        if not len(all_ids):
            continue
        xyz = world @ view.T
        radius = data.radius[all_ids]
        front = xyz[:, 2] + radius > NEAR
        # Broad-phase against the widest view, including the sides of a crown.
        front &= np.abs(xyz[:, 0]) < xyz[:, 2] + radius * math.sqrt(2)
        front &= np.abs(xyz[:, 1]) < xyz[:, 2] / ASPECT + radius * math.sqrt(
            1 + ASPECT**-2
        )
        i = all_ids[front]
        if not len(i):
            continue
        x, y, z = xyz[front].T
        world = world[front]
        r = radius[front]
        d = np.maximum(np.linalg.norm(world, axis=1), NEAR)
        model = data.model[i]
        group = data.layer[i] + (x >= 0) * len(data.layers)
        fade = (d >= data.cull[i, 0]) & (data.cull[i, 1] > 0)
        # For a local triangle n, the perspective Jacobian contains the
        # absolute dot of n and the ray in the inverse transformed frame.
        ray = np.einsum("nij,nj->ni", data.inverse[i], world)
        weight = np.linalg.norm(ray, axis=1) * data.volume[i] / np.maximum(z, NEAR) ** 3
        direction = bins(ray)
        authored = data.authored[model]
        for f, fov in enumerate(FOVS):
            tan = math.tan(math.radians(fov) / 2)
            vertical = tan / ASPECT
            keep = (abs(x) < z * tan + r * math.hypot(1, tan)) & (
                abs(y) < z * vertical + r * math.hypot(1, vertical)
            )
            if not keep.any():
                continue
            index = group[keep]
            m = model[keep]
            level = lod_index(r[keep] * ASPECT / (tan * d[keep]), data.thresholds[m])
            triangles = data.tris[m, level]
            # Approximate edge clipping by the visible share of the sphere's
            # projected box. Report near-field pressure separately.
            dxy = np.maximum(z[keep], NEAR)
            width = tan * dxy
            height = vertical * dxy
            a = r[keep]
            fx = np.minimum(2 * a, np.maximum(0, width - abs(x[keep]) + a))
            fy = np.minimum(2 * a, np.maximum(0, height - abs(y[keep]) + a))
            share = (fx * fy) / (4 * a * a)
            pre, masked = (
                lookup[m, level, direction[keep]]
                * (weight[keep] * share / (4 * tan * vertical))[:, None]
            ).T
            stock = np.where(
                authored[keep], 0, np.minimum(1, fx * fy / (4 * width * height))
            )
            labels = (
                np.unique(index.astype(np.int64) * data.nparts + data.parts[i[keep]])
                // data.nparts
            )
            output = result[k, f].reshape(length, -1)
            output[:, 0] = np.bincount(index, minlength=length)
            output[:, 1] = np.bincount(labels, minlength=length)
            for col, values in enumerate(
                (
                    triangles,
                    np.where(level == 0, triangles, 0),
                    fade[keep],
                    pre,
                    masked,
                    stock,
                    dxy < 2 * a,
                ),
                2,
            ):
                output[:, col] = np.bincount(index, weights=values, minlength=length)
    return addr, result
