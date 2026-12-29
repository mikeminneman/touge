"""Opt-in non-solid path fence from registered mobile and airborne returns."""

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from touge import acr, project, survey, terrain_ir, width
from touge.acr import _require
from touge.terrain import perimeter

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

import itertools

from integrations import fixtures, marker_builder, roadside
from integrations import utility_spans as utility
from scripts.check_gutters import heights
from scripts.extract_mms import records

PREFIX = "touge_path_fence_"
MATERIAL = "render/touge_side_cable.dds"
UP = np.array([0.0, 1.0, 0.0])
POST = 0.057
LOWER = 0.038
UPPER = 0.0525
MODES = ("measured", "survey")


def _review(stage):
    name = stage["id"]
    _require(re.fullmatch(r"[\w-]+", name), "Invalid path fence stage")
    route = ROOT / "routes" / (name + ".path-fence.toml")
    cfg = tomllib.loads(route.read_text("utf-8"))
    _require(
        name == cfg["stage"]
        and re.fullmatch(r"[\w-]+", cfg["guide"])
        and project.sha(route.with_name(cfg["guide"] + ".geojson"))
        == cfg["guide_sha256"]
        and stage["coordinates"]["origin"]["crs"] == "EPSG:6676"
        and cfg["credit"].strip(),
        "Stale path fence guide",
    )
    return cfg, project.sha(route)


def _runs(cfg, mode):
    _require(mode in MODES, "Unknown path fence mode")
    measured = np.asarray(cfg["measured"], float)
    runs = [measured]
    if mode == "survey":
        south = np.asarray(cfg["south"], float)
        join = np.asarray(cfg["join"], float)
        lo, hi = cfg["break_m"]
        _require(
            south[-1, 0] + POST < lo < hi < join[0, 0] - POST
            and np.allclose(
                np.vstack([south, join])[:, 4] - np.vstack([south, join])[:, 5],
                0.43,
                rtol=0,
                atol=0.001,
            ),
            "Path fence crosses unverified break or inferred level changed",
        )
        runs = [south, np.vstack([join, measured])]
    for run in runs:
        _require(
            run.ndim == 2
            and run.shape[1] == 6
            and len(run) >= 2
            and np.isfinite(run).all(),
            "Invalid path fence knots",
        )
        length = np.linalg.norm(np.diff(run[:, 1:3], axis=0), axis=1)
        pitch = np.diff(run[:, 0])
        upper, lower = (run[:, 4:] - run[:, 3:4]).T
        _require(
            np.all((1.20 < pitch) & (pitch < 1.40))
            and np.max(abs(length - pitch)) < 0.05
            and np.all((0.65 < upper) & (upper < 1.1))
            and np.all((0.20 < lower) & (lower < 0.70))
            and np.all(abs(upper - lower - 0.43) < 0.045)
            and np.max(abs(np.diff(run[:, 4:], axis=0))) < 0.13,
            "Invalid path fence pitch or level",
        )
    multi = sh.MultiLineString([r[:, 1:3] for r in runs])
    _require(
        multi.is_simple
        and (len(runs) == 1 or multi.geoms[0].distance(multi.geoms[1]) > 1),
        "Crossed path fence or lost opening",
    )
    return runs


def _mobile(cfg, xy, archive):
    tile = cfg["mms_tile"]
    _require(re.fullmatch(r"\d\d[A-Z]{2}\d{4}", tile), "Invalid path fence MMS tile")
    if archive is None:
        archive = (
            ROOT
            / "data/raw/2019/MMS/Ground"
            / tile[:2]
            / tile[2:4]
            / tile[4:6]
            / (tile + ".zip")
        )
    _require(project.sha(archive) == cfg["mms_sha256"], "Stale path fence MMS")
    points = []
    for h, batch in records(archive, archive.stat().st_size, False):
        mask = (batch["point_source_id"] == cfg["mms_strip"]) & (
            batch["gps_time"] < cfg["before_gps_s"]
        )
        xyz = np.column_stack([batch[k][mask] for k in "XYZ"]) * h.scales + h.offsets
        use = np.all(
            (xyz[:, :2] >= xy.min(0) - 1) & (xyz[:, :2] <= xy.max(0) + 1), axis=1
        )
        if np.any(use):
            points.append(xyz[use])
    _require(points, "Empty path fence MMS")
    return np.vstack(points)


def _axis(a, b, xyz):
    delta = b[1:3] - a[1:3]
    span = np.linalg.norm(delta)
    vec = delta / span
    xy = xyz[:, :2] - a[1:3]
    return span, xy @ vec, xy @ (vec[::-1] * [1, -1])


def _support(air, mobile, measured, inferred, strips):
    """Test primary-sweep radii in each bay and post independently."""
    poles = []
    upper = []
    lower = []
    aerial = []
    for p in measured:
        radius = np.linalg.norm(mobile[:, :2] - p[1:3], axis=1)
        level = mobile[:, 2] - p[4]
        poles.append(
            int(
                np.sum((abs(radius - POST) < 0.016) & (level > -0.30) & (level < -0.13))
            )
        )
    for a, b in itertools.pairwise(measured):
        span, x, t = _axis(a, b, mobile)
        mask = (x > 0.16) & (x < span - 0.16)
        for row, radius, hits in [(4, UPPER, upper), (5, LOWER, lower)]:
            level = a[row] + x / span * (b[row] - a[row])
            error = np.hypot(t, mobile[:, 2] - level) - radius
            hits.append(int(np.sum(mask & (abs(error) < 0.018))))
    hits = air[(air[:, 3] == 1) & np.isin(air[:, 4], strips)]
    low = []
    supports = []
    for run in inferred:
        for a, b in itertools.pairwise(run):
            span, x, t = _axis(a, b, hits)
            basis = (x >= 0) & (x < span) & (abs(t) < 0.20)
            delta = hits[:, 2] - (a[4] + x / span * (b[4] - a[4]))
            active = basis & (abs(delta) < 0.13)
            aerial.append(int(active.sum()))
            low.append(int((basis & (abs(delta + 0.43) < 0.08)).sum()))
            supports.append(len(np.unique(hits[active, 4])))
    return {
        "posts": poles,
        "upper": upper,
        "lower": lower,
        "air_upper": aerial,
        "air_lower": low,
        "air_strips": supports,
    }


def _evidence(cfg, runs, air, mobile):
    measured = np.asarray(cfg["measured"], float)
    extra = [runs[0], runs[1][: 1 - len(measured)]] if len(runs) > 1 else []
    hits = _support(air, mobile, measured, extra, cfg["lp_strips"])
    _require(
        min(hits["posts"]) >= 40
        and min(hits["upper"]) >= 200
        and min(hits["lower"]) >= 100
        and min(hits["air_upper"], default=5) >= 5
        and min(hits["air_strips"], default=2) >= 2
        and hits == _expected(cfg, len(runs) > 1),
        "Path fence source counts changed or insufficient support",
    )
    # Refit the recorded ground estimate locally, with no vertical scene correction.
    ground = air[air[:, 3] == 2, :3]
    xy = np.vstack(runs)
    dist, idx = cKDTree(ground[:, :2]).query(xy[:, 1:3], k=12)
    _require(dist.max() < 0.85, "Missing path fence ground")
    relative = ground[idx, :2] - xy[:, None, 1:3]
    fit = np.concatenate((relative, np.ones_like(relative[:, :, :1])), axis=2)
    weights = fit.transpose(0, 2, 1) / (dist[:, None, :] ** 2 + 0.025)
    z = np.linalg.solve(weights @ fit + np.eye(3) * 1e-8, weights @ ground[idx, 2:])[
        :, 2, 0
    ]
    _require(np.max(abs(z - xy[:, 3])) < 0.01, "Path fence ground changed")
    return hits


def _expected(cfg, extended):
    return {
        k: v if extended or not k.startswith("air_") else []
        for k, v in cfg["support"].items()
    }


def _register(cfg, runs, mms_archive):
    xy = np.vstack(runs)[:, 1:3]
    # Include both sides of a sheet boundary when fitting local ground.
    air = np.vstack(
        [
            utility.cloud(
                tile,
                np.vstack([np.asarray(cfg["south"]), np.asarray(cfg["measured"])])[
                    :, 1:3
                ],
            )
            for tile in cfg["lp_tiles"]
        ]
    )
    mobile = _mobile(cfg, xy, mms_archive)
    return _evidence(cfg, runs, air, mobile)


def _local(runs, origin):
    shift = [origin["easting"], origin["northing"], 0]
    return [
        tuple(acr._ir(run[:, [1, 2, k]] - shift, 0) for k in (3, 4, 5)) for run in runs
    ]


def generate(local):
    """Extrude each tube to the joint centre. Do not extend beyond terminal posts."""
    selected = {}

    def draw(label, a, b, radius):
        name = PREFIX + label
        trim = (b - a) * (0.035 / np.linalg.norm(b - a))
        _, rim, delta, repeat = fixtures.tube(a + trim, b - trim, radius)
        selected[name] = roadside._strip(name, "cable", rim, delta, repeat)

    for j, (roots, upper, lower) in enumerate(local):
        # Number from the measured terminal back for stable IDs in both modes.
        index = len(local) - 1 - j
        for i in range(len(roots)):
            key = f"{index}_{len(roots) - i - 1:04d}_"
            draw(key + "post", roots[i] - 0.36 * UP, upper[i] + 0.055 * UP, POST)
            if i:
                draw(key + "upper", upper[i - 1], upper[i], UPPER)
                draw(key + "lower", lower[i - 1], lower[i], LOWER)
    count = sum(4 * (len(t["acr_strip"]["line"]) - 1) for t, _ in selected.values())
    return selected, {"cable": count}


def selection(obj):
    out = {}
    for i in obj["instances"]:
        key = i["template"]
        if key.startswith(PREFIX):
            _require(
                key == i["id"] and key not in out and key in obj["templates"],
                "Dangling or duplicate path fence",
            )
            out[key] = (obj["templates"][key], i)
    _require(
        out.keys() == {k for k in obj["templates"] if k.startswith(PREFIX)},
        "Unused path fence",
    )
    return out


def _shape(local):
    return sh.MultiLineString([roots[:, [0, 2]] for roots, _, _ in local])


def _contacts(local, land, faces, *, collision=False):
    """Probe all rims and the lower member at approximately 10 cm spacing."""
    roots = np.vstack([r for r, _, _ in local])
    theta = np.arange(8) * np.pi / 4
    rim = np.vstack([[0.0, 0.0], POST * np.c_[np.cos(theta), np.sin(theta)]])
    probe = (roots[:, None, [0, 2]] + rim).reshape(-1, 2)
    lower = np.vstack(
        [np.linspace(p[:-1], p[1:], 15).reshape(-1, 3) for _, _, p in local]
    )
    points = np.vstack([probe, lower[:, [0, 2]]])
    near = np.all(
        (land[:, [0, 2]] >= points.min(0) - 15)
        & (land[:, [0, 2]] <= points.max(0) + 15),
        axis=1,
    )
    z = heights(points, land, faces[near[faces].any(axis=1)])
    error = z[: len(probe)].reshape(len(roots), -1) - roots[:, 1:2]
    margin = lower[:, 1] - z[len(probe) :] - LOWER
    # Collision has a sharper notch at two northern posts. Preserve the original
    # axis heights and flag this discrepancy even when the buried feet reach it.
    _require(
        np.isfinite(z).all()
        and error.min() > (-0.32 if collision else -0.16)
        and error.max() < 0.16
        and margin.min() > 0.10,
        "Missing or displaced path fence terrain",
    )
    return {
        "max_abs_ground_error_m": round(float(np.max(abs(error))), 4),
        "min_lower_clearance_m": round(float(margin.min()), 4),
        "outside_display_tolerance": np.flatnonzero(
            np.max(abs(error), axis=1) >= 0.16
        ).tolist(),
    }


def _furniture(obj):
    return {
        k: v
        for k, v in utility._selection(obj, utility=False).items()
        if not k.startswith(PREFIX)
    }


def _clearance(stage, local):
    """Conservative full plan gap, including both rails between adjacent supports."""
    obj = stage["objects"]
    path = _shape(local)
    other = {**_furniture(obj), **utility._selection(obj)}
    boxes = np.vstack(list(utility._quads(other)))
    polys = sh.convex_hull(sh.multipoints(boxes[:, :, [0, 2]]))
    gap = sh.distance(path, polys).min() - POST
    _require(gap > 0.20, "Path fence conflicts with furniture or utility")
    stems = [
        i["transform"]["position"]
        for i in obj["instances"]
        if "acr_strip" not in obj["templates"][i["template"]]
    ]
    stem = None
    if stems:
        stem = sh.distance(path, sh.points(np.asarray(stems)[:, [0, 2]])).min() - POST
        _require(stem > 1.0, "Path fence conflicts with stem")
    gates = np.array([p for _, _, p in marker_builder.gate_points(stage)])[:, [0, 2]]
    reserve = (
        sh.distance(path, sh.points(gates)).min() - POST - marker_builder.RADIUS - 0.75
    )
    _require(reserve > 0.25, "Path fence conflicts with gate")
    return {
        "furniture_m": round(float(gap), 4),
        "stem_m": None if stem is None else round(float(stem), 4),
        "gate_reserve_m": round(float(reserve), 4),
    }


def _pavement(grid, local):
    road = sh.Polygon(perimeter(grid)[:, [0, 2]])
    gap = road.distance(_shape(local)) - POST
    _require(road.is_valid and gap > 1, "Path fence inside road reserve")
    return round(gap, 4)


def _summary(cfg, mode, runs):
    measured = len(cfg["measured"])
    return {
        "mode": mode,
        "measured_posts": measured,
        "inferred_posts": sum(map(len, runs)) - measured,
        "measured_bays": measured - 1,
        "inferred_bays": sum(len(r) - 1 for r in runs) - (measured - 1),
        "unverified_interval_m": cfg["break_m"],
        "runs_m": [[float(r[0, 0]), float(r[-1, 0])] for r in runs],
        "source": cfg["credit"],
        "mms_sha256": cfg["mms_sha256"],
        "lp_tiles": cfg["lp_tiles"],
    }


def add_path_fence(
    stage_dir: Path, folder: Path, mode: str, *, mms_archive: Path | None = None
):
    """Explicit call only, after cable chord fitting and before utilities and planting."""
    stage, doc, data = terrain_ir._read(stage_dir)
    cfg, source = _review(stage)
    meta = stage["validation"]
    obj = stage["objects"]
    ref = stage["coordinates"]["origin"]
    runs = _runs(cfg, mode)
    local = _local(runs, ref)
    _require(
        stage["id"] == folder.name
        and not {"path_fence", "utility", "native_cover", "native_canopy"}.intersection(
            meta
        )
        and not selection(obj)
        and "cable" in meta["roadside"]["triangles"],
        "Wrong, late or repeated path fence stage",
    )
    road, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    land, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    with np.load(folder / "mesh.npz") as mesh, np.load(folder / "road.npz") as guide:
        _require(
            width.frame_id(guide) == cfg["frame"]
            and np.allclose(
                [ref["easting"], ref["northing"]], mesh["origin"][:2], rtol=0, atol=1e-6
            )
            and np.array_equal(
                road[:count], acr._ir(mesh["vertices"], mesh["origin"][2]).astype("<f4")
            )
            and acr._position_digest(road[:count]) == meta["position_sha256"]
            and acr._position_digest(land) == meta["terrain"]["position_sha256"]
            and project.sha(folder / "scenery.geojson")
            == meta["roadside"]["scenery_sha256"],
            "Stale path fence registration",
        )
    strips, counts = generate(local)
    _require(
        strips.keys().isdisjoint(i["id"] for i in obj["instances"]),
        "Repeated path fence ID",
    )
    result = {
        "enabled": True,
        "collision": False,
        **_summary(cfg, mode, runs),
        "source_sha256": source,
        "collision_sha256": project.sha(stage_dir / "collision.glb"),
        "scenery_sha256": meta["roadside"]["scenery_sha256"],
        "furniture_sha256": utility._digest(_furniture(obj)),
        "material_sha256": project.sha(stage_dir / MATERIAL),
        "strip_sha256": utility._digest(strips),
        "strips": len(strips),
        "triangles": counts,
        "ground": _contacts(local, land, faces, collision=True),
        "road_gap_m": _pavement(road[:count].reshape(-1, meta["columns"], 3), local),
        "clearance": _clearance(stage, local),
        "support": _register(cfg, runs, mms_archive),
    }
    for key, (template, instance) in strips.items():
        obj["templates"][key] = template
        obj["instances"].append(instance)
    for field in ("instances_total", "instances_in_corridor"):
        obj[field] += len(strips)
    if cfg["credit"] not in stage["sources"]["attribution"]:
        stage["sources"]["attribution"].append(cfg["credit"])
    meta["path_fence"] = result
    survey.write_json(stage_dir / "stage.json", stage)
    return result


def _registered(stage):
    """Replay every strip from the route review, including inferred status and breaks."""
    receipt = stage["validation"].get("path_fence")
    obj = stage.get("objects") or {"templates": {}, "instances": []}
    strips = selection(obj)
    if receipt is None:
        _require(not strips, "Unregistered path fence")
        return None
    cfg, stamp = _review(stage)
    mode = receipt["mode"]
    runs = _runs(cfg, mode)
    local = _local(runs, stage["coordinates"]["origin"])
    expected, counts = generate(local)
    _require(
        receipt["enabled"] is True
        and receipt["collision"] is False
        and receipt["source_sha256"] == stamp
        and cfg["credit"] in stage["sources"]["attribution"]
        and all(receipt[k] == v for k, v in _summary(cfg, mode, runs).items())
        and receipt["support"] == _expected(cfg, mode == "survey")
        and receipt["scenery_sha256"]
        == stage["validation"]["roadside"]["scenery_sha256"]
        and receipt["furniture_sha256"] == utility._digest(_furniture(obj))
        and receipt["strip_sha256"]
        == utility._digest(strips)
        == utility._digest(expected)
        and receipt["strips"] == len(strips)
        and receipt["triangles"] == counts,
        "Path fence registration, geometry or source changed",
    )
    return strips, local


def verify_path_fence(stage, report, markers=None):
    replay = _registered(stage)
    if replay is None:
        return {"enabled": False}
    strips, local = replay
    meta = stage["validation"]
    receipt = meta["path_fence"]
    visuals = report["cell"]["visuals"]
    objects = visuals["objects"]
    # The builder pools by texture, independently of the source object family.
    count = sum(
        meta.get(k, {}).get("triangles", {}).get("cable", 0)
        for k in ("roadside", "path_fence", "utility")
    )
    _require(
        stage["id"] == report["stage"]
        and all(objects["templates"].get(k) == "strip" for k in strips)
        and objects.get("strip:" + MATERIAL)
        == f"{count} triangles, {MATERIAL} through a MIC",
        "Lost path fence or miscounted pooled cable",
    )
    gap = None
    if markers is not None:
        posts = markers["posts"]
        _require(
            len(posts) == markers["count"] == visuals["edge_posts"]
            and markers["width_m"]
            == visuals["touge_post_width_m"]
            == marker_builder.WIDTH
            and all(i["edge"] == stage["gates"][i["gate"]][i["side"]] for i in posts),
            "Path fence marker inventory changed",
        )
        centers = sh.points(np.array([i["position"] for i in posts])[:, [0, 2]])
        distance = (
            sh.distance(_shape(local), centers).min() - POST - marker_builder.RADIUS
        )
        _require(distance > 0.25, "Path fence conflicts with marker")
        gap = round(float(distance), 4)
    else:
        _require("touge_post_width_m" not in visuals, "Missing path fence marker plan")
    roots = np.vstack([r for r, _, _ in local])
    return {
        **receipt,
        "marker_gap_m": gap,
        "final_clearance": _clearance(stage, local),
        **utility._replay(stage, report, strips, roots),
    }


def _display(prepared, local):
    from integrations import approach_paint, apron, gutter_builder

    render = prepared / "render"
    if (render / approach_paint.SURFACE).is_file():
        v, f, *masks = approach_paint.read_surface(prepared)
    elif (render / gutter_builder.SURFACE).is_file():
        v, f, *masks = gutter_builder.read_surface(prepared)
    elif (render / apron.SURFACE).is_file():
        v, f, *masks = apron.read_surface(prepared)
    else:
        v, f = terrain_ir._arrays(
            *apron.glb(render / "touge_surface.glb"), 1, terrain_ir.GRASS
        )
        masks = []
    result = _contacts(local, v, f)
    if masks:
        polys = sh.polygons(v[f[np.concatenate(masks)]][:, :, [0, 2]])
        gap = sh.distance(_shape(local), polys).min() - POST
        _require(gap > 1, "Path fence over apron, gutter or paint")
        result["apron_gap_m"] = round(float(gap), 4)
    return result


def check_files(prepared: Path, report: Path, markers: Path | None = None):
    stage = json.loads((prepared / "stage.json").read_bytes())
    if "path_fence" not in stage["validation"]:
        return verify_path_fence(stage, {})
    data = json.loads(report.read_bytes())
    plan = None
    if "touge_post_width_m" in data["cell"]["visuals"]:
        path = markers or report.parents[2] / "touge-markers.json"
        plan = json.loads(path.read_bytes())
        _require(
            plan["stage_sha256"] == project.sha(prepared / "stage.json"),
            "Stale path fence markers",
        )
    result = verify_path_fence(stage, data, plan)
    _require(
        result["collision_sha256"] == project.sha(prepared / "collision.glb")
        and result["material_sha256"] == project.sha(prepared / MATERIAL),
        "Stale path fence ground or material",
    )
    cfg, _ = _review(stage)
    local = _local(_runs(cfg, result["mode"]), stage["coordinates"]["origin"])
    result["display"] = _display(prepared, local)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--markers", type=Path)
    print(json.dumps(check_files(**vars(parser.parse_args())), indent=2))
