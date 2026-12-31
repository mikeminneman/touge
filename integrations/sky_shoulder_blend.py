"""Material proposals only. No geometry, coverage, obstacle or planting updates."""

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra

from integrations.sky_shoulder_survey import RIM
from touge.acr import _require


def edges(tri):
    return np.unique(
        np.sort(tri[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0
    )


def shared(links, pairs, n):
    """At least one whole 1/12 edge, not a neighbouring point across a gap."""
    key = lambda p: p[:, 0].astype(np.int64) * n + p[:, 1]
    return np.isin(key(pairs), key(links))


def supported(d):
    s = d["survey"]
    # The containing metre has class-2 observations and a local fit across
    # neighbouring metres. Do not compensate a missing fit by using brightness.
    fit = s["ok"] & (s["ground"] >= 3) & (s["rms"] < 0.10) & (abs(d["dz"]) < 0.16)
    aerial = (d["rgb"].min(1) > 8) & (d["rgb"].max(1) < 215)
    timed = (d["timed"] > 57) & (d["timed"] < 13596)
    return {
        "ground": fit,
        "photo": aerial,
        "approach": timed,
        "control": ~d["held"],
        "soil": ~d["dirt"],
    }


def clearance(d, flags):
    tri = d["faces"]
    safe = np.logical_and.reduce(list(flags.values()))
    flat = d["xyz"][tri, :2].astype(float)
    area = np.abs(np.linalg.det(flat[:, 1:] - flat[:, :1])) / 2
    blocked = d["reserve"] | d["protected"] | ~safe[tri].all(1) | (area < 1e-8)
    # Any nonzero corner changes interpolation over its whole triangle. Retire
    # all owners of all three vertices, including copies in neighbouring cells.
    safe[tri[blocked]] = False
    return safe, blocked


def flow(xyz, tri, links, safe, rim):
    p = xyz.astype(float)
    n = len(p)
    pairs = edges(tri)
    pairs = pairs[pairs[:, 0] != pairs[:, 1]]
    a, b = pairs.T
    delta = np.linalg.norm(p[a, :2] - p[b, :2], axis=1)
    _require(
        np.isfinite(delta).all() and (delta > 0).all(), "Vertical or invalid verge"
    )
    seam = shared(links, pairs, n)
    _require(rim[pairs[seam]].all(), "Unexpected seam endpoint")
    both = safe[a] & safe[b]
    local = seam & both
    graph = csr_matrix((delta[both], (a[both], b[both])), shape=(n, n))
    _, group = connected_components(graph, directed=False)
    span = np.bincount(group[a[local]], weights=delta[local], minlength=n)
    seed = np.unique(pairs[local])
    eligible = safe & (span[group] >= 1.2)
    depth = (
        dijkstra(graph, indices=seed, min_only=True, directed=False)
        if len(seed)
        else np.full(n, np.inf)
    )
    eligible &= depth <= 1.5
    # Distance to the first unchanged neighbour along the surface. A protected
    # edge or missing link cannot act as a material donor.
    graph = csr_matrix((delta, (a, b)), shape=(n, n))
    stops = np.flatnonzero(~eligible)
    gap = (
        dijkstra(graph, indices=stops, min_only=True, directed=False, limit=1.0)
        if len(stops)
        else np.full(n, np.inf)
    )
    fade = np.minimum(1.0, gap / 0.78)
    fade = np.where(eligible, fade * fade * (3 - 2 * fade), 0)
    return pairs[seam], delta[seam], depth, fade


def material(d, depth, fade):
    """Continue the mixed surface at the seam, with a drier worn inner edge."""
    x, y = d["xyz"][:, :2].astype(float).T
    obs = d["survey"]
    # Original world-space modulation in metres. The imagery selects a broad
    # exposure range only. It is not a texture or a reflectance estimate.
    exposed = np.clip((d["rgb"].mean(1) - 80) / 90, 0, 1)
    grade = np.clip(np.hypot(obs["u"], obs["v"]) * 1.6, 0, 1)
    texture = (
        0.49 * np.sin(2.1 * x + 1.6 * y + np.cos(y * 0.38))
        + 0.30 * np.sin(3.1 * y - 0.7 * x)
        + 0.21 * np.sin(0.6 * x - 0.32 * y)
    )
    wear = np.where(d["rim"], 0, np.where(d["edge"], 1, np.clip(depth / 0.67, 0, 1)))
    target = np.c_[
        112 + 17 * texture + 10 * exposed,
        69 - 19 * exposed - 11 * texture,
        np.full(len(x), 255),
        68 + 19 * grade - 18 * texture,
    ]
    values = RIM + wear[:, None] * (target - RIM)
    codes = np.rint(fade[:, None] * values).astype("u1")
    codes[codes[:, 2] < 5] = 0
    return codes


def solve(d):
    flags = supported(d)
    safe, blocked = clearance(d, flags)
    seam, length, depth, fade = flow(d["xyz"], d["faces"], d["links"], safe, d["rim"])
    codes = material(d, depth, fade)
    used = codes.any(1)
    touched = used[d["faces"]].any(1)
    _require(
        not (touched & blocked).any() and not used[~safe].any(), "Protected triangle"
    )
    _require(not (used & (depth > 1.5)).any(), "No connection to mixed ground")
    _require((codes[d["rim"] & (fade == 1)] == RIM).all(), "Material seam")
    return {
        "codes": codes,
        "used": used,
        "seam": seam,
        "length": length,
        "touched": touched,
        "fade": fade,
        "depth": depth,
        "flags": flags,
        "blocked": blocked,
    }
