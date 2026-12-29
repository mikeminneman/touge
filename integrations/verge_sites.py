"""Procedural WebGL verge proposals. Never write back to a survey or a Stage IR.

All distances are metres. Positions are ENU relative to the preview origin in
EPSG:6676 with the original survey Z. Stations follow the forward timed midpoint.
"""

import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from touge.acr import _require
from touge.rail_review import alignment, coverage
from touge.survey import FWD
from touge.terrain import perimeter

if __package__:
    from . import rail_ground, stage_preview
else:
    import rail_ground
    import stage_preview


LOW_COVER = ("ハコネダケ群落", "岩角地・風衝地低木群落")


def _mesh(folder, index, name):
    (entry,) = [m for m in index["meshes"] if m["name"] == name]
    raw = (folder / (name + ".bin")).read_bytes()
    n, count = entry["vertices"], entry["indices"]
    _require(
        entry["file"] == name + ".bin"
        and hashlib.sha256(raw).hexdigest() == entry["sha256"]
        and len(raw) == n * 32 + count * 4,
        f"Stale preview mesh {name}",
    )
    vertices = np.frombuffer(raw, "<f4", count=n * 8).reshape(-1, 8)[:, :3]
    faces = np.frombuffer(raw, "<u4", offset=n * 32).reshape(-1, 3)
    _require(np.isfinite(vertices).all() and faces.max() < n, "Invalid preview mesh")
    return vertices.astype(float), faces


def _surface(vertices, faces, xy):
    """Barycentric height and steepest local grade. No extrapolation over holes."""
    tree = sh.STRtree(sh.points(xy))
    low = np.full(len(xy), np.inf)
    high = np.full(len(xy), -np.inf)
    slope = np.full(len(xy), np.nan)
    for start in range(0, len(faces), 32768):
        tri = vertices[faces[start : start + 32768]]
        bounds = np.hstack([tri[:, :, :2].min(1), tri[:, :, :2].max(1)])
        f, i = tree.query(sh.box(*bounds.T))
        a, b, c = tri[f].transpose(1, 0, 2)
        u, v = b - a, c - a
        n = np.cross(u, v)
        _require(np.all(np.abs(n[:, 2]) > 1e-12), "Vertical ground triangle")
        x, y = (xy[i] - a[:, :2]).T
        s = (x * v[:, 1] - y * v[:, 0]) / n[:, 2]
        t = (y * u[:, 0] - x * u[:, 1]) / n[:, 2]
        keep = (s >= -1e-9) & (t >= -1e-9) & (s + t <= 1 + 1e-9)
        z = (a[:, 2] + s * u[:, 2] + t * v[:, 2])[keep]
        np.minimum.at(low, i[keep], z)
        np.maximum.at(high, i[keep], z)
        grade = np.hypot(n[:, 0], n[:, 1]) / np.abs(n[:, 2])
        np.fmax.at(slope, i[keep], grade[keep])
    _require(np.all(high - low < 1e-4), "Overlapping ground heights")
    return np.where(np.isfinite(low), low, np.nan), slope


def _patches(path, left, rng):
    """Stagger bands in loose patches. The road edge and cable both run forward."""
    distance = np.r_[0, np.linalg.norm(np.diff(path[:, :2], axis=0), axis=1).cumsum()]
    _require(np.all(np.diff(distance) > 0), "Zero-length verge segment")
    for kind, (rate, rmin, rmax, hmin, hmax) in enumerate(
        [
            (11, 0.23, 0.44, 0.28, 0.60),
            (4, 0.39, 0.73, 0.65, 1.12),
            (1.6, 0.8, 1.5, 1, 2.2),
        ]
    ):
        start = rng.uniform(0, [0.7, 1.5, 3.0][kind])
        while start < distance[-1]:
            length = min(distance[-1] - start, rng.uniform(2.4, 9.5))
            count = round(rate * length * rng.uniform(0.8, 1.2))
            at = start + rng.uniform(0, length, count)
            radius = rng.uniform(rmin, rmax, count)
            height = rng.uniform(hmin, hmax, count)
            if left:
                depth = rng.uniform([0.5, 1.4, 2.1][kind], [2.8, 5.6, 7.0][kind], count)
            elif kind == 2:
                depth = rng.uniform(2.2, 4.8, count)
            else:
                # On the valley side the shoulder can end very close to the
                # cable. Concentrate smaller tufts on the remaining shelf.
                depth = 0.105 + (1.1 + kind) * rng.random(count) ** 2.6
                radius *= 0.62 + 0.38 * np.minimum(depth, 1)
            centre = np.column_stack([np.interp(at, distance, c) for c in path.T])
            tangent = np.column_stack(
                [
                    np.interp(at + 0.65, distance, c)
                    - np.interp(at - 0.65, distance, c)
                    for c in path[:, :2].T
                ]
            )
            normal = tangent[:, ::-1] * ([-1, 1] if left else [1, -1])
            normal /= np.linalg.norm(normal, axis=1)[:, None]
            xy = centre[:, :2] + (depth + radius)[:, None] * normal
            yield np.column_stack(
                (
                    xy,
                    radius,
                    height,
                    np.full(count, kind),
                    rng.integers(1, 2**24, count),
                    centre[:, 2],
                )
            )
            start += length + rng.uniform([0.35, 1, 4][kind], [1.8, 4, 11][kind])


def _zones(features, origin, xy, allowed):
    hits = np.zeros(len(xy), bool)
    zones = []
    for p in features.values():
        if (
            p["category"] != "vegetation_zone"
            or p["vegetation"] not in allowed
            or p.get("skip")
        ):
            continue
        poly = sh.transform(
            sh.geometry.shape(p["footprint"]),
            lambda a: np.array(FWD.transform(*a.T)).T - origin[:2],
        )
        _require(poly.is_valid, "Invalid vegetation footprint")
        mask = sh.contains_xy(poly, *xy.T)
        if mask.any():
            zones.append(
                (
                    {
                        k: p[k]
                        for k in (
                            "id",
                            "vegetation",
                            "source_year",
                            "confidence",
                            "attribution",
                        )
                    },
                    mask,
                )
            )
            hits |= mask
    return hits, zones


def _station(path, xy):
    """Project onto either neighbouring segment of the closest midpoint sample."""
    near = cKDTree(path[:, 1:3]).query(xy)[1]
    i = np.clip(near[:, None] + [-1, 0], 0, len(path) - 2)
    a, d = path[i], path[i + 1] - path[i]
    offset = xy[:, None] - a[:, :, 1:3]
    segment = d[:, :, 1:3]
    t = np.clip((offset * segment).sum(2) / (segment**2).sum(2), 0, 1)
    error = np.linalg.norm(offset - t[:, :, None] * segment, axis=2)
    return (a + t[:, :, None] * d)[np.arange(len(xy)), error.argmin(1), 0]


def _clear_of_gaps(station, radius, openings):
    ok = np.ones(len(station), bool)
    for a, b in openings:
        ok &= (station + radius < a - 0.8) | (station - radius > b + 0.8)
    return ok


def _supported(z, grade, h, anchor_z, left):
    """Reject a missing or steep root and inspect four points around its spread."""
    supported = grade.max(1) < 1.25
    supported &= np.abs(z - z[:, :1]).max(1) < h * 0.84
    return supported & np.where(
        left, z[:, 0] >= anchor_z - 0.08, z[:, 0] + h < anchor_z + 0.22
    )


def _distance(paths, points):
    """Nearest plan segment. Retain breaks instead of bridging disjoint runs."""
    segments = np.concatenate(
        [np.stack([a[:-1, :2], a[1:, :2]], axis=1) for a in paths]
    )
    tree = sh.STRtree(sh.linestrings(segments))
    (i, _), distance = tree.query_nearest(
        points, all_matches=False, return_distance=True
    )
    result = np.zeros(len(points))
    result[i] = distance
    return result


def _terminal_clearance(xy, radius, bottom, floor):
    _require(np.isfinite(floor).all(), "Unsupported cable")
    buried = bottom[floor > bottom[:, 2], :2]
    if len(buried):
        return buried, cKDTree(buried).query(xy)[0] - radius
    return buried, np.full(len(xy), np.inf)


def _checked(file, digest):
    _require(stage_preview.sha(file) == digest, f"Wrong input {file.name}")
    return json.loads(file.read_bytes())


def _survey(index, review):
    """Bind the review to the preview's survey, stage, frame and camera path."""
    prepared = Path(json.loads((review / "source.json").read_bytes())["prepared"])
    hashes = index["hashes"]
    stage = _checked(prepared / "stage.json", hashes["stage.json"])
    widths = _checked(review / "width.json", hashes["width.json"])
    scenery = _checked(review / "scenery.geojson", hashes["scenery.geojson"])
    stage_preview.require_frame(widths, stage["id"], scenery)
    _require(
        index["axes"] == "ENU"
        and index["frame"] == widths["frame"]
        and not scenery.get("unmatched_overrides")
        and stage["validation"]["roadside"]["scenery_sha256"]
        == hashes["scenery.geojson"]
        and stage_preview.sha(review / "mesh.npz") == hashes["mesh.npz"],
        "Wrong verge frame or stale survey",
    )
    with np.load(review / "mesh.npz") as mesh:
        axis = alignment(stage, mesh)
        path, length = stage_preview.station_path(stage, mesh)
        origin = mesh["origin"]
        grid = mesh["vertices"].reshape(len(path), -1, 3)
    _require(
        np.array_equal(path, index["path"])
        and np.array_equal(origin, index["origin"])
        and length == index["length"],
        "Misregistered preview path",
    )
    road = sh.Polygon(perimeter(grid)[:, :2])
    _require(road.is_valid, "Invalid pavement footprint")
    features = {f["id"]: f["properties"] for f in scenery["features"]}
    rows = json.loads((prepared / "roadside-review.json").read_bytes())
    return stage, axis, origin, grid, road, features, rows


def _runs(stage, axis, origin, grid, features, rows, cable):
    """Rebuild the true cable paths without connecting separated structures."""
    rails, posts = rail_ground._decode(stage["objects"], rows)
    _require(
        len(posts) == stage["validation"]["roadside"]["posts"],
        "Stale rail support list",
    )
    for row in rows:
        if row["category"] == "guardrail" and row["status"] == "placed":
            p = features[row["id"]]
            row.update(side=p["side"], method=p["method"])
            _require(
                row["side"] == "right"
                and not p.get("skip")
                and row["asset"] != "roadside/w_beam"
                and row["prefix"]
                == "touge_side_" + hashlib.sha256(row["id"].encode()).hexdigest()[:15],
                "Unregistered right cable",
            )
    profile = coverage(rows, axis)
    _require(not profile["unregistered"] and rails, "Missing registered cable runs")
    time, survey, _ = axis
    full = coverage(rows, (time - time[0], survey, time[-1] - time[0]))
    openings = np.array(full["gaps"]) + time[0]
    rail_vertices = cKDTree(cable)
    runs, lines, samples = [], [], []
    for uid, seg, lower, upper in sorted(rails, key=lambda rail: rail[1]["start_m"]):
        p = features[uid]
        start, end = seg["start_m"], seg["end_m"]
        _require(p["start_m"] <= start < end <= p["end_m"], "Stale rail interval")
        line = stage_preview.local(upper, origin[2])
        bottom = stage_preview.local(lower, origin[2])
        _require(
            rail_vertices.query(np.vstack([line, bottom]))[0].max() < 0.0001,
            "Cable geometry differs from preview",
        )
        _, _, lo, _ = rail_ground._samples(lower, upper, 0.10)
        samples.append(stage_preview.local(lo, origin[2]))
        runs.append(
            {
                "id": uid,
                "side": "right",
                "method": p["method"],
                "confidence": p["confidence"],
                "offset_max_m": seg["offset_max_m"],
                "survey_m": [start, end],
            }
        )
        lines.append(line)
    runs.append(
        {
            "id": "left-bank",
            "side": "left",
            "method": "pavement_edge",
            "survey_m": [0, float(axis[1][-1])],
        }
    )
    lines.append(grid[:, -1])
    return runs, lines, np.vstack(samples), openings, profile["gaps"]


def _propose(lines, runs, seed):
    picks = []
    for i, (line, run) in enumerate(zip(lines, runs, strict=True)):
        digest = hashlib.sha256(
            f"{seed}/{run['id']}/{run['survey_m'][0]}".encode()
        ).digest()
        rng = np.random.default_rng(int.from_bytes(digest[:8], "big"))
        for band in _patches(line, run["side"] == "left", rng):
            picks.append(np.column_stack((band, np.full(len(band), i))))
    return np.vstack(picks).T


def generate(preview: Path, review: Path, *, seed: int = 7325, allowed=LOW_COVER):
    """Return [east,north,up,radius,height,kind,seed,timed_m,run] and supporting evidence."""
    preview = Path(preview)
    raw = (preview / "index.json").read_bytes()
    index = json.loads(raw)
    stage, axis, origin, grid, road, features, rows = _survey(index, Path(review))
    path = np.asarray(index["path"])
    cable, _ = _mesh(preview, index, "touge_side_cable")
    runs, lines, bottom, openings, gaps = _runs(
        stage, axis, origin, grid, features, rows, cable
    )
    x, y, r, h, kind, seeds, anchor_z, run_id = _propose(lines, runs, seed)
    xy = np.column_stack((x, y)).round(4)
    r, h = r.round(4), h.round(4)
    left = run_id == len(runs) - 1
    timed = _station(path, xy)
    points = sh.points(xy)
    road_margin = _distance([np.asarray(road.exterior.coords)], points) - r
    cable_margin = _distance(lines[:-1], points) - r
    accepted, zones = _zones(features, origin, xy, allowed)
    sh.prepare(road)
    accepted &= (road_margin > 0.45) & ~sh.contains(road, points)
    accepted &= cable_margin > np.where(kind == 2, 2, 0.08)
    accepted &= left | _clear_of_gaps(timed, r, openings)
    for name in ("markers", "touge_side_blocks", "touge_side_cap", "touge_side_curb"):
        vertices, triangles = _mesh(preview, index, name)
        # Include vertical faces too. Their projection can be a segment or point.
        tree = sh.STRtree(sh.convex_hull(sh.multipoints(vertices[triangles, :2])))
        collision, _ = tree.query(points, predicate="dwithin", distance=r + 0.35)
        accepted[collision] = False
    ground, faces = _mesh(preview, index, "ground")
    probes = xy[:, None, :] + r[:, None, None] * np.array(
        [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]
    )
    ground_z, grade = _surface(
        ground, faces, np.vstack((bottom[:, :2], probes.reshape(-1, 2)))
    )
    buried, terminal_margin = _terminal_clearance(
        xy, r, bottom, ground_z[: len(bottom)]
    )
    accepted &= terminal_margin > 5
    z = ground_z[len(bottom) :].reshape(-1, 5)
    accepted &= _supported(z, grade[len(bottom) :].reshape(-1, 5), h, anchor_z, left)
    _require(accepted.any(), "No supported verge sites")
    order = np.argsort(timed, kind="stable")
    sites = [
        [
            *xy[i].tolist(),
            round(float(z[i, 0]), 5),
            round(float(r[i]), 4),
            round(float(h[i]), 4),
            int(kind[i]),
            int(seeds[i]),
            round(float(timed[i]), 3),
            int(run_id[i]),
        ]
        for i in order
        if accepted[i]
    ]

    def counts(mask):
        return np.bincount(kind[accepted & mask].astype(int), minlength=3).tolist()

    def minimum(values, mask=True):
        data = values[accepted & mask]
        return (
            round(float(data.min()), 4)
            if len(data) and np.isfinite(data).all()
            else None
        )

    return {
        "frame": index["frame"],
        "seed": seed,
        "sites": sites,
        "runs": runs,
        "preview_sha256": hashlib.sha256(raw).hexdigest(),
        "evidence": "Procedural proposals only. ENU relative to the preview survey origin. Timed metres project onto the forward midpoint. Zone maps and cable traces do not locate individual plants.",
        "zones": [dict(p, count=int((mask & accepted).sum())) for p, mask in zones],
        "stats": {
            "counts": counts(True),
            "left": counts(left),
            "right": counts(~left),
            "gaps": gaps,
            "buried_m": np.round(_station(path, buried), 3).tolist(),
            "min_road_m": minimum(road_margin),
            "min_cable_m": minimum(cable_margin),
            "min_tall_cable_m": minimum(cable_margin, kind == 2),
            "min_buried_m": minimum(terminal_margin),
            "proposed": len(accepted),
        },
    }
