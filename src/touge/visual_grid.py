"""An independent display mesh for long, fully sampled collision surfaces.

All distances are metres. GLB positions are east, up, south. Road errors
compare the serialized source rows and their six paint boundaries in the
same station frame. Terrain errors compare heights at discarded samples.
"""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from scipy.spatial import Delaunay, cKDTree

from . import acr, paint_ir, survey, terrain_ir
from .acr import _require
from .terrain import perimeter

PLAN_M = 0.008
HEIGHT_M = 0.002
SPAN_M = 1.2


def _faces(rows, cols):
    """Use the same diagonal as road.mesh, also used by _contours."""
    a = np.arange(rows * cols).reshape(rows, cols)[:-1, :-1].reshape(-1, 1)
    return np.vstack((a + [0, cols, cols + 1], a + [0, cols + 1, 1])).astype("<u4")


def _contours(grid, cuts, a, b, t):
    """Evaluate the six stripe contours on triangle planes, not bilinear patches."""
    u = cuts[a] + t * (cuts[b] - cuts[a])
    i = np.minimum(u.astype(int), grid.shape[1] - 2)
    u = (u - i)[..., None]
    p, q = grid[a[:, None], i], grid[b[:, None], i]
    r, s = grid[b[:, None], i + 1], grid[a[:, None], i + 1]
    t = t[..., None]
    return p + t * (q - p) + u * (s - p) + np.minimum(t, u) * (p + r - q - s)


def _errors(grid, cuts, keep):
    """Return absolute plan and height residuals at every skipped source row."""
    end = np.searchsorted(keep, np.arange(len(grid)))
    ix = np.flatnonzero(keep[end] != np.arange(len(grid)))
    a, b = keep[end[ix] - 1], keep[end[ix]]
    t = ((ix - a) / (b - a))[:, None]
    line = _contours(grid, cuts, a, b, t)
    truth = _contours(grid, cuts, ix, ix, np.zeros_like(t))
    diff = grid[a] + t[..., None] * (grid[b] - grid[a]) - grid[ix]
    delta = np.concatenate((diff, line - truth), axis=1)
    return (
        ix,
        np.linalg.norm(delta[:, :, [0, 2]], axis=2).max(axis=1),
        abs(delta[:, :, 1]).max(axis=1),
    )


def _select_rows(grid, cuts, step):
    _require(0 < step <= SPAN_M, "Road source spacing exceeds visual span")
    grid = grid.astype(float)
    # Retain both ends of each run where a stripe begins, ends or meets a shoulder.
    flags = np.c_[
        cuts[:, 0] == 0, cuts[:, -1] == grid.shape[1] - 1, cuts[:, 2] == cuts[:, 3]
    ]
    change = np.flatnonzero(np.any(np.diff(flags, axis=0), axis=1))
    stride = int(np.floor(SPAN_M / step + 1e-9))
    keep = np.unique(
        np.r_[np.arange(0, len(grid), stride), change, change + 1, len(grid) - 1]
    )
    # Budget for float32 rounding at the new stripe intersections.
    xy_limit = PLAN_M - np.linalg.norm(
        np.spacing(np.max(abs(grid[:, :, [0, 2]]), axis=(0, 1)).astype("f4"))
    )
    z_limit = HEIGHT_M - np.spacing(np.float32(np.max(abs(grid[:, :, 1]))))
    _require(min(xy_limit, z_limit) > 0, "Insufficient GLB precision")
    while True:
        ix, plan, height = _errors(grid, cuts, keep)
        score = np.maximum(plan / xy_limit, height / z_limit)
        bad = score > 1
        if not bad.any():
            return keep, {
                "source_rows": len(grid),
                "retained_rows": len(keep),
                "max_plan_m": float(plan.max(initial=0)),
                "max_height_m": float(height.max(initial=0)),
                "max_span_m": float(np.diff(keep).max() * step),
                "stripe_transitions": len(change),
            }
        # Split each failing interval at its worst error, then measure again.
        worst = ix[bad][np.argsort(-score[bad], kind="stable")]
        first = np.unique(np.searchsorted(keep, worst), return_index=True)[1]
        keep = np.sort(np.r_[keep, worst[first]])


def _initial_samples(xy, distance):
    """Preserve the verge. Further out choose real samples nearest cell centres."""
    keep = distance <= 1.1
    for near, far, pitch in [
        (1.1, 2.5, 0.95),
        (2.5, 8, 1.6),
        (8, 24, 3.2),
        (24, 58, 6),
        (58, np.inf, 9),
    ]:
        ids = np.flatnonzero((distance > near) & (distance <= far))
        cells = xy[ids] / pitch
        centre = np.rint(cells)
        error = ((cells - centre) ** 2).sum(axis=1)
        order = np.lexsort((error, centre[:, 1], centre[:, 0]))
        first = np.r_[True, np.any(np.diff(centre[order], axis=0), axis=1)]
        if len(order):
            keep[ids[order[first]]] = True
    return keep


def _locate(tri, query):
    """Walk from nearby faces. Avoid a full inverse transform for each TIN face."""
    centers = tri.points[tri.simplices].mean(axis=1)
    cells = cKDTree(centers).query(query)[1]
    weights = np.empty((len(query), 3))
    ids = np.arange(len(query))
    for _ in range(64):
        if not len(ids):
            return cells, weights, centers
        a, b, c = tri.points[tri.simplices[cells[ids]].T]
        u, v, p = a - c, b - c, query[ids] - c

        def cross(x, y):
            return x[:, 0] * y[:, 1] - x[:, 1] * y[:, 0]

        area = cross(u, v)
        x, y = cross(p, v) / area, cross(u, p) / area
        coords = np.c_[x, y, 1 - x - y]
        weights[ids] = coords
        # In scipy.spatial, neighbour k is the face across from vertex k.
        outside = coords.min(axis=1) < -1e-9
        ids = ids[outside]
        cells[ids] = tri.neighbors[cells[ids], coords[outside].argmin(axis=1)]
        _require(np.all(cells[ids] >= 0), "Terrain sample outside display mesh")
    raise ValueError("Could not locate all omitted terrain vertices")


def _terrain(grid, source, old_edge, outer_count):
    """Re-tile around the new exact pavement rim. Keep the complete vista rim."""
    edge = perimeter(grid)
    outer = source[old_edge : old_edge + outer_count]
    inside = source[old_edge + outer_count :]
    xy = inside[:, [0, 2]].astype(float) * [1, -1]
    distance = cKDTree(source[:old_edge, [0, 2]] * [1, -1]).query(xy)[0]
    keep = _initial_samples(xy, distance)
    # Restore steep or irregular areas which exceed the local vertical tolerance.
    limits = np.select(
        [distance <= 2.5, distance <= 8, distance <= 24, distance <= 58],
        [0.04, 0.10, 0.25, 0.5],
        default=1.0,
    )
    border = len(edge) + outer_count
    for _ in range(8):
        vertices = np.vstack((edge, outer, inside[keep]))
        points = vertices[:, [0, 2]].astype(float) * [1, -1]
        tri = Delaunay(points)
        missing = np.flatnonzero(~keep)
        cells, weights, centers = _locate(tri, xy[missing])
        z = (weights * vertices[tri.simplices[cells], 1]).sum(axis=1)
        error = abs(z - inside[missing, 1])
        _require(np.isfinite(error).all(), "Invalid terrain interpolation")
        bad = error > limits[missing]
        if not bad.any():
            break
        keep[missing[bad]] = True
    else:
        raise ValueError("Visual terrain height refinement did not converge")
    shell = sh.Polygon(points[len(edge) : border], [points[: len(edge)]])
    sh.prepare(shell)
    accepted = sh.contains_xy(shell, *centers.T)
    _require(accepted[cells].all(), "Visual terrain interpolation crossed an outline")
    faces = tri.simplices[accepted].astype("<u4")
    return (
        vertices,
        faces,
        {
            "outer_vertices": outer_count,
            "source_interior": len(inside),
            "discarded": len(missing),
            "max_height_m": float(error.max(initial=0)),
            "p95_height_m": float(np.percentile(error, 95)) if len(error) else 0.0,
            "max_height_within_2_5m": float(
                error[distance[missing] <= 2.5].max(initial=0)
            ),
            "max_height_within_8m": float(error[distance[missing] <= 8].max(initial=0)),
        },
    )


def _encode(doc, terrain, faces, vertices, road, paint):
    """Pack a compact GLB, preserving the three original material slots."""
    doc["accessors"] = []
    doc["bufferViews"] = []
    primitives = doc["meshes"][0]["primitives"]
    primitives.pop()
    doc["materials"].pop()
    primitives[1].update(indices=0, attributes={"POSITION": 1})
    data = b""
    for values, code, kind in [
        (faces.reshape(-1, 1), 5125, "SCALAR"),
        (terrain, 5126, "VEC3"),
    ]:
        doc["accessors"].append(
            {
                "componentType": code,
                "type": kind,
                "count": len(values),
                "bufferView": len(doc["bufferViews"]),
                **terrain_ir._bounds(values),
            }
        )
        doc["bufferViews"].append(
            {"buffer": 0, "byteOffset": len(data), "byteLength": values.nbytes}
        )
        data += values.tobytes()
    return paint_ir._encode(doc, data, vertices, road, paint)


def _verify(path, grid, outer):
    """Re-open the display GLB and check every paired seam and both outlines."""
    _, doc, data = terrain_ir._read(path)
    v, road = terrain_ir._arrays(doc, data, 0, acr.CODE)
    terrain, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    p, paint = terrain_ir._arrays(doc, data, 2, paint_ir.PAINT)
    _require(
        np.array_equal(p, v)
        and np.array_equal(v[: grid.size // 3], grid.reshape(-1, 3)),
        "Visual road moved",
    )
    paired = paint_ir.verify_edges(np.vstack([road, paint]), grid.shape[:2])
    n = len(perimeter(grid))
    _require(
        np.array_equal(terrain[n : n + len(outer)], outer), "Visual terrain rim moved"
    )
    shared, attached = terrain_ir._check_tin(grid, terrain, faces, len(outer))
    return {
        "road_triangles": len(road),
        "paint_triangles": len(paint),
        "terrain_triangles": len(faces),
        "triangles": len(road) + len(paint) + len(faces),
        "shared_edges": shared + paired + attached,
        "attachment_edges": attached,
        "open_interior_edges": 0,
        "max_shared_gap_m": 0.0,
    }


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare(target: Path, folder: Path, *, guard=False):
    """Write only render/touge_surface.glb and its companion audit."""
    target, folder = Path(target), Path(folder)
    stage, doc, data = terrain_ir._read(target)
    meta = stage["validation"]
    spec = meta["terrain"]
    _require(
        spec.get("kind") == "tin" and len(doc["meshes"][0]["primitives"]) == 3,
        "Expected painted road with closed terrain",
    )
    rows, cols = meta["gate_rows"][-1] + 1, meta["columns"]
    v, road = terrain_ir._arrays(doc, data, 0, acr.CODE)
    land, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    p, paint = terrain_ir._arrays(doc, data, 2, paint_ir.PAINT)
    grid = v[: rows * cols].reshape(rows, cols, 3)
    _require(
        np.array_equal(p, v)
        and acr._position_digest(v) == meta["paint"]["position_sha256"]
        and acr._position_digest(grid) == meta["position_sha256"]
        and acr._position_digest(land) == spec["position_sha256"],
        "Stale source surface",
    )
    paint_ir.verify_edges(np.vstack((road, paint)), grid.shape[:2])
    outer_count = spec["outer_count"]
    _, old_edge = terrain_ir._check_tin(grid, land, faces, outer_count)
    outer = land[old_edge : old_edge + outer_count]
    with np.load(folder / "road.npz") as samples:
        cuts = paint_ir.stripe_edges(grid, samples, stage["id"].endswith("Reverse"))
        step = float(samples["arc"][-1] / (rows - 1))
    # Paint cannot be transferred from a stale frame with the same road widths.
    ids = np.arange(rows)
    marks = _contours(grid.astype(float), cuts, ids, ids, np.zeros((rows, 1))).reshape(
        -1, 3
    )
    nearest = cKDTree(v).query(marks.astype("<f4"))[0]
    _require(nearest.max() <= 0.001, "Stale source paint contours")
    keep, road_stats = _select_rows(grid, cuts, step)
    display = grid[keep]
    vertices, asphalt, lines = paint_ir.divide(
        display, _faces(len(display), cols), cuts[keep]
    )
    terrain, triangles, terrain_stats = _terrain(display, land, old_edge, outer_count)
    if guard:
        from . import terrain_guard

        terrain, triangles, terrain_stats = terrain_guard.refine(
            display,
            land,
            faces,
            old_edge,
            outer_count,
            terrain,
            triangles,
            terrain_stats,
        )
    payload = _encode(doc, terrain, triangles, vertices, asphalt, lines)
    render = target / "render"
    render.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=render) as tmp:
        work = Path(tmp)
        (work / "stage.json").write_text("{}", encoding="utf8")
        file = work / "collision.glb"
        file.write_bytes(payload)
        stats = _verify(work, display, outer)
        stats.update(
            road=road_stats,
            terrain=terrain_stats,
            collision_sha256=_digest(target / "collision.glb"),
            visual_sha256=_digest(file),
            source_triangles=len(road) + len(faces) + len(paint),
        )
        audit = work / "touge_surface.json"
        survey.write_json(audit, stats)
        file.replace(render / "touge_surface.glb")
        audit.replace(render / audit.name)
    return stats
