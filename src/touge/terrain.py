"""Build a single surveyed terrain surface around the serialized Stage IR road."""

import argparse
import json
import tomllib
import warnings
import zipfile
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import laspy
import numpy as np
import shapely as sh
import trimesh
from scipy.spatial import Delaunay, cKDTree
from shapely.affinity import translate

from . import survey


def interpolate(tree, heights, xy):
    """Inverse-distance weighting with large deviations from the median trimmed."""
    radius, idx = tree.query(xy, k=8)
    values = heights[idx]
    mid = np.median(values, axis=-1, keepdims=True)
    w = 1 / (radius**2 + 0.04**2)
    w *= np.minimum(1, 0.25 / np.maximum(abs(values - mid), 1e-6))
    return (w * values).sum(axis=-1) / w.sum(axis=-1), radius[..., 0]


def strips(
    grid, origin, ground, distances=(0, 0.18, 0.4, 0.75, 1.25, 2, 3, 4.5, 6.5, 9, 12)
):
    """Interpolate elevation from surveyed class 2 returns around each side.

    Geometry arrives in east, absolute height, south. Project only the lookup
    coordinates to the source ENU system and keep pavement corners unchanged.
    """
    d = np.asarray(distances, dtype=float)
    if len(d) < 2 or d[0] != 0 or not np.isfinite(d).all() or np.any(np.diff(d) <= 0):
        raise ValueError("Expected increasing positive offsets after zero")
    if len(ground) < 8 or not np.isfinite(ground).all():
        raise ValueError("Insufficient terrain observations")
    across = grid[:, -1] - grid[:, 0]
    across[:, 1] = 0
    across /= np.linalg.norm(across, axis=1)[:, None]
    tree = cKDTree(ground[:, :2])
    parts = []
    errors = []
    for col, sign in [(0, -1), (-1, 1)]:
        edge = grid[:, col]
        side = edge[:, None] + across[:, None] * d[None, :, None] * sign
        xy = side[:, 1:, [0, 2]] * [1, -1] + origin
        side[:, 1:, 1], distance = interpolate(tree, ground[:, 2], xy)
        errors.append(distance)
        parts.append(side[:, ::-1] if sign == -1 else side)
    nearest = np.stack(errors)
    if nearest.max() > 5:
        raise ValueError("Unsupported terrain more than 5 m from observed ground")
    return *parts, {
        "extension_m": float(d[-1]),
        "sample_count": int(nearest.size),
        "over_1m_from_ground": int((nearest > 1).sum()),
        "nearest_ground_m": np.percentile(nearest, [50, 95, 100]).tolist(),
    }


def perimeter(grid):
    """All pavement boundary vertices, CCW in east/north, no repeated corners."""
    return np.vstack([grid[:, 0], grid[-1, 1:], grid[-2::-1, -1], grid[0, -2:0:-1]])


def _samples(road, shell, clearance, *, profile="source"):
    """Staggered sampling with denser bands near the road, shared between bends."""
    inside = road.buffer(clearance)
    samples = []
    # Keep free samples outside the diameter circles of boundary segments.
    # The boundary edges will then appear in the Delaunay triangulation.
    safe = shell.buffer(-2.1)
    bands = {
        "source": ((0.24, 2.5), (0.50, 9), (1, 28), (2, 70), (4, 140), (6, None)),
        "long": ((0.56, 2.5), (0.95, 8), (1.8, 24), (3.6, 58), (5.5, None)),
    }
    for step, limit in bands[profile]:
        outside = safe if limit is None else road.buffer(limit)
        ring = outside.difference(inside).intersection(safe)
        inside = outside
        if ring.is_empty:
            continue
        xmin, ymin, xmax, ymax = ring.bounds
        xs = np.arange(np.floor(xmin / step), np.ceil(xmax / step) + 1)
        ys = np.arange(np.floor(ymin / step), np.ceil(ymax / step) + 1)
        sh.prepare(ring)
        # Long routes often run diagonally across a very large empty rectangle.
        # Select 128 by 128 cell blocks conservatively on the same lattice.
        if profile == "long":
            starts = np.arange(0, len(xs), 128)
            x0 = xs[starts]
            indices = np.arange(len(xs)) // 128
        for start in range(0, len(ys), 128):
            y = ys[start : start + 128, None]
            x = xs
            if profile == "long":
                boxes = sh.box(
                    (x0 - 1) * step,
                    (y[0, 0] - 1) * step,
                    (x0 + 129) * step,
                    (y[-1, 0] + 1) * step,
                )
                x = xs[sh.intersects(ring, boxes)[indices]]
                if not len(x):
                    continue
            x = x[None, :] + (y % 2) / 2
            i, j = np.nonzero(sh.contains_xy(ring, x * step, y * step))
            samples.append(np.column_stack([x[i, j], y[i, 0]]) * step)
    return np.vstack(samples)


def _region(grid, reach, radii, park=None):
    """Request the road buffer plus any larger circles around the two gates."""
    if not np.isfinite([reach, *radii]).all() or reach <= 0 or min(radii) < 0:
        raise ValueError("Expected positive terrain reach and nonnegative radii")
    road = sh.Polygon(perimeter(grid)[:, [0, 2]].astype(float) * [1, -1])
    if not road.is_valid or not road.exterior.is_ccw:
        raise ValueError("Invalid pavement perimeter")
    request = road.buffer(reach)
    for row, radius in zip((grid[0], grid[-1]), radii, strict=True):
        if radius > reach:
            center = row[[0, -1]].astype(float).mean(axis=0)[[0, 2]] * [1, -1]
            request = request.union(sh.Point(center).buffer(radius, quad_segs=64))
    if park is not None:
        vertices = np.asarray(park, dtype=float)
        if vertices.shape != (4, 2) or not np.isfinite(vertices).all():
            raise ValueError("Expected four finite service park corners")
        pad = sh.Polygon(vertices)
        if (
            not pad.is_valid
            or pad.area <= 0
            or pad.area > 250_000
            or pad.distance(road) < 40
            or not request.intersects(pad)
        ):
            raise ValueError(
                "Review service park position against the road and terrain"
            )
        request = request.union(pad.buffer(50, quad_segs=32))
    return road, sh.Polygon(request.exterior)


def _clip(road, request, origin, footprint):
    coverage = translate(footprint, xoff=-origin[0], yoff=-origin[1]).buffer(
        -1, join_style="mitre"
    )
    area = request.intersection(coverage)
    parts = [p for p in sh.get_parts(area) if p.contains(road)]
    if len(parts) != 1 or len(parts[0].interiors):
        raise ValueError("Terrain sheets must contain the entire road without gaps")
    shell = sh.orient_polygons(sh.segmentize(parts[0].simplify(0.65), 4))
    sh.prepare(road)
    if sh.dwithin(road, shell.exterior, 4) and road.distance(shell.exterior) < 4:
        raise ValueError("Terrain survey ends too close to pavement")
    return shell


def _minimum_reach(road, shell):
    """Index short runs to compare every segment of two long perimeters."""

    def runs(boundary):
        xy = np.asarray(boundary.coords)
        return [sh.LineString(xy[i : i + 65]) for i in range(0, len(xy) - 1, 64)]

    if len(road.exterior.coords) < 8192:
        return road.distance(shell.exterior)
    tree = sh.STRtree(runs(road.exterior))
    _, distances = tree.query_nearest(runs(shell.exterior), return_distance=True)
    return float(distances.min())


def terrain_mesh(
    grid,
    origin,
    ground,
    footprint,
    reach=180,
    radii=(0, 0),
    *,
    profile="source",
    park=None,
):
    """Adaptive Delaunay terrain with the exact road perimeter as its hole.

    The hull and road are in local east/north metres during triangulation.
    Only the lookup coordinates use the absolute plane of the source points.
    """
    if profile not in ("source", "long"):
        raise ValueError("Unknown terrain profile")
    if len(ground) < 8 or not np.isfinite(ground).all():
        raise ValueError("Insufficient terrain observations")
    grid = np.asarray(grid, dtype="<f4")
    edge = perimeter(grid)
    inner = edge[:, [0, 2]].astype(float) * [1, -1]
    road, request = _region(grid, reach, radii, park)
    shell = _clip(road, request, origin, footprint)
    outer = np.asarray(shell.exterior.coords)[:-1]
    clearance = max(
        0.16, 0.55 * np.linalg.norm(inner - np.roll(inner, 1, axis=0), axis=1).max()
    )
    interior = _samples(road, shell, clearance, profile=profile)
    # Snap before triangulation so winding and topology apply to exported floats.
    xy = np.vstack([inner, outer, interior]).astype("<f4").astype(float)
    domain = sh.Polygon(xy[len(inner) : len(inner) + len(outer)], [inner])
    sh.prepare(domain)
    faces = Delaunay(xy).simplices
    centers = xy[faces].mean(axis=1)
    faces = faces[sh.contains_xy(domain, *centers.T)].astype("<u4")
    lookup = xy[len(inner) :] + origin
    del centers
    tree = cKDTree(ground[:, :2])
    heights, radius = np.empty((2, len(lookup)))
    for first in range(0, len(lookup), 100_000):
        block = slice(first, first + 100_000)
        heights[block], radius[block] = interpolate(tree, ground[:, 2], lookup[block])
    del tree
    if radius.max() > 10:
        raise ValueError(
            f"Unsupported terrain {radius.max():.1f} m from nearest observed ground at {lookup[radius.argmax()]}"
        )
    positions = np.vstack(
        [edge, np.c_[xy[len(inner) :, 0], heights, -xy[len(inner) :, 1]]]
    ).astype("<f4")
    info = {
        "target_reach_m": reach,
        "endpoint_radii_m": list(radii),
        "minimum_reach_m": float(_minimum_reach(road, shell)),
        "terrain_area_m2": float(domain.area),
        "sample_count": len(lookup),
        "ground_returns": len(ground),
        "over_1m_from_ground": int((radius > 1).sum()),
        "nearest_ground_m": np.percentile(radius, [50, 95, 100]).tolist(),
    }
    return {"positions": positions, "faces": faces, "outer_count": len(outer)}, info


def _thin_sheet(path, cache):
    """Keep actual ground samples nearest each 50 cm grid centre, in EPSG:6676."""
    with zipfile.ZipFile(path) as z:
        member = z.getinfo(path.stem + ".las")
        dest = cache / f"{path.stem}-{member.CRC:08x}-{member.file_size}.npy"
        if dest.exists():
            return np.load(dest, mmap_mode="r")
        samples = []
        with z.open(member) as stream, laspy.open(stream) as las:
            for points in las.chunk_iterator(500_000):
                take = np.asarray(points.classification) == 2
                if take.any():
                    samples.append(
                        np.column_stack(
                            [v[take] for v in (points.x, points.y, points.z)]
                        )
                    )
        if not samples:
            raise ValueError(f"No ground returns on {path.stem}")
        ground = np.vstack(samples)
        del samples
        if (
            not np.isfinite(ground).all()
            or (np.ptp(ground[:, :2], axis=0) > [402, 302]).any()
        ):
            raise ValueError(f"Invalid FY2019 ground sheet extent on {path.stem}")
        xy = ground[:, :2] * 2
        cell = np.floor(xy).astype(np.int64)
        local = cell - cell.min(axis=0)
        ids = local[:, 0] * (1 + local[:, 1].max()) + local[:, 1]
        dist = np.sum((xy - cell - 0.5) ** 2, axis=1)
        nearest = np.full(ids.max() + 1, np.inf)
        np.minimum.at(nearest, ids, dist)
        # Use the first point in file order to break ties.
        best = np.flatnonzero(dist == nearest[ids])
        choice = np.full(len(nearest), len(ground), dtype=np.int64)
        np.minimum.at(choice, ids[best], best)
        selected = ground[choice[choice < len(ground)]]
        cache.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=cache) as tmp:
            out = Path(tmp) / dest.name
            np.save(out, selected)
            out.replace(dest)
        return np.load(dest, mmap_mode="r")


def _long_ground(paths, cache, area):
    """Aggregate ground just around the selected shell, in absolute metres."""
    mask = area.buffer(12)
    sh.prepare(mask)
    parts = []
    for path in paths:
        points = _thin_sheet(path, cache)
        keep = sh.contains_xy(mask, points[:, 0], points[:, 1])
        if keep.any():
            parts.append(points[keep])
    if not parts:
        raise ValueError("No class 2 terrain in the selected footprint")
    return np.vstack(parts)


def _ground(paths):
    """Read only class 2 from each source archive, beyond the narrow road crop."""
    parts = []
    for path in paths:
        with (
            zipfile.ZipFile(path) as archive,
            archive.open(path.stem + ".las") as stream,
            laspy.open(stream) as las,
        ):
            for points in las.chunk_iterator(300_000):
                keep = np.asarray(points.classification) == 2
                if keep.any():
                    parts.append(
                        np.column_stack(
                            [v[keep] for v in (points.x, points.y, points.z)]
                        )
                    )
    if not parts:
        raise ValueError("No class 2 terrain in the requested sheets")
    return np.vstack(parts)


@dataclass
class _Plan:
    grid: np.ndarray
    origin: np.ndarray
    reach: float
    radii: tuple
    sheets: list
    boxes: dict
    footprint: sh.Geometry
    profile: str
    shell: sh.Geometry
    park: list | None = None


def _plan(stage_dir, cloud_file, sheets=None, *, reach=None, start=None, end=None):
    cloud_file = Path(cloud_file).resolve()
    data = json.loads((stage_dir / "stage.json").read_bytes())
    frame = data["coordinates"]["origin"]
    if frame["crs"] != "EPSG:6676":
        raise ValueError("Terrain must use the source survey frame")
    mesh = trimesh.load_scene(stage_dir / "collision.glb", process=False).geometry[
        "collision"
    ]
    grid = np.asarray(mesh.vertices, dtype="<f4").reshape(
        -1, data["validation"]["columns"], 3
    )
    origin = np.array([frame["easting"], frame["northing"]])
    config = cloud_file.parents[3] / "routes" / (cloud_file.parent.name + ".toml")
    stage = {}
    if config.is_file():
        stage = tomllib.loads(config.read_text(encoding="utf8")).get("stage", {})
    profile = stage.get("terrain_profile", "source")
    if profile not in ("source", "long"):
        raise ValueError("Unknown terrain profile")
    if sheets is None:
        sheets = stage.get("terrain_tiles")
    if sheets is None and profile == "source":
        sheets = list(json.loads(cloud_file.with_suffix(".json").read_bytes()))
    if reach is None:
        reach = stage.get("terrain_reach_m", 180)
    if start is None:
        start = stage.get("terrain_start_radius_m", 0)
    if end is None:
        end = stage.get("terrain_end_radius_m", 0)
    radii = (end, start) if data["id"].endswith("Reverse") else (start, end)
    park = stage.get("park_footprint_en_m")
    road, request = _region(grid, reach, radii, park)
    boxes = survey.tiles(translate(request, xoff=origin[0], yoff=origin[1]))
    if sheets is None:
        sheets = _listed_ground(boxes)
    if not sheets or len(set(sheets)) != len(sheets) or not set(sheets) <= boxes.keys():
        raise ValueError(
            "Expected unique terrain tiles intersecting the requested footprint"
        )
    sheets = sorted(sheets)
    footprint = sh.union_all([boxes[s] for s in sheets])
    # Reject missing coverage before any downloads.
    shell = _clip(road, request, origin, footprint)
    if park and not shell.covers(sh.Polygon(park).buffer(40)):
        raise ValueError(
            "Missing survey coverage under the service park or its transition"
        )
    return _Plan(
        grid, origin, reach, radii, sheets, boxes, footprint, profile, shell, park
    )


def _listed_ground(boxes):
    """Consult only the existing FY2019 inventory. Include any clipped partial sheets."""
    sheets = []
    for code in boxes:
        name = f"2019_LP_Ground_08_{code[2:4]}_{code[4:6]}.json"
        index = survey.RAW / "index" / name
        if not index.exists():
            raise ValueError(
                f"Survey index missing for {code}. Fetch the survey inventory first."
            )
        if code in json.loads(index.read_bytes()):
            sheets.append(code)
    return sheets


def from_survey(stage_dir: Path, cloud_file: Path, sheets=None):
    plan = _plan(stage_dir, cloud_file, sheets)
    paths = [survey.fetch(code, "Ground") for code in plan.sheets]
    if plan.profile == "long":
        area = translate(plan.shell, xoff=plan.origin[0], yoff=plan.origin[1])
        cache = Path(cloud_file).resolve().parents[1] / "terrain-cache" / "halfmetre-v1"
        ground = _long_ground(paths, cache, area)
    else:
        ground = _ground(paths)
    terrain, stats = terrain_mesh(
        plan.grid,
        plan.origin,
        ground,
        plan.footprint,
        plan.reach,
        plan.radii,
        profile=plan.profile,
        park=plan.park,
    )
    stats["tiles"] = plan.sheets
    if plan.profile == "long":
        stats["profile"] = "long"
        stats["ground_sampling"] = (
            "Nearest observed class 2 return to each 0.5 m grid centre"
        )
        stats["omitted_tiles"] = sorted(set(plan.boxes) - set(plan.sheets))
        if stats["omitted_tiles"]:
            warnings.warn(
                f"Terrain clipped to surveyed sheets, minimum reach {stats['minimum_reach_m']:.1f} m. Check vista and park clearance.",
                RuntimeWarning,
                stacklevel=2,
            )
    return terrain, stats


def footprint_report(stage_dir, cloud_file, **options):
    """Plan from the Stage IR and local listing cache. Never fetch an index or survey."""
    plan = _plan(stage_dir, cloud_file, **options)
    road, request = _region(plan.grid, plan.reach, plan.radii, plan.park)
    shell = plan.shell
    absolute = translate(request, xoff=plan.origin[0], yoff=plan.origin[1])
    rows = []
    for code, box in sorted(plan.boxes.items()):
        prefix = f"2019_LP_Ground_08_{code[2:4]}_{code[4:6]}.json"
        listing = survey.RAW / "index" / prefix
        entry = (
            json.loads(listing.read_bytes()).get(code) if listing.is_file() else None
        )
        remaining = None
        if entry:
            path = survey.RAW / entry["key"]
            size = entry["bytes"]
            remaining = 0 if path.is_file() and path.stat().st_size == size else size
        rows.append(
            {
                "tile": code,
                "selected": code in plan.sheets,
                "request_m2": round(absolute.intersection(box).area, 1),
                "download_bytes": remaining,
            }
        )
    return {
        "target_reach_m": plan.reach,
        "endpoint_radii_m": list(plan.radii),
        "minimum_reach_m": round(_minimum_reach(road, shell), 2),
        "requested_land_m2": round(request.area - road.area, 1),
        "selected_land_m2": round(shell.area - road.area, 1),
        "tiles": rows,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Plan terrain coverage from a road-only Stage IR without downloading data."
    )
    parser.add_argument("stage", type=Path, help="e.g. build/hakone/stage")
    parser.add_argument("--reach", type=float, help="trial buffer in metres")
    parser.add_argument(
        "--start-radius",
        type=float,
        help="trial radius around the forward start, in metres",
    )
    parser.add_argument(
        "--end-radius",
        type=float,
        help="trial radius around the forward finish, in metres",
    )
    args = parser.parse_args()
    cloud = Path("data/processed") / args.stage.parent.name / "cloud.npz"
    report = footprint_report(
        args.stage,
        cloud,
        reach=args.reach,
        start=args.start_radius,
        end=args.end_radius,
    )
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
