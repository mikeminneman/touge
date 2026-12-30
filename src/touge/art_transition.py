"""Two disjoint material transitions.

One feathers an outer terrain edge into its existing regional chart. The
other tests an optional understory on a locally evidenced stand. Neither
changes a coordinate, silhouette, surface type, plant or driving parameter.
"""

from collections import defaultdict

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from . import ground_art as ga
from . import ground_finish as gf


def edge_samples(loop, step=0.50):
    loop = np.asarray(loop, dtype=float)
    if (
        loop.ndim != 2
        or len(loop) < 3
        or loop.shape[1] != 2
        or not np.isfinite(loop).all()
        or not 0.05 <= step <= 2
        or not sh.Polygon(loop).is_valid
    ):
        raise ValueError("Invalid outer loop")
    vec = np.roll(loop, -1, axis=0) - loop
    length = np.linalg.norm(vec, axis=1)
    if length.min() < 1.0e-5 or length.max() > 100:
        raise ValueError("Bad outer edge")
    count = np.ceil(length / step).astype(int)
    if count.sum() > 2_000_000:
        raise ValueError("Unexpected boundary length")
    i = np.repeat(np.arange(len(count)), count)
    local = (np.arange(len(i)) - (np.cumsum(count) - count)[i]) / count[i]
    return loop[i] + local[:, None] * vec[i]


def join(xyz, faces, rim, tolerance=0.0004):
    """Prove the ordered perimeter is shared after release float conversion.

    Matching XYZ alone would miss a non-conforming fan or a disconnected lip.
    Require each mapped edge exactly once in the combined near material.
    """
    if (
        xyz.ndim != 2
        or xyz.shape[1] != 3
        or rim.ndim != 2
        or rim.shape[1] != 3
        or len(rim) < 3
        or len(xyz) >= 2**31
        or not np.isfinite(xyz).all()
        or not np.isfinite(rim).all()
        or faces.ndim != 2
        or faces.shape[1] != 3
        or faces.dtype.kind not in "iu"
        or faces.min() < 0
        or faces.max() >= len(xyz)
        or not 0 < tolerance <= 0.001
    ):
        raise ValueError("Invalid regional boundary inputs")
    d, index = cKDTree(xyz).query(rim)
    if d.max() > tolerance or len(np.unique(index)) != len(index):
        raise ValueError("Unregistered rim point or duplicate")
    # Separate material charts may divide a parent edge once. Require a
    # directed chain of perimeter edges. This tolerance applies only to the
    # inserted vertex, never to the original anchors or their registration.
    ordered = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2).astype(np.int64)
    key = ordered.min(1) * len(xyz) + ordered.max(1)
    _, first, count = np.unique(key, return_index=True, return_counts=True)
    if np.any(count > 2):
        raise ValueError("Non-manifold ground")
    border = ordered[first[count == 1]]
    after = defaultdict(list)
    before = defaultdict(list)
    for a, b in border:
        after[a].append(b)
        before[b].append(a)
    split = []
    peak = 0.0
    for j, a in enumerate(index):
        b = index[(j + 1) % len(index)]
        if len(after[a]) != 1 or len(before[b]) != 1:
            raise ValueError("Missing or ambiguous outer edge")
        mid = after[a][0]
        if mid == b:
            continue
        if before[b] != [mid] or before[mid] != [a] or after[mid] != [b]:
            raise ValueError("Disconnected or reversed outer edge")
        start = rim[j].astype(float)
        v = rim[(j + 1) % len(rim)].astype(float) - start
        q = xyz[mid] - start
        t = float((q @ v) / (v @ v))
        residual = float(np.linalg.norm(q - t * v))
        if not (0 < t < 1 and residual <= 0.0006):
            raise ValueError("Inserted corner outside parent edge")
        peak = max(peak, residual)
        split.append(mid)
    whole = np.concatenate([index, np.array(split, dtype=int)])
    if len(np.unique(whole)) != len(whole):
        raise ValueError("Reused outer corner")
    return whole, {
        "matched": len(index),
        "max_xyz_mm": float(d.max() * 1000),
        "interior_points": len(split),
        "max_split_mm": 1000 * peak,
        "winding": "along",
    }


def fringe(xyz, faces, outer, guide_xy, width, protected):
    if (
        not 5 <= width <= 32
        or len(protected) != len(xyz)
        or protected.dtype != bool
        or len(guide_xy) < 3
        or not np.isfinite(guide_xy).all()
    ):
        raise ValueError("Unreviewed transition reach")
    index, audit = join(xyz, faces, outer)
    edge = edge_samples(outer[:, :2])
    gap = cKDTree(edge).query(xyz[:, :2], distance_upper_bound=width)[0]
    proximity = cKDTree(guide_xy).query(xyz[:, :2])[0]
    q = (1 - gf.smooth(0, width, gap)) * gf.smooth(32.0, 45.0, proximity)
    guard = protected | (proximity < 30.0)
    q[faces[guard[faces].any(1)].ravel()] = 0
    q[guard] = 0
    result = np.rint(q * 127).astype("u1")
    if not np.any(result) or np.any(result[guard]):
        raise ValueError("No valid interior fade")
    touched = faces[result[faces].any(1)]
    audit.update(
        full_edge=int(np.sum(result[index] == 127)),
        vertices=int(np.sum(result > 0)),
        faces=len(touched),
        nearest_guide_corner_m=float(proximity[touched].min()),
    )
    return result, audit


def understory(xyz, faces, road, origin, grid, data, habitat, rule, permitted):
    """Only the registered side of the interval can receive a leaf-litter tint.

    Require observed raised returns and previous living-ground support. Use
    whole-face exclusions even where a wide triangle spans a survey gap.
    """
    a, b = rule["guide"]
    near, far = rule["setback"]
    fade = rule["fade"]
    if (
        not (0 < a < b and 1 <= near < far <= 20 and 0 < fade < (b - a) * 0.5)
        or rule["side"] not in ("left", "right")
        or not habitat.is_valid
        or habitat.is_empty
        or not np.isfinite(xyz).all()
        or permitted.dtype != bool
        or len(permitted) != len(xyz)
    ):
        raise ValueError("Invalid understory registration")
    en = xyz[:, :2] + np.asarray(origin[:2])
    _, s, y, d = ga.project(road, en)
    side = (y > 0) if rule["side"] == "left" else (y < 0)
    zone = side & (s >= a) & (s <= b) & (d >= near) & (d <= far)
    sh.prepare(habitat)
    inside = sh.contains_xy(habitat, en[:, 0], en[:, 1])
    allowed = zone & inside
    q = np.zeros(len(xyz))
    active = np.flatnonzero(allowed & permitted)
    if not len(active):
        raise ValueError("No registered candidate")
    obs = ga.sample(grid, data, en[active])
    mid = (obs["middle"] >= 3) & (obs["upper"] < 3) & obs["ok"]
    h, m = gf.canopy(grid, data, en[active])
    w = gf.smooth(0, fade, np.minimum(s[active] - a, b - s[active]))
    w *= gf.smooth(0.0, 2.0, np.minimum(d[active] - near, far - d[active]))
    q[active] = w * mid * gf.smooth(0.52, 0.9, m) * (1 - gf.smooth(0.02, 0.28, h))
    # A zero corner alone would still paint its triangle by interpolation.
    bad = ~(allowed & permitted)
    bad[active] = ~mid
    q[faces[bad[faces].any(1)].ravel()] = 0
    values = np.rint(q * 127).astype("u1")
    chosen = faces[(values[faces] > 0).any(1)]
    if (
        not len(chosen)
        or bad[chosen].any()
        or not np.all(sh.covers(habitat, sh.convex_hull(sh.multipoints(en[chosen]))))
    ):
        raise ValueError("Unregistered or empty patch")
    return values, {
        "vertices": int(np.sum(values > 0)),
        "faces": len(chosen),
        "min_setback_m": float(d[chosen].min()),
        "max_setback_m": float(d[chosen].max()),
        "nearest_habitat_edge_m": float(
            sh.distance(sh.points(en[chosen.ravel()]), habitat.boundary).min()
        ),
        "start_m": float(s[chosen].min()),
        "end_m": float(s[chosen].max()),
    }


def sparse(transition, leaves):
    """In the dashboard the spare fourth signed normal byte carries the tag."""
    if (
        leaves.shape != transition.shape
        or len(leaves) >= 2**24
        or len(leaves.shape) != 1
        or leaves.dtype != np.uint8
        or transition.dtype != np.uint8
        or np.any(leaves > 127)
        or np.any(transition > 127)
        or np.any((leaves > 0) & (transition > 0))
    ):
        raise ValueError("Overlapping or invalid material channels")
    encoded = np.where(leaves > 0, 128 + leaves, transition).astype("u1")
    indices = np.flatnonzero(encoded).astype("<u4")
    return (indices << 8) | encoded[indices]
