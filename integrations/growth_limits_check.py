"""Offline replay of the Detailed geometric exclusions. No installation or game access."""

import argparse
import json
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np
import shapely as sh

from integrations import art_control
from integrations import growth_limits as gl
from integrations import growth_limits_source as source
from touge.acr import _require

EPS_M = 0.000001


def covers(tri, shapes):
    """Check entire projected faces including collapsed vertical lines and points.

    Piece order follows lexicographic centroid cells. Reading face coordinates
    back from the actual stage also detects any missing/stale piece or slot.
    """
    cell = np.floor(tri[:, :, :2].mean(axis=1) / 9).astype(np.int64)
    keys, group = np.unique(cell, axis=0, return_inverse=True)
    _require(len(keys) == len(shapes), "Missing or additional geometry group")
    sh.prepare(shapes)
    fallback = 0
    for start in range(0, len(tri), 16384):
        span = slice(start, start + 16384)
        geom = sh.convex_hull(sh.multipoints(tri[span, :, :2]))
        ids = group[span]
        missing = ~sh.covers(shapes[ids], geom)
        if missing.any():
            # Degenerate edges can straddle two rounded GEOS intersection
            # points. Retry those exact full faces with a one-micron bound.
            pick, local = np.unique(ids[missing], return_inverse=True)
            padded = sh.buffer(shapes[pick], EPS_M)
            sh.prepare(padded)
            # Long, almost vertical roof edges can be accounted for by two
            # adjacent pieces of this same section. Verify their union at
            # exactly the same tolerance. Never use a different layer.
            incomplete = ~sh.covers(padded[local], geom[missing])
            if incomplete.any():
                tree = sh.STRtree(shapes)
                for face in geom[missing][incomplete]:
                    neighbours = sh.union_all(shapes[tree.query(face)])
                    _require(
                        sh.buffer(neighbours, EPS_M).covers(face),
                        "Uncovered Detailed face",
                    )
            fallback += int(missing.sum())
    return fallback


def surfaces(root, doc):
    stage, items = source.source()
    slots = sorted({l["slot"] for l in doc["layers"] if "slot" in l})
    _require(
        set(slots) == set(source.PAVEMENT) | set(source.SOLIDS) | set(source.SOFT),
        "Missing layer",
    )
    planes = Counter()
    fallback = 0
    anchor = {}
    with source.native() as raw:
        for slot in slots:
            v, f = source.mesh(raw, slot)
            if slot in (8, 9, 10):
                key = {8: "gutter", 9: "flank", 10: "red"}[slot]
                anchor[key] = (v - [0, 0, art_control.ORIGIN[2]], f)
            pieces = 0
            for kind, label, tri in source.split(v, f, slot, items):
                (layer,) = [
                    a
                    for a in doc["layers"]
                    if a.get("slot") == slot
                    and a["class"] == kind
                    and a["reason"] == label
                ]
                shapes = sh.from_wkb(
                    [
                        bytes.fromhex(x)
                        for x in (root / layer["file"]).read_text().splitlines()
                    ]
                )
                _require(len(tri) == layer["triangles"], "Unexpected face count")
                fallback += covers(tri, shapes)
                planes[kind] += len(tri)
                pieces += len(tri)
            _require(pieces == len(f), "Incomplete slot")
            print(slot, len(f), flush=True)
    _require(
        planes == {"paved": 1145455, "hard": 133455, "soft": 104368},
        "Mismatched section costs",
    )
    return {
        "anchors": art_control.anchors(anchor),
        "native_faces": dict(planes),
        "slots": len(slots),
        "precision_retries": fallback,
        "epsilon_m": EPS_M,
        "collision_triangles": stage["collision"]["triangles"],
    }


def sweep(limits):
    """Compare both query paths and the replay contract across 100,000 route probes."""
    viewer = source.registered(
        art_control.WEB / "ride/index.json",
        "2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51",
    )
    path = np.asarray(viewer["path"])
    rng = np.random.default_rng(415)
    ix = rng.integers(1, len(path) - 1, 100000)
    t = path[ix + 1, 1:3] - path[ix - 1, 1:3]
    left = t[:, ::-1] * [-1, 1] / np.linalg.norm(t, axis=1)[:, None]
    off = rng.choice([-1, 1], len(ix)) * rng.uniform(2.9, 22, len(ix))
    xy = path[ix, 1:3] + left * off[:, None]
    h = np.where(rng.random(len(ix)) < 0.5, 0.18, 0.85)
    radius = rng.uniform(0.1, 0.7, len(h))
    then = perf_counter()
    fast = limits.allowed(xy, radius, h)
    timing = perf_counter()
    q = limits.query(xy)
    dt = perf_counter() - timing
    replay = gl.Clearance(q.hard_m, q.soft_m, q.pavement_m)
    _require(
        np.array_equal(fast, q.allowed(radius, h))
        and np.array_equal(fast, replay.allowed(radius, h)),
        "Growth acceptance differs after replay",
    )
    _require(
        np.array_equal(q.pavement_m[:128], limits.pavement(xy[:128])),
        "Wrong pavement channel",
    )
    _require(
        not limits.allowed(path[:, 1:3], 0.0, 0.04).any(), "Unprotected route centre"
    )
    return {
        "probes": len(xy),
        "accepted": int(fast.sum()),
        "fast_s": timing - then,
        "query_s": dt,
        "route_centres": len(path),
        "hard": dict(Counter(map(str, q.hard_reason))),
        "soft": dict(Counter(map(str, q.soft_reason))),
    }


def events(limits, root, doc):
    report = source.registered(source.OPS / "survey.json", source.SURVEY)
    rings = sh.polygons([r["footprint"] for r in report["placements"]])
    actual = source.registered(
        source.OPS / "events.json",
        source.registered(source.DETAILED / "summary.json", source.SUMMARY)[
            "events_sha256"
        ],
    )
    xy = np.asarray([r["transform"]["position"] for r in actual["instances"]])[
        :, [0, 2]
    ] * [1, -1]
    q = limits.query(xy)
    _require(
        (q.hard_m == 0).all()
        and (q.hard_reason == "event").all()
        and not q.allowed(0.0, 0.0).any(),
        "Event contact escaped",
    )
    idx = next(layer for layer in doc["layers"] if layer["reason"] == "event")
    holds = sh.from_wkb(
        [bytes.fromhex(k) for k in (root / idx["file"]).read_text().splitlines()]
    )
    # GEOS can round an intersection on a pad edge onto its neighbouring
    # float. Check the complete closed footprint to one nanometre.
    _require(
        sh.covers(sh.buffer(holds, 1.0e-9), rings).all(), "Missing event footprint"
    )
    park = next(layer for layer in doc["layers"] if layer["reason"] == "parking")
    pavement = sh.union_all(
        sh.from_wkb(
            [bytes.fromhex(k) for k in (root / park["file"]).read_text().splitlines()]
        )
    )
    group = sh.union_all(rings[[r["window"] == "layby" for r in report["placements"]]])
    _require(
        len(rings) == 27
        and pavement.covers(group)
        and group.distance(pavement.boundary) > 1.92,
        "Changed Detailed parking",
    )
    return {
        "event_items": len(xy),
        "footprints": len(rings),
        "apron_m2": pavement.area,
        "group_gap_m": group.distance(pavement.boundary),
    }


def verify(root=gl.ROOT):
    limits = gl.load(root)
    doc = source.registered(root / "manifest.json", gl.MANIFEST)
    return {
        "version": gl.VERSION,
        "events": events(limits, root, doc),
        "checks": surfaces(root, doc),
        "sweep": sweep(limits),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=gl.ROOT)
    print(json.dumps(verify(parser.parse_args().folder), indent=2, allow_nan=False))
