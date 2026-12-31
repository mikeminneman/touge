"""Visibility and civil tests for the untouched V9 control at the Section A cameras."""

from functools import lru_cache

import numpy as np
import shapely as sh

from integrations import growth_field as field
from integrations import growth_limits_lawn as lawn
from integrations import growth_limits_tall as tall
from integrations import growth_limits_turf as turf
from integrations import growth_start as start
from integrations import sector_a_fit as fit
from integrations import sky_verge as verge
from touge.acr import _require
from touge.project import sha

AXIS = turf.RAYS.with_name("axis.bin")
AXIS_PIN = "6d691b36553a3b9dded21e6a2ef5c260a6ff0b29e01cf27c96e6285e4c3cd822"
RANGE = 40
PRIORITY = ("event", "gantry", "parking", "lot_reserve", "mapped_parking")


def hulls(edges, n):
    """Overbound both directions and both driver offsets, even inside a corner."""
    _require(
        edges.ndim == 3 and edges.shape[1:] == (2, 2) and len(edges) > n > 0,
        "Missing road edges",
    )
    windows = np.lib.stride_tricks.sliding_window_view(edges, n + 1, axis=0)
    points = windows.transpose(0, 3, 1, 2).reshape(len(windows), -1, 2)
    return sh.convex_hull(sh.multipoints(points))


@lru_cache(maxsize=1)
def road():
    _require(sha(AXIS) == AXIS_PIN, "Changed road audit")
    axis = np.fromfile(AXIS, "<f4").reshape(-1, 10).astype(float)
    _require(
        len(axis) == 14007 and (np.diff(axis[:, 2]) > 0).all(), "Incomplete road axis"
    )
    # Use all stations. Protect 40 timed metres even where fitted timing
    # runs slower than guide metre spacing. Include both endpoint brackets.
    t = axis[:, 2]
    span = int(np.max(np.searchsorted(t, t + RANGE) - np.arange(len(t)))) + 2
    edges = axis[:, 6:].reshape(-1, 2, 2)
    groups = [
        hulls(edges[i : i + 256 + span], span) for i in range(0, len(edges) - span, 256)
    ]
    return sh.STRtree(np.concatenate(groups)), span


@lru_cache(maxsize=1)
def groups():
    all_groups = verge.holds()
    _require(set(PRIORITY) <= all_groups.keys(), "Missing event or lot register")
    return {k: all_groups[k] for k in PRIORITY}


def gap(index, points, r):
    i = index.nearest(points)
    return sh.distance(points, index.geometries[i]) - r


def margins(d, rows, model):
    i = rows["site"]
    xy = d["xy"][i]
    points = sh.points(xy)
    r = rows["radius"]
    top = rows["high"] - rows["pivot"]
    q = model.query(xy)
    _require(q.allowed(r, top).all() and model.allowed(xy, r, top).all(), "R1 conflict")
    reserves = {k: gap(tree, points, r) for k, tree in groups().items()}
    distances = {
        "hard": q.hard_m - r,
        "soft": q.soft_m - r,
        "pavement": q.pavement_m - r,
        "drive": gap(road()[0], points, r),
        **reserves,
    }
    ok = field.brush.guard(d["guide"][i], d["timed"][i], r, d["left"][i], [])
    ok &= (d["timed"][i] - r > 55) & (d["timed"][i] + r < fit.survey.END)
    ok &= (
        (distances["hard"] > fit.R1)
        & (distances["soft"] > fit.SOFT)
        & (distances["pavement"] > fit.PAVEMENT)
    )
    ok &= distances["drive"] > 0.255
    for v in reserves.values():
        ok &= v > 2.005
    _require(
        sha(start.BENCH) == start.PINS[start.BENCH]
        and sha(start.TIMING) == start.PINS[start.TIMING],
        "Changed hollow inputs",
    )
    near, sight, _ = start.hollow(xy)
    distances.update(hollow=near - r, hollow_sight=sight - r)
    ok &= (near - r > 4.05) & (sight - r > 0.05)
    return ok, distances


@lru_cache(maxsize=1)
def screens():
    _require(sha(turf.RAYS) == turf.RAYS_PIN, "Changed sightline source")
    rays = np.fromfile(turf.RAYS, "<f8").reshape(-1, 2, 3)
    _require(len(rays) == sum(turf.BATCHES), "Incomplete view register")
    return rays, tall.station_rays()


def visible(d, rows, model):
    """Check the historical summit and lake guards and the independent segment set."""
    ok, distances = margins(d, rows, model)
    counts = {"candidates": len(rows), "clear_civil_and_road": int(ok.sum())}
    rows = rows[ok]
    _require(len(rows) > 0, "No sites clear of the road")
    # Ground cover and taller shrubs may share a candidate site, so test each
    # form directly. No tall result transfers approval to a shorter plant.
    i = rows["site"]
    xy = d["xy"][i]
    r = rows["radius"]
    low, high = rows["low"], rows["high"]
    path = field.gf.FOLDER / "mesh.npz"
    _require(sha(path) == field.MESH, "Changed summit axis")
    with np.load(path) as file:
        eyes = file["centerline"] + [0, 0, 1.32]
    _require(eyes.shape == (69960, 3), "Missing driver eyes")
    target = np.array(field.FUJI) - field.control.ORIGIN
    summit = field.brush.summit_clear(eyes, target, xy, low, high, r)
    stamp = {"frame": field.control.FRAME, "archive": 43, "preview": field.PREVIEW}
    lake = np.zeros(len(xy), bool)
    short = rows["role"] == "mow"
    for mask in (short, ~short):
        if mask.any():
            lake[mask] = field.gf.lake(xy[mask], r[mask], low[mask], high[mask], stamp)
    bounds = np.c_[xy, low + turf.ORIGIN_Z, high + turf.ORIGIN_Z, r]
    rays, station = screens()
    segments = ~lawn.intersections(rays, bounds)
    gates = ~lawn.intersections(station, bounds)
    keep = summit & lake & segments & gates
    counts.update(
        summit_held=int((~summit).sum()),
        lake_held=int((~lake).sum()),
        segment_held=int((~segments).sum()),
        toll_held=int((~gates).sum()),
        passed=int(keep.sum()),
    )
    return (
        rows[keep],
        counts,
        {k: float(v[ok][keep].min()) for k, v in distances.items()},
    )
