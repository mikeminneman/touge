"""Check finite protected sightlines against serialized stone, including the 250 mm guard."""

import numpy as np
import shapely as sh

from integrations import sector_a_views as av
from integrations import sky_civil_edge_source as src
from touge.acr import _require
from touge.project import sha

# Edges of the Cartesian product of a triangle and a line segment.
EDGES = np.array(
    [[0, 1], [1, 2], [2, 0], [3, 4], [4, 5], [5, 3], [0, 3], [1, 4], [2, 5]]
)


def proximity(tri, ray, pad):
    """Minimum horizontal separation where the absolute height difference is at most pad.

    The set of triangle minus segment offsets is the linear image of a prism.
    Slice that prism by the vertical tolerance before projecting into EN.
    Both original corners inside the slab and intersections along every edge
    are needed. A face can graze the distance threshold between all vertices.
    """
    offsets = (tri[:, None] - ray[None, :, None]).reshape(-1, 6, 3)
    start, end = offsets[:, EDGES].transpose(2, 0, 1, 3)
    d = end - start
    dz = d[:, :, 2]
    chunks = []
    owner = []
    i, j = np.nonzero(abs(offsets[:, :, 2]) <= pad)
    chunks.append(offsets[i, j, :2])
    owner.append(i)
    for z in (-pad, pad):
        t = np.divide(z - start[:, :, 2], dz, out=np.full_like(dz, -1.0), where=dz != 0)
        i, j = np.nonzero((t >= 0) & (t <= 1))
        chunks.append(start[i, j, :2] + d[i, j, :2] * t[i, j, None])
        owner.append(i)
    k = np.concatenate(owner)
    if not len(k):
        return np.inf
    order = k.argsort()
    _, ids = np.unique(k[order], return_inverse=True)
    hulls = sh.convex_hull(sh.multipoints(np.vstack(chunks)[order], indices=ids))
    return float(sh.distance(hulls, sh.Point(0, 0)).min())


def contacts(tri, rays, pad):
    """Broad phase by the fully padded box. Recheck every candidate triangle."""
    lo, hi = tri.min(1) - pad, tri.max(1) + pad
    active = np.flatnonzero(av.lawn.clip(rays, (lo.min(0), hi.max(0))))
    hits = []
    for i in active:
        ray = rays[i]
        delta = ray[1] - ray[0]
        keep = ((delta != 0) | ((ray[0] >= lo) & (ray[0] <= hi))).all(1)
        a = (lo - ray[0]) / np.where(delta != 0, delta, 1)
        b = (hi - ray[0]) / np.where(delta != 0, delta, 1)
        x = np.where(delta != 0, np.minimum(a, b), 0)
        y = np.where(delta != 0, np.maximum(a, b), 1)
        keep &= np.maximum(x.max(1), 0) <= np.minimum(y.min(1), 1) + 1.0e-12
        if keep.any() and proximity(tri[keep], ray, pad) <= pad + 1.0e-9:
            hits.append(int(i))
    return hits


def registered():
    rays, stations = av.screens()
    return np.concatenate([rays, stations]) - [0, 0, src.UP]


def road(tri):
    """Both 1.45 m eye offsets to the deck width over the next 40 timed metres.

    Convex hulls overbound all the segments and interpolate neighbouring eyes.
    Check both directions, all offsets between the eyes and all deck targets.
    """
    _require(sha(av.AXIS) == av.AXIS_PIN, "Stale sight corridor")
    axis = np.fromfile(av.AXIS, "<f4").reshape(-1, 10).astype(float)
    subset = axis[(axis[:, 2] >= 13000) & (axis[:, 2] <= 13220)]
    edge = subset[:, 6:].reshape(-1, 2, 2)
    unit = edge[:, 0] - edge[:, 1]
    unit /= np.linalg.norm(unit, axis=1)[:, None]
    eyes = subset[:, None, 3:5] + unit[:, None] * np.array([1.45, -1.45])[None, :, None]
    _require(
        len(subset) > 200 and np.diff(subset[:, 2]).max() < 1.2, "Incomplete corridor"
    )
    t = subset[:, 2]
    i, j = np.nonzero(
        (t[:-1, None] - t[None, 1:] <= 40) & (t[None, :-1] - t[1:, None] <= 40)
    )
    pts = np.concatenate([eyes[i], eyes[i + 1], edge[j], edge[j + 1]], axis=1)
    corners = sh.convex_hull(sh.multipoints(pts))
    # The two short walls are almost straight. Bound each by a single hull.
    shape = sh.MultiPoint(tri[:, :, :2].reshape(-1, 2)).convex_hull
    gap = sh.distance(corners, shape).min()
    return float(gap)
