"""Opt-in, in-memory recovery of reviewed terrain samples before a paving cut."""

import hashlib
import json
import re

import numpy as np
import shapely as sh

from integrations import apron
from touge import aprons, project, terrain_ir
from touge.acr import _require


def _local(points, origin):
    """Absolute E,N,survey Z to the registered float32 display lattice."""
    p = np.asarray(points, float)
    _require(
        p.ndim == 2 and p.shape[1] == 3 and np.isfinite(p).all(),
        "Invalid landing coordinates",
    )
    return np.column_stack([p[:, 0] - origin[0], p[:, 2], origin[1] - p[:, 1]]).astype(
        "<f4"
    )


def _vertices(v, points):
    result = []
    for p in points:
        found = np.flatnonzero((v[:, 0] == p[0]) & (v[:, 2] == p[2]))
        _require(
            len(found) == 1 and v[found[0], 1] == p[1],
            "Missing, duplicate or displaced landing vertex",
        )
        result.append(found[0])
    _require(len(set(result)) == len(points), "Repeated landing vertex")
    return np.array(result, dtype=np.int64)


def _rows(f, faces):
    rows = []
    for a, b, c in faces:
        ids = np.flatnonzero((f[:, 0] == a) & (f[:, 1] == b) & (f[:, 2] == c))
        _require(len(ids) == 1, "Unregistered landing face or winding")
        rows.append(ids.item())
    _require(len(set(rows)) == len(rows), "Repeated landing face")
    return np.array(rows, dtype=np.int64)


def _original(v, f, insert, xy):
    # Only actual vertices of the original ground channel may be inserted.
    ids = _vertices(v, insert)
    _require(np.isin(ids, f).all(), "Unreferenced landing source")
    if not len(xy):
        return np.empty(0)
    # Reject a triangle only if all three corners lie beyond the same side.
    lo, hi = xy.min(0), xy.max(0)
    outside = np.zeros(len(v), dtype=np.uint8)
    for i, k in enumerate((0, 2)):
        outside |= (v[:, k] < lo[i]).astype(np.uint8) << (2 * i)
        outside |= (v[:, k] > hi[i]).astype(np.uint8) << (2 * i + 1)
    local = v[f[np.bitwise_and.reduce(outside[f], axis=1) == 0]].astype(float)
    tree = sh.STRtree(sh.polygons(local[:, :, ::2]))
    i, j = tree.query(sh.points(xy), predicate="intersects")
    _require(len(np.unique(i)) == len(xy), "Missing original terrain under landing")
    a, b, c = local[j].transpose(1, 0, 2)
    n = np.cross(b - a, c - a)
    _require((n[:, 1] > 0).all(), "Invalid source terrain normal")
    z = a[:, 1] - (n[:, ::2] * (xy[i] - a[:, ::2])).sum(1) / n[:, 1]
    heights = np.empty(len(xy))
    heights[i] = z
    _require(
        np.max(abs(heights[i] - z)) < 1e-6, "Ambiguous original terrain at landing"
    )
    return heights


def _digest(tri):
    rows = np.asarray(tri, "<f4").reshape(-1, 9)
    return hashlib.sha256(rows[np.lexsort(rows.T[::-1])].tobytes()).hexdigest()


def _audit(v, f, rows):
    """Check every changed face, its incident edges and the complete vertex fans."""
    active = set(rows.tolist())
    vertices = np.unique(f[rows])
    neighborhood = np.flatnonzero(np.isin(f, vertices).any(1))
    tri = v[f[neighborhood]].astype(float)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    _require((n[:, 1] > 0).all(), "Folded or degenerate landing face")
    normal = n / np.linalg.norm(n, axis=1)[:, None]
    edges = {}
    adj = {i: set() for i in vertices}
    for row, face in zip(neighborhood, f[neighborhood], strict=True):
        for i, j in zip(face, np.roll(face, -1), strict=True):
            _require((i, j) not in edges, "Non-manifold landing fan")
            edges[i, j] = row
            if i in adj:
                adj[i].add(j)
            if j in adj:
                adj[j].add(i)
    border = set()
    dot = 1.0
    for (i, j), row in edges.items():
        if row not in active:
            continue
        other = edges.get((j, i))
        _require(other is not None, "Open landing seam")
        if other not in active:
            border.add((i, j))
        x, y = np.searchsorted(neighborhood, [row, other])
        dot = min(dot, normal[x] @ normal[y])
    extrema = set()
    for i, nb in adj.items():
        dh = v[list(nb), 1] - v[i, 1]
        if dh.min() >= 0 or dh.max() <= 0:
            extrema.add((i, dh.min() >= 0))
    use = np.isin(neighborhood, rows)
    projected = sh.polygons(tri[use, :, ::2])
    _require(sh.coverage_is_valid(projected), "Overlapping or split landing edges")
    return (
        border,
        extrema,
        {
            "fan_sha256": _digest(tri),
            "faces": len(rows),
            "area_m2": float(n[use, 1].sum() / 2),
            "max_slope_deg": float(
                np.degrees(np.arccos(np.clip(normal[use, 1].min(), -1, 1)))
            ),
            "max_dihedral_deg": float(np.degrees(np.arccos(np.clip(dot, -1, 1)))),
        },
    )


def _apply(v, f, protected, physical, origin, site):
    refs = _vertices(v, _local(site["anchors"], origin))
    insert = _local(site["insert"], origin)
    for p in insert:
        _require(
            not np.any((v[:, 0] == p[0]) & (v[:, 2] == p[2])),
            "Occupied landing insertion",
        )
    before = np.array(site["old_faces"])
    after = np.array(site["new_faces"])
    lift = np.asarray(site["restore"]) if site["restore"] else np.empty(0, dtype=int)
    _require(
        lift.ndim == 1
        and before.ndim == after.ndim == 2
        and before.shape[1] == after.shape[1] == 3
        and len(v) + len(insert) <= np.iinfo(f.dtype).max + 1,
        "Invalid landing indices or face layout",
    )
    for ids, limit in (
        (before, len(refs)),
        (after, len(refs) + len(insert)),
        (lift, len(refs)),
    ):
        _require(
            ids.dtype.kind in "iu" and (ids >= 0).all() and (ids < limit).all(),
            "Invalid local landing reference",
        )
    _require(
        len(after) == len(before) + 2 * len(insert)
        and len(np.unique(lift)) == len(lift),
        "Invalid landing face budget",
    )
    moved = refs[lift]
    swap = _rows(f, refs[before])
    rows = np.union1d(swap, np.flatnonzero(np.isin(f, moved).any(1)))
    _require(
        not np.isin(rows, protected).any(), "Landing touches protected paving or review"
    )
    border, old_extrema, old = _audit(v, f, rows)
    _require(old["fan_sha256"] == site["before_sha256"], "Stale landing neighborhood")
    z = _original(*physical, insert, v[moved, ::2].astype(float))
    points = np.vstack([v, insert])
    points[moved, 1] = z
    ids = np.r_[refs, np.arange(len(v), len(points))]
    new = ids[after].astype(f.dtype)
    faces = np.vstack([f, new[len(before) :]])
    faces[swap] = new[: len(before)]
    final = np.r_[rows, np.arange(len(f), len(faces))]
    rim, extrema, stats = _audit(points, faces, final)
    _require(
        border == rim
        and not np.isin(list(border), moved).any()
        and abs(old["area_m2"] - stats["area_m2"]) < 1e-6,
        "Changed landing seam",
    )
    _require(extrema <= old_extrema, "New landing peak or depression")
    _require(
        stats["max_slope_deg"] <= site["max_slope_deg"]
        and stats["max_dihedral_deg"] <= site["max_dihedral_deg"],
        "Landing slope or edge angle exceeds review",
    )
    _require(stats["fan_sha256"] == site["after_sha256"], "Unregistered landing result")
    return (
        points,
        faces,
        {
            "before": old,
            "after": stats,
            "restored": len(moved),
            "max_vertical_change_m": float(
                np.max(abs(v[moved, 1] - points[moved, 1]), initial=0)
            ),
            "added_vertices": len(insert),
            "added_triangles": len(final) - len(rows),
        },
    )


def repair(stage_dir, v, f, ex, sites=("spur", "continuation")):
    """Return new display arrays and a receipt. The caller supplies all protected face IDs."""
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    name = stage["id"]
    _require(re.fullmatch(r"[a-zA-Z0-9_-]+", name), "Invalid landing stage")
    route = apron.ROOT / "routes"
    path = route / (name + ".landing.toml")
    cfg = aprons.read(path)
    branch = aprons.read(route / (name + ".branch.toml"))
    coords = stage["coordinates"]
    reg = coords["origin"]
    origin = [reg["easting"], reg["northing"]]
    _require(
        cfg["stage"] == name
        and all(cfg[k] == branch[k] for k in ("stage", "frame", "station_m", "area"))
        and reg["crs"] == cfg["crs"]
        and origin == cfg["origin_en"]
        and coords["axes"] == "x east, y up, z south (metres)"
        and coords["frame"] == "Projected offsets, absolute survey elevation",
        "Unregistered landing frame",
    )
    source = stage_dir / "collision.glb"
    _require(project.sha(source) == cfg["collision_sha256"], "Stale landing collision")
    protected = np.asarray(ex)
    _require(
        v.dtype == np.float32
        and f.dtype.kind in "iu"
        and f.min() >= 0
        and f.max() < len(v)
        and protected.ndim == 1
        and (not len(protected) or protected.dtype.kind in "iu")
        and (protected >= 0).all()
        and (protected < len(f)).all(),
        "Invalid landing input or protected faces",
    )
    selected = set(sites)
    names = [s["name"] for s in cfg["site"]]
    _require(
        len(selected) == len(sites)
        and selected <= set(names)
        and len(set(names)) == len(names),
        "Unknown or repeated landing site",
    )
    physical = terrain_ir._arrays(*apron.glb(source), 1, terrain_ir.GRASS)
    points, faces = v, f
    reports = {}
    for site in cfg["site"]:
        if site["name"] in selected:
            points, faces, reports[site["name"]] = _apply(
                points, faces, protected, physical, origin, site
            )
    return (
        points,
        faces,
        {
            "enabled": bool(reports),
            "collision": False,
            "credit": cfg["credit"],
            "source_sha256": project.sha(path),
            "source_lf_sha256": hashlib.sha256(
                path.read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest(),
            "collision_sha256": cfg["collision_sha256"],
            "sites": reports,
            "added_vertices": len(points) - len(v),
            "added_triangles": len(faces) - len(f),
        },
    )
