"""Fit only the lower surveyed shelf. Keep vegetation supports and the upper bank."""

import numpy as np
import shapely as sh
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_stone_fit as model
from integrations import sky_civil_edge_toe_fit as tf
from integrations import sky_rubble_grid as grid
from touge.acr import _require


def shell(track):
    front, back, _, _ = model.physical(track)
    return sh.Polygon(
        np.vstack([front[:, :2], back[::-1, :2]]).astype("f4").astype(float)
    )


def ground(p, g):
    x, y, h = grid.axes(p, g[:, :3]).T
    length = cut.grade.walk(p)[-1]
    use = (x > 0) & (x < length) & (y > -0.41) & (y < -0.19)
    sample = use & (np.floor(2 * x) % 4 != 0)
    s = np.linspace(0, length, int(np.ceil(length / 0.5)) + 1)
    values = []
    for t in s:
        a = h[sample & (abs(x - t) <= 1.2)]
        _require(len(a) >= 4 and abs(np.median(a)) < 0.095, "Unconfirmed lower shelf")
        values.append(np.median(a))
    return s, np.array(values), use & ~sample


def reserve(q, children, owners, slots, roots, groups):
    shapes = sh.polygons(q[children, :2])
    fixed = ~np.isin(slots[owners], list(grid.SOIL))
    tree = sh.STRtree(shapes)
    idx = tree.query(
        sh.points(roots[:, :2]), predicate="dwithin", distance=roots[:, 2] + 0.035
    )[1]
    fixed[idx] = True
    for key, group in groups.items():
        if key in ("wall", "post", "rail", "low_rail"):
            continue
        if key in ("edge", "deck", "paint", "road"):
            # Retain every original shared vertex. Verify projected contact
            # and all intersected triangles again after rounding.
            continue
        fixed[group.query(shapes, predicate="dwithin", distance=0.075)[0]] = True
    locked = np.zeros(len(q), bool)
    locked[children[fixed]] = True
    locked[grid.perimeter(children).ravel()] = True
    for key in ("edge", "deck", "road", "paint"):
        locked[
            groups[key].query(sh.points(q[:, :2]), predicate="dwithin", distance=0.15)[
                0
            ]
        ] = True
    return locked


def stage(p, track, q, children, roots, groups, slots, owners, g, cap=0.65, angle=63):
    locked = reserve(q, children, owners, slots, roots, groups)
    x, y, h = grid.axes(p, q).T
    s, lo, held = ground(p, g)
    shape = shell(track)
    sh.prepare(shape)
    hidden = sh.covers(shape, sh.polygons(q[children, :2]))
    base = np.interp(x, s, lo)
    # A narrow lower shelf rises a little towards the wall. Blend the outside
    # towards the measured approach, never raising the control.
    target = (
        base
        + 0.025
        + 0.10 * (np.clip(y, -0.35, 0) + 0.35)
        + 0.55 * np.maximum(-0.4 - y, 0.0)
    )
    active = ~locked & (y > -0.52) & (y < 0.001) & (x > 0.04) & (x < s[-1] - 0.04)
    limit = np.minimum.reduce(
        [np.full(len(q), cap), h - target, (y + 0.53) * 4.5, x * 1.6, (s[-1] - x) * 1.6]
    )
    active &= limit > 0.002
    _require(active.any(), "No eligible soil")
    # Every exposed piece has an explicit gradient constraint. The vertical
    # break is only permissible inside the closed stone core.
    idx = children[~hidden & active[children].any(1)]
    tri = q[idx]
    op = tf.gradient(tri)
    grad = np.einsum("ijk,ik->ij", op, tri[:, :, 2])
    bearing = np.arctan2(grad[:, 1], grad[:, 0])[:, None] + np.arange(12) * np.pi / 6
    vector = np.stack((np.cos(bearing), np.sin(bearing)), axis=2)
    planes = vector @ op
    slope = np.einsum("ijk,ik->ij", planes, tri[:, :, 2])
    bound = np.maximum(np.tan(np.deg2rad(angle)), slope.max(1))
    m = coo_matrix(
        (
            -planes.ravel(),
            (np.arange(slope.size).repeat(3), np.repeat(idx, 12, axis=0).ravel()),
        ),
        shape=(slope.size, len(q)),
    ).tocsr()
    result = linprog(
        -np.ones(active.sum()),
        m[:, active],
        (bound[:, None] - slope).ravel(),
        bounds=np.c_[np.zeros(active.sum()), limit[active]],
    )
    _require(result.success, "Infeasible bank")
    new = q.copy()
    new[active, 2] = (q[active, 2] - result.x).astype("f4")
    _require(np.array_equal(new[locked], q[locked]), "Protected root moved")
    return new, held, hidden
