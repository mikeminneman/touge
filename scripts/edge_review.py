"""Offline, route-wide screen of steep collision edges against FY2019 LP ground."""

import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely as sh
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree

from scripts.wheel_contact import Contact
from touge import acr, paint_ir, project, road, survey, terrain_ir, width
from touge.acr import _require

RADIUS, WIDTH = 0.32, 0.205
SIDES = ("right", "left")
OFFSETS = np.array([0.15, 0.25, 0.45])
MAX_DISTANCE = 0.65
CREDIT = (
    "Shizuoka Prefecture, VIRTUAL SHIZUOKA FY2019 LP Ground via AIGID "
    "(CC BY 4.0, https://creativecommons.org/licenses/by/4.0/), processed by Touge. "
    "Guide © OpenStreetMap contributors (ODbL, https://www.openstreetmap.org/copyright)."
)
LIMITS = [
    "Only grouped steep drops at the fitted pavement rims are screened. Short or shallower defects can be missed.",
    "Unshifted class-2 airborne returns share inputs with the fit. A class label cannot locate the true lip or prove independent accuracy.",
    "Each hit uses its actual XY on the collision triangle and the same axle XY for a rigid tyre. No suspension, deformation or game contacts.",
    "Signed residuals are airborne minus model in metres. Missing observations have null statistics. Sparse rows and partial sheets limit interpretation.",
    "High means at least 20 hits with median airborne minus triangle ≥0.15 m and complete local sheets. It prioritizes inspection only.",
]


def _register(rim, model):
    """Recompute both edges using the same offset centre and profile as road.mesh."""
    s, arc = model["s"], model["arc"]
    _require(
        s.shape == arc.shape
        and s.ndim == 1
        and len(s) >= 2
        and np.isfinite([s, arc]).all()
        and arc[0] == 0
        and np.all(np.diff(s) > 0)
        and np.all(np.diff(arc) > 0),
        "Invalid guide stations",
    )
    sample = np.linspace(0, arc[-1], len(rim))

    def at(key):
        return CubicSpline(arc, model[key])(sample)

    xy = at("xy")
    n = road.frame(xy)[1]
    d = at("width")[:, None] * [-0.5, 0.5]
    if "edges" in model:
        d += np.diff(at("edges"), axis=1) / 2
    z = at("z")[:, None] + at("bank")[:, None] * d + at("crown")[:, None] * d**2
    expected = np.dstack([xy[:, None] + n[:, None] * d[:, :, None], z])
    error = float(np.max(abs(rim - expected)))
    _require(error <= 0.002, "Survey and collision rims disagree")
    return np.interp(sample, arc, s), error


def _control(folder, data):
    stage, doc, raw = terrain_ir._read(folder)
    name, origin = stage["id"], stage["coordinates"]["origin"]
    _require(
        re.fullmatch(r"[a-zA-Z0-9_-]+", name)
        and origin["crs"] == "EPSG:6676"
        and stage["coordinates"]["axes"] == "x east, y up, z south (metres)"
        and stage["coordinates"]["frame"]
        == "Projected offsets, absolute survey elevation"
        and len(doc["meshes"][0]["primitives"]) == 3,
        "Expected a projected, painted FY2019 stage",
    )
    ref = data / "processed" / name
    record = json.loads((ref / "generation.json").read_bytes())
    digest = project.sha(ref / "road.npz")
    _require(
        record["project"] == name
        and record["artifacts_sha256"][f"data/processed/{name}/road.npz"] == digest,
        "Stale generated survey",
    )
    meta = stage["validation"]
    rows, cols = meta["gate_rows"][-1] + 1, meta["columns"]
    pavement, asphalt = terrain_ir._arrays(doc, raw, 0, acr.CODE)
    terrain, faces = terrain_ir._arrays(doc, raw, 1, terrain_ir.GRASS)
    paint, marks = terrain_ir._arrays(doc, raw, 2, paint_ir.PAINT)
    grid = pavement[: rows * cols].reshape(rows, cols, 3)
    _require(
        np.array_equal(paint, pavement)
        and acr._position_digest(grid) == meta["position_sha256"]
        and acr._position_digest(pavement) == meta["paint"]["position_sha256"]
        and acr._position_digest(terrain) == meta["terrain"]["position_sha256"],
        "Stale painted collision",
    )
    terrain_ir._check_tin(grid, terrain, faces, meta["terrain"]["outer_count"])
    road_faces = np.vstack([asphalt, marks])
    paint_ir.verify_edges(road_faces, (rows, cols))

    def enu(vertices):
        return vertices[..., [0, 2, 1]].astype(float) * [1, -1, 1] + [
            origin["easting"],
            origin["northing"],
            0,
        ]

    rim = enu(grid[:, [0, -1]])
    with np.load(ref / "road.npz", allow_pickle=False) as model:
        frame = width.frame_id(model)
        _require(record["frame"] == frame, "Stale guide frame")
        station, error = _register(rim, model)
        chainage = hashlib.sha256(
            np.array([model["s"], model["arc"]], dtype="<f8").tobytes()
        ).hexdigest()
    report = {
        "schema": 1,
        "stage": name,
        "frame": frame,
        "collision_sha256": project.sha(folder / "collision.glb"),
        "stage_sha256": project.sha(folder / "stage.json"),
        "road_sha256": digest,
        "guide_arc_sha256": chainage,
        "rim_max_error_m": error,
        "credit": CREDIT,
        "limits": LIMITS,
        "wheel": {"radius_m": RADIUS, "width_m": WIDTH, "yaw_deg": 0},
        "guide_start_m": float(station[0]),
        "guide_end_m": float(station[-1]),
        "total_rows": rows,
    }
    return report, station, rim, (enu(terrain), faces), (enu(pavement), road_faces)


def _near(mesh, tree, reach):
    """Keep even long triangles whose vertices are outside the study."""
    vertices, faces = mesh
    for first in range(0, len(faces), 100_000):
        tri = vertices[faces[first : first + 100_000]]
        low, high = tri[:, :, :2].min(1), tri[:, :, :2].max(1)
        limit = reach + np.linalg.norm(high - low, axis=1) * 0.5
        keep = (
            tree.query((low + high) * 0.5, distance_upper_bound=limit.max() + 1e-6)[0]
            <= limit
        )
        if keep.any():
            yield tri[keep]


def _height(surface, xy):
    """Pierce actual triangles vertically. Never borrow the nearest vertex."""
    p = xy.reshape(-1, 2)
    out = np.full(len(p), np.nan)
    for start in range(0, len(p), 30000):
        q = p[start : start + 30000]
        i, j = surface.tree.query(sh.points(q), predicate="covered_by")
        triangles = surface.tris[j]
        a, b, c = triangles.transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        _require((np.abs(n[:, 2]) > 1e-14).all(), "Collapsed triangle")
        z = a[:, 2] - ((q[i] - a[:, :2]) * n[:, :2]).sum(1) / n[:, 2]
        out[start + i] = z
        _require(
            np.allclose(z, out[start + i], atol=1e-6, rtol=0),
            "Ambiguous collision height",
        )
    return out.reshape(xy.shape[:-1])


def _runs(levels):
    flag = ((levels[:, :, 0] < -0.20) | (levels[:, :, 1] < -0.35)) & (
        levels[:, :, 2] < -0.40
    )
    runs = []
    for side in (0, 1):
        ids = np.flatnonzero(flag[:, side])
        for rows in np.split(ids, np.flatnonzero(np.diff(ids) > 8) + 1):
            if len(rows) >= 5:
                runs.append((side, rows))
    return sorted(runs, key=lambda r: (r[1][0], r[0]))


def _ground(path, sheet, positions):
    points = []
    tree = cKDTree(positions)
    lo, hi = positions.min(0) - 0.70, positions.max(0) + 0.70
    with (
        zipfile.ZipFile(path) as archive,
        archive.open(sheet + ".las") as stream,
        laspy.open(stream) as las,
    ):
        for chunk in las.chunk_iterator(500_000):
            x, y = np.asarray(chunk.x), np.asarray(chunk.y)
            ids = np.flatnonzero(
                (x >= lo[0])
                & (x <= hi[0])
                & (y >= lo[1])
                & (y <= hi[1])
                & (chunk.classification == 2)
            )
            if len(ids):
                ids = ids[
                    tree.query(np.c_[x[ids], y[ids]], distance_upper_bound=0.70)[0]
                    < 0.70
                ]
                points.append(
                    np.column_stack(
                        [
                            a[ids]
                            for a in (x, y, np.asarray(chunk.z), chunk.point_source_id)
                        ]
                    )
                )
    return np.vstack(points) if points else np.empty((0, 4))


def _evidence(data, rim, runs):
    footprint = [rim[rows, k, :2] for k, rows in runs]
    sheets = [sorted(survey.tiles(sh.LineString(xy).buffer(0.70))) for xy in footprint]
    fingerprints = {}
    hits = []
    for sheet in sorted(set().union(*sheets)):
        path = (
            data / "raw/2019/LP/Ground/08" / sheet[2:4] / sheet[4:6] / (sheet + ".zip")
        )
        fingerprints[sheet] = None
        if path.is_file():
            positions = np.vstack(
                [
                    xy
                    for xy, keys in zip(footprint, sheets, strict=True)
                    if sheet in keys
                ]
            )
            hits.append(_ground(path, sheet, positions))
            fingerprints[sheet] = project.sha(path)
    ground = np.unique(np.vstack(hits), axis=0) if hits else np.empty((0, 4))
    return ground, fingerprints, sheets


def _pairs(rim, left, tree, runs, ground):
    """Nearest of *all* rows, both sides, before testing the flagged subset."""
    dist, idx = tree.query(ground[:, :2])
    row, side = np.divmod(idx, 2)
    delta = ground[:, :2] - rim[row, side, :2]
    offset = (delta * left[row]).sum(1) * (side * 2 - 1)
    lookup = np.full(rim.shape[:2], -1, int)
    for i, (k, rows) in enumerate(runs):
        lookup[rows, k] = i
    group = lookup[row, side]
    take = (dist <= MAX_DISTANCE) & (offset >= 0.05) & (offset <= 0.25) & (group >= 0)
    return ground[take], row[take], group[take]


def _compare(ground, left, meshes):
    if not len(ground):
        return np.empty(0), np.empty(0)
    xy = ground[:, :2]
    tree = cKDTree(xy)
    reach = np.hypot(RADIUS, WIDTH / 2) + 0.01
    triangles = np.vstack([a for mesh in meshes for a in _near(mesh, tree, reach)])
    surface = Contact(triangles)
    forward = left[:, ::-1] * [1, -1]
    corners = np.stack(
        [
            xy + a * forward * RADIUS + b * left * WIDTH / 2
            for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        ],
        axis=1,
    )
    patch = sh.coverage_union_all(surface.tree.geometries)
    sh.prepare(patch)
    _require(sh.covers(patch, sh.polygons(corners)).all(), "Incomplete tyre footprint")
    z = _height(surface, xy)
    _require(np.isfinite(z).all(), "Unpaired collision surface")
    axle = surface.support(xy, forward, left, RADIUS, WIDTH)
    return ground[:, 2] - (axle - RADIUS), ground[:, 2] - z


def _site(run, station, rows, wheel, surface, missing):
    k, selected = run
    first, last = map(int, selected[[0, -1]])
    n = len(rows)
    med, p90 = np.percentile(wheel, [50, 90]).tolist() if n else (None, None)
    m, p = np.percentile(surface, [50, 90]).tolist() if n else (None, None)
    severity = (
        "no_data"
        if not n
        else "high"
        if n >= 20 and m >= 0.15 and not missing
        else "review"
    )
    return {
        "side": SIDES[k],
        "start_m": float(station[first]),
        "end_m": float(station[last]),
        "first_row": first,
        "last_row": last,
        "rows": len(selected),
        "covered_rows": len(np.unique(rows)),
        "observations": n,
        "median_m": med,
        "p90_m": p90,
        "surface_median_m": m,
        "surface_p90_m": p,
        "severity": severity,
        "missing_sheets": missing,
    }


def review(folder, data=Path("data")):
    report, station, rim, terrain, pavement = _control(folder, data)
    left = rim[:, 1, :2] - rim[:, 0, :2]
    left /= np.linalg.norm(left, axis=1)[:, None]
    tree = cKDTree(rim[:, :, :2].reshape(-1, 2))
    xy = (
        rim[:, :, None, :2]
        + left[:, None, None]
        * np.array([-1, 1])[None, :, None, None]
        * OFFSETS[None, None, :, None]
    )
    levels = (
        _height(Contact(np.vstack(list(_near(terrain, tree, 0.46)))), xy)
        - rim[:, :, 2, None]
    )
    _require(np.isfinite(levels).all(), "Missing terrain at a screening probe")
    runs = _runs(levels)
    ground, report["lp_sha256"], sheets = _evidence(data, rim, runs)
    hits, rows, group = _pairs(rim, left, tree, runs, ground)
    wheel, surface = _compare(hits, left[rows], (terrain, pavement))
    report["sites"] = []
    for idx, run in enumerate(runs):
        selected = group == idx
        missing = [s for s in sheets[idx] if report["lp_sha256"][s] is None]
        report["sites"].append(
            _site(
                run,
                station,
                rows[selected],
                wheel[selected],
                surface[selected],
                missing,
            )
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path, help="Prepared stage IR directory")
    parser.add_argument(
        "--data", type=Path, default=Path("data"), help="Existing local survey root"
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="New private JSON report"
    )
    args = parser.parse_args()
    _require(
        args.output.suffix.lower() == ".json" and not args.output.exists(),
        "Supply a new report.json path",
    )
    inputs = (args.stage, args.data / "raw", args.data / "processed")
    _require(
        not any(args.output.resolve().is_relative_to(p.resolve()) for p in inputs),
        "Keep reports outside the prepared stage and survey inputs",
    )
    report = review(args.stage, args.data)
    result = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf8") as out:
        out.write(result + "\n")


if __name__ == "__main__":
    main()
