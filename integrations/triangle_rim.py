"""Reviewed line and measured flat margin of a small raised verge at a junction."""

from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from integrations import (
    apron,
    apron_review,
    landing_mobile,
    slip_road,
)
from integrations import branch_apron as branch
from touge import aprons, project, survey, terrain_ir
from touge.acr import _require

WARNING = (
    "Display-only triangle rim. The first part of the oblique stroke remains "
    "unpainted by a held mobile disagreement. The worn width and endpoints are "
    "estimates. Preserve the grass centre and through-road fog line."
)


def _outline(cfg):
    (mark,) = cfg["mark"]
    ((ring,),) = mark["outline_uv"]
    line = sh.LineString(mark["centre_uv"])
    mask = sh.Polygon(ring)
    cells, white = mark["mobile_cells"]
    photos, bright = mark["ortho_cells"]
    flights = mark["flights_bright"]
    _require(
        mark["kind"] == "triangle"
        and mark["confidence"] == "medium"
        and mark["station_m"] == cfg["station_m"]
        and len(flights) == 3
        and min(flights) >= 3
        and 20 <= sum(flights) == mark["lp_bright"] <= mark["lp_ground"]
        and cells >= 500
        and 0.6 * cells <= white <= cells
        and photos >= 500
        and 0.35 * photos <= bright <= photos
        and line.is_simple
        and not line.has_z
        and 5 < line.length < 20
        and mask.is_valid
        and not mask.has_z
        and 0 < mask.area < 4
        and 0.1 <= mark["width_m"] <= 0.18
        and mask.equals_exact(
            line.buffer(mark["width_m"] / 2, cap_style="flat", join_style="mitre"), 1e-9
        )
        and 0.05 < cfg["margin"]["padding_m"] <= 0.1,
        "Invalid or unsupported triangle rim",
    )
    return mask


def _registered(stage, folder=None):
    slip, digest, _, origin, at, axes, _, supports = slip_road._registered(
        stage, folder
    )
    name = stage["id"]
    folder0 = apron.ROOT / "routes"
    file = folder0 / (name + ".triangle-rim.toml")
    cfg = aprons.read(file)
    _require(
        all(
            cfg[k] == slip[k] for k in ("stage", "area", "frame", "station_m", "credit")
        )
        and cfg["slip_lf_sha256"] == slip_road._lf(folder0 / (name + ".slip.toml")),
        "Unregistered triangle frame",
    )
    return (
        {**cfg, "settings_sha256": project.sha(file), "warning": WARNING},
        _outline(cfg),
        slip,
        digest,
        origin,
        at,
        axes,
        supports,
    )


def _locked(saved):
    groups = [saved["branch_review"], *saved["slip_review"]["sections"]]
    ids = [
        i
        for group in groups
        for block in group["groups"].values()
        for i in block["faces"]
    ]
    _require(len(ids) == len(set(ids)) > 0, "Repeated triangle exclusion")
    return np.union1d(saved["faces"], ids)


def _positions(xyz):
    a = np.asarray(xyz, dtype="<f4")
    order = np.lexsort(a.reshape(-1, 9).T[::-1])
    return apron_review._hash(a[order])


def _split(points, faces, locked, mask, frame, cfg):
    region = mask.buffer(cfg["padding_m"], quad_segs=4, join_style="bevel")
    v, f, rows, error = branch._refine(points, faces, locked, region, frame)
    rows = rows[~np.isin(rows, locked)]
    at, axes = frame
    local = (v[f[rows]][:, :, [0, 2]] - at) @ axes.T
    ids = rows[sh.intersects(sh.polygons(local), mask.buffer(0.055))]
    _require(
        len(ids) == cfg["paving"] > 0
        and len(v) - len(points) == cfg["added_vertices"] > 0
        and np.array_equal(f[locked], faces[locked])
        and _positions(v[f[ids]]) == cfg["positions_sha256"],
        "Changed triangle rim ground or protected decisions",
    )
    return v, f, ids, error


def _survey(folder, cfg, slip, origin, at, axes, xyz):
    from integrations import approach_paint

    crop = folder / "junctions/cloud.npz"
    _require(project.sha(crop) == cfg["cloud_sha256"], "Changed triangle survey")
    en = xyz[:, :, [0, 2, 1]] * [1, -1, 1] + [*origin, 0]
    inventory = {}
    rgb = aprons.photos(en.mean(1)[:, :2], inventory)
    local = np.concatenate(((xyz[:, :, [0, 2]] - at) @ axes.T, xyz[:, :, 1:2]), axis=2)
    with np.load(crop) as cloud:
        p, c = cloud["p"], cloud["cls"]
        status = aprons.classify(en, rgb, p[c == 2], p[(c != 2) & (c != 7)])
    mms = landing_mobile.surface(folder, slip, at * [1, -1] + origin, axes * [1, -1])
    code, reach, residual = landing_mobile.check(local, mms)
    _require(
        inventory == cfg["margin"]["ortho"]
        and np.all(status == "supported")
        and np.all(code == 1),
        "Unsupported triangle margin or mobile disagreement",
    )
    mask = sh.transform(_outline(cfg), lambda xy: xy @ axes + at)
    approach_paint._lp_check(folder, origin, cfg["mark"], [mask])
    return {
        "mobile_max_radius_m": float(reach.max()),
        "mobile_max_residual_m": float(residual.max()),
    }


def _clearance(stage_dir, stage, folder, points, xyz, supports, grid):
    # The shoulder is two disjoint strips meeting the existing paved surface.
    poly = sh.polygons(xyz[:, :, [0, 2]])
    pieces = sh.get_parts(sh.coverage_union_all(poly))
    _require(len(pieces) > 0, "Empty triangle shoulder")
    inside = np.stack([sh.covers(part, poly) for part in pieces])
    _require(np.all(inside.sum(0) == 1), "Overlapping triangle strips")
    checks = [
        branch._clearance(stage_dir, stage, folder, points, xyz[hit], supports, grid)
        for hit in inside
    ]
    return {
        "support_gap_m": min(r["support_gap_m"] for r in checks),
        "max_contact_error_m": max(r["max_contact_error_m"] for r in checks),
    }


def prepare(stage_dir, folder, info):
    """Add verified paving immediately after slip review and before gutter cuts."""
    stage_dir, folder = Path(stage_dir), Path(folder)
    render = stage_dir / "render"
    source = render / apron.SURFACE
    layer = render / apron.LAYER
    file = layer.with_suffix(".json")
    stage = branch._read(stage_dir / "stage.json")
    cfg, mask, slip, digest, origin, at, axes, supports = _registered(stage, folder)
    saved = branch._read(file)
    _require(
        "triangle_review" not in saved
        and not (render / "touge_gutter.json").exists()
        and info == {**saved, "sha256": project.sha(file)}
        and saved["slip_review"]["settings_sha256"] == digest
        and saved["refined_sha256"] == project.sha(source)
        and all(
            project.sha(layer.with_suffix(k)) == h for k, h in saved["outputs"].items()
        ),
        "Triangle rim requires the registered whole access surface",
    )
    slip_road.verify(stage_dir)
    points, faces, paved = apron.read_surface(stage_dir)
    v, f, ids, error = _split(
        points, faces, _locked(saved), mask, (at, axes), cfg["margin"]
    )
    xyz = v[f[ids]].astype(float)
    _require(
        branch._linked(f, paved, ids).all()
        and not branch._on_pavement(stage_dir, stage, xyz).any(),
        "Detached triangle shoulder or through-road overlap",
    )
    evidence = _survey(folder, cfg, slip, origin, at, axes, xyz)
    grid = apron.surface(stage_dir, stage)[2]
    clearance = _clearance(stage_dir, stage, folder, v, xyz, supports, grid)
    shared, attached = terrain_ir._check_tin(
        grid, v, f, stage["validation"]["terrain"]["outer_count"]
    )
    _require(
        attached == saved["refinement"]["attachment_edges"],
        "Changed triangle road attachment",
    )
    flat = sh.coverage_union_all(sh.polygons(xyz[:, :, [0, 2]]))
    audit = dict(
        area=cfg["area"],
        settings_sha256=cfg["settings_sha256"],
        input_sha256=project.sha(source),
        credit=cfg["credit"],
        warning=WARNING,
        faces=ids.tolist(),
        added_vertices=len(v) - len(points),
        added_triangles=len(f) - len(faces),
        added_m2=flat.area,
        max_plane_error_m=error,
        **evidence,
        **clearance,
    )
    result = branch._update(saved, audit, ids, shared)
    result["triangle_review"] = result.pop("branch_review")
    result["branch_review"] = saved["branch_review"]
    regions = branch._read(layer.with_suffix(".geojson"))
    world = sh.transform(flat, lambda xy: xy * [1, -1] + origin)
    regions["features"].append(
        {
            "type": "Feature",
            "geometry": sh.geometry.mapping(
                sh.transform(world, survey.INV.transform, interleaved=False)
            ),
            "properties": {
                "area": cfg["area"],
                "role": "triangle_margin",
                "display_paving": True,
                "m2": flat.area,
            },
        }
    )
    with TemporaryDirectory(dir=render) as tmp:
        target = Path(tmp) / source.name
        apron.write_surface(source, target, v, f)
        result["refined_sha256"] = project.sha(target)
        out = Path(tmp) / layer.name
        out.with_suffix(".glb").write_bytes(apron.preview(v, f[result["faces"]]))
        survey.write_json(out.with_suffix(".geojson"), regions)
        for ext in (".glb", ".geojson"):
            result["outputs"][ext] = project.sha(out.with_suffix(ext))
        survey.write_json(out.with_suffix(".json"), result)
        target.replace(source)
        for ext in (".glb", ".geojson", ".json"):
            out.with_suffix(ext).replace(layer.with_suffix(ext))
    return {**result, "sha256": project.sha(file)}


def verify(stage_dir):
    """Check all new face IDs and their surveyed geometry against the final apron."""
    stage_dir = Path(stage_dir)
    cfg, _, _, digest, *_ = _registered(branch._read(stage_dir / "stage.json"))
    saved = branch._read(stage_dir / "render" / (apron.LAYER + ".json"))
    row = saved.get("triangle_review", {})
    m = cfg["margin"]
    _require(
        row.get("settings_sha256") == cfg["settings_sha256"]
        and saved["slip_review"]["settings_sha256"] == digest
        and row["area"] == cfg["area"]
        and row["warning"] == WARNING
        and row["credit"] == cfg["credit"]
        and row["added_triangles"]
        == 2 * row["added_vertices"]
        == 2 * m["added_vertices"]
        and 0 <= row["max_plane_error_m"] <= 0.001
        and row["support_gap_m"] >= 0.35
        and 0 <= row["max_contact_error_m"] <= 0.1
        and 0 <= row["mobile_max_radius_m"] <= 0.07
        and 0 <= row["mobile_max_residual_m"] <= 0.10,
        "Invalid triangle rim receipt",
    )
    v, f, paved = apron.read_surface(stage_dir)
    ids = np.asarray(row["faces"])
    _require(
        ids.ndim == 1
        and ids.dtype.kind in "iu"
        and len(ids) == len(set(ids)) == m["paving"] > 0
        and np.isin(ids, paved).all()
        and not np.isin(ids, _locked({**saved, "faces": []})).any()
        and _positions(v[f[ids]]) == m["positions_sha256"]
        and abs(
            sh.area(sh.polygons(v[f[ids]][:, :, [0, 2]].astype(float))).sum()
            - row["added_m2"]
        )
        < 1e-6,
        "Changed triangle margin or protected faces",
    )
    return row


def extend(stage_dir, folder, arrays, info):
    """Paint only verified asphalt after the separately registered turn markings."""
    from integrations import turn_paint

    cfg, mask, _, _, _, at, axes, _ = _registered(
        branch._read(stage_dir / "stage.json"), folder
    )
    verify(stage_dir)
    _require("turn_review" in info, "Missing turn markings")
    return turn_paint.partition(
        arrays,
        info,
        cfg,
        [sh.transform(mask, lambda xy: xy @ axes + at)],
        label="triangle_review",
    )
