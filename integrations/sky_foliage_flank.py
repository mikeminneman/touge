"""Fit and check a soft material footprint on the Fuji-side flank.

Inputs are the camera's exposed terrain and the local EN survey. The window
is a spending limit. A single failed clearance or satellite cell shrinks
the window. Missing LP permits a lower-frequency colour response only.
"""

import json
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_ridge as geo
from integrations import sky_distance as sky
from integrations import sky_foliage_trace as trace
from scripts.ground_survey import require
from touge.project import sha

FOCUS = (600, 222, 860, 395)
POSE = (3430, 33, 2)
SHADER = Path("site/sky-flank.mjs")


def camera_rect(frame, box, width=1056, screen=trace.SIZE):
    y, x = np.indices((width * 9 // 16, width)).reshape(2, -1)
    u, v = (x + 0.5) * screen[0] / width, (y + 0.5) * screen[1] / (width * 9 // 16)
    x0, y0, x1, y1 = box
    return (frame["slot"] == 38) & (u >= x0) & (u < x1) & (v >= y0) & (v < y1)


def seed(frame, box=FOCUS):
    selected = camera_rect(frame, box) & (frame["dist"] < 900)
    require(
        selected.sum() > 500 and (frame["dist"][selected] > 100).all(),
        "Too little mid-range terrain or wrong surface",
    )
    # Round only the candidate search domain. No geometry is resampled.
    a, b = np.percentile(frame["xyz"][selected, :2], [1, 99], axis=0)
    centre = np.rint((a + b) / 20) * 10
    axes = np.ceil(0.75 * (b - a) / 10) * 10
    require(
        np.isfinite(centre).all() and (axes >= 50).all() and (axes <= 500).all(),
        "Degenerate or oversized fit",
    )
    return centre, axes


def lattice(centre, axes):
    dx, dy = np.ceil(axes + 4).astype(int)
    j, i = np.mgrid[-dy:dy, -dx:dx]
    return np.column_stack([i.ravel() + 0.5, j.ravel() + 0.5]) + centre


def accepted(rgb, scl, road, blocked):
    r, g, b = rgb.astype(float).T
    return (
        (scl == 4)
        & (g >= r + 4)
        & (g >= b + 7)
        & (rgb @ sky.LUMA <= 112)
        & np.isfinite(road)
        & (road >= 72)
        & ~blocked
    )


def fit(xy, ok, centre, axes):
    require(
        np.array_equal(xy, lattice(centre, axes))
        and ok.shape == (len(xy),)
        and ok.dtype == bool,
        "Incomplete or transposed grid",
    )
    attempts = []
    while min(axes) >= 50:
        # Check every intersected cell plus one extra metre beyond the
        # half-diagonal. The fade reaches zero before the support boundary.
        active = np.linalg.norm((xy - centre) / axes, axis=1) < 1 + 1.72 / min(axes)
        failed = int((active & ~ok).sum())
        attempts.append({"axes": axes.tolist(), "rejected": failed})
        if not failed:
            return axes, active, attempts
        axes = axes - 10
    raise ValueError("No fully supported window")


def evidence(axis, obs):
    """Find a supported eastern zone or fail closed. Never reverse NO DATA."""
    require(
        axis.ndim == 1
        and axis.size
        and np.isfinite(axis).all()
        and obs.shape == (len(axis), 4)
        and np.isin(obs, [0, 1]).all()
        and (obs[:, 1:] <= obs[:, :1]).all(),
        "Invalid return register",
    )
    # Columns are 10 m wide. Fit the side receiving direct airborne evidence.
    # Hold a smooth 80 m ramp inside this side of the surveyed area.
    bins = np.floor(axis / 10).astype(int)
    ids = bins - bins.min()
    area = np.bincount(ids)
    ground = np.bincount(ids, weights=obs[:, 0])
    high = np.bincount(ids, weights=obs[:, 3])
    valid = (area >= 50) & (ground >= 0.86 * area) & (high >= 0.95 * ground)
    edge = np.flatnonzero(~valid)
    start = int(edge[-1] + 1) if len(edge) else 0
    require(len(valid) - start >= 10, "No contiguous high-return side")
    return float(10 * (bins.min() + start))


def window_summary(frame, box, trees, mosaic):
    take = camera_rect(frame, box)
    require(take.any(), "No mapped surface")
    centres = (
        np.unique(np.floor(frame["xyz"][take, :2] + geo.g.ORIGIN[:2]), axis=0) + 0.5
    )
    rgb, scl = geo.sensor(*centres.T)
    hits = mosaic.lookup(centres)
    road = trees.query(centres - geo.g.ORIGIN[:2])[0]
    return {
        "display": box,
        "cells": len(centres),
        "scl4": int((scl == 4).sum()),
        "RGB": np.median(rgb, axis=0).tolist(),
        "valid": int(hits[:, 0].sum()),
        "upper": int(hits[:, 3].sum()),
        "guide_m": np.percentile(road, [5, 50, 95]).round(1).tolist(),
        "camera_m": np.percentile(frame["dist"][take], [5, 50, 95]).round(1).tolist(),
    }


def survey():
    doc = sky.camera.trace.control()
    frame = sky.camera.raster(doc, POSE, 1056)
    centre, axes = seed(frame)
    xy = lattice(centre, axes)
    g = geo.g
    absolute = xy + g.ORIGIN[:2]
    rgb, scl = geo.sensor(*absolute.T)
    _, info, lake, _, _ = g.av.register()
    registry = g.ar.pinned(g.av.HOME / "sheets.json", g.av.SHEETS)
    mosaic = g.av.coverage(registry, info["foothills"]["sheets"])
    route = g.ac.path()[:, 1:3]
    require(
        np.linalg.norm(np.diff(route, axis=0), axis=1).max() < 2,
        "Insufficient guide density",
    )
    trees = cKDTree(route)
    road = trees.query(xy)[0] - 1.0
    _, hold = g.obstacles(None, None, None)
    blocked = sh.contains_xy(lake.buffer(40), *absolute.T)
    blocked[hold.query(sh.points(xy), predicate="dwithin", distance=7)[0]] = True
    active = accepted(rgb, scl, road, blocked)
    final, use, trace_list = fit(xy, active, centre, axes)
    observed = mosaic.lookup(absolute[use])
    edge = evidence(xy[use, 0], observed)
    return {
        "frame": doc["frame"],
        "mesh": doc["mesh"],
        "origin": doc["origin"],
        "camera": POSE,
        "terrain": sky.camera.trace.TERRAIN,
        "drive": sky.camera.trace.DRIVE,
        "centre": centre.tolist(),
        "axes": final.tolist(),
        "edge": edge,
        "attempts": trace_list,
        "focus": FOCUS,
        "checked": int(use.sum()),
        "median": np.median(rgb[use], axis=0).tolist(),
        "guide_min_m": float(road[use].min()),
        "returns": observed.sum(0).tolist(),
        "sample": [
            window_summary(frame, b, trees, mosaic)
            for b in [(706, 306, 749, 360), (680, 316, 703, 350)]
        ],
        "sentinel": geo.SENTINEL,
        "credit": geo.CREDIT,
    }


def validate(data, source):
    expected = np.array([-280.0, -2070.0, 290.0, 210.0, -270.0])
    actual = np.array([*data["centre"], *data["axes"], data["edge"]])
    compact = "".join(source.split())
    require(
        np.array_equal(actual, expected)
        and data["attempts"][-1]["rejected"] == 0
        and data["guide_min_m"] >= 72.0,
        "Unregistered flank extent or rejection",
    )
    require(
        "(p.xy-vec2(-280.,-2070.))/vec2(290.,210.)" in compact
        and "smoothstep(-270.,-190.,p.x)" in compact,
        "Unmatched shader",
    )


def shade(rgb, pt, norm, d, sun, eye):
    """Mirror the flank shader for a terrain-only proof in both light directions."""
    smooth = sky.smooth
    noise = sky.noise
    uv = (pt[:, :2] - [-280, -2070]) / [290, 210]
    r2 = (uv * uv).sum(1)
    k = (d > 116) & (d < 1430) & (r2 < 1)
    out = rgb.copy()
    p, dist = pt[k], d[k]
    amount = (
        (1 - smooth(0.42, 1, r2[k]))
        * smooth(116, 218, dist)
        * (1 - smooth(875, 1430, dist))
    )
    measured = smooth(-270, -190, p[:, 0])
    t = p[:, :2] + p[:, 2:3] * [0.26, -0.37]
    group = noise(t / 51.6) - 0.5
    rotate = np.array([[0.6, 0.8], [-0.8, 0.6]])
    q = t @ rotate + group[:, None] * [19, -25]
    canopy = noise(q / 13.1) - 0.5
    bough = noise(q / 6.7) - 0.5
    light = np.maximum(0, norm[k] @ sun)
    face = smooth(0.11, 0.39, np.abs((norm[k] * (p - eye)).sum(1) / dist))
    value = 0.105 * group + (0.041 + 0.057 * face) * canopy + 0.079 * face * bough
    tuft = noise(q / 3.26) - 0.5
    other = noise((q + sun[:2] @ rotate * 3.9) / 3.26) - 0.5
    relief = 0.081 * tuft + 0.139 * (tuft - other)
    value += np.where(
        measured > 0.001, measured * face * (1 - smooth(595, 965, dist)) * relief, 0.0
    )
    depth = smooth(180, 1280, dist)
    leaves = (0.80 + 0.35 * light[:, None]) * [0.158, 0.225, 0.179] + value[:, None] * [
        0.95,
        1.0,
        0.81,
    ]
    sky_light = sky.mix([0.48, 0.55, 0.66], [0.63, 0.68, 0.77], depth)
    colour = sky.mix(leaves, sky_light, 0.094 + 0.27 * depth)
    out[k] = sky.mix(
        rgb[k], np.clip(colour, 0.055, 0.68), amount * (0.63 + 0.18 * measured)
    )
    return out


def terrain_pair(frame, tex, masks, sun):
    slot = frame["slot"]
    mask = slot == 38
    keys = [frame[key][mask] for key in ("xyz", "norm", "dist", "uv")]
    source = sky.camera.sample(tex, keys[-1])
    original = sky.original(source, *keys, masks, light=sun)
    current = sky.trial(original, source, *keys, frame["eye"], masks[0], light=sun)
    proposal = shade(current, *keys[:3], sun, frame["eye"])
    output = np.full((2, len(slot), 3), 0.09)
    output[:, mask] = np.stack([current, proposal])
    output[:, slot == 0] = sky.sky(frame["ray"][slot == 0])
    return np.rint(output.clip(0, 1) * 255).astype("u1")


if __name__ == "__main__":
    dest = trace.HOME / "flank.json"
    data = survey()
    validate(data, SHADER.read_text(encoding="utf8"))
    trace.HOME.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf8") as output:
        json.dump(data, output, indent=2, allow_nan=False, ensure_ascii=False)
    print(json.dumps(data), sha(dest))
