"""Lightweight ENU survey ride. No game data or builder required."""

import json
import tomllib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.interpolate import CubicSpline
from scipy.spatial import Delaunay, cKDTree

from . import acr, survey, terrain, width


def _faces(rows, columns):
    ids = np.arange(rows * columns).reshape(rows, columns)
    a = ids[:-1, :-1].ravel()
    b = a + columns
    return np.vstack([np.c_[a, b, b + 1], np.c_[a, b + 1, a + 1]])


def _save(dest, kind, points, faces):
    """Same format as stage-model.mjs. Normals are area-weighted."""
    xyz = np.asarray(points, dtype="<f4").reshape(-1, 3)
    indices = np.asarray(faces, dtype="<u4")
    a, b, c = xyz[indices.T]
    normals = np.cross(b - a, c - a)
    if not np.isfinite(xyz).all() or np.any(normals[:, 2] <= 0):
        raise ValueError(f"Invalid or folded {kind} preview triangles")
    vertices = np.zeros((len(xyz), 8), dtype="<f4")
    vertices[:, :3] = xyz
    for column in indices.T:
        np.add.at(vertices[:, 3:6], column, normals)
    n = vertices[:, 3:6]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    file = dest / (kind + ".bin")
    with file.open("wb") as stream:
        vertices.tofile(stream)
        indices.tofile(stream)
    return {
        "kind": kind,
        "file": file.name,
        "vertices": len(xyz),
        "indices": indices.size,
    }


def _sample(mesh, road):
    """Keep the full length including both ends, right-to-left cross sections."""
    s, arc = mesh["station"], road["arc"]
    if (
        len(s) < 2
        or s[0] != 0
        or np.any(np.diff(s) <= 0)
        or abs(s[-1] - arc[-1]) > 0.0001
    ):
        raise ValueError("Survey and road mesh have different station frames")
    stride = max(1, round(0.8 / np.median(np.diff(s))))
    rows = np.unique(np.r_[np.arange(0, len(s), stride), len(s) - 1])
    grid = mesh["vertices"].reshape(len(s), -1, 3)[rows]
    columns = np.unique(np.rint(np.linspace(0, grid.shape[1] - 1, 9)).astype(int))
    grid = grid[:, columns]
    d = s[rows]
    values = mesh["widths"][rows]
    axis = CubicSpline(arc, road["xy"])(d) - mesh["origin"][:2]
    span = grid[:, -1, :2] - grid[:, 0, :2]
    edges = CubicSpline(arc, road["edges"])(d)
    normal = span / values[:, None]
    lateral = values[:, None] * (columns / columns[-1]) - edges[:, :1]
    z, bank, crown = [
        CubicSpline(arc, road[key])(d)[:, None] for key in ("z", "bank", "crown")
    ]
    height = z + bank * lateral + crown * lateral**2 - mesh["origin"][2]
    if (
        not np.allclose(grid[:, 0, :2] + edges[:, :1] * normal, axis, rtol=0, atol=1e-5)
        or not np.allclose(edges.sum(1), values, rtol=0, atol=1e-5)
        or not np.allclose(grid[:, :, 2], height, rtol=0, atol=1e-5)
        or not np.allclose(
            grid[:, len(columns) // 2], mesh["centerline"][rows], rtol=0, atol=1e-5
        )
    ):
        raise ValueError("Road survey and mesh disagree")
    path = np.column_stack(
        [
            d,
            mesh["centerline"][rows],
            values,
            mesh["grade"][rows] * 100,
            mesh["bank"][rows] * 100,
            np.interp(d, arc, road["s"]),
        ]
    )
    return grid, path, edges, columns / columns[-1]


def _paint(grid, fractions, edges, line, single=None):
    # Nominal display strips clipped at the estimated pavement limit.
    centres = edges[:, :1] + np.c_[-line[:, 0], np.zeros(len(line)), line[:, 1]]
    parts, triangles = [], []
    for i, centre in enumerate(centres.T):
        f = np.clip((centre[:, None] + [-0.075, 0.075]) / edges.sum(1)[:, None], 0, 1)
        j = np.clip(np.searchsorted(fractions, f) - 1, 0, len(fractions) - 2)
        t = (f - fractions[j]) / (fractions[j + 1] - fractions[j])
        k = np.arange(len(grid))[:, None]
        strip = grid[k, j] + (grid[k, j + 1] - grid[k, j]) * t[..., None]
        strip[:, :, 2] += 0.007
        use = np.diff(f, axis=1).ravel() > 0.001
        if i == 1 and single is not None:
            use &= ~single
        faces = _faces(len(grid), 2)
        parts.append(strip.reshape(-1, 3))
        triangles.append(faces[use[faces // 2].all(1)] + 2 * i * len(grid))
    return np.vstack(parts), np.vstack(triangles)


def _ground(file, grid, origin):
    # A shared triangulation between adjacent bends avoids folding strips.
    rim = terrain.perimeter(grid)
    polygon = sh.Polygon(rim[:, :2])
    if not polygon.is_valid:
        raise ValueError("Self-intersection in sampled pavement")
    samples = grid[::2, :, :2]
    side = samples[:, -1] - samples[:, 0]
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    candidates = np.vstack(
        [
            samples[:, col, None]
            + sign * side[:, None] * np.arange(1, 29, 1.5)[None, :, None]
            for col, sign in [(0, -1), (-1, 1)]
        ]
    )
    xy = np.unique(np.rint(candidates.reshape(-1, 2) / 1.5), axis=0) * 1.5
    exclusion = polygon.buffer(0.75)
    sh.prepare(exclusion)
    xy = xy[~sh.contains_xy(exclusion, *xy.T)]
    with np.load(file) as cloud:
        ids = np.flatnonzero(cloud["cls"] == 2)
        if len(ids) < 8:
            return None
        # Bound the tree cost on longer passes. This only affects the verges.
        ground = cloud["p"][ids[:: max(1, int(np.ceil(len(ids) / 1_500_000)))]] - origin
    z, radius = terrain.interpolate(cKDTree(ground[:, :2]), ground[:, 2], xy)
    keep = radius < 2.0
    if not keep.any():
        return None
    vertices = np.vstack([rim, np.c_[xy[keep], z[keep]]])
    faces = Delaunay(vertices[:, :2]).simplices
    triangles = vertices[faces, :2]
    sh.prepare(polygon)
    outside = ~sh.contains_xy(polygon, *triangles.mean(axis=1).T)
    # Keep gaps in the survey visible instead of spanning them with a triangle.
    short = (np.linalg.norm(triangles - np.roll(triangles, 1, axis=1), axis=2) < 4).all(
        1
    )
    faces = faces[outside & short]
    return (vertices, faces) if len(faces) else None


def _gutters(features, origin, frame, end):
    """Project resolved survey traces into the ride's ENU frame."""
    runs = []
    for feature in features:
        p = feature["properties"]
        if (
            p.get("category") != "drainage_channel"
            or p.get("skip")
            or not p.get("samples")
        ):
            continue
        points = np.array(p["samples"], dtype=float)
        if (
            p.get("side") not in ("left", "right")
            or p.get("frame", frame) != frame
            or points.ndim != 2
            or points.shape[1] != 4
            or len(points) < 2
            or not np.isfinite(points).all()
            or np.any(np.diff(points[:, 0]) <= 0)
            or points[0, 0] < 0
            or points[-1, 0] > end + 0.01
        ):
            raise ValueError("Invalid gutter samples or stale survey frame")
        points[:, 1:] -= origin
        runs.append(
            {
                "side": p["side"],
                "samples": points.round(4).tolist(),
                "confidence": p.get("confidence"),
                "median_dip_m": p.get("median_dip_m"),
                "holdout_windows": p.get("holdout_windows"),
                "holdout_dips": p.get("holdout_dips"),
            }
        )
    return sorted(runs, key=lambda r: r["samples"][0][0])


def _trees(features, grid, origin):
    result = []
    road = sh.Polygon(terrain.perimeter(grid)[:, :2])
    corridor = road.buffer(26).difference(road.buffer(2))
    sh.prepare(corridor)
    for feature in features:
        p = feature["properties"]
        if (
            p.get("method") != "canopy_peak"
            or p.get("skip")
            or not p.get("height_m")
            or p.get("ground_z_m") is None
        ):
            continue
        x, y = (
            survey.FWD.transform(*feature["geometry"]["coordinates"][:2]) - origin[:2]
        )
        if sh.contains_xy(corridor, x, y):
            result.append(
                [
                    round(float(x), 3),
                    round(float(y), 3),
                    round(float(p["ground_z_m"] - origin[2]), 3),
                    p["height_m"],
                    (p.get("width_m") or 4) / 2,
                ]
            )
    return result


def export(folder: Path, dest: Path):
    """Write a standalone ride directory for site/pass.html?project=ID&s=0."""
    config = (
        folder.parents[2] / "routes" / (folder.name + ".toml")
        if len(folder.parents) >= 3
        else None
    )
    project = (
        tomllib.loads(config.read_text(encoding="utf8"))
        if config and config.is_file()
        else {}
    )
    stage = project.get("stage", {})
    with np.load(folder / "road.npz") as road, np.load(folder / "mesh.npz") as mesh:
        grid, path, edges, fractions = _sample(mesh, road)
        origin = mesh["origin"]
        arc = road["arc"]
        frame = width.frame_id(road)
        lines = CubicSpline(arc, road["line"])(path[:, 0])
        ranges = road["single_lane"].tolist() if "single_lane" in road else []
        single = np.zeros(len(path), bool)
        for start, end in ranges:
            single |= (path[:, 7] >= start) & (path[:, 7] <= end)
        flagged = [
            [float(arc[i]), float(arc[j - 1])]
            for i, j in width.intervals(road["flags"])
        ]
    audit = folder / "width-audit.json"
    warnings = [[a, b, "Survey review"] for a, b in flagged]
    if audit.exists():
        report = json.loads(audit.read_bytes())
        if report["summary"]["frame"] != frame:
            raise ValueError("Stale width report for pass preview")
        warnings = [[r["start"], r["end"], r["reason"]] for r in report["runs"]]
    scenery = folder / "scenery.geojson"
    features = json.loads(scenery.read_bytes())["features"] if scenery.exists() else []
    gutters = _gutters(features, origin, frame, arc[-1])
    dest.mkdir(parents=True, exist_ok=True)
    meshes = [_save(dest, "road", grid, _faces(*grid.shape[:2]))]
    if (folder / "cloud.npz").exists():
        land = _ground(folder / "cloud.npz", grid, origin)
        if land:
            meshes.insert(0, _save(dest, "ground", *land))
    meshes.append(_save(dest, "paint", *_paint(grid, fractions, edges, lines, single)))
    index = {
        "project": folder.name,
        "guide": project.get("guide", folder.name),
        "name": stage.get("name", folder.name),
        "frame": frame,
        "single_lane": ranges,
        "origin": origin.tolist(),
        "path": path.round(5).tolist(),
        "meshes": meshes,
        "gutters": gutters,
        "trees": _trees(features, grid, origin)
        if meshes[0]["kind"] == "ground"
        else [],
        "warnings": warnings,
        "credit": stage.get(
            "route_credit", acr.HAKONE_CREDITS[0] if folder.name == "hakone" else ""
        ),
    }
    (dest / "index.json").write_text(
        json.dumps(index, separators=(",", ":"), ensure_ascii=False, allow_nan=False),
        encoding="utf8",
    )
    return index
