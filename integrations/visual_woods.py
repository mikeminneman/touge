"""Bounded, procedural infill of independently supported gaps in a canopy.

Work on the original EPSG:6676 metre grid with unmodified vertical datum.
Use the full survey crop only after checking common returns against the stage.
Existing peak records (including rejected or skipped ones) remain exclusion
centres. These proposals are never inserted into the observation database.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import shapely as sh
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from touge import road, scenery, terrain_ir
from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import marker_builder, trees, verge_banks
from integrations import verge_corridor as vc
from integrations import visual_native as native


def _cells(points, classes):
    base = scenery.canopy_grid(points, classes)
    _require(base is not None, "Canopy fill needs ground and non-ground returns")
    offset, ground, distance, tops, seen = base
    valid = seen & (distance <= 2) & (tops >= 4)
    sample = points[classes == 1]
    ij = np.floor(sample[:, :2]).astype(int) - offset
    delta = sample[:, 2] - ground[tuple(ij.T)]
    low = np.zeros_like(ground, dtype=np.int32)
    np.add.at(low, tuple(ij[(delta >= 0.8) & (delta < 4)].T), 1)
    supported = ndi.median_filter(low, 3, mode="constant") >= 3
    fraction = ndi.uniform_filter(valid.astype(float), 5, mode="constant")
    height = ndi.median_filter(tops, 5, mode="constant")
    coords = np.argwhere(seen)
    keys = tuple(coords.T)
    return (
        coords + offset + 0.5,
        ground[keys],
        tops[keys],
        supported[keys],
        fraction[keys],
        height[keys],
    )


def _select(xy, plausible, support, height, gap, cap):
    """Resolve each patch once, largest well-supported void first."""
    gap = gap.copy()
    picks = []
    for _ in range(cap):
        ok = np.flatnonzero(plausible & (gap > 6.5))
        if not len(ok):
            break
        score = np.minimum(gap[ok], 16) * support[ok] * np.minimum(1, height[ok] / 7)
        chosen = ok[np.argmax(score)]
        picks.append(chosen)
        gap = np.minimum(gap, np.linalg.norm(xy - xy[chosen], axis=1))
    return np.asarray(picks, int)


def _peak_exclusions(folder, prepared, origin, routes):
    edits = routes / (folder.name + ".overrides.json")
    peaks = trees._observations(folder, edits)
    review = vc._read(prepared / "tree-review.json")
    _require(
        peaks and {row["id"] for row in peaks} == {row["id"] for row in review},
        "Canopy exclusions differ from the reviewed peaks",
    )
    xy = [
        scenery._project(sh.geometry.shape(row["geometry"])).coords[0][:2]
        for row in peaks
    ]
    return np.array(xy) - origin[:2]


def _survey_cells(folder, cloud, path, alignment, origin, span, side):
    start, end = span
    _require(
        path[0, 0] <= start < end <= path[-1, 0] and side in vc.SIDES,
        "Requested interval outside survey",
    )
    centres = (
        path[np.searchsorted(path[:, 0], np.linspace(start, end, 3)), 1:3] + origin[:2]
    )
    xyz, labels = verge_banks._returns(
        folder, folder / "cloud.npz", cloud, centres, np.zeros(3)
    )
    easting, ground, top, under, support, height = _cells(xyz, labels)
    xy = easting - origin[:2]
    timed = vc.verge_sites._station(path, xy)
    i, along, lat = road.project(alignment["xy"], easting)
    arc = alignment["arc"][i] + along
    sign = 1 if side == "left" else -1
    mask = (
        (timed >= start - 5)
        & (timed < end + 5)
        & (lat * sign >= 3)
        & (lat * sign <= 27)
    )
    _require(mask.any(), "Survey has no returns on the requested side")
    return tuple(
        x[mask] for x in (xy, ground, top, under, support, height, timed, arc, lat)
    )


def _occupancy(points, trees):
    d, i = cKDTree(trees[:, :2]).query(
        points, k=list(range(1, min(16, len(trees)) + 1))
    )
    return (d <= trees[i, 4]).any(axis=1)


def _filter_displaced(xy, ground, heights, collision, reference):
    """Retain supported benches, avoid hollows, grading and poor root fits."""
    drop = heights - reference
    mask = np.isfinite(heights) & np.isfinite(collision)
    mask &= (np.abs(heights - ground) < 0.25) & (np.abs(heights - collision) < 0.15)
    mask &= np.abs(drop) < 2
    pit = drop < -0.75
    if pit.any():
        mask &= cKDTree(xy[pit]).query(xy)[0] >= 4
    return mask


def _visible(path, xy, top, radius, targets, origin):
    s = np.arange(np.ceil(path[0, 0]), path[-1, 0])
    samples = np.column_stack([np.interp(s, path[:, 0], c) for c in path[:, 1:].T])
    eye = np.vstack((vc._camera(path), samples + [0, 0, 1.32]))
    clear = np.ones(len(xy), bool)
    for target in targets:
        clear &= vc._sightline(eye, target - origin, xy, top, radius)
    return clear


def generate(
    prepared,
    folder,
    preview,
    proposals,
    plant_plan,
    *,
    cloud,
    span,
    side,
    cap,
    routes=Path("routes"),
):
    data = vc._read(plant_plan)
    native_plan = native._read_plan(data, prepared)
    _require(
        native_plan["proposals_sha256"] == sha(proposals)
        and "stand" not in native_plan
        and 0 < cap <= 100,
        "Expected an unmodified, bounded planting plan",
    )
    doc = vc._read(proposals)
    index = vc._read(preview / "index.json")
    stage, hashes, alignment, features, path, axis, origin, grid, terrain = vc._inputs(
        prepared, folder, preview
    )
    region, _ = vc._register_routes(stage, routes, hashes)
    zone = folder.parent / region / "vegetation.geojson"
    hashes["vegetation.geojson"] = sha(zone)
    native._registered(doc, index, hashes, prepared, preview)
    _require(
        native_plan["preview_sha256"] == hashes["index.json"]
        and native_plan["apron_sha256"] == sha(prepared / native.APRON)
        and native_plan["surface_sha256"] == sha(prepared / native.SURFACE),
        "Ground changed under canopy plan",
    )
    xy, ground, top, under, support, height, timed, arc, lat = _survey_cells(
        folder, cloud, path, alignment, origin, span, side
    )
    start, end = span
    inside = (timed >= start) & (timed < end)
    # The palette reuses a small existing broadleaf silhouette, no species inference.
    scale = np.floor(np.clip(height / 10.2, 0.55, 1.30) * 1e5) / 1e5
    radius = np.hypot(2.71, 2.31) * scale + 0.02
    crown = np.minimum(0.30 * height, 2.75)
    observations = inside & (np.abs(lat) >= 5) & (np.abs(lat) <= 18)
    high = observations & (top >= 4)
    old = np.asarray(index["trees"])
    before = _occupancy(xy, old)
    # On this corridor low bamboo and scrub can sit beneath trees, but a map
    # class alone cannot turn a clearing into a forest.
    labels = [
        m
        for m in scenery.mapped([], vc._read(zone)["features"])
        if m["properties"]["category"] == "vegetation_zone"
    ]
    _, layer = vc._vegetation(
        labels, origin, xy, np.ones(len(xy)), np.zeros(len(xy), bool)
    )
    valid = (
        inside & (support >= 0.90) & (height >= 5.62) & (height <= 13.26) & (top >= 5)
    )
    valid &= np.isin(layer, [1, 3]) & ~before
    guide = np.interp(arc, alignment["arc"], alignment["s"])
    for a, b, _ in doc["windows_guide_m"]:
        valid &= (guide + radius < a - 15) | (guide - radius > b + 15)
    z, _ = vc.verge_sites._surface(*terrain, xy)
    _, raw, buf = terrain_ir._read(prepared)
    v, f = terrain_ir._arrays(raw, buf, 1, terrain_ir.GRASS)
    collision, _ = vc.verge_sites._surface(vc.stage_preview.local(v, origin[2]), f, xy)
    road_z = np.interp(timed, path[:, 0], path[:, 3])
    valid &= _filter_displaced(xy, ground - origin[2], z, collision, road_z)
    peaks = _peak_exclusions(folder, prepared, origin, routes)
    gap = cKDTree(peaks).query(xy)[0]
    valid &= gap > 6.5
    # Actual gate edges, prepared objects, drainage, polygonal road, cable,
    # paved faces and every selected low clump remain in the exclusion set.
    rows = vc._read(prepared / "roadside-review.json")
    _, lines, *_ = vc._cables(stage, rows, features, origin, axis)
    ok, edge, _ = vc._clearance(
        grid,
        lines,
        features,
        origin,
        xy,
        radius,
        np.full(len(xy), 2),
        np.ones(len(xy), bool),
    )
    valid &= ok & vc._furniture(stage, origin, xy, radius)
    from integrations import visual_footprint

    clear, _ = visual_footprint.exclusion(stage, prepared, preview, index, xy, radius)
    valid &= clear
    gate = vc.stage_preview.local(
        [g[k] for g in stage["gates"] for k in ("crossing", "left", "right")], origin[2]
    )
    valid &= cKDTree(gate[:, :2]).query(xy)[0] + radius <= 44
    obstacles = sh.STRtree(
        list(marker_builder.obstacles(stage, vc._read(folder / "scenery.geojson")))
    )
    j, _ = obstacles.query(
        sh.points(xy * [1, -1]), predicate="dwithin", distance=radius + 0.25
    )
    valid[j] = False
    vertices, faces = vc.verge_sites._mesh(preview, index, "touge_apron")
    j, _ = sh.STRtree(sh.polygons(vertices[faces, :2])).query(
        sh.points(xy), predicate="dwithin", distance=radius + 4
    )
    valid[j] = False
    plants = np.asarray(native_plan["sites"])
    if native_plan.get("checks", {}).get("green_banks"):
        from integrations.visual_banks import canopy_clearances

        plants = canopy_clearances(native_plan, doc)
    _i, j = sh.STRtree(sh.points(xy)).query(
        sh.points(plants[:, :2]), predicate="dwithin", distance=plants[:, 3] + 0.25
    )
    valid[j] = False
    candidates = np.flatnonzero(valid)
    targets = vc._targets(None, doc["targets"], doc["frame"], {})
    clear = _visible(
        path,
        xy[candidates],
        z[candidates] + 10.21 * scale[candidates],
        radius[candidates],
        targets,
        origin,
    )
    valid[candidates[~clear]] = False
    selected = _select(xy, valid, support, height, gap, cap)
    _require(len(selected) > 0, "No supported canopy openings after exclusions")
    stems = []
    for j in selected:
        stems.append(
            {
                "position": [*xy[j].tolist(), float(z[j])],
                "scale": float(scale[j]),
                "timed_m": round(float(timed[j]), 3),
                "support_fraction": round(float(support[j]), 4),
                "support_height_m": round(float(height[j]), 3),
                "low_returns": bool(under[j]),
                "radius_m": float(crown[j]),
                "envelope_m": float(radius[j]),
                "pavement_margin_m": round(float(edge[j]), 4),
                "min_peak_distance_m": round(float(gap[j]), 4),
            }
        )
    after = before | _occupancy(
        xy,
        np.column_stack((xy[selected], z[selected], height[selected], crown[selected])),
    )
    stats = {
        "cells": int(observations.sum()),
        "tall": int(high.sum()),
        "understory": int((observations & under).sum()),
        "overlap_before": int((high & before).sum()),
        "overlap_after": int((high & after).sum()),
        "eligible": int(valid.sum()),
        "sightline_skips": int((~clear).sum()),
        "added": len(stems),
        "lod0_triangles": 1280 * len(stems),
    }
    native_plan["stand"] = {
        "method": "procedural_canopy_infill",
        "source_sha256": sha(cloud),
        "parent_sha256": data["plan_sha256"],
        "side": side,
        "timed_limits_m": list(span),
        "template": "acrmg_decor_silverbirch11",
        "stems": stems,
        "stats": stats,
    }
    return {"plan": native_plan, "plan_sha256": native.digest(native_plan)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("prepared", "folder", "preview", "proposals", "plant_plan"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--cloud", type=Path, required=True)
    parser.add_argument("--span", nargs=2, type=float, required=True)
    parser.add_argument("--side", choices=vc.SIDES, required=True)
    parser.add_argument("--cap", type=int, required=True)
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    parser.add_argument("--out", type=Path, required=True)
    args = vars(parser.parse_args())
    out = args.pop("out")
    result = generate(**args)
    out.parent.mkdir(exist_ok=True, parents=True)
    with out.open("x", encoding="utf8") as stream:
        json.dump(
            result, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
    print(result["plan_sha256"], result["plan"]["stand"]["stats"])
