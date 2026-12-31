"""Visual-only longitudinal grades over fixed V9 control polygons."""

import numpy as np
from scipy.optimize import linprog
from scipy.spatial import cKDTree

from touge.acr import _require


def edges(q):
    return np.vstack((q[:, 0], q[-1, 1])).astype(float)


def walk(p):
    return np.r_[0, np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1).cumsum()]


def design(s, lo, hi, grade, penalty=4):
    """Minimise height and variation of grade with hard limits at knots."""
    n = len(s)
    if np.any(lo > hi) or np.min(np.diff(s)) < 0.001:
        return None
    d = np.diff(np.eye(n), axis=0) / np.diff(s)[:, None]
    bend = np.diff(d, axis=0)
    a = np.block(
        [
            [d, np.zeros((n - 1, n - 2))],
            [-d, np.zeros((n - 1, n - 2))],
            [bend, -np.eye(n - 2)],
            [-bend, -np.eye(n - 2)],
        ]
    )
    b = np.r_[np.full(2 * (n - 1), grade), np.zeros(2 * (n - 2))]
    weight = np.diff(s)
    cost = np.r_[(np.r_[0, weight] + np.r_[weight, 0]) * 0.5, np.full(n - 2, penalty)]
    result = linprog(
        cost, a, b, bounds=[*zip(lo, hi, strict=True)] + [(0, None)] * (n - 2)
    )
    return result.x[:n] if result.success else None


def bounds(surfaces, p):
    """Bound both ends of each line by the highest ground anywhere on it."""
    lines = np.stack((p[:-1], p[1:]), axis=1).astype(float)
    lines[:, :, 2] = 0
    results = [v.profile(lines) for v in surfaces]
    if not all(r.ok.all() for r in results):
        return None
    high = -np.minimum.reduce([r.lo for r in results])
    return np.maximum(np.r_[high[0], high], np.r_[high, high[-1]])


def rail(mesh, r, surfaces, road):
    a, b = r["bands"][0]
    m = mesh[31]["xyz"].astype(float, copy=False)
    p = edges(m[a:b][:, [3, 2]])
    s = walk(p)
    centres = np.array(
        [mesh[34]["xyz"][j:k, 0].astype(float).mean(0) for j, k in r["posts"]]
    )
    if not len(centres):
        return None, {"hold": "no_posts"}
    dist, posts = cKDTree(p[:, :2]).query(centres[:, :2])
    if (
        dist.max() > 0.0015
        or posts[0] != 0
        or posts[-1] != len(s) - 1
        or np.any(np.diff(posts) <= 0)
    ):
        return None, {"hold": "open_or_shared_support"}
    # Least-height taut strands. Solve at supports and constrain both
    # endpoints of every internal interval, retaining actual horizontal kinks.
    i, j = r["bands"][-1]
    depth = (m[i:j, 0, 2] - m[a:b, 3, 2]).mean()
    upper = np.minimum(p[:, 2] + 0.60, road + 1.15 - depth)
    lower = p[:, 2] - 0.06
    # A difference of two linear functions is extremal at their endpoints.
    # Interpolate all bounds onto the posts via a linear constraint matrix.
    probes = [s]
    heights = [lower]
    limits = [upper]
    for surface in surfaces:
        profile = surface.profile(m[a:b][:, [3, 2]])
        if not profile.ok.all():
            return None, {"hold": "terrain_coverage"}
        u = profile.index
        left, right, d0, d1 = profile.ends
        for t, d in [(left, d0), (right, d1)]:
            x = s[u] + t * np.diff(s)[u]
            h = p[u, 2] + t * np.diff(p[:, 2])[u] - d
            heights.append(h + 0.105)
            limits.append(h + 1.49 - depth)
            probes.append(x)
    z = wire(
        s,
        posts,
        np.concatenate(heights),
        np.concatenate(limits),
        np.concatenate(probes),
    )
    if z is None:
        return None, {"hold": "grade_or_rise"}
    dz = z - p[:, 2]
    parts = []
    for u, t in r["bands"]:
        src = m[u:t]
        _require(
            np.array_equal(src[:, 0, :2], p[:-1, :2])
            and np.array_equal(src[:, 1, :2], p[1:, :2]),
            "Strand offset",
        )
        q = src[:, :4].copy()
        q[:, :, 2] += np.stack((dz[:-1], dz[1:], dz[1:], dz[:-1]), axis=1)
        parts.append((31, u, t, q.astype("f4")))
    for node, (u, t) in zip(posts, r["posts"], strict=True):
        q = mesh[34]["xyz"][u:t, :4].astype(float)
        q[:, :2, 2] += dz[node]
        parts.append((34, u, t, q.astype("f4")))
    strand = np.concatenate([q for _, _, _, q in parts[:4]]).astype(float)
    post = np.concatenate([q for _, _, _, q in parts[4:]]).astype(float)
    data = {
        "supports": len(posts),
        "max_lift_m": float(dz.max()),
        "max_lower_m": float(max(0, -dz.min())),
        "max_strand_above_axis_m": float((z + depth - road).max()),
        "max_grade": float(np.max(abs(np.diff(z) / np.diff(s)))),
        "interval_m": float((depth - 0.026) / 3),
    }
    for name, v in zip(("display", "collision"), surfaces, strict=True):
        low, high, base, tip = [
            v.profile(q[:, idx])
            for q, idx in [
                (strand, [3, 2]),
                (strand, [0, 1]),
                (post, [3, 2]),
                (post, [0, 1]),
            ]
        ]
        data[name] = {
            "min_clear_m": float(low.lo.min()),
            "max_clear_m": float(high.hi.max()),
            "min_seat_m": float(-base.hi.max()),
            "min_post_m": float(tip.lo.min()),
        }
        if not all(u.ok.all() for u in [low, high, base, tip]):
            return None, {"hold": "terrain_coverage"}
        if (
            low.lo.min() < 0.10
            or high.hi.max() > 1.65
            or base.hi.max() > -0.025
            or tip.lo.min() < 0.20
        ):
            return None, dict(**data, hold="cable_or_foot_height")
    return parts, data


def wire(s, posts, lower, upper, probes):
    n = len(posts)
    mapping = np.array([np.interp(probes, s[posts], row) for row in np.eye(n)]).T
    d = np.diff(np.eye(n), axis=0) / np.diff(s[posts])[:, None]
    bend = np.diff(d, axis=0)
    hard = np.vstack((mapping, -mapping, d, -d))
    a = np.block(
        [
            [hard, np.zeros((len(hard), n - 2))],
            [bend, -np.eye(n - 2)],
            [-bend, -np.eye(n - 2)],
        ]
    )
    b = np.r_[upper, -lower, np.full(2 * (n - 1), 0.19), np.zeros(2 * (n - 2))]
    result = linprog(
        np.r_[np.ones(n), np.full(n - 2, 8.0)],
        a,
        b,
        bounds=[(None, None)] * n + [(0, None)] * (n - 2),
    )
    return mapping[: len(s)] @ result.x[:n] if result.success else None
