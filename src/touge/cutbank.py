"""Measure 55° contours on welded display terrain in metres, without moving the mesh."""

import numpy as np


def _len(a):
    return np.linalg.norm(a, axis=-1)


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def relax(pts, faces, deg, passes=2, cap=0.249, mix=0.55):
    """Slide strictly interior 55-degree crossings on their own parent edges.

    Anchors at 55 degrees are represented by the incident edge ending there.
    They stay fixed. Level contours touching a vertex on two coincident ends
    need no movement and remain degenerate segments in the diagnostic only.
    A row is used once per triangle touching or crossing 55 from below.
    Native terrain cutting and 35-degree interpolation stay independent.
    """
    pts, faces, deg = np.asarray(pts, float), np.asarray(faces), np.asarray(deg, float)
    if (
        pts.ndim != 2
        or pts.shape[1] != 3
        or faces.ndim != 2
        or faces.shape[1] != 3
        or faces.dtype.kind not in "iu"
        or deg.shape != (len(pts),)
        or np.any(faces < 0)
        or np.any(faces >= len(pts))
        or not np.isfinite(pts).all()
        or not np.isfinite(deg).all()
        or type(passes) is not int
        or passes < 0
        or not 0 <= mix <= 1
        or not 0 <= cap <= 0.25
    ):
        raise ValueError("Unexpected cutbank mesh or parameters")
    g = deg[faces]
    rows = np.flatnonzero((g.min(1) < 55.0) & (g.max(1) >= 55.0))
    i = faces[rows]
    j = np.roll(i, -1, axis=1)
    hit = (deg[i] >= 55.0) != (deg[j] >= 55.0)
    pair = np.sort(np.stack((i[hit], j[hit]), axis=1), axis=1)
    edges, back = np.unique(pair, axis=0, return_inverse=True)
    stops = back.reshape(-1, 2)
    a, b = edges.T
    t0 = (55.0 - deg[a]) / (deg[b] - deg[a])
    d = pts[b] - pts[a]
    dist = _len(d)
    if np.any(dist <= 1.0e-7):
        raise ValueError("Collapsed crossing edge")
    counts = np.bincount(stops.ravel(), minlength=len(edges))
    other = stops[:, ::-1].ravel()[np.argsort(stops.ravel(), kind="stable")]
    head = np.cumsum(counts) - counts
    neighbours = np.stack((other[head], other[head + (counts >= 2)]), axis=1)
    left, right = neighbours.T
    movable = (
        (counts == 2)
        & (left != right)
        & (t0 > 0.001)
        & (t0 < 0.999)
        & (np.minimum(deg[a], deg[b]) > 35.0)
    )
    limit = np.minimum(0.35, cap / dist)
    low = np.minimum(t0, np.maximum(0.05, t0 - limit))
    high = np.maximum(t0, np.minimum(0.95, t0 + limit))
    t = t0.copy()
    for _ in range(passes):
        p = pts[a] + t[:, None] * d
        l, r = p[left], p[right]
        dl, dr = _len(l - p), _len(r - p)
        # Simultaneous (Jacobi) update. No ordering dependence.
        target = (l * dr[:, None] + r * dl[:, None]) / np.maximum(dl + dr, 1.0e-12)[
            :, None
        ]
        nxt = t + mix * _dot(target - p, d) / _dot(d, d)
        active = movable & (dl + dr > 1.0e-10)
        t[active] = np.clip(nxt, low, high)[active]
    return {
        "edges": edges,
        "t0": t0,
        "t": t,
        "movable": movable,
        "stops": stops,
        "rows": rows,
        "neighbours": neighbours,
    }


def rock_samples(faces, deg, result, indices, bary):
    """Classify samples using the two shared cuts of each original triangle.

    indices refer to source faces. Barycentric weights follow their winding.
    No new positions, normal changes or extra surface are involved.
    """
    faces, deg = np.asarray(faces), np.asarray(deg)
    indices, bary = np.asarray(indices), np.asarray(bary)
    if (
        indices.ndim != 1
        or indices.dtype.kind not in "iu"
        or np.any(indices < 0)
        or np.any(indices >= len(faces))
        or bary.shape != (len(indices), 3)
        or not np.isfinite(bary).all()
        or not np.allclose(bary.sum(axis=1), 1)
        or np.any(bary < -1.0e-6)
    ):
        raise ValueError("Invalid cutbank samples")
    rows = result["rows"]
    f = faces[rows]
    higher = deg[f] >= 55.0
    solo = higher.sum(1) == 1
    # The odd vertex forms a triangle with the two cut points. Its other
    # side is the complementary trapezoid, even when a cut is an exact tie.
    pole = f[higher == solo[:, None]]
    edge = result["edges"][result["stops"]]
    t = result["t"][result["stops"]]
    if np.any(~(edge == pole[:, None, None]).any(2)) or not np.all((t >= 0) & (t <= 1)):
        raise ValueError("Unmatched cutbank edges")
    from_a = edge[:, :, 0] == pole[:, None]
    opposite = np.where(from_a, edge[:, :, 1], edge[:, :, 0])
    distance = np.where(from_a, t, 1.0 - t)
    coef = np.zeros_like(f, dtype=float)
    for j in (0, 1):
        coef[f == opposite[:, j, None]] = 1.0 / np.maximum(distance[:, j], 1.0e-12)
    valid = distance.min(1) > 0
    ref = np.full(len(faces), -1, dtype=np.int64)
    ref[rows] = np.arange(len(rows))
    lookup = ref[indices]
    take = lookup >= 0
    idx = lookup[take]
    inside = (coef[idx] * bary[take]).sum(1) <= 1
    out = (deg[faces[indices]] >= 55.0).all(1)
    out[take] = (valid[idx] & inside) == solo[idx]
    return out


def _area(t):
    return 0.5 * _len(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]))


def measure(pts, faces, deg, result, region):
    """Surface areas in m², 3D isoline lengths in metres and unsigned bend.

    Region is a mask over original vertices. Only complete triangles count.
    Bends are measured at eligible cut points with both adjacent segments
    longer than 5 mm in that variant. Whole segments on a 55-degree tie
    are fixed. An exact tie can count on each touching triangle.
    """
    inside = np.asarray(region)[faces].all(1)
    take = inside[result["rows"]]
    idx = faces[result["rows"]][take]
    has = deg[idx] >= 55
    solo = has.sum(1) == 1
    pole = pts[idx[has == solo[:, None]]]
    whole = _area(pts[faces[inside & (deg[faces] >= 55).all(1)]]).sum()
    a, b = result["edges"].T
    s = result["stops"][take]
    n0, n1 = result["neighbours"].T
    eligible = np.zeros(len(a), bool)
    eligible[s] = True
    eligible &= result["movable"]
    positions = []
    out = {}
    for name in ("t0", "t"):
        p = pts[a] + result[name][:, None] * (pts[b] - pts[a])
        positions.append(p)
        small = _area(np.concatenate((pole[:, None], p[s]), axis=1))
        total = _area(pts[idx])
        if np.any(small > total + 1.0e-8):
            raise ValueError("Invalid cutbank area")
        area = whole + np.where(solo, small, total - small).sum()
        segments = _len(p[s[:, 0]] - p[s[:, 1]])
        u, v = p - p[n0], p[n1] - p
        valid = eligible & (_len(u) > 0.005) & (_len(v) > 0.005)
        cos = _dot(u[valid], v[valid]) / (_len(u[valid]) * _len(v[valid]))
        turns = np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))
        out[name] = {
            "area_m2": float(area),
            "length_m": float(segments.sum()),
            "cuts": int((segments > 1.0e-5).sum()),
            "valid": len(turns),
            "over60": int((turns > 60).sum()),
            "mean_deg": float(turns.mean()) if len(turns) else None,
            "p90_deg": float(np.percentile(turns, 90)) if len(turns) else None,
        }
    shift = _len(positions[1] - positions[0])[eligible]
    out["moved"] = int((shift > 1.0e-7).sum())
    out["max_m"] = float(shift.max(initial=0))
    return out
