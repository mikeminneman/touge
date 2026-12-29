"""Recheck explicitly reviewed channel bins against local LP measurements.

Stations are forward arc metres. Positive cross-section offsets point away
from the road on either side. Terrain coordinates are IR east, up, south.
"""

import json
import re
import tomllib
from collections import defaultdict

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from scripts.check_gutters import heights
from touge import drainage_review as dr
from touge import project, road, width
from touge.acr import _require


def measure(run, frame, samples, section, origin):
    """Clip to adjoining confirmed bins without bridging a missing observation."""
    s = frame["s"]
    geom = dr._geometry(section, s[0], s[-1])
    bins = run["bins"]
    _require(
        len(bins) >= 2
        and all(type(i) is int for i in bins)
        and bins[0] >= 0
        and bins[-1] < geom["bins"]
        and np.all(np.diff(bins) == 1)
        and not geom["mixed_bins"]
        and geom["confirmed_bins"] >= 0.6 * geom["tested_bins"]
        and min(geom["fit_dip_m"] or 0, geom["held_dip_m"] or 0) >= 0.04,
        "Disputed gutter, missing bin or mixed heights",
    )
    limits = np.linspace(s[0] - 0.25, s[-1] + 0.25, geom["bins"] + 1)
    ground = section[section[:, 3] == 2]
    for i in bins:
        part = ground[(ground[:, 0] >= limits[i]) & (ground[:, 0] < limits[i + 1])]
        fit = dr._dip(part[part[:, 5] == 0], 5)
        test = dr._dip(part[part[:, 5] == 1], 2)
        _require(min(fit or 0, test or 0) >= 0.04, "Gutter bin did not repeat")
    a, b = limits[bins[0]], limits[bins[-1] + 1]
    ground = ground[(ground[:, 0] >= a) & (ground[:, 0] < b)]
    train = ground[ground[:, 5] == 0]
    held = ground[ground[:, 5] == 1]
    half = dr._profile(train)
    dip, repeat = dr._dip(train, 5), dr._dip(held, 3)
    start, end = max(a, s[0]), min(b, s[-1])
    _require(
        half is not None
        and half[0] < -0.02
        and half[1] > 0.02
        and 0.18 <= half[1] - half[0] <= 0.55
        and min(dip or 0, repeat or 0) >= 0.04
        and np.allclose(half, run["half_depth_m"], atol=1e-5, rtol=0)
        and np.allclose([start, end], run["extent_m"], atol=0.0001, rtol=0),
        "Unverified gutter width, depth or station",
    )
    # Keep the original curve, including every intermediate survey station.
    station = np.unique(np.r_[start, s[(s > start) & (s < end)], end])

    def at(key):
        return np.interp(station, s, frame[key])

    _require(
        np.max(np.diff(station)) <= 0.65
        and np.max(abs(np.diff(at("distance")))) <= 0.15
        and np.all(at("stripe") + 0.075 <= at("edge")),
        "Gutter conflicts with paint or has a sampling gap",
    )
    xy = np.stack([np.interp(station, s, c) for c in frame["xy"].T], 1) - origin
    outward = np.stack([np.interp(station, s, c) for c in frame["out"].T], 1)
    inner, outer = half[0] + 0.02, half[1] - 0.02
    ring = np.vstack([xy + inner * outward, (xy + outer * outward)[::-1]]) * [1, -1]
    footprint = sh.Polygon(ring)
    _require(footprint.is_valid and footprint.area > 0, "Folded gutter footprint")
    floor = np.interp(station, s, np.asarray(samples)[:, 3])
    review = {
        "id": run["id"],
        "section": run["section"],
        "bins": bins,
        "start_m": float(start),
        "end_m": float(end),
        "width_m": float(outer - inner),
        "side": "left" if frame["sign"] > 0 else "right",
        "training_returns": len(train),
        "held_returns": len(held),
        "training_dip_m": dip,
        "held_dip_m": repeat,
        "trace_edge_review_samples": int(frame["flagged"].sum()),
        "cover": "unknown",
        "material": "procedural",
        "outline_ir_xz": ring.tolist(),
    }
    return footprint, xy * [1, -1], floor, review


def approved(folder, source, stage, origin):
    register = tomllib.loads(source.read_text(encoding="utf8"))
    raw = folder / "scenery.geojson"
    _require(
        stage["id"] == folder.name
        and stage["direction"] == "forwards"
        and project.sha(raw) == stage["validation"]["roadside"]["scenery_sha256"],
        "Stale gutter scenery",
    )
    with np.load(folder / "mesh.npz") as mesh:
        _require(np.array_equal(mesh["origin"][:2], origin), "Wrong gutter origin")
    with np.load(folder / "road.npz") as data:
        fit = {
            k: data[k]
            for k in ("arc", "s", "xy", "z", "bank", "crown", "edges", "line", "flags")
        }
    fit["frame"] = width.frame_id(fit)
    _require(fit["frame"] == register["frame"], "Stale gutter registration")
    fit["grade"] = np.gradient(fit["z"], fit["arc"])
    fit["tangent"], fit["normal"] = road.frame(fit["xy"])
    features = {
        f["id"]: f["properties"] for f in json.loads(raw.read_bytes())["features"]
    }
    groups = defaultdict(list)
    seen = set()
    for run in register["run"]:
        key, section = run["id"], run["section"]
        props = features.get(key)
        _require(
            props
            and key not in seen
            and props["category"] == "drainage_channel"
            and not props.get("skip")
            and not props.get("override")
            and re.fullmatch("[a-zA-Z0-9_-]+", section)
            and props["source_project"] == section,
            "Missing, duplicate or manually edited gutter",
        )
        seen.add(key)
        groups[section].append((run, props, dr._frame(fit, props)))
    rows = []
    for section, runs in sorted(groups.items()):
        src = folder.parent / section
        with np.load(src / "road.npz") as data:
            frame = width.frame_id(data)
        _require(
            all(p["source_frame"] == frame for _, p, _ in runs), "Stale gutter source"
        )
        cloud = dr._near(src / "cloud.npz", np.vstack([f["xy"] for _, _, f in runs]))
        tree = cKDTree(cloud[:, :2])
        for run, props, f in runs:
            ids = np.unique(
                np.concatenate(tree.query_ball_point(f["xy"], 1.7)).astype(int)
            )
            local = dr._section(fit, f, cloud[ids])
            rows.append(measure(run, f, props["samples"], local, origin))
    return rows


def local_faces(vertices, faces, points):
    """Shortlist nearby triangles. Coverage is checked on the final overlay."""
    low, high = points.min(0) - 8, points.max(0) + 8
    x, z = vertices[:, 0], vertices[:, 2]
    nearby = (x >= low[0]) & (x <= high[0]) & (z >= low[1]) & (z <= high[1])
    return faces[nearby[faces].any(1)]


def discrepancy(area, v, f, cv, cf):
    """Evaluate all extrema of the display minus collision over the lining."""

    def clipped(points, triangles):
        polys = sh.polygons(points[triangles][:, :, [0, 2]])
        return polys[sh.intersects(polys, area)]

    a, b = clipped(v, f), clipped(cv, cf)
    i, j = sh.STRtree(b).query(a, predicate="intersects")
    patches = sh.intersection(sh.intersection(a[i], b[j]), area)
    _require(
        abs(sh.area(patches).sum() - area.area) < 1e-6
        and area.difference(sh.union_all(patches)).area < 1e-6,
        "Gutter leaves the ground",
    )
    # Height difference is linear on each common planar patch.
    xy = np.unique(sh.get_coordinates(patches), axis=0)
    dz = heights(xy, v, f) - heights(xy, cv, cf)
    _require(
        np.isfinite(dz).all() and max(abs(dz)) <= 0.025,
        "Gutter differs from collision by over 25 mm",
    )
    return [float(dz.min()), float(dz.max())]


def validate(footprint, centres, floor, rims, blocks, v, f, cv, cf):
    gap = min(footprint.distance(rim) for rim in rims)
    _require(gap >= 0.05, "Gutter too close to pavement")
    _require(
        not len(blocks.query(footprint, predicate="dwithin", distance=0.025)),
        "Gutter conflicts with roadside object or apron",
    )
    local = local_faces(v, f, centres)
    physics = local_faces(cv, cf, centres)
    offset = heights(centres, v, local) - floor
    _require(
        np.isfinite(offset).all()
        and np.median(abs(offset)) <= 0.10
        and max(abs(offset)) <= 0.15,
        "Gutter floor too far below ground",
    )
    return {
        "pavement_clearance_m": float(gap),
        "median_abs_floor_error_m": float(np.median(abs(offset))),
        "max_abs_floor_error_m": float(max(abs(offset))),
        "visual_minus_collision_m": discrepancy(footprint, v, local, cv, physics),
    }
