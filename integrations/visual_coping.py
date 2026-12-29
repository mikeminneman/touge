"""Optional continuous front coping for already accepted survey walls.

IR metres throughout, X east, Y original survey elevation, Z south. The caller
owns registration of the final display terrain, marker plan and other obstacles,
and must keep the source wall on overrides and unsupported observations.
"""

import itertools

import numpy as np
import shapely as sh
from scipy.optimize import minimize
from scipy.sparse import diags

from touge.acr import _require

_UP = np.array([0.0, 1.0, 0.0])
_ROUNDING = 0.00001  # margin for six-decimal strip serialization


def _grade(s, raw, lower):
    """Fit a smooth crest at the original nonuniform stations, never above raw."""
    d = np.diff(s)
    slope = diags([-1 / d, 1 / d], [0, 1], shape=(len(d), len(s)), format="csr")
    mid = (d[:-1] + d[1:]) / 2
    curvature = (
        diags([-1 / mid, 1 / mid], [0, 1], shape=(len(mid), len(d)), format="csr")
        @ slope
    )
    weights = diags(np.r_[d[0], mid, d[-1]])
    # Balance data error against change in grade at a 1.5 m smoothing length.
    q = (weights + 1.5**4 * (curvature.T @ diags(mid) @ curvature)).tocsr()
    trend = np.interp(s, s[[0, -1]], raw[[0, -1]])
    target = weights @ (raw - trend)

    def cost(x):
        y = q @ x
        return 0.5 * x @ y - x @ target, y - target

    fit = minimize(
        cost,
        raw - trend,
        jac=True,
        method="L-BFGS-B",
        bounds=list(zip(lower - trend, raw - trend, strict=True)),
        options={"maxiter": 1500, "ftol": 1e-13, "gtol": 1e-9},
    )
    if fit.success and np.all(np.isfinite(fit.x)):
        return np.clip(fit.x + trend, lower, raw)
    return None


def _panels(s, normal, rise, batter, margin, count):
    """Minimise height spread, width variation and turning at fixed strip count."""
    n = len(s)
    mean = s[-1] / count
    # Store feasible neighbouring cuts only. A single extrusion must seat the
    # highest knot without pushing the low end of the panel into the road.
    edges = []
    for a, end in enumerate(
        np.searchsorted(s, s + max(7.0, mean * 1.75), side="right")[:-1]
    ):
        g = rise[a:end]
        high = np.maximum.accumulate(g)
        spread = high - np.minimum.accumulate(g)
        reserve = margin[a:end] - batter * 0.08 - 0.09 - 0.08 - 0.045
        capacity = np.minimum.accumulate(reserve + batter * g) - batter * high
        size = s[a:end] - s[a]
        turn = np.minimum.accumulate(normal[a:end] @ normal[a])
        # As in the source, a turn past the threshold may end the current panel.
        safe = (size > 0) & (capacity > 0) & (np.r_[1.0, turn[:-1]] >= 0.99)
        penalty = (
            ((size - mean) / mean) ** 2
            + 2 * spread**2
            + 0.03 * np.maximum(0, (1 - turn) * 100) ** 2
        )
        b = np.flatnonzero(safe)
        edges.append(np.column_stack([np.full(len(b), a), a + b, penalty[b]]))
    left, right, penalty = np.vstack(edges).T
    left, right = left.astype(int), right.astype(int)
    best = np.full(n, np.inf)
    best[0] = 0
    prev = []
    for _ in range(count):
        trial = best[left] + penalty
        best.fill(np.inf)
        np.minimum.at(best, right, trial)
        wins = (trial == best[right]) & np.isfinite(trial)
        if not np.any(wins):
            return None
        src = np.full(n, n, dtype=int)
        np.minimum.at(src, right[wins], left[wins])
        prev.append(src)
    if not np.isfinite(best[-1]):
        return None
    cuts = [n - 1]
    for src in reversed(prev):
        cuts.append(int(src[cuts[-1]]))
    return cuts[::-1]


def _terrain_check(front, triangles):
    """Clip every fascia segment to every overlapping triangle in plan.

    Both heights are linear on the clipped interval. Testing both endpoints
    catches a ridge between survey knots. Reject gaps, including interior holes.
    """
    xy = front[:, [0, 2]]
    seg = sh.STRtree(sh.linestrings(np.stack([xy[:-1], xy[1:]], axis=1)))
    xz = triangles[:, :, [0, 2]]
    face, i = seg.query(sh.box(*np.column_stack([xz.min(1), xz.max(1)]).T))
    a, b, c = xz[face].transpose(1, 0, 2)
    u, v = b - a, c - a
    den = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    ok = np.abs(den) > 1e-12
    i, face, u, v = i[ok], face[ok], u[ok], v[ok]
    segment = i[:, None] + [0, 1]
    delta = xy[segment] - a[ok, None]
    x, y = delta.transpose(2, 0, 1)
    w1 = (x * v[:, 1, None] - y * v[:, 0, None]) / den[ok, None]
    w2 = (y * u[:, 0, None] - x * u[:, 1, None]) / den[ok, None]
    bary = np.stack([1 - w1 - w2, w1, w2], axis=2)
    # Each barycentric weight must stay nonnegative.
    w = bary[:, 0] + 1e-10
    step = bary[:, 1] - bary[:, 0]
    t = -w / np.where(step == 0, 1, step)
    lo = np.maximum(0, np.where(step > 0, t, 0).max(1))
    hi = np.minimum(1, np.where(step < 0, t, 1).min(1))
    keep = (lo <= hi) & np.all((step != 0) | (w >= 0), axis=1)
    i, lo, hi = i[keep], lo[keep], hi[keep]
    order = np.lexsort((lo, i))
    begin = (i + lo)[order]
    end = np.maximum.accumulate((i + hi)[order])
    if (
        not len(end)
        or end[-1] < len(xy) - 1 - 1e-8
        or np.any(begin > np.r_[0, end[:-1]] + 1e-8)
    ):
        return "ground-gap"
    gap = front[segment[keep], 1] - np.einsum(
        "ijk,ik->ij", bary[keep], triangles[face[keep], :, 1]
    )
    exposure = gap[:, 0, None] + np.column_stack([lo, hi]) * (gap[:, 1:] - gap[:, :1])
    if not np.isfinite(exposure).all() or exposure.min() < 0.01 + _ROUNDING:
        return "cap-burial"
    # Gross frame error, e.g. preview-local altitude paired with absolute IR
    # elevations. Bound by the source's 10 m wall and 1 m ground tolerances.
    if exposure.max() > 11:
        return "ground-height"
    return None


class Guard:
    """Reusable guard built from one verified stage, in the same IR as the wall.

    Pass the pavement polygon, final display ground excluding apron and gutter,
    approved marker centres and the marker adapter's rotation-safe radius.
    Optional obstacles are further IR XZ geometries, e.g. posts and gutters.
    Keep inputs fixed during replay and recheck marker selections afterwards.
    """

    graded = False

    def __init__(self, road, points, faces, markers_xz, marker_radius, *, obstacles=()):
        vertices = np.array(points, dtype=float, copy=True)
        faces = np.array(faces, copy=True)
        markers = np.asarray(markers_xz, dtype=float)
        _require(
            isinstance(road, sh.Polygon) and road.is_valid and not road.is_empty,
            "Invalid coping pavement",
        )
        _require(
            vertices.ndim == 2
            and vertices.shape[1] == 3
            and np.isfinite(vertices).all()
            and faces.ndim == 2
            and faces.shape[1] == 3
            and faces.dtype.kind in "iu"
            and faces.size
            and faces.min() >= 0
            and faces.max() < len(vertices),
            "Invalid coping terrain",
        )
        _require(
            markers.ndim == 2
            and markers.shape[1] == 2
            and len(markers) > 0
            and np.isfinite(markers).all()
            and isinstance(marker_radius, (float, int, np.number))
            and np.isfinite(marker_radius)
            and marker_radius > 0,
            "Invalid coping markers",
        )
        self.road = sh.Polygon(road.exterior, road.interiors)
        sh.prepare(self.road)
        edges = []
        for ring in sh.get_rings(road):
            xy = sh.get_coordinates(ring)
            edges.append(np.stack([xy[:-1], xy[1:]], axis=1))
        self.border = sh.STRtree(sh.linestrings(np.vstack(edges)))
        self.markers = sh.STRtree(sh.points(markers))
        self.radius = marker_radius
        obstacles = list(obstacles)
        _require(
            np.all(sh.is_valid(obstacles)) and not np.any(sh.is_empty(obstacles)),
            "Invalid coping obstacle",
        )
        self.obstacles = sh.STRtree(obstacles)
        vertices.setflags(write=False)
        faces.setflags(write=False)
        self.vertices = vertices
        self.faces = faces
        # A box per face, without constructing a polygon for every triangle
        # along a multi-kilometre stage.
        self.bounds = np.empty((len(faces), 4))
        for k in range(0, len(faces), 32768):
            sl = slice(k, k + 32768)
            xz = vertices[faces[sl]][:, :, [0, 2]]
            self.bounds[sl] = np.column_stack([xz.min(1), xz.max(1)])

    def check(self, parts, front):
        rings = []
        for _, p, delta, _ in parts:
            unit = delta / np.linalg.norm(delta)
            d = np.diff(p, axis=0)
            if np.any(np.linalg.norm(np.cross(d, unit), axis=1) <= 0.00011):
                return "degenerate-strip"
            a = p[:, [0, 2]]
            b = a + delta[[0, 2]]
            rings.append(np.stack([a[:-1], a[1:], b[1:], b[:-1]], axis=1))
        sweep = sh.convex_hull(sh.multipoints(np.vstack(rings)))
        if (
            sh.intersects(self.road, sweep).any()
            or self.border.query(
                sweep, predicate="dwithin", distance=0.08 + _ROUNDING
            ).size
        ):
            return "pavement-clearance"
        if self.markers.query(
            sweep, predicate="dwithin", distance=self.radius + _ROUNDING
        ).size:
            return "marker-overlap"
        if self.obstacles.query(sweep, predicate="dwithin", distance=_ROUNDING).size:
            return "obstacle-overlap"
        xy = front[:, [0, 2]]
        x0, z0, x1, z1 = self.bounds.T
        left, near = xy.min(0)
        right, far = xy.max(0)
        hits = (x1 >= left) & (x0 <= right) & (z1 >= near) & (z0 <= far)
        return _terrain_check(front, self.vertices[self.faces[hits]])


def _lap_extension(parts, i, end, along, need, low, high):
    """A horizontal continuation of the face with its top and end return."""
    _, p, d, _ = parts[i]
    step = p[end] - p[-2 if end == -1 else 1]
    step -= d * (step[1] / d[1])
    step[1] = 0.0
    advance = step @ along
    if advance <= need:
        return None
    shift = step * (need / advance)
    # Do not move a run extremum or run beyond it. Let the other panel
    # take the full lap when one end has to stay fixed.
    _, top, across, _ = parts[i + 2]
    cap = i + 5 if end == -1 else i + 4
    side = parts[cap][1]
    edge = np.vstack([top[end], top[end] + across, side, side + d])
    axis = np.abs(shift) > 1e-10
    if np.any(
        np.minimum(edge, edge + shift)[:, axis] <= low[axis] + _ROUNDING
    ) or np.any(np.maximum(edge, edge + shift)[:, axis] >= high[axis] - _ROUNDING):
        return None
    return p[end], top[end], side, shift


def _joint_laps(parts, cuts, base, outward):
    """Return whether the laps changed, or None if the run cannot be closed.

    On bends the two raked extrusions can diverge below the coping. Each
    edge is affine in elevation. The least overlap occurs at the top or
    bottom of the common height range, including the buried foot.
    """
    points = np.vstack([q for _, p, d, _ in parts for q in (p, p + d)])
    low, high = points.min(0), points.max(0)
    changed = False
    for j, knot in enumerate(cuts[1:-1]):
        left = 1 + 6 * j
        right = left + 6
        _, a, da, _ = parts[left]
        _, b, db, _ = parts[right]
        bottom = max(a[-1, 1] + da[1], b[0, 1] + db[1])
        top = min(a[-1, 1], b[0, 1])
        if bottom >= top:
            return None
        y = np.array([bottom, top])[:, None]
        pa = a[-1] + (y - a[-1, 1]) * da / da[1]
        pb = b[0] + (y - b[0, 1]) * db / db[1]
        along = np.cross(_UP, outward[knot])
        if along @ (base[knot + 1] - base[knot - 1]) < 0:
            along = -along
        need = 0.01 + _ROUNDING - np.min((pa - pb) @ along)
        if need <= 0:
            continue
        choices = [
            _lap_extension(parts, left, -1, along, need, low, high),
            _lap_extension(parts, right, 0, -along, need, low, high),
        ]
        available = [option for option in choices if option is not None]
        if not available:
            return None
        for face, cap, side, shift in available:
            shift /= len(available)
            face += shift
            cap += shift
            side += shift
        changed = True
    return changed


def continuous(base, heights, batter, outward, original, guard):
    """Return (parts, status) for one accepted, unedited steep-ground wall.

    Pass the identical base, heights, batter and outward arrays supplied to
    roadside._wall and its original result. Preserve every curb strip and
    fall back to the entire original run if a geometric guard fails.
    """
    base, heights, outward = (
        np.asarray(x, dtype=float) for x in (base, heights, outward)
    )
    n = len(base) if base.ndim == 2 else 0
    _require(
        isinstance(guard, Guard)
        and base.shape == (n, 3)
        and n >= 2
        and outward.shape == base.shape
        and heights.shape == (n,)
        and np.isfinite(base).all()
        and np.isfinite(outward).all()
        and np.all((heights >= 0.35) & (heights <= 10))
        and 0 <= batter <= 1
        and np.allclose(outward[:, 1], 0, atol=1e-9)
        and np.allclose(np.linalg.norm(outward, axis=1), 1),
        "Invalid coping inputs",
    )
    count = (len(original) - 1) // 6
    _require(
        count >= 1
        and [part[0] for part in original]
        == ["curb"] + ["blocks", "curb", "cap", "cap", "cap", "cap"] * count,
        "Expected original wall strips",
    )
    lip = original[0][1]
    _require(
        lip.shape == base.shape
        and np.isfinite(lip).all()
        and np.all(lip[:, 1] >= base[:, 1] + 0.02 - 1e-8)
        and np.all(lip[:, 1] <= base[:, 1] + 1.17 + 1e-8)
        and np.allclose(
            lip[:, [0, 2]], (base - 0.108 * outward)[:, [0, 2]], rtol=0, atol=1e-8
        )
        and sum(len(p) - 1 for role, p, _, _ in original if role == "blocks") == n - 1,
        "Original wall and survey differ",
    )
    if n < 3:
        return original, "short-run"
    xy = base[:, [0, 2]]
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    _require(np.all(np.diff(s) >= 0.002), "Degenerate coping samples")
    toe = lip[:, 1] - 0.11
    raw = base[:, 1] + heights
    profile = _grade(s, raw, np.minimum(toe + 0.25, raw))
    if profile is None or np.any(profile - toe <= 0.1):
        return original, "infeasible-grade"
    (index, _), d = guard.border.query_nearest(
        sh.points(xy), all_matches=False, return_distance=True
    )
    margin = np.empty(n)
    margin[index] = d
    args = base, batter, outward, original, guard, s, toe, margin, count
    previous = _assemble(profile, *args)
    if not guard.graded or previous[1] != "continuous":
        return previous
    from integrations.civil_wall import grades

    for proposal in grades(s, raw, profile, toe):
        parts, status = _assemble(proposal, *args)
        if status == "continuous":
            return parts, status
    return previous


def _assemble(profile, base, batter, outward, original, guard, s, toe, margin, count):
    """Fit and guard a complete candidate. Never keep isolated panel changes."""
    n = len(base)
    rise = profile - toe
    cuts = _panels(s, outward, rise, batter, margin, count)
    if cuts is None:
        return original, "infeasible-panels"
    crest = base + (batter * rise - 0.09)[:, None] * outward
    crest[:, 1] = profile
    front = crest - 0.025 * outward
    if not sh.LineString(front[:, [0, 2]]).is_simple:
        return original, "folded-front"
    parts = [original[0]]
    for i, (a, b) in enumerate(itertools.pairwise(cuts)):
        group = slice(a, b + 1)
        facing = outward[group].mean(0)
        facing /= np.linalg.norm(facing)
        axis = _UP + batter * facing
        h = rise[group].max()
        face = crest[group].copy()
        top = front[group].copy()
        tangent = face[-1] - face[0]
        if np.linalg.norm(tangent) < 0.0001:
            return original, "degenerate-strip"
        tangent /= np.linalg.norm(tangent)
        if a:
            face[0] -= 0.07 * tangent
            top[0] -= 0.07 * tangent
        if b < n - 1:
            face[-1] += 0.07 * tangent
            top[-1] += 0.07 * tangent
        # Keep the existing lip panel breaks. Only the blocks and top lap.
        parts.extend(
            [
                ("blocks", face, -axis * (h + 0.08), np.linalg.norm(axis) * h),
                original[6 * i + 2],
                ("cap", top, 0.39 * facing, 1.6),
                ("cap", front[group], -_UP * 0.075, 1.6),
            ]
        )
        for k in (0, -1):
            parts.append(
                (
                    "cap",
                    np.stack([face[k], face[k] + 0.36 * facing]),
                    -axis * (h + 0.08),
                    1.6,
                )
            )
    # Never promote a rejected run by adjusting a lap. Recheck the full
    # swept footprint if an internal endpoint moved.
    failure = guard.check(parts, front)
    if not failure:
        changed = _joint_laps(parts, cuts, base, outward)
        if changed is None:
            return original, "infeasible-joint"
        if changed:
            failure = guard.check(parts, front)
    return (original, failure) if failure else (parts, "continuous")
