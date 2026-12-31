"""A continuous buried plinth and keyed block toe. Preserve every upper joint."""

import numpy as np
import shapely as sh

from integrations import sky_civil_edge_grade as grade
from integrations.sky_civil_edge_clip import cross
from touge.acr import _require


def bary(points, t):
    x = t[:, 1, :2] - t[:, 0, :2]
    y = t[:, 2, :2] - t[:, 0, :2]
    z = points - t[:, 0, :2]
    den = cross(x, y)
    b = cross(z, y) / den
    c = cross(x, z) / den
    return np.column_stack((1 - b - c, b, c))


def overlay(q, v, block):
    """Exact ground gaps and effect of changing either end of the course."""
    fi = np.array([[0, 2, 1], [0, 3, 2]])
    tri = q[:, fi].reshape(-1, 3, 3)
    shape = sh.polygons(tri[:, :, :2])
    if (sh.area(shape) < 1.0e-8).any():
        return None
    u, j = v.index.query(shape)
    earth = sh.polygons(v.xyz[j, :, :2])
    keep = (sh.area(earth) > 1.0e-12) & sh.intersects(shape[u], earth)
    u, j = u[keep], j[keep]
    cut = sh.intersection(shape[u], earth[keep])
    size = np.bincount(u, weights=sh.area(cut), minlength=len(shape))
    if not np.allclose(size, sh.area(shape), rtol=1.0e-7, atol=2.0e-9):
        return None
    xy, idx = sh.get_coordinates(cut, return_index=True)
    face = u[idx]
    t = tri[face]
    terrain = v.xyz[j[idx]]
    weights = bary(xy, t)
    gap = (weights * t[:, :, 2] - bary(xy, terrain) * terrain[:, :, 2]).sum(1)
    # On the battered block only the lower two corners can move.
    k = fi[face % 2]
    if block:
        weights[k < 2] = 0
    left = (weights * ((k == 0) | (k == 3))).sum(1)
    right = weights.sum(1) - left
    return face // 2, gap, left, right


def join(high, low):
    return np.stack((high[:-1], high[1:], low[1:], low[:-1]), axis=1)


def baseline(mesh, r):
    _, a, b = r["parts"][0]
    old = grade.edges(mesh[33]["xyz"][a:b, :4])

    def series(i):
        return np.vstack(
            [mesh[s]["xyz"][u:t, :4] for s, u, t in r["parts"][i::6]]
        ).astype(float)

    blocks = series(1)
    ledge = series(2)
    crest = grade.edges(series(4))
    _require(
        len(blocks) == len(ledge) == len(old) - 1
        and np.max(abs(ledge[:, :2] - join(old, old)[:, :2])) < 0.0015,
        "Wrong plinth spans",
    )
    out = grade.edges(ledge[:, [3, 2]]) - old
    out[:, 2] = 0
    out /= np.linalg.norm(out, axis=1)[:, None]
    return old, blocks, crest, out


def set_toe(front, toe, blocks):
    sill = join(front, toe)
    panel = blocks.copy()
    panel[:, 2:] = sill[:, 2:]
    return sill, panel


def lower_bound(front, toe, blocks, surfaces):
    # Relative to the old lip, raise both knots by enough to lift every
    # clipped corner. Conservative even for sharply raked panel ends.
    add = np.full(len(front) - 1, -0.11)
    for block, q in enumerate(set_toe(front, toe, blocks)):
        for v in surfaces:
            result = overlay(q, v, block)
            if result is None:
                return None
            i, gap, left, right = result
            w = left + right
            if ((w < 1.0e-7) & (gap < 0.025)).any():
                return None
            use = w >= 1.0e-7
            np.maximum.at(add, i[use], (0.032 - gap[use]) / w[use])
    return front[:, 2] + np.maximum(np.r_[add[0], add], np.r_[add, add[-1]])


def pieces(mesh, r, lip, sill, panel):
    out = [(*r["parts"][0], lip)]
    i = j = 0
    for k in range(1, len(r["parts"]), 6):
        block, ledge, _, _, start, end = r["parts"][k : k + 6]
        n = block[2] - block[1]
        m = ledge[2] - ledge[1]
        group = panel[i : i + n]
        out.extend([(*block, group), (*ledge, sill[j : j + m])])
        for (s, u, t), bottom in zip(
            [start, end], [group[0, 3], group[-1, 2]], strict=True
        ):
            q = mesh[s]["xyz"][u:t, :4].copy()
            width = q[:, 1] - q[:, 0]
            q[:, 3] = bottom
            q[:, 2] = bottom + width
            out.append((s, u, t, q))
        i += n
        j += m
    _require(i == j == len(lip), "Incomplete wall")
    return out


def projection(p, roots):
    """Keep the entire projected lip outside the original cover envelopes."""
    lines = sh.linestrings(np.stack((p[:-1, :2], p[1:, :2]), axis=1))
    i, j = sh.STRtree(sh.points(roots[:, :2])).query(
        lines, predicate="dwithin", distance=roots[:, 2].max() + 0.21
    )
    margin = np.full(len(lines), 0.165)
    np.minimum.at(
        margin, i, sh.distance(lines[i], sh.points(roots[j, :2])) - roots[j, 2] - 0.032
    )
    bound = np.minimum(np.r_[margin[0], margin], np.r_[margin, margin[-1]])
    s = grade.walk(p)
    return np.min(bound[:, None] + 0.029 * abs(s[:, None] - s), axis=0)


def fit(mesh, r, surfaces, roots):
    old, blocks, crest, out = baseline(mesh, r)
    shift = projection(old, roots)
    if shift.min() < 0:
        return None, {"hold": "plant_contact"}
    front = old - shift[:, None] * out
    toe = front + 0.095 * out
    low = lower_bound(front, toe, blocks, surfaces)
    if low is None:
        return None, {"hold": "coverage_or_upper_face"}
    ground = grade.bounds(surfaces, front)
    if ground is None:
        return None, {"hold": "lip_coverage"}
    s = grade.walk(front)
    lower = np.maximum(low, ground + 0.069)
    upper = np.minimum(crest[:, 2] - 0.26, old[:, 2] + 0.54)
    z = grade.design(s, lower, upper, 0.22, 15)
    if z is None:
        return None, {"hold": "lip_grade_or_rise"}
    front[:, 2] = toe[:, 2] = z
    sill, panel = set_toe(front, toe, blocks)
    # Independently round the actual render geometry, including cell seams.
    sill, panel = [q.astype("f4") for q in (sill, panel)]
    lip = join(front, front - [0, 0, 1.10]).astype("f4")
    lift = z - old[:, 2]
    slope = (panel[:, :2] - panel[:, [3, 2]]).astype(float)
    ratio = np.linalg.norm(slope[:, :, :2], axis=2) / slope[:, :, 2]
    data = {
        "min_pull_m": float(shift.min()),
        "max_pull_m": float(shift.max()),
        "raise_m": float(lift.max()),
        "lower_m": float(max(0, -lift.min())),
        "peak_grade": float(np.max(abs(np.diff(z) / np.diff(s)))),
        "max_batter": float(ratio.max()),
        "min_batter": float(ratio.min()),
    }
    if ratio.min() < 0.05 or ratio.max() > 0.90:
        return None, dict(**data, hold="batter")
    for name, v in zip(("display", "collision"), surfaces, strict=True):
        top = v.profile(lip[:, :2])
        base = v.profile(lip[:, [3, 2]])
        measure = [overlay(q.astype(float), v, i) for i, q in enumerate((sill, panel))]
        if any(item is None for item in measure) or not (
            top.ok.all() and base.ok.all()
        ):
            return None, {"hold": "final_coverage"}
        gap = [float(item[1].min()) for item in measure]
        data[name] = {
            "min_lip_m": float(top.lo.min()),
            "max_lip_m": float(top.hi.max()),
            "min_seat_m": float(-base.hi.max()),
            "min_sill_m": gap[0],
            "min_face_m": gap[1],
        }
        if (
            min(gap) < 0.012
            or top.lo.min() < 0.05
            or base.hi.max() > -0.05
            or top.hi.max() > 0.93
        ):
            return None, dict(**data, hold="final_exposure")
    return pieces(mesh, r, lip, sill, panel), data
