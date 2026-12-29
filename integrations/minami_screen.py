"""Replay the registered Minami summit masks and signed near-ground barriers.

Coordinates are local east, north, up in metres. The caller authenticates the
preview against the dry stage, guide against its survey, and camera poses
against the replay plan. This module pins their actual geometry independently.
"""

import json
import zlib
from base64 import b64decode
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull

if __package__:
    from . import verge_sites
else:
    import verge_sites


_RECORD = Path(__file__).with_name("minami_screen_record.json")
RECORD_SHA256 = "6c3aad065e6bc562fe6cd8d1da577c74ca16c32d2ecc007833929875d2f2884c"
SCHEME = "minami-ground-screen-v1"
_LO = np.array([-2.60, -2.60, 0.60])
_HI = np.array([2.60, 2.60, 2.05])
_CORNERS = np.array(list(product([False, True], repeat=3)))


def _require(ok, why):
    if not ok:
        raise ValueError("Minami screen: " + why)


def _array(value, shape):
    data = np.asarray(value)
    _require(
        data.shape == shape and data.dtype.kind in "fiu" and np.isfinite(data).all(),
        "invalid coordinate array",
    )
    return np.ascontiguousarray(data, dtype="<f8")


def _pins(index, path, eyes, guards, target):
    _require(
        index["axes"] == "ENU" and index["surface"] == "visual",
        "expected local ENU display ground",
    )
    _require(np.all(np.diff(path[:, 0]) > 0), "non-increasing guide")
    _require(
        np.all(guards[:, 3] > guards[:, 2]) and np.all(guards[:, 4] > 0),
        "empty guard",
    )
    return {
        "project": index["project"],
        "frame": index["frame"],
        "origin_sha256": sha256(_array(index["origin"], (3,))).hexdigest(),
        "path_sha256": sha256(path).hexdigest(),
        "eyes_sha256": sha256(eyes).hexdigest(),
        "guards_sha256": sha256(guards).hexdigest(),
        "target_sha256": sha256(target).hexdigest(),
    }


def _oriented(triangles):
    # Cyclic permutations preserve winding. A reversal is a different face.
    p = np.asarray(triangles, dtype="<f4")
    first = np.lexsort((p[:, :, 2], p[:, :, 1], p[:, :, 0]))[:, 0]
    return p[np.arange(len(p))[:, None], (first[:, None] + np.arange(3)) % 3]


def _keys(oriented):
    # Short lookup keys only. The complete ordered table is also SHA-256 pinned.
    return np.fromiter(
        (sha256(row).digest()[:8] for row in oriented), "V8", count=len(oriented)
    )


def _match(vertices, indices, centre, record):
    # Limit lookup cost. An omitted or ambiguous triangle always fails closed.
    local = np.max(abs(vertices[:, :2] - centre), axis=1) <= 1024
    faces = _oriented(vertices[indices[local[indices].all(axis=1)]])
    keys = np.frombuffer(b64decode(record["keys"], validate=True), "V8")
    _require(
        len(keys) == record["unique_faces"] and len(np.unique(keys)) == len(keys) > 0,
        "ambiguous record",
    )
    lookup = _keys(faces)
    order = np.argsort(lookup)
    left = np.searchsorted(lookup, keys, sorter=order)
    right = np.searchsorted(lookup, keys, side="right", sorter=order)
    _require(np.all(right - left == 1), "missing or duplicated ground face")
    selected = faces[order[left]]
    _require(
        sha256(selected).hexdigest() == record["geometry_sha256"], "changed ground"
    )
    return selected.astype(float)


def _box(lo, hi):
    return np.where(_CORNERS, hi, lo)


def _risk(eye, radius, tree, target):
    """Angle bound for both swept boxes, including opposing diagonal corners."""
    mid = (tree.min(0) + tree.max(0)) * 0.5
    reach = np.linalg.norm(np.ptp(tree, axis=0) * 0.5) + 0.01
    aim, delta = target - eye, mid - eye
    d, r = np.linalg.norm(aim, axis=1), np.linalg.norm(delta, axis=1)
    _require(
        np.all(np.asarray(radius) >= 0)
        and np.all(d > radius)
        and np.all(r > radius + reach),
        "inseparable camera, aim or guard",
    )
    angle = np.arctan2(
        np.linalg.norm(np.cross(aim, delta), axis=1), (aim * delta).sum(1)
    )
    limit = np.deg2rad(5.001) + np.arcsin(radius / d) + np.arcsin((radius + reach) / r)
    _require(np.isfinite(angle + limit).all(), "invalid angle")
    return angle <= limit


def _parts(box, node, depth=0):
    """A node is [front, back] or [axis, low child, high child]."""
    _require(type(node) is list and len(node) in (2, 3), "partial split")
    if len(node) == 2:
        _require(
            all(type(n) is int for n in node) and node[0] > node[1] >= 0,
            "invalid signed counts",
        )
        yield box, tuple(node)
        return
    axis, low, high = node
    _require(depth < 5 and type(axis) is int and 0 <= axis < 3, "invalid split")
    lo, hi = box.min(0), box.max(0)
    a, b = hi.copy(), lo.copy()
    a[axis] = b[axis] = (lo[axis] + hi[axis]) * 0.5
    yield from _parts(_box(lo, a), low, depth + 1)
    yield from _parts(_box(b, hi), high, depth + 1)


def _witnesses(path, eyes, guards, target, partitions, counts):
    lo = np.minimum(path[:-1, 1:], path[1:, 1:]) + _LO
    hi = np.maximum(path[:-1, 1:], path[1:, 1:]) + _HI
    centre = (hi + lo) * 0.5
    radius = np.linalg.norm((hi - lo) * 0.5, axis=1)
    for (x, y, bottom, top, r), (sweeps, cameras) in zip(
        guards, partitions, strict=True
    ):
        tree = _box([x - r, y - r, bottom], [x + r, y + r, top])
        suspect = _risk(centre, radius, tree, target)
        covered = np.zeros_like(suspect)
        last = -1
        for a, b, node in sweeps:
            _require(
                type(a) is int and type(b) is int and last < a <= b < len(suspect),
                "out of order or overlapping guide intervals",
            )
            covered[a : b + 1] = True
            last = b
            counts["segments"] += b - a + 1
            eye = _box(lo[a : b + 1].min(0), hi[a : b + 1].max(0))
            for part, signed in _parts(eye, node):
                yield part, tree, signed
        _require(np.array_equal(covered, suspect), "guide coverage mismatch")
        ids = np.flatnonzero(_risk(eyes, np.sqrt(3) * 0.1, tree, target))
        _require(
            all(type(k) is int for k, _ in cameras)
            and [k for k, _ in cameras] == ids.tolist(),
            "replay coverage mismatch",
        )
        counts["replay"] += len(cameras)
        for k, node in cameras:
            for part, signed in _parts(_box(eyes[k] - 0.1, eyes[k] + 0.1), node):
                yield part, tree, signed


def _screen(p, eye, tree, expected):
    """A nonzero oriented crossing survives all endpoint motion in the boxes."""
    _require(len(p) and np.isfinite(p).all(), "invalid occluder")
    v0, v1, v2 = p.transpose(1, 0, 2)
    a, b = v1 - v0, v2 - v0
    n = np.cross(a, b)
    area = np.linalg.norm(n, axis=1)
    _require(np.all(n[:, 2] > 1e-10), "degenerate or backwards face")
    n /= area[:, None]

    def gap(box):
        # Any strictly separating axis suffices for each triangle and endpoint.
        dist = np.einsum("ijk,ik->ij", box[None] - v0[:, None], n)
        return np.maximum.reduce(
            (
                (p.min(1) - box.max(0)).max(1),
                (box.min(0) - p.max(1)).max(1),
                dist.min(1),
                -dist.max(1),
            )
        ).min()

    separation = float(min(gap(eye), gap(tree)))
    _require(separation > 0.059, "endpoint touches occluder")

    # Exact equality of serialized points, never a tolerance weld. Interior
    # edges cancel in opposite pairs. Every exposed edge must strictly miss
    # the convex hull of all possible rays, including the edge endpoints.
    points, tri = np.unique(p.reshape(-1, 3), axis=0, return_inverse=True)
    tri = tri.reshape(-1, 3)
    pairs = np.stack((tri, np.roll(tri, -1, axis=1)), axis=2).reshape(-1, 2)
    edges = Counter(map(tuple, pairs.tolist()))
    _require(max(edges.values()) == 1, "repeated oriented edge")
    border = [(i, j) for i, j in edges if (j, i) not in edges]
    _require(border, "missing boundary")
    hull = np.vstack((eye, tree))
    normals = ConvexHull(hull).equations[:, :3]
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    # Recompute support from all input corners, independent of hull offsets.
    outside = points[border] @ normals.T - (hull @ normals.T).max(0)
    boundary = float(outside.min(1).max(1).min())
    _require(boundary > 0.074, "open or grazed boundary")

    origin = eye.mean(0)
    direction = tree.mean(0) - origin
    det = n @ direction
    dist = ((v0 - origin) * n).sum(1)
    parallel = abs(det) < 1e-8
    _require(not np.any(parallel & (abs(dist) <= 1e-6)), "coplanar witness")
    take = ~parallel
    matrix = np.stack((a, b, np.broadcast_to(-direction, a.shape)), axis=2)[take]
    rhs = origin - v0[take]
    solution = np.linalg.solve(matrix, rhs[..., None])[..., 0]
    residual = (matrix @ solution[..., None])[..., 0] - rhs
    _require(
        np.isfinite(solution).all() and np.all(np.linalg.norm(residual, axis=1) < 1e-8),
        "invalid crossing",
    )
    u, v, depth = solution.T
    weights = np.array([u, v, 1 - u - v])
    lengths = np.array([np.linalg.norm(e, axis=1)[take] for e in (b, a, a - b)])
    edge = np.min(weights * area[take] / lengths, axis=0)
    across = (depth >= 0) & (depth <= 1)
    _require(
        not np.any(across & ((abs(edge) <= 9e-7) | (abs(det[take]) <= 9e-6))),
        "grazing witness",
    )
    hits = det[take][across & (edge > 0)]
    front, back = int((hits < 0).sum()), int((hits > 0).sum())
    _require(front > back and (front, back) == expected, "signed crossing mismatch")
    return separation, boundary


def _replay(table, record, path, eyes, guards, target):
    partitions = json.loads(
        zlib.decompress(b64decode(record["partitions"], validate=True))
    )
    bits = zlib.decompress(b64decode(record["membership"], validate=True))
    packed = np.frombuffer(bits, dtype="u1").reshape(
        record["patches"], (len(table) + 7) // 8
    )
    rows = np.unpackbits(packed, axis=1)
    _require(
        not rows[:, len(table) :].any() and rows[:, : len(table)].any(0).all(),
        "invalid face membership",
    )
    counts = {"segments": 0, "replay": 0, "patches": 0, "faces": 0}
    witnesses = _witnesses(path, eyes, guards, target, partitions, counts)
    separation = boundary = np.inf
    for row, (eye, tree, signed) in zip(rows, witnesses, strict=True):
        piece = table[np.flatnonzero(row)]
        s, b = _screen(piece, eye, tree, signed)
        separation, boundary = min(separation, s), min(boundary, b)
        counts["patches"] += 1
        counts["faces"] += len(piece)
    _require(all(0 < n == record[k] for k, n in counts.items()), "proof counts changed")
    _require(
        separation >= record["min_separation_m"]
        and boundary >= record["min_boundary_m"],
        "lost registered margin",
    )
    return dict(
        **counts,
        min_separation_m=round(separation, 8),
        min_boundary_m=round(boundary, 8),
    )


def _verify(preview, index, path, eyes, guards, target, record):
    _require(record["scheme"] == SCHEME, "unknown proof")
    data = (preview / "index.json").read_bytes()
    _require(json.loads(data) == index, "stale preview index")
    path = _array(path, (record["path_points"], 4))
    eyes = _array(eyes, (93, 3))
    guards = _array(guards, (16, 5))
    target = _array(target, (3,))
    pins = _pins(index, path, eyes, guards, target)
    _require(
        pins == record["inputs"], "unregistered frame, guide, cameras, guards or aim"
    )
    (spec,) = [m for m in index["meshes"] if m["name"] == "ground"]
    _require(
        spec["kind"] == "ground"
        and all(type(spec[k]) is int and spec[k] > 0 for k in ("vertices", "indices"))
        and spec["indices"] % 3 == 0,
        "invalid ground specification",
    )
    vertices, faces = verge_sites._mesh(preview, index, "ground")
    table = _match(vertices, faces, guards[:, :2].mean(0), record)
    with np.errstate(divide="raise", invalid="raise", over="raise"):
        result = _replay(table, record, path, eyes, guards, target)
    return dict(
        scheme=SCHEME,
        **pins,
        **result,
        instances=len(guards),
        path_points=len(path),
        eyes=len(eyes),
        unique_faces=len(table),
        geometry_sha256=record["geometry_sha256"],
        index_sha256=sha256(data).hexdigest(),
        ground_sha256=spec["sha256"],
    )


def verify_screen(
    preview: Path,
    index: dict,
    path: np.ndarray,
    eyes: np.ndarray,
    guards: np.ndarray,
    target: np.ndarray,
) -> dict:
    """Check the full registered group or raise. No camera sampling or fallback.

    path is [station, east, north, up]. eyes and target are local ENU.
    Each ordered guard is [east, north, lower up, upper up, radius].
    """
    raw = _RECORD.read_bytes().replace(b"\r\n", b"\n")
    _require(sha256(raw).hexdigest() == RECORD_SHA256, "changed proof record")
    summary = _verify(Path(preview), index, path, eyes, guards, target, json.loads(raw))
    return dict(summary, record_sha256=RECORD_SHA256)
