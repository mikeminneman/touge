"""Conservative continuous 3D sight corridors at Nagao. Local ENU in metres."""

import json

import numpy as np
from scipy.spatial import ConvexHull

from integrations import growth_start as start
from integrations import sector_e as checks
from integrations.growth_sites import require
from touge.project import sha

CUSHION = 0.251
EYE = 0.40
LATERAL = 1.8
AREA = (-16.0, 56.0)


def control():
    require(
        sha(start.BENCH) == start.PINS[start.BENCH]
        and sha(start.TIMING) == start.PINS[start.TIMING],
        "Changed approach evidence",
    )
    with np.load(start.BENCH) as data:
        r, p, w, edge, v = (data[k] for k in ("r", "p", "w", "z", "v"))
    low = (r[:, 4] == 2) & (r[:, 2] < edge - 0.75) & (w < 10) & (abs(p - 21) < 6)
    left = low & (v > 0)
    deep = left & (r[:, 2] < edge - 2.7)
    require(
        [low.sum(), left.sum(), deep.sum()] == [2377, 70, 36], "Changed suspect shelf"
    )
    target = r[low, :3] - start.control.ORIGIN
    upper = edge[low] - start.control.ORIGIN[2]
    require(
        np.isfinite(target).all() and np.all(upper > target[:, 2]),
        "Invalid low endpoints",
    )
    ride = start.control.path()
    timing = np.array(json.loads(start.TIMING.read_bytes())["samples"])
    clock = np.interp(ride[:, 7], *timing.T)
    require(sha(checks.DRIVE) == checks.bend.DRIVE, "Changed camera track")
    path = np.fromfile(checks.DRIVE, dtype="<f8").reshape(-1, 6)
    require(
        np.allclose(ride[:, 1:4], path[:, 1:4], rtol=0, atol=0.001),
        "Shifted centreline",
    )
    selected = np.flatnonzero(
        ((clock >= AREA[0]) & (clock <= AREA[1]))
        | ((path[:, 4] >= AREA[0]) & (path[:, 4] <= AREA[1]))
    )
    lo, hi = selected[0] - 1, selected[-1] + 1
    require(
        lo >= 0
        and hi < len(path)
        and np.all(np.diff(path[:, 4]) > 0)
        and len(selected) > 84,
        "Incomplete approach",
    )
    return path[lo : hi + 1, 1:4], target, upper, left[low], path[lo : hi + 1, 4]


def eye_hull(points, segments=16):
    """Outward regular polygon contains every lateral offset in either direction."""
    require(
        segments >= 8 and len(points) >= 2 and np.isfinite(points).all(),
        "Incomplete eye sweep",
    )
    angle = np.arange(segments) * 2 * np.pi / segments
    radius = (LATERAL + 0.002) / np.cos(np.pi / segments)
    ring = np.c_[
        np.cos(angle) * radius, np.sin(angle) * radius, np.full(segments, EYE - 0.002)
    ]
    return (points[:, None, :] + ring).reshape(-1, 3)


def planes(eyes, targets):
    """The upward extrusion includes every higher eye and upper endpoint."""
    require(len(targets) > 0 and np.isfinite(targets).all(), "Missing low returns")
    vertices = np.vstack((eyes, targets))
    hull = ConvexHull(vertices)
    a = hull.equations
    # Every half-space points outward. Discard all that would constrain a
    # higher ray. Duplicates and extra near-zero slopes only cost precision.
    xy = ConvexHull(vertices[:, :2]).equations
    return np.vstack([a[a[:, 2] <= 0], np.insert(xy, 2, 0.0, axis=1)])


def separated(eq, xy, top, radius):
    """Positive values certify a separating plane outside the expanded plant."""
    require(
        len(eq) > 0 and np.all(eq[:, 2] <= 0), "An upper plane cannot certify a view"
    )
    horizontal = np.linalg.norm(eq[:, :2], axis=1)
    pad = CUSHION * (horizontal - eq[:, 2])
    centre = np.c_[xy, top]
    return np.max(
        centre @ eq[:, :3].T + eq[:, 3] - radius[:, None] * horizontal - pad, axis=1
    )


def sweep(centres, target, left, xy, top, radius, step=5, cell=1.5):
    """All eye segments and all returns, including occluded ones. Never bridge
    the depression in the geometry. Hold spans where separation is uncertain.
    """
    n = len(top)
    require(
        n == len(xy) == len(radius)
        and np.all(np.isfinite(np.c_[xy, top, radius]))
        and np.all(radius > 0),
        "Invalid plant envelope",
    )
    require(
        len(centres) > 1 and len(target) == len(left) > 0 and step > 0 and cell > 0,
        "Missing view groups",
    )
    # Each group contains a subset of original targets. The convex hull
    # overbounds all segment interpolations, even inside bends.
    _, groups = np.unique(
        np.c_[left, np.floor(target[:, :2] / cell)], axis=0, return_inverse=True
    )
    targets = [target[groups == j] for j in range(groups.max() + 1)]
    margin = np.full(n, np.inf)
    failures = np.full((n, 2), -1, int)
    blocks = 0
    for i in range(0, len(centres) - 1, step):
        eyes = eye_hull(centres[i : i + step + 1])
        for j, points in enumerate(targets):
            eq = planes(eyes, points)
            ids = np.flatnonzero(margin > 0)
            for a in range(0, len(ids), 512):
                q = ids[a : a + 512]
                m = separated(eq, xy[q], top[q], radius[q])
                update = m < margin[q]
                margin[q[update]] = m[update]
                failures[q[update]] = [i, j]
            blocks += 1
    require(np.isfinite(margin).all(), "Unswept envelope")
    return (
        margin,
        failures,
        {
            "targets": len(target),
            "eye_segments": len(centres) - 1,
            "groups": len(targets),
            "blocks": blocks,
            "step": step,
            "cell_m": cell,
        },
    )
