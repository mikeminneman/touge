"""Add reviewed survey-supported tree groups beyond the near canopy pass.

Operate on a sealed control and a registered native plan. No survey edits.
Absolute E,N,H metres enter here. Output uses the plan's local ENU origin.
"""

import argparse
import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from touge import grove, scenery, survey, terrain_ir
from touge.acr import _require
from touge.preview import _rotation
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import marker_builder, visual_footprint, visual_planting
from integrations import verge_corridor as vc
from integrations import visual_native as native
from integrations import visual_woods as woods


def _cells(cfg, index, cap):
    xy = np.asarray(cfg["cells_en"], float)
    box = np.asarray(cfg["box"], float)
    _require(
        cfg["crs"] == "EPSG:6676"
        and cfg["project"] == index["project"]
        and cfg["frame"] == index["frame"]
        and box.shape == (4,)
        and np.isfinite(box).all()
        and (box == np.floor(box)).all()
        and np.all((box[2:] - box[:2] >= 20) & (box[2:] - box[:2] <= 512))
        and xy.ndim == 2
        and xy.shape[1] == 2
        and type(cap) is int
        and 0 < cap <= len(xy) <= 32
        and np.all(xy % 1 == 0.5)
        and np.all((xy >= box[:2]) & (xy < box[2:]))
        and set(cfg["sheets"]) == set(survey.tiles(sh.box(*box).buffer(6))),
        "Wrong fringe register, limits or survey sheets",
    )
    _require(not cKDTree(xy).query_pairs(6.5), "Crowded fringe roots")
    return xy[:cap]


def _measure(grid, en):
    offset, soil, distance, tops, seen = grid
    ij = np.floor(en).astype(int) - offset
    _require(
        np.all((ij >= 4) & (ij < np.array(soil.shape) - 4)),
        "Fringe cells outside common survey grid",
    )
    i = tuple(ij.T)
    cover = seen & (distance <= 4) & (tops >= 4)
    fraction = ndi.uniform_filter(cover.astype(float), 5, mode="constant")[i]
    _require(
        np.all(seen[i] & (distance[i] <= 2) & (tops[i] >= 5.7) & (fraction >= 0.95)),
        "Insufficient contiguous canopy support",
    )
    smooth = ndi.gaussian_filter(tops, 0.9)
    maxima = (smooth == ndi.maximum_filter(smooth, 7)) & (smooth >= 5)
    return soil[i], tops[i], fraction, maxima[i]


def _cone(path, target, centres, radii, half_heights):
    """Protect five degrees about the summit, including between guide rows.

    Enclose each path segment plus a 2.5 m lateral and 0.65 m vertical
    eye offset. A separating plane outside that expanded cone proves clearance.
    Missing a separating plane rejects a candidate conservatively.
    """
    _require(
        path.ndim == 2
        and len(path) >= 2
        and path.shape[1] == 4
        and np.isfinite(path).all()
        and np.all(np.diff(path[:, 0]) > 0),
        "Invalid guide for summit cone",
    )
    ends = path[:, 1:4]
    eye = (ends[1:] + ends[:-1]) * 0.5 + [0, 0, 1.32]
    half = np.abs(np.diff(ends, axis=0)) * 0.5
    horizontal = np.linalg.norm(half[:, :2], axis=1) + 2.5
    vertical = half[:, 2] + 0.65
    vec = target - eye
    d = np.linalg.norm(vec, axis=1)
    shift = np.hypot(horizontal, vertical)
    _require(np.all(d > 2 * shift), "Sightline target too close to guide")
    f = vec / d[:, None]
    beta = np.deg2rad(5) + np.arcsin(shift / d)
    c, s = np.cos(beta), np.sin(beta)
    for p, radius, h in zip(centres, radii, half_heights, strict=True):
        radial = radius + horizontal + 0.005
        height = h + vertical + 0.025
        a = p - eye
        ahead = (a * f).sum(1)
        perp = a - ahead[:, None] * f
        width = np.linalg.norm(perp, axis=1)
        bound = np.hypot(radial, height)
        close = (ahead >= -bound) & (width * c - ahead * s <= bound)
        if not close.any():
            continue
        n = perp[close] / np.maximum(1e-9, width[close, None])
        right = np.cross(n, f[close])
        clear = np.zeros(close.sum(), bool)
        for angle in np.arange(32) * np.pi / 16:
            axis = (n * np.cos(angle) + right * np.sin(angle)) * c[close, None] - f[
                close
            ] * s[close, None]
            limit = (
                np.linalg.norm(axis[:, :2], axis=1) * radial[close]
                + np.abs(axis[:, 2]) * height[close]
            )
            clear |= (axis * a[close]).sum(1) > limit
        _require(clear.all(), "Fringe inside protected summit cone")


def _park(report, forecast, xy, radius):
    """At this distance a gate buffer no longer proves park clearance.

    Recover the actual pad from the control's reported local extents and poses.
    Guard both the planned envelope and the builder's fitted one.
    """
    pad = report["service_park"]["placement"]
    p = report["placement"]
    obj = report["cell"]["visuals"]["objects"]["by_reference"]
    yaw, tx, ty, z, x0, x1, y0, y1 = obj["service_park_pad"]
    offset = [float(x) for x in pad["translation_m"].split(",")]
    _require(
        x0 < x1
        and y0 < y1
        and pad["blend_m"] >= 0
        and yaw == pad["yaw_deg"]
        and abs(z - pad["pad_z_m"]) < 0.01
        and np.allclose([tx, ty], offset[:2], atol=0.01, rtol=0),
        "Bad service park registration",
    )
    local = np.asarray(sh.box(x0, y0, x1, y1).exterior.coords)
    world = local @ _rotation(yaw) + [tx, ty]
    xz = (world - [p["tx"], p["tz"]]) @ _rotation(p["theta_deg"]) + [p["cx"], p["cz"]]
    actual = sh.Polygon(xz * [1, -1])
    planned = sh.Polygon(forecast)
    _require(
        planned.is_valid and planned.area > 0 and planned.covers(actual),
        "Fitted service park outside reviewed forecast",
    )
    clearance = sh.distance(planned.union(actual), sh.points(xy)) - radius
    _require(
        np.all(clearance > max(50, pad["blend_m"] + 10)),
        "Fringe inside service park blend",
    )
    return clearance


def _unoccupied(
    stage,
    prepared,
    folder,
    preview,
    index,
    plan,
    origin,
    features,
    axis,
    grid,
    xy,
    radius,
    prior,
    peaks,
):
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
    ok &= vc._furniture(stage, origin, xy, radius)
    safe, _ = visual_footprint.exclusion(stage, prepared, preview, index, xy, radius)
    _require((ok & safe).all(), "Fringe overlaps roadside or grove")
    obstacles = sh.STRtree(
        list(marker_builder.obstacles(stage, vc._read(folder / "scenery.geojson")))
    )
    j, _ = obstacles.query(
        sh.points(xy * [1, -1]), predicate="dwithin", distance=radius + 0.25
    )
    _require(not len(j), "Fringe overlaps marker")
    v, f = vc.verge_sites._mesh(preview, index, "touge_apron")
    j, _ = sh.STRtree(sh.polygons(v[f, :2])).query(
        sh.points(xy), predicate="dwithin", distance=radius + 4
    )
    _require(not len(j), "Fringe overhangs apron")
    plants = np.asarray(plan["sites"])
    j, _ = sh.STRtree(sh.points(xy)).query(
        sh.points(plants[:, :2]), predicate="dwithin", distance=plants[:, 3] + 0.25
    )
    _require(not len(j), "Fringe trunk through low cover")
    existing = np.vstack((peaks, [p["position"][:2] for p in prior]))
    gap = cKDTree(existing).query(xy)[0]
    _require(np.all(gap > 6.51), "Fringe interferes with earlier trees")
    return edge, gap


def generate(
    manifest, preview, survey_dir, parent, config, *, cap, routes=Path("routes")
):
    prepared, pins = visual_planting._control(manifest, preview, survey_dir)
    data = vc._read(parent)
    plan = native._read_plan(data, prepared)
    stand = plan["stand"]
    prior = stand["stems"]
    index = vc._read(preview / "index.json")
    _require(
        plan["preview_sha256"] == pins["index"]
        and plan["apron_sha256"] == sha(prepared / native.APRON)
        and plan["surface_sha256"] == sha(prepared / native.SURFACE)
        and "fringe" not in stand
        and stand["template"] == native.STAND_TEMPLATE
        and len(prior) == stand["stats"]["added"]
        and 0 < len(prior) <= 100 - cap,
        "Use the matching registered canopy control once",
    )
    source = sha(config)
    cfg = tomllib.loads(config.read_text(encoding="utf8"))
    en = _cells(cfg, index, cap)
    stage, hashes, _, features, path, axis, origin, grid, terrain = vc._inputs(
        prepared, survey_dir, preview
    )
    region, _ = vc._register_routes(stage, routes, hashes)
    zone = survey_dir.parent / region / "vegetation.geojson"
    route = routes / (stage["id"] + ".toml")
    edits = route.with_suffix(".overrides.json")
    files = {p.name: sha(p) for p in (route, zone, edits)}
    overrides = vc._read(edits)
    _require(
        all(f"lp/peak/{int(x)}/{int(y)}" not in overrides for x, y in np.floor(en)),
        "Fringe cells include manual scenery edits",
    )
    _require(
        stage["coordinates"]["origin"]["crs"] == cfg["crs"]
        and np.array_equal(plan["origin"], origin),
        "Fringe origin mismatch",
    )
    labels = [
        m
        for m in scenery.mapped([], vc._read(zone)["features"])
        if m["properties"]["category"] == "vegetation_zone"
    ]
    xy = en - origin[:2]
    _, layer = vc._vegetation(labels, origin, xy, np.ones(cap), np.zeros(cap, bool))
    _require(np.isin(layer, [1, 3]).all(), "Fringe outside mapped woody cover")
    soil, top, density, peak = _measure(grove.read_grid(cfg), en)
    z, _ = vc.verge_sites._surface(*terrain, xy)
    _, raw, buf = terrain_ir._read(prepared)
    v, f = terrain_ir._arrays(raw, buf, 1, terrain_ir.GRASS)
    collision, _ = vc.verge_sites._surface(vc.stage_preview.local(v, origin[2]), f, xy)
    delta = z + origin[2] - soil
    scale = np.floor(np.minimum(1.30, (top - delta) / 10.2) * 1e5) / 1e5
    _require(
        np.all(
            (np.abs(delta) < 0.25) & (np.abs(collision - z) < 0.15) & (scale >= 0.55)
        ),
        "Unseated fringe roots",
    )
    radius = np.hypot(2.71, 2.31) * scale + 0.02
    heights = 10.2 * scale
    limits = vc._read(manifest)
    report = vc._read(manifest.parent / limits["report"])
    _require(report["stage"] == index["project"], "Wrong fringe placement report")
    clearance = _park(
        report, vc._table(route)["stage"]["park_footprint_en_m"], xy, radius
    )
    peaks = woods._peak_exclusions(survey_dir, prepared, origin, routes)
    edge, gap = _unoccupied(
        stage,
        prepared,
        survey_dir,
        preview,
        index,
        plan,
        origin,
        features,
        axis,
        grid,
        xy,
        radius,
        prior,
        peaks,
    )
    stations = vc.verge_sites._station(path, xy)
    targets = vc._targets(None, plan["targets"], plan["frame"], {})
    _require(
        woods._visible(path, xy, z + 10.21 * scale, radius, targets, origin).all(),
        "Fringe covers a protected view",
    )
    for target in targets:
        _cone(
            path, target - origin, np.c_[xy, z - 0.1 + heights / 2], radius, heights / 2
        )
    for i in range(cap):
        prior.append(
            {
                "position": [*xy[i].tolist(), float(z[i])],
                "scale": float(scale[i]),
                "timed_m": round(float(stations[i]), 3),
                "support_fraction": round(float(density[i]), 4),
                "support_height_m": round(float(top[i]), 3),
                "local_maximum": bool(peak[i]),
                "radius_m": min(2.75, 0.30 * float(heights[i])),
                "envelope_m": float(radius[i]),
                "pavement_margin_m": round(float(edge[i]), 4),
                "min_peak_distance_m": round(float(gap[i]), 4),
            }
        )
    stand["fringe"] = {
        "method": "reviewed_procedural_fringe",
        "parent_sha256": data["plan_sha256"],
        "config_sha256": source,
        "files": files,
        "report_sha256": pins["report"],
        "sheets": cfg["sheets"],
        "added": cap,
        "maxima": int(peak.sum()),
        "min_park_m": float(clearance.min()),
        "max_root_delta_m": float(np.abs(delta).max()),
        "max_collision_delta_m": float(np.abs(collision - z).max()),
        "protected_deg": 5,
    }
    stand["stats"].update(added=len(prior), lod0_triangles=1280 * len(prior))
    _require(
        visual_planting._control(manifest, preview, survey_dir) == (prepared, pins)
        and sha(config) == source
        and all(files[p.name] == sha(p) for p in (route, zone, edits)),
        "Fringe inputs changed while planning",
    )
    result = {"plan": plan, "plan_sha256": native.digest(plan)}
    native._read_plan(result, prepared)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "preview", "survey_dir", "parent", "config"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cap", type=int, required=True)
    args = vars(parser.parse_args())
    out = args.pop("out")
    result = generate(**args)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf8") as stream:
        json.dump(
            result, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
    print(sha(out), result["plan"]["stand"]["fringe"])


if __name__ == "__main__":
    main()
