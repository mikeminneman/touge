"""Measure and partition transverse red panels on a reviewed asphalt display mesh.

Survey frame EPSG:6676 metres. Lateral distances increase to the driver's left.
The sparse replay never edits the input collision, IR or existing white paint.
"""

import hashlib
import json
import re
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from scipy.ndimage import gaussian_filter1d
from scipy.signal import find_peaks

from integrations import (
    apron,
    dash_evidence,
    drainage_lining,
    flank_paint,
    fork_paint,
    gutter_builder,
)
from integrations import flank_builder as flank
from touge import acr, paint_ir, project, road, survey, width
from touge.acr import _require
from touge.preview import _rotation

LAYER = "touge_vermilion"
SECTION = "terrain:lining_" + LAYER
MANIFEST = LAYER + ".json"
REGISTER = "render/" + MANIFEST
HELPER_SHA256 = "848e470ea9b1eb812e7e16713cdefe586b208376522f188a87a566bd275b623c"
TEXTURE_SHA256 = "cf6e41e5d366f9944b0b59308c364f3fb5a5b34add0ad0b36867bc2e611b878a"
WARNING = (
    "Interior visual samples only. Aerial red fades along the approach. "
    "Width, colour and lateral extent are estimates. LP holdout shares the acquisition. "
    "All road warnings remain. No inferred friction, height or meaning."
)
ROOT = Path(__file__).resolve().parents[1]


def _read(file):
    return json.loads(file.read_bytes())


def _digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def _axis(fit, seed):
    """Nearest survey frame. Each panel has an independent intercept and skew."""
    t, n = road.frame(fit["xy"])
    j = np.argmin(abs(fit["s"] - seed))
    return fit["xy"][j] + (seed - fit["s"][j]) * t[j], t[j], n[j]


def _observations(folder, fit, run):
    """Read only local photos and the registered airborne crop. No network fallback."""
    name = run["project"]
    _require(re.fullmatch(r"[a-zA-Z0-9_-]+", name), "Invalid panel survey")
    src = folder.parent / name
    with np.load(src / "road.npz") as part:
        _require(width.frame_id(part) == run["frame"], "Wrong panel survey frame")
    a, b = run["guide_m"]
    mask = (fit["s"] >= a - 1) & (fit["s"] < b + 1)
    route = fit["xy"][mask]
    tiles = sorted(survey.tiles(sh.LineString(route).buffer(4.4)))
    _require(tiles == run["ortho"], "Wrong panel orthophoto coverage")
    with np.load(src / "cloud.npz") as cloud:
        p = cloud["p"]
        lo, hi = route.min(0) - 5, route.max(0) + 5
        k = (
            (cloud["cls"] == 2)
            & (p[:, 0] >= lo[0])
            & (p[:, 0] <= hi[0])
            & (p[:, 1] >= lo[1])
            & (p[:, 1] <= hi[1])
        )
        p = p[k]
        intensity = cloud["intensity"][k].astype(float)
    idx, offset, x = road.project(fit["xy"], p)
    h = (
        fit["z"][idx]
        + np.gradient(fit["z"], fit["arc"])[idx] * offset
        + fit["bank"][idx] * x
        + fit["crown"][idx] * x**2
    )
    s, residual = fit["s"][idx] + offset, p[:, 2] - h
    use = (
        (abs(offset) < 0.37)
        & (s >= a - 1)
        & (s < b + 1)
        & (abs(x) <= 3.4)
        & (abs(residual) < 0.13)
    )
    _require(use.any(), "No panel returns")
    p = p[use]
    samples = np.arange(a * 5, b * 5) / 5

    def at(v):
        return np.stack([np.interp(samples, fit["s"], u) for u in v.T], 1)

    lateral = np.arange(-31, 32) * 0.1
    positions = (
        at(fit["xy"])[:, None]
        + at(road.frame(fit["xy"])[1])[:, None] * lateral[None, :, None]
    )
    rgb = survey.orthophoto(
        [dash_evidence.ortho_path(folder, t) for t in tiles], positions
    )
    _require((rgb.max(2) > 0).all(), "Missing panel imagery")
    return {
        "s": s[use],
        "x": x[use],
        "z": residual[use],
        "hold": road.holdout(p),
        "p": p,
        "i": intensity[use],
        "rgb": rgb,
    }


def _centres(data, run):
    """Find every registered peak without using the reserved LP points."""
    a, b = run["guide_m"]
    mask = (data["x"] > 0.45) & (data["x"] < 2.45) & ~data["hold"]
    row = np.rint((data["s"][mask] - a + 1) * 20).astype(int)

    def profile(w):
        y = np.bincount(row, weights=w, minlength=(b - a + 2) * 20 + 1)
        return gaussian_filter1d(y.astype(float), 2.1)

    value = profile(data["i"][mask]) / np.maximum(0.01, profile(None))
    ids, _ = find_peaks(value, prominence=1700, distance=43.8)
    seeds = ids / 20 + a - 1
    lo, hi = run["review_m"]
    seeds = seeds[(seeds >= lo) & (seeds <= hi)]
    _require(
        len(seeds) == run["count"] >= 4
        and np.all((np.diff(seeds) >= 2.7) & (np.diff(seeds) <= 3.75)),
        "Incomplete or ambiguous panel sequence",
    )
    return seeds


def _local(data, axis, seed):
    center, t, n = axis
    k = abs(data["s"] - seed) < 2.5
    p = data["p"][k, :2] - center
    return p @ n, p @ t, data["i"][k], data["z"][k], data["hold"][k]


def _fit(axis, data, seed):
    """Fit an intensity-weighted line only to training returns on this lane."""
    x, u, i, _, held = _local(data, axis, seed)
    use = (~held) & (x >= 0.40) & (x <= 2.40)
    y = np.zeros(2)
    for _ in range(3):
        q = u - y[0] - y[1] * (x - 1.4)
        base = use & (abs(q) > 0.8) & (abs(q) < 1.30)
        near = use & (abs(q) < 0.65)
        _require(
            base.sum() >= 10 and near.sum() >= 10 and np.median(i[base]) > 0,
            "Missing adjacent asphalt",
        )
        asphalt = np.median(i[base])
        w = np.clip(i[near] / asphalt - 1.22, 0, 2.0)
        _require((w > 0).sum() >= 8, "Insufficient bright panel returns")
        y = np.linalg.lstsq(
            np.c_[np.ones(len(w)), x[near] - 1.4] * w[:, None], u[near] * w, rcond=None
        )[0]
    q = u - y[0] - y[1] * (x - 1.4)
    bright = use & (abs(q) < 0.5) & (i > 1.43 * asphalt)
    _require(
        bright.sum() >= 8 and abs(y[0]) < 0.22 and abs(y[1]) < 0.20,
        "Ambiguous transverse panel",
    )
    estimated = np.diff(np.quantile(q[bright], [0.05, 0.95]))[0] / 0.90
    _require(0.5 <= estimated <= 0.86, "Unsupported panel width")
    return y, float(estimated)


def _evidence(axis, data, seed, run):
    """Require leading and trailing asphalt, both half-bars and opposite-lane checks."""
    (shift, lean), span = _fit(axis, data, seed)
    x, u, i, z, held = _local(data, axis, seed)
    u = u - shift - lean * (x - 1.4)
    lo, hi = run["lateral_m"]
    mid = (lo + hi) / 2
    near = abs(u) < 0.25
    back = (u < -0.8) & (u >= -1.30)
    front = (u > 0.8) & (u <= 1.30)
    lane = (x >= lo) & (x <= hi)
    opposite = (-x >= lo) & (-x <= hi)
    proof = {}
    for label, use, count, flanks in (
        ("inner", lane & (x < mid) & ~held, 5, 6),
        ("outer", lane & (x >= mid) & ~held, 5, 6),
        ("held", lane & held, 3, 2),
        ("opposite", opposite, 12, 12),
    ):
        test = [use & k for k in (near, back, front)]
        n = [int(t.sum()) for t in test]
        _require(
            n[0] >= count and min(n[1:]) >= flanks,
            "Missing panel or adjacent LP support",
        )
        signal, before, after = [np.mean(i[t]) for t in test]
        _require(min(before, after) > 0, "Invalid panel background")
        ratio = signal / (
            min(before, after) if label == "opposite" else max(before, after)
        )
        _require(
            ratio <= 1.28 if label == "opposite" else ratio >= 1.50,
            "Unconfirmed LP panel contrast",
        )
        proof[label] = {"ratio": float(ratio), "points": n}
    residual = np.percentile(abs(z[near & lane]), 95)
    _require(residual <= 0.05, "Panel outside fitted road height")
    a, _b = run["guide_m"]
    rgb = data["rgb"].astype(float)
    red = rgb[:, :, 0] - 0.5 * (rgb[:, :, 1] + rgb[:, :, 2])
    s = np.arange(len(rgb)) / 5 + a
    across = np.arange(-31, 32) * 0.1
    score = red[:, (across >= 0.5) & (across <= 2.4)].mean(1)
    close = np.flatnonzero(abs(s - seed) < 0.7)
    _require(len(close) >= 5, "Incomplete panel photo")
    photo = s[close[np.argmax(score[close])]]
    delta = s - photo
    on = abs(delta) < 0.21
    back = (delta >= -1.31) & (delta < -0.75)
    front = (delta > 0.75) & (delta <= 1.31)
    _require(
        abs(photo - seed - shift) < 0.46
        and min(on.sum(), back.sum(), front.sum()) >= 2,
        "Photo and LP panel do not coincide",
    )
    for label, use in (
        ("inner", (across >= lo) & (across < mid)),
        ("outer", (across >= mid) & (across <= hi)),
        ("opposite", (-across >= lo) & (-across <= hi)),
    ):
        cur = red[:, use].mean(1)
        floor = np.mean(cur[back]), np.mean(cur[front])
        contrast = np.mean(cur[on]) - (
            min(floor) if label == "opposite" else max(floor)
        )
        _require(
            contrast <= 3.5 if label == "opposite" else contrast >= 3.5,
            "No transverse red photo confirmation",
        )
        proof[label]["red_contrast"] = float(contrast)
    base = np.median(score[(abs(delta) >= 0.65) & (abs(delta) < 1.4)])
    photo_width = 0.2 * int(
        (
            (abs(delta) < 0.6) & (score > base + 0.5 * (score[s == photo][0] - base))
        ).sum()
    )
    _require(0.4 <= photo_width <= 0.8, "Unsupported photo panel width")
    c, t, n = axis
    anchor = c + t * shift + n * 1.4
    corners = [
        anchor + (n + t * lean) * (x - 1.4) + t * y
        for x, y in ((lo, 0.25), (hi, 0.25), (hi, -0.25), (lo, -0.25))
    ]
    row = {
        "project": run["project"],
        "guide_m": float(seed + shift),
        "photo_m": float(photo),
        "offset_m": float(photo - seed - shift),
        "slope": float(lean),
        "apparent_lp_width_m": span,
        "apparent_photo_width_m": photo_width,
        "p95_height_residual_m": float(residual),
        "support": proof,
        "corners_en_m": np.round(corners, 6).tolist(),
    }
    return _rounded(row)


def _rounded(value):
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    if isinstance(value, float):
        return round(value, 6)
    return value


def observations(fit, folder, config):
    rows = []
    for run in config["run"]:
        d = _observations(folder, fit, run)
        for seed in _centres(d, run):
            rows.append(_evidence(_axis(fit, seed), d, seed, run))
    return rows


def _coverage(vertices, road_faces, paint, ids, parents, shape, masks):
    """Recheck every cut against the reviewed footprint and original lane."""
    xz = vertices[:, ::2].astype(float)
    triangles = sh.polygons(xz[road_faces[ids]])
    _require(sh.coverage_is_valid(triangles), "Overlapping panel faces")
    merged = sh.coverage_union_all(triangles)
    masks = [part for mask in masks for part in sh.get_parts(mask)]
    requested = sh.MultiPolygon(masks)
    difference = merged.symmetric_difference(requested).area
    boundary = merged.hausdorff_distance(requested)
    _require(
        requested.is_valid
        and merged.is_valid
        and len(sh.get_parts(merged)) == len(masks)
        and difference < 0.06
        and boundary < 0.0012,
        "Missing or shifted panel footprint",
    )
    rows, columns = shape
    grid = xz[: rows * columns].reshape(rows, columns, 2)
    rim = sh.MultiLineString([grid[:, 0], grid[:, -1]])
    parent_clearance = float(sh.distance(rim, sh.polygons(xz[parents])).min())
    local = sh.STRtree(sh.polygons(xz[paint]))
    _, distance = local.query_nearest(masks, return_distance=True)
    _require(
        len(distance) >= len(masks)
        and distance.min() > 0.10
        and parent_clearance > 0.45,
        "Panel overlaps white or risks shoulder clipping",
    )
    return {
        "white_clearance_m": float(distance.min()),
        "parent_edge_clearance_m": parent_clearance,
        "mask_difference_m2": difference,
        "boundary_error_m": boundary,
    }


def split(vertices, faces, paint, shape, masks, placement):
    """Keep the wheel mesh and each unaffected ordered visual corner intact."""
    matched = paint_ir.verify_edges(np.vstack([faces, paint]), shape)
    points, road_faces, ids, stats = drainage_lining.partition(vertices, faces, masks)
    ids = np.asarray(ids, dtype=np.int64)
    changed = np.flatnonzero((road_faces[: len(faces)] != faces).any(1))
    replace = np.union1d(changed, ids[ids < len(faces)])
    affected = np.r_[replace, np.arange(len(faces), len(road_faces))]
    _require(
        np.array_equal(points[: len(vertices)], vertices)
        and len(ids) == len(np.unique(ids)) > 0
        and np.isin(ids, affected).all()
        and stats["added_triangles"] == stats["added_vertices"] * 2 <= 8000
        and stats["max_plane_error_m"] <= 0.0001,
        "Moved or unregistered panel geometry",
    )
    paired = paint_ir.verify_edges(np.vstack([road_faces, paint]), shape)
    placed = flank_paint.check_placement(points, road_faces[affected], placement)
    proof = _coverage(points, road_faces, paint, ids, faces[replace], shape, masks)
    patch = {
        "replace": replace.astype("<u4"),
        "replacement_faces": road_faces[replace],
        "append_faces": road_faces[len(faces) :],
        "append_points": points[len(vertices) :],
        "flank_ids": np.sort(ids).astype("<u4"),
    }
    unique = np.unique(road_faces[ids])
    return patch, {
        **stats,
        **proof,
        **placed,
        "positions_sha256": hashlib.sha256(
            vertices[faces[replace]].tobytes()
        ).hexdigest(),
        "input_paired_edges": matched,
        "output_paired_edges": paired,
        "open_interior_edges": 0,
        "source_triangles": len(replace),
        "triangles": len(ids),
        "strip_records": len(unique),
        "anchor": vertices[np.min(faces[replace])].tolist(),
    }


def _stage(stage_dir):
    metadata = _read(stage_dir / "stage.json")
    name = metadata["id"]
    _require(re.fullmatch(r"[a-zA-Z0-9_-]+", name), "Invalid panel stage")
    file = ROOT / "routes" / (name + ".vermilion.toml")
    config = tomllib.loads(file.read_text(encoding="utf8"))
    ref = metadata["coordinates"]["origin"]
    _require(
        config["stage"] == name
        and metadata["direction"] == "forwards"
        and ref["crs"] == "EPSG:6676"
        and config["credit"].strip()
        and {s["code"] for s in metadata["surface_segments"]} == {acr.CODE},
        "Unregistered panel surface",
    )
    origin = np.array([ref["easting"], ref["northing"]])
    return metadata, config, project.sha(file), origin


def _survey(folder, config, origin):
    keys = ("xy", "s", "z", "arc", "bank", "crown", "flags", "single_lane")
    with np.load(folder / "road.npz") as raw, np.load(folder / "mesh.npz") as mesh:
        fit = {k: raw[k] for k in keys}
        _require(
            width.frame_id(fit) == config["frame"]
            and folder.name == config["stage"]
            and np.array_equal(origin, mesh["origin"][:2]),
            "Stale panel survey",
        )
    selected = np.zeros(len(fit["s"]), bool)
    for run in config["run"]:
        low, high = run["review_m"]
        mask = (fit["s"] >= low) & (fit["s"] <= high)
        _require(
            low < high
            and all(high < a or b < low for a, b in fit["single_lane"])
            and not selected[mask].any()
            and np.array_equal(fit["s"][mask], np.arange(low, high + 0.25, 0.5)),
            "Panel survey gap, crossing or duplicate",
        )
        selected |= mask
    return {
        "panels": observations(fit, folder, config),
        "samples": int(selected.sum()),
        "flagged_samples": int(np.count_nonzero(fit["flags"][selected])),
        "route_flags_sha256": hashlib.sha256(fit["flags"].tobytes()).hexdigest(),
    }


def _compute(stage_dir, placement, input_road, control, *, folder=None, record=None):
    stage, config, pin, origin = _stage(stage_dir)
    _require(
        type(input_road) is int
        and input_road > 0
        and isinstance(control, dict)
        and "world" in placement,
        "Missing panel reference",
    )
    review = (
        _survey(folder, config, origin)
        if folder is not None
        else {
            k: record[k]
            for k in ("panels", "samples", "flagged_samples", "route_flags_sha256")
        }
    )
    _require(
        _digest(review) == config["evidence_sha256"]
        and len(review["panels"]) == sum(run["count"] for run in config["run"]),
        "Changed panel evidence",
    )
    masks = [
        sh.Polygon((np.asarray(row["corners_en_m"]) - origin) * [1, -1])
        for row in review["panels"]
    ]
    render = stage_dir / "render"
    base = _read(render / "touge_surface.json")
    apr = _read(render / "touge_apron.json")
    path, layer = fork_paint._surface(stage_dir)
    _require(
        base["visual_sha256"]
        == project.sha(render / "touge_surface.glb")
        == apr["surface_sha256"]
        and apr["refined_sha256"] == project.sha(render / apron.SURFACE)
        and apr["stage_sha256"] == project.sha(stage_dir / "stage.json")
        and apr["collision_sha256"]
        == base["collision_sha256"]
        == project.sha(stage_dir / "collision.glb")
        and base["open_interior_edges"] == base["max_shared_gap_m"] == 0,
        "Stale compact surface for panel",
    )
    v, f, p, prior = flank._source(stage_dir)
    _require(
        len(f) == base["road_triangles"] and len(p) == base["paint_triangles"],
        "Unexpected panel carrier",
    )
    shape = base["road"]["retained_rows"], stage["validation"]["columns"]
    patch, metrics = split(v, f, p, shape, masks, placement)
    binary = flank.encode(v, f, patch)
    digest = hashlib.sha256(binary).hexdigest()
    _require(
        digest == config["binary_sha256"]
        and metrics["positions_sha256"] == config["positions_sha256"],
        "Different panel parents or interpolation",
    )
    info = {
        "schema": 1,
        "stage": stage["id"],
        "frame": config["frame"],
        "stage_sha256": apr["stage_sha256"],
        "settings_sha256": pin,
        "collision_sha256": base["collision_sha256"],
        "collision_changed": False,
        "surface_sha256": project.sha(path),
        "layer": layer,
        "previous": prior.get("layer_name"),
        "previous_sha256": prior.get("sha256"),
        "input_road": input_road,
        "output_road": input_road + metrics["added_triangles"] - metrics["triangles"],
        "placement": placement,
        "control": control,
        "binary_sha256": digest,
        "warning": WARNING,
        "credit": config["credit"],
        **review,
        **metrics,
    }
    return info, binary, (v, f, p, prior, patch)


def texture():
    """Original worn brick-red aggregate, generated without image pixels."""
    rng = np.random.default_rng(11449)
    grain = rng.integers(-14, 15, (128, 128, 1))
    dense = rng.integers(0, 17, (128, 128, 1)) == 0
    return np.clip(grain + [125, 75, 64] - dense * [46, 18, 12], 0, 255).astype("u1")


def prepare(stage_dir, folder, *, input_road, placement, provenance=None):
    """Write only the new render sidecars in a disposable private copy."""
    from acr_map_generator.export import dds

    stage_dir = Path(stage_dir)
    info, binary, _ = _compute(
        stage_dir,
        placement,
        input_road,
        {} if provenance is None else provenance,
        folder=Path(folder),
    )
    render = stage_dir / "render"
    with TemporaryDirectory(dir=render) as temp:
        files = [Path(temp) / (LAYER + ext) for ext in (".bin", ".dds", ".json")]
        files[0].write_bytes(binary)
        dds.write_bc1_dds(files[1], texture())
        info["texture_sha256"] = project.sha(files[1])
        _require(
            info["texture_sha256"] == TEXTURE_SHA256,
            "Unexpected panel texture encoding",
        )
        survey.write_json(files[2], info)
        for f in files:
            f.replace(render / f.name)
    return {**info, "sha256": project.sha(render / MANIFEST)}


def _replay(stage_dir):
    stage_dir = Path(stage_dir)
    render = stage_dir / "render"
    file = render / MANIFEST
    record = _read(file)
    info, binary, objects = _compute(
        stage_dir,
        record["placement"],
        record["input_road"],
        record["control"],
        record=record,
    )
    info["texture_sha256"] = project.sha(render / (LAYER + ".dds"))
    _require(
        info["texture_sha256"] == TEXTURE_SHA256
        and info == record
        and (render / (LAYER + ".bin")).read_bytes() == binary,
        "Stale panel ledger or sparse transfer",
    )
    return {**info, "sha256": project.sha(file)}, objects


def check(stage_dir):
    return _replay(stage_dir)[0]


def _preview(v, faces, patch, vertices, asphalt):
    """Match exact parent corners even if another independent pass retired records."""
    _require(np.array_equal(vertices[: len(v)], v), "Panel preview source changed")
    parents = faces[patch["replace"]]
    candidates = np.flatnonzero(np.isin(asphalt[:, 0], np.unique(parents[:, 0])))
    lookup = {tuple(tri): j for j, tri in enumerate(parents)}
    matched = np.full(len(parents), -1, dtype=int)
    for face in candidates:
        key = lookup.get(tuple(asphalt[face]))
        if key is not None:
            _require(matched[key] == -1, "Duplicate panel parent in preview")
            matched[key] = face
    _require((matched >= 0).all(), "Another finish displaced a panel parent")
    child = np.vstack([patch["replacement_faces"], patch["append_faces"]]).astype(
        np.int64
    )
    child[child >= len(v)] += len(vertices) - len(v)
    ids = np.r_[
        patch["replace"], np.arange(len(faces), len(faces) + len(patch["append_faces"]))
    ]
    red = np.isin(ids, patch["flank_ids"])
    output = np.vstack([vertices, patch["append_points"]])
    return (
        output,
        np.vstack([np.delete(asphalt, matched, axis=0), child[~red]]),
        child[red],
    )


def read_surface(stage_dir, vertices, asphalt, paint, *, report=None):
    info, (v, f, p, prior, patch) = _replay(stage_dir)
    if report is not None:
        _verify(info, report)
    original = fork_paint.partition(f, p, prior["faces"])[1] if prior else p
    _require(np.array_equal(original, paint), "Earlier white paint changed")
    return _preview(v, f, patch, vertices, asphalt)


def uv(points, placement, anchor=None):
    """Stage IR metres to placed grain coordinates. Reproduce the private wrap."""
    _require(anchor is not None, "Missing panel texture origin")
    xz = np.vstack([anchor, points])[:, ::2].astype(float)
    xy = (xz - [placement["cx"], placement["cz"]]) @ _rotation(-placement["theta_deg"])
    xy += [placement["tx"], placement["tz"]]
    cm = (xy * 100).astype("<f4")
    return (cm[1:] - cm[0]) / 160


def _helper():
    """Reuse the same reviewed corner matcher. Never weaken the original flank pass."""
    helper = flank.HELPER.read_text(encoding="utf8")
    _require(
        hashlib.sha256(helper.encode("utf8")).hexdigest() == HELPER_SHA256,
        "Unreviewed sparse transfer helper",
    )
    source = helper.replace("TougeFlank", "TougeVermilion").replace(
        "Touge flank", "Touge vermilion"
    )
    changes = [
        ("string Digest()", "string Digest(bool roadOnly)"),
        (
            "foreach (var section in new[] { road, Strip, white })",
            "foreach (var section in (roadOnly ? new[] { road } : new[] { Strip, white }))",
        ),
        ("internal void Finish()", "internal void Finish(bool laterFlank)"),
        (
            "&& Digest() == geometry,",
            """&& Digest(false) == geometry
            && (laterFlank || Digest(true) == Audit["road_corners_sha256"]!.GetValue<string>()),""",
        ),
        (
            'Audit["checked_after_wrap"] = true;',
            """Audit["checked_after_wrap"] = true;
        Audit["wrapped_road_records"] = road.Pos.Count;
        Audit["wrapped_strip_records"] = Strip.Pos.Count;""",
        ),
        ("geometry = Digest();", "geometry = Digest(false);"),
        (
            '["corners_sha256"] = geometry,',
            """["corners_sha256"] = geometry,
            ["road_corners_sha256"] = Digest(true),""",
        ),
    ]
    for old, new in changes:
        _require(source.count(old) == 1, "Unexpected sparse transfer helper")
        source = source.replace(old, new)
    return source


def adapt(source, info):
    """Insert before optional flanks at runtime, after installing their adapter."""
    fields = (
        "stage_sha256",
        "sha256",
        "binary_sha256",
        "surface_sha256",
        "texture_sha256",
    )
    _require(
        all(re.fullmatch("[0-9a-f]{64}", info[k]) for k in fields)
        and info["layer"] in (apron.LAYER, gutter_builder.LAYER)
        and info["collision_changed"] is False
        and all(
            type(info[k]) is int and info[k] > 0
            for k in ("input_road", "output_road", "triangles", "added_triangles")
        )
        and info["input_road"] + info["added_triangles"]
        == info["output_road"] + info["triangles"],
        "Invalid transverse paint metadata",
    )
    name = "gutterGround" if info["layer"] == gutter_builder.LAYER else "apronGround"
    finish = 'int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");'
    sections = 'var mats = new List<int> { 0, terrainMat, roadMat, postsMat, Mat("materials", "gates") };'
    audit = 'r["sections"] = sectionNames;'
    prior = info.get("previous")
    choices = [name]
    if name == "gutterGround":
        choices.extend(["approachGround", "taperGround"])
        if "new Glb(extraGround)" in source or "touge_gutter_extension" in source:
            _require(
                source.count("new Glb(extraGround)") == 1
                and source.count("ApronHash(taperGround)") == 1
                and source.count("ApronHash(extraGround)") == 1
                and source.count(
                    'r["touge_gutter_extension"]!["checked_after_wrap"] = true;'
                )
                == 1,
                "Unverified terminal gutter carrier",
            )
            choices.append("extraGround")
    loading = [
        f"var glb = new Glb({key});"
        for key in choices
        if f"var glb = new Glb({key});" in source
    ]
    _require(len(loading) == 1, "Missing or ambiguous panel display carrier")
    marks = [
        loading[0],
        "RoadUv.Apply(ir, pl, cfg, road);",
        "var edgeStrips = edges?.Cut(",
    ]
    if prior:
        marks.append(f'r["{prior}"] = forkPaint.Transfer(')
    with_flank = "new TougeFlank(" in source
    insert = finish
    if with_flank:
        insert = 'var flankFile = Path.Combine(ir.Dir, "render", "touge_flank.bin");'
        marks.extend([insert, "new TougeFlank("])
        before = f'linings["RoadLine"].Section, {info["input_road"]});'
        after = f'linings["RoadLine"].Section, {info["output_road"]});'
        _require(source.count(before) == 1, "Flank pre-transfer reference changed")
        source = source.replace(before, after)
    marks.extend([finish, sections, "if (UvWrap.Apply("])
    if with_flank:
        marks.append("flank.Finish();")
    marks.append(audit)
    _require(
        "TougeVermilion" not in source
        and source.count("forkPaint.Transfer(") == int(bool(prior))
        and all(source.count(mark) == 1 for mark in marks)
        and [source.index(m) for m in marks] == sorted(source.index(m) for m in marks),
        "Missing or reordered panel transfer hook",
    )
    action = f'''var vermilionFile = Path.Combine(ir.Dir, "render", "{LAYER}.bin");
        var vermilionTex = Path.Combine(ir.Dir, "render", "{LAYER}.dds");
        if (!opt.Textured || opt.Dr2 || opt.NativeGround is null || dr2 is null
            || opt.Ground != "collision" || styledRoads.Count != 0 || edges is null
            || ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}"
            || ApronHash(Path.Combine(ir.Dir, "render", "{MANIFEST}")) != "{info["sha256"]}"
            || ApronHash({name}) != "{info["surface_sha256"]}"
            || ApronHash(vermilionFile) != "{info["binary_sha256"]}"
            || ApronHash(vermilionTex) != "{info["texture_sha256"]}")
            throw new InvalidDataException("Stale Touge transverse panels");
        var vermilion = new TougeVermilion(vermilionFile, "{info["sha256"]}", pl, road,
            linings["RoadLine"].Section, {info["input_road"]});
        vermilion.Audit["binary_sha256"] = "{info["binary_sha256"]}";
        vermilion.Audit["texture_sha256"] = "{info["texture_sha256"]}";
        vermilion.Audit["surface_sha256"] = "{info["surface_sha256"]}";
        vermilion.Audit["added_triangles"] = {info["added_triangles"]};
        r["{LAYER}"] = vermilion.Audit;
        '''
    material = f'''bakeSections.Add((GroundLooks.SectionPrefix + "{LAYER}", vermilion.Strip,
            MatPath(dr2.Mic("{LAYER}", dr2.TextureFromFile(vermilionTex, "{LAYER}")))));
        '''
    return (
        source.replace(insert, action + insert)
        .replace(sections, material + sections)
        .replace(
            audit, f"vermilion.Finish({str(with_flank).lower()});\n        " + audit
        )
    )


def patch(path, info):
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private Touge builder",
    )
    source = path.read_text(encoding="utf8")
    _require(
        'const string layer = "touge_vista";' in source
        and "string ApronHash(" in source,
        "Missing vista or apron adapter",
    )
    updated = adapt(source, info)
    with path.with_name("TougeVermilion.cs").open("x", encoding="utf8") as stream:
        stream.write(_helper())
    path.write_text(updated, encoding="utf8")


def transition(visuals, incoming):
    if LAYER not in visuals:
        return incoming
    row = visuals[LAYER]
    slots = visuals["sections"]
    _require(
        row["input_road"] == incoming
        and row["output_road"] + row["triangles"] == incoming + row["added_triangles"]
        and row["placed_triangles"] == row["matched_parents"] + row["added_triangles"]
        and 0 < row["triangles"] < row["placed_triangles"]
        and 0 < row["matched_parents"] < row["placed_triangles"]
        and row["collision_changed"] is False
        and row["checked_after_wrap"] is True
        and row["wrapped_road_records"] > 0
        and row["wrapped_strip_records"] >= row["strip_records"] > 0
        and all(
            re.fullmatch("[0-9a-f]{64}", row[k])
            for k in (
                "sha256",
                "binary_sha256",
                "surface_sha256",
                "texture_sha256",
                "corners_sha256",
                "road_corners_sha256",
            )
        )
        and slots.count(SECTION) == 1
        and len(slots) == len(visuals["materials"])
        and visuals["materials"][slots.index(SECTION)] == "MI_" + LAYER,
        "Invalid panel pass or material",
    )
    return row["output_road"]


def signature(visuals):
    """Stable geometry and material proof across stage-only provenance changes."""
    if LAYER not in visuals:
        return None
    row = visuals[LAYER]
    transition(visuals, row["input_road"])
    keys = (
        "input_road",
        "output_road",
        "added_triangles",
        "triangles",
        "matched_parents",
        "placed_triangles",
        "strip_records",
        "added_road_records",
        "retired_road_records",
        "texture_sha256",
        "surface_sha256",
        "binary_sha256",
        "corners_sha256",
        "road_corners_sha256",
    )
    return _digest({k: row[k] for k in keys})


def _verify(info, report):
    visuals = report["cell"]["visuals"]
    row = visuals.get(LAYER, {})
    _require(
        info["stage"] == report["stage"]
        and info["placement"] == report["placement"]
        and transition(visuals, info["input_road"]) == info["output_road"]
        and all(
            row[k] == info[k]
            for k in (
                "sha256",
                "binary_sha256",
                "surface_sha256",
                "texture_sha256",
                "added_triangles",
                "triangles",
                "strip_records",
                "minimum_placed_area_mm2",
            )
        )
        and row["matched_parents"] == info["source_triangles"]
        and abs(row["minimum_up_component"] - info["minimum_up_component"]) < 1e-6
        and info["added_vertices"]
        <= row["added_road_records"]
        <= 2 * info["added_vertices"]
        and 0 <= row["retired_road_records"] <= 3 * info["source_triangles"]
        and visuals[info["layer"] + "_surface_sha256"] == info["surface_sha256"],
        "Unregistered transverse panels",
    )
    later = visuals.get(flank.LAYER)
    _require(
        (later["input_road"] if later else flank._counts(visuals))
        == info["output_road"]
        and (
            not later
            or (
                later["output_road"] == flank._counts(visuals)
                and later["checked_after_wrap"] is True
                and later["collision_changed"] is False
            )
        ),
        "Later road counts disagree with transverse panels",
    )
    return info


def verify(stage_dir, report):
    return _verify(check(stage_dir), report)
