"""Fit the lower shelf and shoulder together with existing vertical plant pivots."""

import numpy as np
import shapely as sh
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, csr_matrix, hstack, vstack

from integrations import sky_bench_mats as plants
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_toe_fit as tf
from integrations import sky_civil_edge_wall as wall
from integrations import sky_rubble_grade as bank
from integrations import sky_rubble_grid as grid
from touge.acr import _require

CAP = 0.70
ANGLE = 56


def refine(p, tri, slots, roots, active, fixed):
    old, faces, _ = cut.lattice(tri)
    locked = roots[~active]
    pin = ~active
    pin[fixed] = False
    _, children, owners, _, prec = grid.refine(p, tri, slots, roots[pin])
    frozen = np.zeros(len(tri), bool)
    frozen[
        sh.STRtree(sh.polygons(tri[:, :, :2])).query(
            sh.points(locked[:, :2]), predicate="dwithin", distance=0.002
        )[1]
    ] = True
    frozen |= (
        sh.distance(sh.points(tri[:, :, :2]), sh.LineString(p[:, :2])).max(1) > 0.999
    )
    # Resolve the slope transition at the road side of the surveyed low shelf.
    for location in [-0.75, -0.59]:
        prec, children, owners = grid.crease(
            p, prec, children, owners, location, frozen
        )
    q = prec.astype("f4").astype(float)
    summary = grid.certify(old, faces, q, children, owners)
    # Give incident parents a shared interpolated Z at the rounded plan vertex.
    z, n = np.zeros((2, len(q)))
    vp = tri[owners]
    for kk in children.T:
        a = (wall.bary(q[kk, :2], vp) * vp[:, :, 2]).sum(1)
        np.add.at(z, kk, a)
        np.add.at(n, kk, 1)
    q[len(old) :, 2] = (z[len(old) :] / n[len(old) :]).astype("f4")
    return q, children, owners, summary


def profile(p, g):
    s, lo, held = bank.ground(p, g)
    x, y, h = grid.axes(p, g[:, :3]).T
    take = (x > 0) & (x < s[-1]) & (np.floor(x * 2) % 4 != 0)
    outer = np.array([-0.9, -0.75, -0.65, -0.55])
    rise = []
    for n in outer:
        values = h[take & (abs(y - n) < 0.05)]
        _require(len(values) >= 12, "Missing shoulder samples")
        rise.append(float(np.median(values)))
    _require(
        np.all(np.diff(rise) < 0) and rise[-1] > 0.012 and rise[0] < 0.42,
        "Unsupported shelf profile",
    )
    return s, lo, held, outer, rise


def pavement(q, children, edge):
    # Constrain the entire continuous edge overlap, including fractional slivers.
    tree = sh.STRtree(sh.polygons(q[children, :2]))
    ig, it = tree.query(edge.geometries, predicate="intersects")
    xy, ix = sh.get_coordinates(
        sh.intersection(edge.geometries[ig], tree.geometries[it]), return_index=True
    )
    ids = children[it[ix]]
    w = wall.bary(xy, q[ids])
    _require(len(w) > 0 and w.min() > -1.0e-5, "Lost edge overlap")
    return csr_matrix(
        (w.ravel(), (np.arange(len(w)).repeat(3), ids.ravel())), shape=(len(w), len(q))
    )


def slope_limits(q, ii):
    tr = q[ii]
    op = tf.gradient(tr)
    grad = np.einsum("ijk,ik->ij", op, tr[:, :, 2])
    bearing = np.arctan2(grad[:, 1], grad[:, 0])[:, None] + np.arange(12) * np.pi / 6
    planes = np.stack((np.cos(bearing), np.sin(bearing)), axis=2) @ op
    slope = np.einsum("ijk,ik->ij", planes, tr[:, :, 2])
    bound = np.maximum(np.tan(np.deg2rad(ANGLE)), slope.max(1))
    m = coo_matrix(
        (
            -planes.ravel(),
            (np.arange(slope.size).repeat(3), np.repeat(ii, 12, axis=0).ravel()),
        ),
        shape=(slope.size, len(q)),
    ).tocsr()
    return m, (bound[:, None] - slope).ravel()


def solve(p, track, q, children, owners, slots, locked, groups, g, mats):
    reserve = bank.reserve(q, children, owners, slots, locked, groups)
    x, y, h = grid.axes(p, q).T
    s, lo, held, outer, rise = profile(p, g)
    hidden = sh.covers(bank.shell(track), sh.polygons(q[children, :2]))
    target = np.interp(x, s, lo) + np.interp(
        y, [*outer, -0.46, -0.22, -0.08, 0], [*rise, 0.012, 0.012, 0.03, 0.052]
    )
    limit = np.minimum.reduce(
        [np.full(len(q), CAP), h - target, (y + 0.83) * 4.5, x * 1.6, (s[-1] - x) * 1.6]
    )
    active = ~reserve & (y < 0.001) & (x > 0.04) & (x < s[-1] - 0.04) & (limit > 0.002)
    _require(active.any(), "No free shelf")
    # Each unburied child has a slope limit. At the near-vertical break the whole
    # triangle must be inside the existing closed stone core.
    ii = children[~hidden & active[children].any(1)]
    gradient, headroom = slope_limits(q, ii)
    edge = pavement(q, children, groups["edge"])
    weights, z, owner, lo, hi, _ = plants.contacts(q, children, mats)
    dz = weights @ q[:, 2] - z
    # Positive unknowns lower each terrain vertex or plant. At any point on a
    # stem the new embed is old embed minus ground drop plus plant drop.
    count = len(mats)
    item = csr_matrix(
        (np.ones(len(owner)), (np.arange(len(owner)), owner)), shape=(len(owner), count)
    )
    constraint = hstack([-weights[:, active], item])

    def soil_only(matrix):
        return hstack([matrix[:, active], csr_matrix((matrix.shape[0], count))])

    system = vstack([soil_only(gradient), constraint, -constraint, soil_only(edge)])
    bounds = np.c_[
        np.zeros(active.sum() + count), np.r_[limit[active], np.full(count, CAP)]
    ]
    result = linprog(
        np.r_[-np.ones(active.sum()), np.full(count, 0.05)],
        system,
        np.r_[headroom, hi - dz, dz - lo, np.full(edge.shape[0], 0.000069)],
        bounds=bounds,
    )
    _require(result.success, "Infeasible mat contact")
    new = q.copy()
    new[active, 2] = (q[active, 2] - result.x[: active.sum()]).astype("f4")
    _require(np.array_equal(q[reserve], new[reserve]), "Moved reserve")
    return new, held, hidden, result.x[active.sum() :], rise
