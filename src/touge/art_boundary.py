"""Route-agnostic diagnostics on rendered triangle soup. All arrays in local ENU metres."""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
import shapely as sh


class Station(NamedTuple):
    guide: np.ndarray  # interpolated guide chainage, m from guide start
    left: np.ndarray  # signed lateral (+ left in guide direction)
    rise: np.ndarray  # vertex height above closest road path interpolation
    distance: np.ndarray  # full EN distance even at a route endpoint
    segment: np.ndarray  # for explicit branch inspection
    ties: np.ndarray  # exact nearest segments, including neighbours at common endpoints


class Boundary(NamedTuple):
    xyz: np.ndarray
    edges: np.ndarray  # exact rock/ground pair, indices into xyz
    mixed_open: np.ndarray  # all remaining unmatched mixed edges
    rock_open: np.ndarray
    audit: dict


def _valid(ok, message):
    if not ok:
        raise ValueError(message)


def station(xyz, path):
    """Exact nearest finite EN segment. Tie-break by earliest guide segment.

    Expects path columns [arc, east, north, up, ..., guide] with guide at 7.
    Examine rise, distance, ties and segment near switchbacks or endpoints.
    """
    p, q = np.asarray(path, float), np.asarray(xyz, float)
    _valid(
        q.ndim == 2
        and q.shape[1] == 3
        and np.isfinite(q).all()
        and p.ndim == 2
        and p.shape[1] >= 8
        and len(p) >= 2
        and np.isfinite(p[:, [1, 2, 3, 7]]).all()
        and np.all(np.diff(p[:, 7]) > 0),
        "Invalid route or station samples",
    )
    a = p[:-1, 1:3]
    d = p[1:, 1:3] - a
    length2 = (d * d).sum(axis=1)
    _valid((length2 > 0).all(), "Zero-length horizontal route segment")
    tree = sh.STRtree(sh.linestrings(np.stack((a, a + d), axis=1)))
    samples, segments = tree.query_nearest(sh.points(q[:, :2]))
    i = np.full(len(q), len(p))
    np.minimum.at(i, samples, segments)
    _valid((i < len(d)).all(), "Missing nearest segment")
    v = q[:, :2] - a[i]
    t = np.clip((v * d[i]).sum(axis=1) / length2[i], 0, 1)
    ref = p[i] + t[:, None] * (p[i + 1] - p[i])
    left = (d[i, 0] * v[:, 1] - d[i, 1] * v[:, 0]) / np.sqrt(length2[i])
    return Station(
        ref[:, 7],
        left,
        q[:, 2] - ref[:, 3],
        np.linalg.norm(v - t[:, None] * d[i], axis=1),
        i,
        np.bincount(samples, minlength=len(q)),
    )


def _edges(faces):
    # Count side use after dropping collapsed triangles. Never round a joint.
    keep = np.all(faces != np.roll(faces, 1, axis=1), axis=1)
    f = faces[keep].astype(np.uint64, copy=False).ravel()
    nxt = faces[keep][:, [1, 2, 0]].astype(np.uint64, copy=False).ravel()
    codes = (np.minimum(f, nxt) << 32) | np.maximum(f, nxt)
    u, first, n = np.unique(codes, return_index=True, return_counts=True)
    one = first[n == 1]
    return (
        u[n == 1],
        f[one] < nxt[one],
        {
            "collapsed_faces": int(np.sum(~keep)),
            "edges_over_two": int(np.sum(n > 2)),
            "single_edges": int(np.sum(n == 1)),
        },
    )


def _decode(s):
    return np.column_stack((s >> 32, s & 0xFFFFFFFF)).astype(np.int64)


def boundary(mixed, rock):
    """Weld only identical XYZ, then keep edges used once by each material.

    Does not force different subdivisions, near-coincident coordinates, or
    overlapping triangles together. An unmatched edge alone is NOT a hole.
    """
    return _boundary(mixed, rock)[0]


def _boundary(mixed, rock):
    for xyz, f in (mixed, rock):
        _valid(
            xyz.ndim == 2
            and xyz.shape[1] == 3
            and np.isfinite(xyz).all()
            and f.ndim == 2
            and f.shape[1] == 3
            and f.dtype.kind in "iu"
            and f.size
            and f.min() >= 0
            and f.max() < len(xyz),
            "Malformed triangle soup",
        )
    n = len(mixed[0])
    xyz, ids = np.unique(
        np.concatenate((mixed[0], rock[0])), axis=0, return_inverse=True
    )
    _valid(len(xyz) < 2**32, "Too many positions")
    ids = ids.ravel()
    used = np.zeros(len(xyz), dtype=bool)
    used[ids[:n][mixed[1]]] = True
    used[ids[n:][rock[1]]] = True
    ids = (np.cumsum(used) - 1)[ids]
    xyz = xyz[used]
    m, md, ma = _edges(ids[:n][mixed[1]])
    r, rd, ra = _edges(ids[n:][rock[1]])
    common, ix, iy = np.intersect1d(m, r, assume_unique=True, return_indices=True)
    b = Boundary(
        xyz,
        _decode(common),
        _decode(np.setdiff1d(m, common, assume_unique=True)),
        _decode(np.setdiff1d(r, common, assume_unique=True)),
        {
            "welded": len(xyz),
            "unused": int(np.sum(~used)),
            "mixed": ma,
            "rock": ra,
            "shared_edges": len(common),
            "same_direction": int(np.count_nonzero(md[ix] == rd[iy])),
        },
    )
    return b, {"mixed": ids[:n], "rock": ids[n:]}


def bends(xyz, edges, min_m=0.005):
    """Unsigned 3D turns on degree-two vertices only. Returns vertex IDs, degrees."""
    edges = np.asarray(edges)
    _valid(
        edges.ndim == 2
        and edges.shape[1] == 2
        and edges.dtype.kind in "ui"
        and min_m >= 0
        and (not len(edges) or (edges.min() >= 0 and edges.max() < len(xyz))),
        "Invalid edge list",
    )
    stops = edges.ravel()
    counts = np.bincount(stops, minlength=len(xyz))
    ids = np.flatnonzero(counts == 2)
    first = (counts.cumsum() - counts)[ids]
    other = edges[:, ::-1].ravel()[np.argsort(stops)]
    a, b = other[first], other[first + 1]
    u, v = xyz[ids] - xyz[a], xyz[b] - xyz[ids]
    lu, lv = np.linalg.norm(u, axis=1), np.linalg.norm(v, axis=1)
    ok = (a != b) & (lu > min_m) & (lv > min_m)
    cos = (u[ok] * v[ok]).sum(1) / (lu[ok] * lv[ok])
    return ids[ok], np.degrees(np.arccos(np.clip(cos, -1, 1)))


def clearance(q, mesh, radius=1.0):
    """Horizontal distance to actual rendered triangle footprints within radius.

    q can be (n,3) points or (n,2,3) segments. Returns inf when no triangle
    is found within radius. Overpasses, near-vertical faces and elevated
    strips conservatively block candidates regardless of height. Subdivide
    q or mesh to bound memory for a dense region.
    """
    q = np.asarray(q, float)
    _valid(
        radius > 0
        and np.isfinite(radius)
        and q.ndim in (2, 3)
        and q.shape[-1] == 3
        and (q.ndim == 2 or q.shape[1] == 2)
        and np.isfinite(q).all(),
        "Invalid probe",
    )
    points = sh.points(q[:, :2]) if q.ndim == 2 else sh.linestrings(q[:, :, :2])
    distances = np.full(len(q), np.inf)
    if len(q) == 0:
        return distances
    tree = sh.STRtree(points)
    v, f = mesh
    for start in range(0, len(f), 16384):
        tri = v[f[start : start + 16384], :2]
        lo, hi = tri.min(1) - radius, tri.max(1) + radius
        ii, jj = tree.query(sh.box(*lo.T, *hi.T))
        if not len(ii):
            continue
        # A collapsed EN face contributes its edge, never an invalid polygon.
        selected, ind = np.unique(ii, return_inverse=True)
        tt = tri[selected]
        a, b, c = tt.transpose(1, 0, 2)
        area2 = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (
            c[:, 0] - a[:, 0]
        )
        geoms = sh.polygons(tt)
        bad = area2 == 0
        if bad.any():
            geoms[bad] = sh.linestrings(tt[bad][:, [0, 1, 2, 0]])
        dd = sh.distance(geoms[ind.ravel()], points[jj])
        np.minimum.at(distances, jj, dd)
    distances[distances > radius] = np.inf
    return distances


def corresponding(before, after, *, threshold_m=0.251):
    """Weld before/after by source corner occurrence, reject hidden seam splits.

    Abort on inconsistent pair, merger, excessive displacement or inversion.
    Unlike matching by nearest neighbour, this also catches one moved UV twin
    among fixed twins. Returns the two boundary objects sharing one point ID
    space in the order of the original geometry. Input names mixed, rock.
    """
    a, before_ids = _boundary(before["mixed"], before["rock"])
    b, after_ids = _boundary(after["mixed"], after["rock"])
    _valid(a.audit == b.audit, "Changed material topology")
    # first[] / last[] over every referenced corner tests UV copies, including unchanged ones.
    n = len(a.xyz)
    high = np.full(n, -1, dtype=np.int64)
    low = np.full(n, len(b.xyz), dtype=np.int64)
    for key in ("mixed", "rock"):
        _, f = before[key]
        _, t = after[key]
        _valid(f.shape == t.shape, "Changed face count or attributes")
        u = before_ids[key]
        v = after_ids[key]
        for i in range(0, len(f), 50000):
            ids = u[f[i : i + 50000]]
            ids2 = v[t[i : i + 50000]]
            np.maximum.at(high, ids, ids2)
            np.minimum.at(low, ids, ids2)
            changed = (a.xyz[ids] != b.xyz[ids2]).any(axis=(1, 2))
            if not changed.any():
                continue

            def normal(p):
                return np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])

            old = normal(a.xyz[ids[changed]])
            new = normal(b.xyz[ids2[changed]])
            _valid(np.all((old * new).sum(1) > 0), "Inverted or collapsed face")
    _valid(
        np.array_equal(low, high) and len(np.unique(high)) == n,
        "Missing vertex, merged vertex or separated UV seam",
    )
    q = b.xyz[high]
    _valid(
        (np.linalg.norm(q - a.xyz, axis=1) <= threshold_m).all(), "Excessive movement"
    )
    return a, a._replace(xyz=q)


def support(points, meshes, radius=0.002):
    """Exact 3D distance to closest ground triangle within an EN search window.

    Candidate triangles come from any of the given materials, independent of
    their re-cut outlines. Inf means no matching surface within radius.
    This samples a surface and does not bound the distance of every point.
    """
    from trimesh.triangles import closest_point

    p = np.asarray(points, float)
    _valid(
        p.ndim == 2
        and p.shape[1] == 3
        and np.isfinite(p).all()
        and np.isfinite(radius)
        and radius > 0,
        "Invalid support sample",
    )
    result = np.full(len(p), np.inf)
    if not len(p):
        return result
    tree = sh.STRtree(sh.points(p[:, :2]))
    for x, f in meshes:
        for j in range(0, len(f), 32768):
            tri = x[f[j : j + 32768]]
            lo, hi = tri.min(1) - radius, tri.max(1) + radius
            a, b = tree.query(sh.box(*lo[:, :2].T, *hi[:, :2].T))
            ok = (lo[a, 2] <= p[b, 2]) & (hi[a, 2] >= p[b, 2])
            a, b = a[ok], b[ok]
            if len(a):
                near = closest_point(tri[a], p[b])
                np.minimum.at(result, b, np.linalg.norm(near - p[b], axis=1))
    result[result > radius] = np.inf
    return result
