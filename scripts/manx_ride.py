"""Build the local Blackboards survey ride after touge generate --project blackboards."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from rasterio.windows import Window
from scipy.spatial import Delaunay

from touge import acr, geotiff, pass_preview, project, terrain
from touge.dtm import open_dtm


def _check_join(grid, vertices, faces):
    """Every road boundary edge must have one opposite neighbour in float32."""
    rim = terrain.perimeter(grid).astype("<f4")
    n = len(rim)
    if not np.array_equal(rim, vertices[:n].astype("<f4")):
        raise ValueError("Detached ground and road positions")
    a, b = faces.ravel(), np.roll(faces, -1, axis=1).ravel()
    shared = (a < n) & (b < n)
    a, b = a[shared], b[shared]
    if np.any((a + 1) % n == b) or not np.array_equal(
        np.sort(a[(b + 1) % n == a]), np.arange(n)
    ):
        raise ValueError("Missing, duplicated or reversed ground edge at the road")


def _ground(raster, grid, origin):
    """Join the native DTM centres to the exact road rim in local ENU metres."""
    rim = terrain.perimeter(grid).astype("<f4")
    road = sh.Polygon(rim[:, :2])
    if not road.is_valid:
        raise ValueError("Self-intersecting pavement")
    src = raster.dataset
    t = src.transform
    z = raster.read(Window(0, 0, src.width, src.height))
    row, col = np.indices(z.shape)
    east, north = t @ (col + 0.5, row + 0.5)
    points = np.column_stack([east.ravel(), north.ravel(), z.ravel()]) - origin
    # Leave room to meet the smoothed pavement without a near-vertical step.
    # Keep missing centres in the triangulation so it cannot fill coastal gaps.
    clearance = road.buffer(6)
    sh.prepare(clearance)
    keep = ~sh.contains_xy(clearance, *points[:, :2].T) | ~np.isfinite(points[:, 2])
    vertices = np.vstack([rim, points[keep]]).astype("<f4")
    faces = Delaunay(vertices[:, :2]).simplices
    faces = faces[np.isfinite(vertices[faces, 2]).all(axis=1)]
    xy = vertices[faces, :2].astype(float)
    sh.prepare(road)
    outside = ~sh.contains_xy(road, *xy.mean(axis=1).T)
    sides = np.linalg.norm(xy - np.roll(xy, 1, axis=1), axis=2)
    # Allow for rounding local coordinates to float32, never span a missing cell.
    faces = faces[outside & (sides.max(axis=1) <= np.hypot(t.a, t.e) + 0.002)]
    ids, compact = np.unique(faces.ravel(), return_inverse=True)
    vertices, faces = vertices[ids], compact.reshape(-1, 3)
    _check_join(grid, vertices, faces)
    return vertices, faces


def _bridges(line, station, distance):
    """OSM ways 833216640, 28663407, 25986612, 28663410 in the 2026-12-28 guide."""
    xy = np.asarray(line.coords)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    ends = np.array([[14, 15], [95, 98], [126, 127], [197, 205]])
    expected = [
        [206.98, 222.46],
        [1818.38, 1831.20],
        [2266.11, 2288.66],
        [4447.16, 4484.68],
    ]
    if len(arc) <= ends.max() or not np.allclose(
        arc[ends], expected, atol=0.01, rtol=0
    ):
        raise ValueError("Guide changed. Recheck mapped bridge endpoints.")
    return [
        [a, b, "Mapped bridge · deck height and shape unverified"]
        for a, b in np.interp(arc[ends], station, distance).round(3).tolist()
    ]


def _road(mesh, stage, demo):
    origin = mesh["origin"]
    grid = mesh["vertices"].reshape(len(mesh["station"]), -1, 3)
    centre = grid[:, grid.shape[1] // 2]
    distance = np.r_[
        0, np.cumsum(np.linalg.norm(np.diff(centre[:, :2], axis=0), axis=1))
    ]
    ref = stage["coordinates"]["origin"]
    if (
        ref != {"crs": demo["crs"], "easting": origin[0], "northing": origin[1]}
        or acr._position_digest(acr._ir(grid, origin[2]))
        != stage["validation"]["position_sha256"]
        or not np.array_equal(mesh["faces"], pass_preview._faces(*grid.shape[:2]))
        or not np.array_equal(
            np.c_[distance, centre + origin].round(6), demo["samples"]
        )
        or not np.allclose(mesh["widths"], demo["width_m"])
        or not np.array_equal(
            mesh["station"], np.linspace(0, demo["length_m"], len(centre))
        )
    ):
        raise ValueError("Road mesh, stage and GeoTIFF preview disagree")
    path = np.c_[
        distance,
        centre,
        mesh["widths"],
        np.gradient(centre[:, 2], distance) * 100,
        np.zeros_like(distance),
        mesh["station"],
    ]
    return grid, path


def export():
    raw = Path("data/raw/blackboards")
    folder = Path("data/processed/blackboards")
    stage_file = Path("build/blackboards/stage/stage.json")
    dest = Path("site/generated/projects/blackboards/ride")
    demo = json.loads((folder / "demo/geotiff.json").read_bytes())
    stage = json.loads(stage_file.read_bytes())
    inputs = [
        raw / "ground.tif",
        raw / "route.geojson",
        Path("routes/blackboards.toml"),
    ]
    if (
        demo["inputs_sha256"] != geotiff.hashes(inputs)
        or demo["export_sha256"]["stage.json"] != project.sha(stage_file)
        or demo["crs"] != "EPSG:32630"
        or demo["start_m"] != 0
        or demo["length_m"] != demo["guide_metres"]
        or demo["resolution_m"] != [20, 20]
        or demo["width_m"] != 5
        or demo["timing"] != [gate["distance"] for gate in stage["timing"]]
    ):
        raise ValueError(
            "Unexpected Blackboards inputs or stage. Regenerate the project."
        )
    with np.load(folder / "mesh.npz") as mesh, open_dtm(raw / "ground.tif") as raster:
        grid, path = _road(mesh, stage, demo)
        origin = mesh["origin"]
        line, _ = geotiff.guide(raw / "route.geojson", raster)
        warnings = _bridges(line, path[:, 7], path[:, 0])
        land = _ground(raster, grid, origin)
        faces = mesh["faces"]

    dest.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest) as temp:
        tmp = Path(temp)
        meshes = [
            pass_preview._save(tmp, "ground", *land),
            pass_preview._save(tmp, "road", grid, faces),
        ]
        index = {
            "project": "blackboards",
            "guide": "blackboards",
            "provider": "geotiff",
            "name": demo["name"],
            "frame": demo["export_sha256"]["stage.json"][:20],
            "origin": origin.tolist(),
            "path": path.round(5).tolist(),
            "timing": demo["timing"],
            "meshes": meshes,
            "single_lane": [],
            "gutters": [],
            "trees": [],
            "warnings": warnings,
            "credit": " · ".join(demo["credits"]),
            "limits": (
                "Proposed road on a smoothed OpenStreetMap alignment. "
                "20 m terrain joins the assumed 5 m road at both edges. "
                "Missing coastal terrain is omitted. Bridge decks, camber and "
                "timing locations are unverified. " + demo["vertical"]
            ),
        }
        (tmp / "index.json").write_text(
            json.dumps(
                index, separators=(",", ":"), ensure_ascii=False, allow_nan=False
            ),
            encoding="utf8",
        )
        for name in ("ground.bin", "road.bin", "index.json"):
            (tmp / name).replace(dest / name)
    return index


if __name__ == "__main__":
    ride = export()
    print(f"{ride['path'][-1][0]:.2f} m · {len(ride['warnings'])} mapped bridges")
    print("http://127.0.0.1:8711/pass.html?project=blackboards&s=0")
