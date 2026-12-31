"""Private, measured lowering of the first shoulder. No change to either crest."""

import numpy as np
import shapely as sh
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, hstack, vstack

from integrations import sky_bench_fit as bench
from integrations import sky_bench_mats as mats
from integrations import sky_civil_edge_ground as cut
from integrations import sky_rubble_grade as grade
from integrations import sky_rubble_grid as grid
from touge.acr import _require

END = 12.08
# Pinned original triangles whose shared edge splits produced uplift under
# the verge in exploratory float32 replay. Keep the entire parent unsplit.
CONTROL = "2827978d7f06960520a2a8d450ad358c2378e35e01993372c16910eb0d049ece"
EDGE = (807, 925, 1001, 1022, 1028, 934, 917, 921, 996, 815)


def line(track, reach):
    p = np.c_[track[:, 1:3], track[:, 5]]
    v = p[-1] - p[-2]
    return np.vstack([p, p[-1] + v * (reach / np.linalg.norm(v[:2]))])


def protected(tri, slots, groups):
    _require(
        mats.digest(tri.astype("<f4").tobytes() + slots.astype("<u2").tobytes())
        == CONTROL,
        "Stale terrace plan",
    )
    shapes = sh.polygons(tri[:, :, :2])
    marker = np.unique(groups["delineator"].query(shapes, predicate="intersects")[0])
    edges = groups["edge"].query(shapes, predicate="intersects")[0]
    _require(
        len(marker) == 3 and np.isin(EDGE, edges).all(), "Changed shoulder contacts"
    )
    return marker


def refine(align, tri, slots, roots, move, fixed, marker):
    # The existing grid routine accepts points inside the parent to lock it.
    keep = ~move
    keep[fixed] = False
    faces = np.r_[marker, EDGE]
    locks = np.vstack([roots[keep], tri[faces].mean(1) * [1, 1, 0]])
    q, children, owners, geo, _ = grid.refine(align, tri, slots, locks)
    _require((np.bincount(owners)[faces] == 1).all(), "Split protected parent")
    return q, children, owners, geo


def reference(p, g, front):
    X, N, H = grid.axes(p, g[:, :3]).T
    shelf = (X > 0) & (X < front) & (N > -0.41) & (N < -0.19)
    training = np.floor(X * 2) % 4 != 0
    sample = shelf & training
    s = cut.grade.walk(p)[:-1]
    values = [H[sample & (abs(X - x0) <= 1.5)] for x0 in s]
    _require(min(map(len, values)) >= 4, "Missing lower shelf")
    offsets = np.array([np.median(a) for a in values])
    side = (X > 0) & (X < front) & training
    bands = [H[side & (abs(N - u) < 0.05)] for u in (-0.85, -0.75, -0.65, -0.55, -0.45)]
    _require(
        min(map(len, bands)) >= 12 and abs(offsets).max() < 0.04,
        "Insufficient outer returns",
    )
    rise = [float(np.median(a)) for a in bands]
    _require(
        np.all(np.diff(rise) < 0) and rise[0] < 0.42 and rise[-1] > 0.03,
        "Unsupported crossfall",
    )
    extension = (X > front) & (X < END) & (N > -0.46) & (N < 0.01)
    _require(
        extension.sum() >= 15 and set(g[extension, 3]) == {90, 91},
        "Unconfirmed transition",
    )
    return s, offsets, rise, shelf & ~training, extension


def solve(p, track, g, tri, slots, roots, move, items, groups, q, children, owners):
    front = track[-1, 0]
    reserve = grade.reserve(q, children, owners, slots, roots[~move], groups)
    x, y, h = grid.axes(p, q).T
    hidden = sh.covers(grade.shell(track), sh.polygons(q[children, :2]))
    w, zz, idxmat, lo, hi, _ = mats.contacts(q, children, items)
    dz = w @ q[:, 2] - zz
    s, offsets, rise, held, extension = reference(p, g, front)
    # Blend only in the short measured transition. No hidden vertical return
    # may continue past the closed end of the existing facing.
    end = END
    cap = bench.CAP
    target = np.interp(x, s, offsets) + np.interp(
        y,
        [-0.85, -0.75, -0.65, -0.55, -0.45, -0.36, -0.22, -0.08, 0],
        [*rise, 0.026, 0.012, 0.027, 0.055],
    )
    target += np.clip((x - front + 1.5) / 4, 0, 1) * (
        np.interp(
            y,
            [-0.75, -0.55, -0.42, -0.30, -0.12, 0],
            [0.33, 0.285, 0.235, 0.145, 0.015, 0.01],
        )
        - target
    )
    # hold short return, protect each face crossing the marker, edge.
    limit = np.minimum.reduce(
        [np.full(len(q), cap), h - target, (y + 0.75) * 3.5, x * 1.6, (end - x) * 1.05]
    )
    free = ~reserve & (y < 0.001) & (x > 0.04) & (x < end - 0.04) & (limit > 0.002)
    ii = children[~hidden & free[children].any(1)]
    gradient, headroom = bench.slope_limits(q, ii)
    edge = bench.pavement(q, children, groups["edge"])
    count = len(items)
    columns = csr_matrix(
        (np.ones(len(idxmat)), (np.arange(len(idxmat)), idxmat)),
        shape=(len(idxmat), count),
    )
    ct = hstack([-w[:, free], columns])

    def soil(matrix):
        return hstack([matrix[:, free], csr_matrix((matrix.shape[0], count))])

    sel = np.flatnonzero(extension)
    extra = mats.project(q, children, g[sel, :2])
    safe = np.maximum(0, extra @ q[:, 2] - g[sel, 2] - 0.002)
    system = vstack([soil(gradient), ct, -ct, soil(edge), soil(extra)])
    bounds = np.c_[
        np.zeros(free.sum() + count), np.r_[limit[free], np.full(count, cap - 0.0005)]
    ]
    result = linprog(
        np.r_[-np.ones(free.sum()), np.full(count, 0.05)],
        system,
        np.r_[headroom, hi - dz, dz - lo, np.full(edge.shape[0], 0.000069), safe],
        bounds=bounds,
    )

    _require(result.success, "Infeasible terrace")
    new = q.copy()
    new[free, 2] = (q[free, 2] - result.x[: free.sum()]).astype("f4")
    _require(np.array_equal(q[reserve], new[reserve]), "Moved protected soil")
    return new, hidden, result.x[free.sum() :], rise, held, extension
