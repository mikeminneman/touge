"""Shallow display-only earth cut on the original triangulation. No XY motion."""

import numpy as np
import shapely as sh
from scipy.optimize import linprog
from scipy.sparse import coo_matrix, vstack
from scipy.spatial import cKDTree

from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_wall as wall
from touge.acr import _require

SLOTS = {1, 12, 13}


def domains(p, xyz, faces, border, slots, roots, groups):
    station, side, _ = cut.axes(p, xyz)
    length = cut.grade.walk(p)[-1]
    work = (
        (station > 0.50)
        & (station < length - 0.50)
        & (side > -0.205)
        & (side < 0.345)
        & ~border
    )
    q = sh.polygons(xyz[faces, :2])
    fixed = ~np.isin(slots, list(SLOTS))
    trees = sh.STRtree(q)
    i = trees.query(
        sh.points(roots[:, :2]), predicate="dwithin", distance=roots[:, 2] + 0.035
    )[1]
    fixed[i] = True
    for name, tree in groups.items():
        if name == "wall":
            continue
        if name in ("deck", "edge", "paint", "road"):
            # A bank triangle can end exactly on a fixed pavement line.
            # Lock every near vertex, then check *interiors* in acceptance().
            work[
                tree.query(sh.points(xyz[:, :2]), predicate="dwithin", distance=0.15)[0]
            ] = False
        else:
            fixed[tree.query(q, predicate="dwithin", distance=0.070)[0]] = True
    work[faces[fixed].ravel()] = False
    return work, fixed


def acceptance(old, new, faces, allowed, fixed, groups):
    changed = old[:, 2] != new[:, 2]
    touched = changed[faces].any(1)
    dh = old[:, 2] - new[:, 2]
    _require(
        changed.any()
        and not np.any(changed & ~allowed)
        and not np.any(touched & fixed)
        and np.array_equal(old[:, :2], new[:, :2])
        and np.isfinite(new).all()
        and dh.min() >= 0
        and dh.max() <= 0.35001,
        "Forbidden cut",
    )
    tri = old[faces[touched]]
    area = sh.polygons(tri[:, :, :2])
    shifts = {}
    for key in ("deck", "road", "paint", "edge"):
        tree = groups[key]
        i, j = tree.query(area, predicate="intersects")
        dz = 0.0
        if len(i):
            shape = sh.intersection(area[i], tree.geometries[j])
            xy, ix = sh.get_coordinates(shape, return_index=True)
            weights = wall.bary(xy, tri[i[ix]])
            dz = float(abs((weights * dh[faces[touched][i[ix]]]).sum(1)).max())
            _require(key == "edge" and dz < 0.00005, "Pavement contact changed")
        shifts[key] = dz
    return changed, touched, shifts


def gradient(points):
    a = points[:, 1:, :2] - points[:, :1, :2]
    return np.linalg.inv(a) @ np.array([[-1.0, 1.0, 0.0], [-1.0, 0.0, 1.0]])


def angles(tri):
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    return np.rad2deg(np.arctan2(np.linalg.norm(n[:, :2], axis=1), abs(n[:, 2])))


def fit(p, g, xyz, faces, active):
    x, y, z = cut.axes(p, g)
    within = (x > 0) & (x < cut.grade.walk(p)[-1]) & (abs(y) < 0.55)
    train = within & (np.floor(2 * x) % 4 != 0)
    a, b, h = cut.axes(p, xyz)
    # Search in an ellipse along the surveyed wall. Relative heights track
    # the fitted grade even where the road is climbing quickly.
    scale = np.array([0.64, 0.115])
    tree = cKDTree(np.c_[x[train], y[train]] / scale)
    dist, index = tree.query(np.c_[a, b] / scale, k=10)
    limit = np.quantile(z[train][index], 0.6, axis=1)
    hi = np.clip(h - limit - 0.015, 0, 0.35)
    free = active & (hi > 0.005) & (dist[:, 5] < 1.65)
    _require(free.any(), "No direct support for soil cut")
    # Limit gradients in 24 compass directions, including the old slope
    # direction where it already exceeded 68 degrees. Hold steep faces
    # to their existing maximum gradient on this lattice.
    ids = faces[free[faces].any(1)]
    tri = xyz[ids]
    op = gradient(tri)
    grad = np.einsum("ijk,ik->ij", op, tri[:, :, 2])
    bearing = np.arctan2(grad[:, 1], grad[:, 0])[:, None] + np.arange(24) * np.pi / 12
    vector = np.stack((np.cos(bearing), np.sin(bearing)), axis=2)
    planes = vector @ op
    slope = np.einsum("ijk,ik->ij", planes, tri[:, :, 2])
    bound = np.maximum(np.tan(np.deg2rad(68)), slope.max(1))
    m = coo_matrix(
        (
            -planes.ravel(),
            (np.arange(slope.size).repeat(3), np.repeat(ids, 24, axis=0).ravel()),
        ),
        shape=(slope.size, len(xyz)),
    ).tocsr()
    # For points already below survey, forbid further cuts through the
    # point. Otherwise retain at least the measured level less 25 mm.
    i, j, w = cut.weights(g[train], xyz[faces])
    room = (w * xyz[faces[j], 2]).sum(1) - g[train][i, 2] + 0.025
    probes = coo_matrix(
        (w.ravel(), (np.arange(len(i)).repeat(3), faces[j].ravel())),
        shape=(len(i), len(xyz)),
    ).tocsr()
    combined = vstack((m, probes), format="csr")[:, free]
    result = linprog(
        -np.ones(free.sum()),
        combined,
        np.r_[(bound[:, None] - slope).ravel(), np.maximum(room, 0)],
        bounds=np.c_[np.zeros(free.sum()), hi[free]],
    )
    _require(result.success, "Soil fit failed")
    out = xyz.copy()
    out[free, 2] = (xyz[free, 2] - result.x).astype("f4")
    return out, within & ~train, dist[:, 5]


def normals(xyz, faces):
    q = xyz[faces]
    n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    v = np.zeros_like(xyz)
    np.add.at(v, faces.ravel(), np.repeat(n * np.sign(n[:, 2:]), 3, axis=0))
    return v / np.maximum(np.linalg.norm(v, axis=1)[:, None], 1.0e-15)
