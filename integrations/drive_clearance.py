"""Audit prepared ACR road, grass, paint, drive splines and camera positions offline."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.interpolate import CubicHermiteSpline
from scipy.spatial import cKDTree

from touge import acr, paint_ir, terrain_ir
from touge.acr import _require
from touge.preview import _rotation

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import stage_preview

MATERIALS = (acr.CODE, terrain_ir.GRASS, paint_ir.PAINT)
ROAD, GRASS, PAINT = 1, 2, 4


def physics(xz, placement):
    """Round only after placement, like the builder's surface-code lookup."""
    return (
        (xz - [placement["cx"], placement["cz"]]) @ _rotation(-placement["theta_deg"])
        + [placement["tx"], placement["tz"]]
    ).astype("<f4")


def probe(points, surfaces, placement=None, sensors=0):
    """Intersect vertical rays with all source triangles in IR east/up/south metres."""
    xz = np.asarray(points, float)
    tree = cKDTree(xz)
    bits = np.zeros(len(xz), dtype=np.uint8)
    low = np.full(len(xz), np.inf)
    high = -low
    # These probes also reproduce the post-placement single-precision material
    # choice. Equal heights retain the first primitive in the GLB.
    selected = np.zeros(sensors, dtype=np.uint8)
    best = np.full(sensors, -np.inf, dtype="f4")
    for code, (vertices, faces) in enumerate(surfaces):
        for first in range(0, len(faces), 65536):
            xyz = vertices[faces[first : first + 65536]].astype(float)
            xy = xyz[:, :, [0, 2]]
            lo = np.minimum(xy[:, 0], np.minimum(xy[:, 1], xy[:, 2]))
            hi = np.maximum(xy[:, 0], np.maximum(xy[:, 1], xy[:, 2]))
            center = 0.5 * (lo + hi)
            radius = 0.5 * np.hypot(*(hi - lo).T) + 0.002
            near = tree.query(center, distance_upper_bound=radius.max())[0] <= radius
            if not near.any():
                continue
            candidates = tree.query_ball_point(center[near], radius[near])
            counts = np.fromiter(map(len, candidates), int, count=len(candidates))
            i = np.repeat(np.flatnonzero(near), counts)
            if not len(i):
                continue
            j = np.fromiter(
                (n for items in candidates for n in items), int, count=len(i)
            )
            pick = j < sensors
            if pick.any():
                ids = j[pick]
                tri = xyz[i[pick]]
                a, b, c = physics(tri[:, :, [0, 2]], placement).transpose(1, 0, 2)
                x, y = physics(xz[ids], placement).T
                den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (
                    c[:, 0] - b[:, 0]
                ) * (a[:, 1] - c[:, 1])
                valid = abs(den) >= 1e-9
                den[~valid] = 1
                f = (
                    (b[:, 1] - c[:, 1]) * (x - c[:, 0])
                    + (c[:, 0] - b[:, 0]) * (y - c[:, 1])
                ) / den
                g = (
                    (c[:, 1] - a[:, 1]) * (x - c[:, 0])
                    + (a[:, 0] - c[:, 0]) * (y - c[:, 1])
                ) / den
                h = 1 - f - g
                top = (tri[:, :, 1] + placement["dy"]).astype("f4")
                height = f * top[:, 0] + g * top[:, 1] + h * top[:, 2]
                ok = valid & (f >= 0) & (g >= 0) & (h >= 0) & (height > best[ids])
                selected[ids[ok]] = 1 << code
                np.maximum.at(best, ids[ok], height[ok])
            a, b, c = xy[i].transpose(1, 0, 2)
            ab, ac, p = b - a, c - a, xz[j] - a

            def cross(u, v):
                return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]

            det = cross(ab, ac)
            u, w = cross(p, ac) / det, cross(ab, p) / det
            inside = (u >= -1e-9) & (w >= -1e-9) & (u + w <= 1 + 1e-9)
            u, w = u[inside], w[inside]
            z = (np.c_[1 - u - w, u, w] * xyz[i[inside], :, 1]).sum(1)
            ids = j[inside]
            np.bitwise_or.at(bits, ids, 1 << code)
            np.minimum.at(low, ids, z)
            np.maximum.at(high, ids, z)
    _require(np.all(high - low < 1e-5), "Overlapping triangles at different heights")
    return bits, np.where(bits, high, np.nan), selected


def paths(centers):
    """Use the pinned builder's ±2 m side probes and open Hermite auto tangents."""
    delta = np.diff(centers, axis=0)
    chord = np.linalg.norm(delta, axis=1)
    side = delta[:, [2, 0]] * [-1, 1]
    width = np.linalg.norm(side, axis=1)
    _require((width >= 0.01).all(), "Duplicate drive stations")
    side = side / width[:, None]
    normal = np.c_[side[:, 0], np.zeros(len(side)), side[:, 1]]
    n = np.ceil(chord).astype(int)
    start = np.repeat(np.arange(len(n)), n)
    fraction = (np.arange(n.sum()) - np.repeat(n.cumsum() - n, n)) / n[start]
    t = np.arange(len(centers))
    # Two-tenths of a metre nominal spacing for the interpolated driving line.
    spline = CubicHermiteSpline(t, centers, np.gradient(centers, axis=0))
    return {
        "gates": centers.copy(),
        "left": centers[:-1] - 2 * normal,
        "right": centers[:-1] + 2 * normal,
        "chords": centers[start] + fraction[:, None] * delta[start],
        "spline": spline(np.linspace(0, t[-1], 50 * t[-1] + 1)),
    }


def lane_camera(ride):
    """Match the southbound camera in pass.js, with the 15 m gate transitions."""
    row = np.asarray(ride["path"], float)
    station, guide = row[:, 0], row[:, 7]
    _require(np.all(np.diff(station) > 0), "Unordered ride path")

    def position(d):
        return np.column_stack([np.interp(d, station, row[:, k]) for k in [1, 2]])

    vector = position(station + 5) - position(station - 2)
    right = vector[:, ::-1] * [1, -1] / np.linalg.norm(vector, axis=1)[:, None]
    distance = np.full(len(row), np.inf)
    for a, b in ride["single_lane"]:
        distance = np.minimum(distance, np.maximum(a - guide, guide - b))
    f = np.clip(distance / 15, 0, 1)
    offset = -np.clip(row[:, 4] / 2 - 1.1, 0, 1.45) * f * f * (3 - 2 * f)
    xy = row[:, 1:3] + right * offset[:, None]
    return np.c_[xy[:, 0], row[:, 3] + ride["origin"][2] + 1.4, -xy[:, 1]]


def replay_cameras(report):
    """Invert the package placement from UE centimetres to IR metres."""
    pos = report["placement"]
    data = report["cell"]["replay_cameras"]
    cameras = data["cameras"]
    _require(len(cameras) == data["count"] > 0, "Wrong replay camera count")
    world = np.array([c["location"] for c in cameras]) / 100
    horizontal = (world[:, :2] - [pos["tx"], pos["tz"]]) @ _rotation(
        pos["theta_deg"]
    ) + [pos["cx"], pos["cz"]]
    return np.c_[horizontal[:, 0], world[:, 2] - pos["dy"], horizontal[:, 1]]


def summary(code):
    return {
        "samples": len(code),
        **{
            name: int(np.count_nonzero(code & (1 << k)))
            for k, name in enumerate(MATERIALS)
        },
        "shared": int(np.count_nonzero((code & (code - 1)) != 0)),
        "missing": int(np.count_nonzero(code == 0)),
    }


def strip_hits(stage, eyes, targets):
    """Single sightline through Touge's double-sided authored strips per camera."""
    objects = stage["objects"]
    quads, labels = [], []
    for instance in objects["instances"]:
        spec = objects["templates"][instance["template"]].get("acr_strip")
        if not spec:
            continue
        xyz, _ = stage_preview.strip_quads(spec, instance["transform"], 0)
        quads.append((xyz[:, [0, 2, 1]] * [1, 1, -1]).reshape(-1, 4, 3))
        labels.extend([Path(spec["texture"]).stem] * (len(xyz) // 4))
    if not quads:
        return {}
    # A strip quad is a parallelogram. Intersect the finite segment with its
    # plane, accepting both faces and checking both local parameters.
    a, b, _, d = np.vstack(quads).transpose(1, 0, 2)
    u, v = b - a, d - a
    normal = np.cross(u, v)
    hits = {}
    for i, (p, q) in enumerate(zip(eyes, targets, strict=True)):
        vec = q - p
        den = np.einsum("ij,j->i", normal, vec)
        t = np.divide(
            np.einsum("ij,ij->i", normal, a - p),
            den,
            out=np.full(len(a), np.inf),
            where=abs(den) > 1e-10,
        )
        k = np.flatnonzero((t > 0) & (t < 1))
        diff = p + t[k, None] * vec - a[k]

        def dot(x, y):
            return np.einsum("ij,ij->i", x, y)

        uu, uv, vv = dot(u[k], u[k]), dot(u[k], v[k]), dot(v[k], v[k])
        du, dv = dot(diff, u[k]), dot(diff, v[k])
        det = uu * vv - uv * uv
        x, y = du * vv - dv * uv, dv * uu - du * uv
        hit = k[(x >= 0) & (x <= det) & (y >= 0) & (y <= det)]
        if len(hit):
            hits[i] = sorted({labels[j] for j in hit})
    return hits


def inspect(stage, surfaces, ride=None, report=None):
    meta = stage["validation"]
    centers = np.array(stage["centreline"], float)
    gates = stage["gates"]
    _require(
        np.array_equal(centers, [g["crossing"] for g in gates]),
        "Gate / centre mismatch",
    )
    rows = np.asarray(meta["gate_rows"])
    cols = meta["columns"]
    count = (rows[-1] + 1) * cols
    vertices = surfaces[0][0]
    _require(
        acr._position_digest(vertices[:count]) == meta["position_sha256"]
        and acr._position_digest(vertices) == meta["paint"]["position_sha256"]
        and acr._position_digest(surfaces[1][0]) == meta["terrain"]["position_sha256"]
        and np.array_equal(vertices, surfaces[2][0]),
        "Stale stage surface",
    )
    grid = vertices[:count].reshape(-1, cols, 3)
    lines = paths(centers)
    # The last double-precision gate can land micrometres beyond the float32
    # end cap. Snap only the two registered terminal cross-section centres.
    ends = [0, -1]
    anchors = grid[ends][:, [0, -1]].astype(float).mean(1)
    if cols % 2:
        anchors = grid[ends, cols // 2].astype(float)
    adjustment = np.linalg.norm(centers[ends][:, [0, 2]] - anchors[:, [0, 2]], axis=1)
    _require(adjustment.max() <= 0.001, "End gate does not match the pavement")
    for name in ("gates", "spline"):
        lines[name][np.ix_(ends, [0, 2])] = anchors[:, [0, 2]]
    lines["chords"][0] = lines["gates"][0]
    if ride:
        ref = stage["coordinates"]["origin"]
        path = np.asarray(ride["path"], float)
        axis = path[:, [1, 3, 2]] * [1, 1, -1] + [0, ride["origin"][2], 0]
        midpoint = grid[:, cols // 2].astype(float)
        if cols % 2 == 0:
            midpoint = (midpoint + grid[:, cols // 2 - 1]) / 2
        distance, nearest = cKDTree(midpoint).query(axis)
        _require(
            ride["project"] == stage["id"]
            and distance.max() < 0.001
            and np.all(np.diff(nearest) > 0)
            and nearest[0] == 0
            and nearest[-1] == len(grid) - 1
            and np.allclose(
                ride["origin"][:2], [ref["easting"], ref["northing"]], rtol=0, atol=1e-5
            ),
            "Unregistered ride",
        )
        lines["lane_camera"] = lane_camera(ride)
    if report:
        _require(
            stage["id"] == report["stage"]
            and report["baked"]["dr2_triangles_per_material"]
            == {key: len(f) for key, (_, f) in zip(MATERIALS, surfaces, strict=True)},
            "Wrong build report",
        )
        lines["replay"] = replay_cameras(report)
        arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(centers, axis=0), axis=1))]
        stations = [c["at_m"] for c in report["cell"]["replay_cameras"]["cameras"]]
        targets = np.column_stack([np.interp(stations, arc, v) for v in centers.T]) + [
            0,
            0.75,
            0,
        ]
        lines["sight"] = np.linspace(lines["replay"], targets, 33).reshape(-1, 3)
    sensors = (
        np.vstack((centers, lines["left"], lines["right"]))
        if report
        else np.empty((0, 3))
    )
    points = np.vstack([sensors, *lines.values()])
    codes, z, choice = probe(
        points[:, [0, 2]],
        surfaces,
        report["placement"] if report else None,
        len(sensors),
    )
    sides = np.vstack(
        [
            np.stack([side[:-1], side[1:]], axis=1)
            for side in (grid[:, 0, [0, 2]], grid[:, -1, [0, 2]])
        ]
    )
    tree = sh.STRtree(sh.linestrings(sides))
    result = {"terminal_snap_m": round(float(adjustment.max()), 7)}
    if report:
        n = len(centers)
        result["builder_probes"] = summary(np.delete(choice, n - 1))
        result["builder_gate_centers"] = summary(choice[:n])
        result["builder_grass_centers"] = np.flatnonzero(choice[:n] == GRASS).tolist()
        result["builder_side_grass"] = int(np.count_nonzero(choice[n:] == GRASS))
    cursor = len(sensors)
    for key, line in lines.items():
        ids = slice(cursor, cursor + len(line))
        hits = codes[ids]
        diff = line[:, 1] - z[ids]
        item = summary(hits)
        if key == "sight":
            item["scope"] = (
                "One ray per replay camera at its nominated station. Terrain and authored strips only."
            )
            item["terrain_blocked"] = np.flatnonzero(
                (diff.reshape(33, -1) < 0).any(0)
            ).tolist()
            item["strip_blocked"] = strip_hits(stage, lines["replay"], targets)
        elif key in ("left", "right"):
            item["grass_gates"] = np.flatnonzero(hits & GRASS).tolist()
        else:
            _, dist = tree.query_nearest(
                sh.points(line[:, [0, 2]]), all_matches=False, return_distance=True
            )
            item["edge_distance_m"] = round(float(dist.min()), 5)
            if key in ("lane_camera", "replay"):
                _require(
                    (hits != 0).all() and (diff > 0).all(),
                    f"Unsupported or buried {key}",
                )
                item["minimum_height_m"] = round(float(diff.min()), 4)
            else:
                allowed = np.zeros(len(line), bool)
                allowed[0] = True
                if key != "chords":
                    allowed[-1] = True
                _require(
                    ((hits & (ROAD | PAINT)) != 0).all()
                    and not (hits[~allowed] & GRASS).any(),
                    f"Drive path leaves pavement at {key}",
                )
                item["grass_shared_endpoints"] = int(np.count_nonzero(hits & GRASS))
                item["max_height_error_m"] = round(float(np.nanmax(abs(diff))), 6)
                if key == "gates":
                    _require(np.max(abs(diff)) <= 0.10, "Gate height differs from road")
        result[key] = item
        cursor += len(line)
    return result


def check(prepared, ride=None, report=None):
    stage, doc, data = terrain_ir._read(prepared)
    surfaces = [
        terrain_ir._arrays(doc, data, k, name) for k, name in enumerate(MATERIALS)
    ]
    return inspect(stage, surfaces, ride, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("--ride", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            check(
                args.prepared,
                json.loads(args.ride.read_bytes()) if args.ride else None,
                json.loads(args.report.read_bytes()) if args.report else None,
            ),
            allow_nan=False,
            indent=2,
        )
    )
