"""Late visual transfer for reviewed centre markings with optional fork gaps."""

import argparse
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from touge import acr, paint_ir, project, road, survey, terrain_ir
from touge.acr import _require

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import apron, dash_evidence, fork_paint

LAYER = "touge_center_dashes"
WARNING = "Visual only. Measured interruptions snap inward to existing mesh rows. All review flags remain. Same-survey holdout is not independent mobile evidence."


def select(points, paint, grid, stations, offset, row_station, limits):
    """Retain the full width of interrupted paint and the original row caps."""
    lo, hi = max(limits[::2]), min(limits[1::2])
    rows = np.flatnonzero((row_station >= lo + 0.005) & (row_station <= hi - 0.005))
    _require(len(rows) >= 2 and np.all(np.diff(rows) == 1), "No complete dash rows")
    inside = (stations >= lo) & (stations <= hi) & (abs(offset) < 0.16)
    use = inside[paint].all(1)
    candidates = paint[use]

    def ahead(k):
        a, b = grid[k, [0, -1]]
        n = (b - a) / np.linalg.norm(b - a)
        return (points[candidates] - a) @ (n[::-1] * [1, -1])

    # Classify float32 vertices within 0.6 mm of an original cross section
    # as lying on that row. All selected points must still satisfy both windows.
    take = (ahead(rows[0]) >= -0.0006).all(1) & (ahead(rows[-1]) <= 0.0006).all(1)
    ids = np.flatnonzero(use)[take]
    _require(len(ids) > 0, "Empty centre gap")
    faces = paint[ids]
    region = sh.coverage_union_all(sh.polygons(points[faces]))
    _require(
        region.geom_type == "Polygon" and not region.interiors and region.is_valid,
        "Incomplete or branched centre gap",
    )
    use[:] = False
    use[ids] = True
    join = fork_paint._edges(faces) & fork_paint._edges(paint[~use])
    # A missing outer triangle can leave a notch in a valid polygon without a
    # hole. Only the two end caps may cross into the middle of the stripe.
    pairs = np.column_stack((faces.ravel(), np.roll(faces, -1, axis=1).ravel()))
    edge, counts = np.unique(np.sort(pairs, axis=1), axis=0, return_counts=True)
    for a, b in edge[counts == 1]:
        if (a, b) not in join:
            _require(
                offset[a] * offset[b] > 0
                and min(abs(offset[a]), abs(offset[b])) >= 0.08,
                "Notch in centre stripe",
            )
    ends = stations[faces]
    start, end = float(ends.min()), float(ends.max())
    _require(
        2.25 <= end - start
        and max(start - lo, hi - end) <= 1.25
        and 0.18 <= region.area / (end - start) <= 0.22,
        "Incomplete dash coverage",
    )
    cap = np.zeros(2)
    for a, b in sorted(join):
        dist = np.max(abs(stations[[a, b], None] - [start, end]), axis=0)
        _require(dist.min() <= 0.03, "Partial or wandering dash cap")
        cap[dist.argmin()] += np.linalg.norm(points[b] - points[a])
    _require(np.all(abs(cap - 0.2) < 0.01), "Missing transverse centre edge")
    return ids, {
        "caps_m": [start, end],
        "widths_m": cap.tolist(),
        "area_m2": region.area,
    }


def _load(stage_dir, include_fork):
    stage_path = stage_dir / "stage.json"
    stage = json.loads(stage_path.read_bytes())
    name = stage["id"]
    _require(re.fullmatch("[a-zA-Z0-9_-]+", name), "Invalid dash stage")
    settings = apron.ROOT / "routes" / (name + ".center-dashes.toml")
    _require(settings.is_file(), "Missing dash review")
    config = tomllib.loads(settings.read_text(encoding="utf8"))
    ref = stage["coordinates"]["origin"]
    materials = {q["code"]: q["acr_physical_material"] for q in stage["surfaces"]}
    _require(
        name == config["stage"]
        and stage["direction"] == "forwards"
        and ref["crs"] == "EPSG:6676"
        and materials[acr.CODE] == materials[paint_ir.PAINT] == "PM_SurfaceTarmacSmooth"
        and {s["code"] for s in stage["surface_segments"]} == {acr.CODE}
        and len(config["gap"]) >= 3
        and np.all(abs(np.diff([g["limits_m"][0] for g in config["gap"]]) - 10) <= 1),
        "Unsupported stage or interrupted dash sequence",
    )
    render = stage_dir / "render"
    compact = json.loads((render / "touge_surface.json").read_bytes())
    paving = json.loads((render / "touge_apron.json").read_bytes())
    path, layer = fork_paint._surface(stage_dir)
    digest = project.sha(stage_path)
    collision = project.sha(stage_dir / "collision.glb")
    _require(
        digest == paving["stage_sha256"]
        and collision == paving["collision_sha256"] == compact["collision_sha256"]
        and paving["refined_sha256"] == project.sha(render / apron.SURFACE)
        and paving["surface_sha256"]
        == project.sha(render / "touge_surface.glb")
        == compact["visual_sha256"]
        and compact["open_interior_edges"] == compact["max_shared_gap_m"] == 0,
        "Stale dash surface",
    )
    doc, data = apron.glb(path)
    v, asphalt = terrain_ir._arrays(doc, data, 0, acr.CODE)
    pv, paint = terrain_ir._arrays(doc, data, 2, paint_ir.PAINT)
    _require(
        np.array_equal(v, pv)
        and len(asphalt) == compact["road_triangles"]
        and len(paint) == compact["paint_triangles"],
        "Misregistered dash primitive",
    )
    fork = fork_paint.check(stage_dir) if include_fork else None
    _require(
        bool(fork) == (render / (fork_paint.LAYER + ".json")).exists(),
        "Stale or missing fork option",
    )
    info = {
        "stage": name,
        "stage_sha256": digest,
        "settings_sha256": project.sha(settings),
        "layer": layer,
        "surface_sha256": project.sha(path),
        "collision_sha256": collision,
        "collision_changed": False,
        "input_paint": len(paint),
        "fork_sha256": fork["sha256"] if fork else None,
        "fork_triangles": fork["triangles"] if fork else 0,
        "warning": WARNING,
        "credit": config["credit"],
    }
    shape = compact["road"]["retained_rows"], stage["validation"]["columns"]
    return (
        info,
        config,
        np.array([ref["easting"], ref["northing"]]),
        shape,
        (v, asphalt, paint),
        fork,
    )


def compute_masks(v, paint, shape, origin, fit, profile, config):
    points = v[:, [0, 2]] * [1, -1] + origin
    grid = points[: np.prod(shape)].reshape(*shape, 2)
    i, ds, offset = road.project(fit["xy"], points)
    s = fit["s"][i] + ds
    row_s = s[: np.prod(shape)].reshape(shape)[:, shape[1] // 2]
    a, b = config["range_m"]
    local = np.flatnonzero(((s > a) & (s < b) & (abs(offset) < 0.5))[paint].all(1))
    records = []
    for gap in config["gap"]:
        limits = gap["limits_m"]
        evidence = dash_evidence.measure(profile, limits)
        idx, entry = select(points, paint[local], grid, s, offset, row_s, limits)
        ids = local[idx]
        trace = (fit["s"] >= min(limits)) & (fit["s"] <= max(limits))
        records.append(
            {
                **entry,
                "faces": ids.tolist(),
                "evidence": evidence,
                "limits_m": limits,
                "flagged_samples": int(fit["flags"][trace].sum()),
            }
        )
    return records


def _mask(records, config, arrays, shape, fork):
    v, r, p = arrays
    _require(len(records) == len(config["gap"]), "Missing reviewed dashes")
    all_ids = list(fork["faces"]) if fork else []
    for record, gap in zip(records, config["gap"], strict=True):
        ids = record["faces"]
        dash_evidence.validate(record["evidence"])
        start, end = record["caps_m"]
        limits = record["limits_m"]
        _require(
            record["limits_m"] == gap["limits_m"]
            and max(limits[::2]) <= start < end <= min(limits[1::2])
            and end - start >= 2.25
            and 0.18 <= record["area_m2"] / (end - start) <= 0.22
            and len(record["widths_m"]) == 2
            and all(abs(w - 0.20) < 0.01 for w in record["widths_m"])
            and record["flagged_samples"] >= 0
            and 0 < len(ids) == gap["triangles"]
            and np.all(np.diff(ids) > 0)
            and 0 <= ids[0] <= ids[-1] < len(p)
            and hashlib.sha256(v[p[ids]].tobytes()).hexdigest()
            == gap["positions_sha256"],
            "Dash triangles changed since review",
        )
        all_ids.extend(ids)
    all_ids.sort()
    a, w = fork_paint.partition(r, p, all_ids)
    paired = paint_ir.verify_edges(np.vstack([a, w]), shape)
    return {
        "faces": all_ids,
        "triangles": len(all_ids),
        "dash_triangles": sum(len(q["faces"]) for q in records),
        "dash_area_m2": sum(q["area_m2"] for q in records),
        "dash_length_m": sum(q["caps_m"][1] - q["caps_m"][0] for q in records),
        "paired_edges": paired,
        "open_interior_edges": 0,
        "windows": records,
    }


def prepare(stage_dir, folder, *, include_fork=False):
    info, config, origin, shape, arrays, fork = _load(stage_dir, include_fork)
    _require(folder.name == info["stage"], "Wrong dash project")
    fit, profile = dash_evidence.profiles(folder, config, origin)
    records = compute_masks(arrays[0], arrays[2], shape, origin, fit, profile, config)
    info.update(_mask(records, config, arrays, shape, fork))
    target = stage_dir / "render" / (LAYER + ".json")
    with TemporaryDirectory(dir=target.parent) as tmp:
        out = Path(tmp) / target.name
        survey.write_json(out, info)
        out.replace(target)
    return {**info, "sha256": project.sha(target)}


def check(stage_dir, include_fork):
    target = stage_dir / "render" / (LAYER + ".json")
    saved = json.loads(target.read_bytes())
    info, config, _, shape, arrays, fork = _load(stage_dir, include_fork)
    info.update(_mask(saved["windows"], config, arrays, shape, fork))
    _require(info == saved, "Stale centre-dash register")
    return {**info, "sha256": project.sha(target)}, arrays


def read_surface(stage_dir, vertices, asphalt, paint):
    include_fork = (stage_dir / "render" / (fork_paint.LAYER + ".json")).exists()
    info, arrays = check(stage_dir, include_fork)
    _require(
        all(
            np.array_equal(a, b)
            for a, b in zip(arrays, (vertices, asphalt, paint), strict=True)
        ),
        "Wrong centre-dash preview geometry",
    )
    return fork_paint.partition(asphalt, paint, info["faces"])


def patch(path, info):
    """Use one guarded late transfer even when fork and centre masks coexist."""
    fork_paint.patch(path, info)
    text = path.read_text(encoding="utf8")
    _require(text.count(fork_paint.LAYER) == 2, "Ambiguous dash adapter hook")
    path.write_text(text.replace(fork_paint.LAYER, LAYER), encoding="utf8")


def verify(stage_dir, report, *, include_fork=False):
    info, _ = check(stage_dir, include_fork)
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    baked = report["baked"]["dr2_triangles_per_material"]
    visual = report["cell"]["visuals"]
    result = visual.get(LAYER, {})
    road_count = re.search(r"([0-9]+) triangles", visual["road"])
    slots = visual["sections"]
    _require(
        report["stage"] == info["stage"]
        and fork_paint.LAYER not in visual
        and all(baked[r["code"]] == r["triangles"] for r in stage["surfaces"])
        and visual.get(info["layer"] + "_surface_sha256") == info["surface_sha256"]
        and result.get("sha256") == info["sha256"]
        and result["collision_changed"] is False
        and result["input_paint"] == info["input_paint"]
        and result["checked_corners"] == 3 * info["input_paint"]
        and result["input_paint"] - result["output_paint"]
        == result["triangles"]
        == info["triangles"]
        > 0
        and result["output_road"] - result["input_road"] == result["triangles"]
        and 0 <= result["planar_fallbacks"] <= result["triangles"]
        and road_count
        and int(road_count[1]) == result["output_road"]
        and slots.count("terrain:lining_paint") == 1
        and len(slots) == len(visual["materials"])
        and visual["materials"][slots.index("terrain:lining_paint")]
        == "MI_lining_paint",
        "Missing or inconsistent centre-dash transfer",
    )
    return {
        **result,
        **{
            k: info[k]
            for k in (
                "dash_triangles",
                "dash_length_m",
                "dash_area_m2",
                "fork_triangles",
                "warning",
            )
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--with-fork", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            verify(
                args.prepared,
                json.loads(args.report.read_bytes()),
                include_fork=args.with_fork,
            ),
            indent=2,
        )
    )
