"""Photo-guided strip fit. Positive offset is left of the direction of travel."""

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d, median_filter
from scipy.spatial import cKDTree

from .survey import orthophoto, stations


def smooth(x, sigma):
    # Linear extrapolation at the ends avoids slowing down the strip there.
    k = min(len(x) - 1, max(1, int(np.ceil(4 * sigma))))
    return gaussian_filter1d(
        np.pad(
            x, [(k, k)] + [(0, 0)] * (x.ndim - 1), mode="reflect", reflect_type="odd"
        ),
        sigma,
        axis=0,
    )[k:-k]


def frame(xy):
    t = np.gradient(xy, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None]
    return t, t[:, ::-1] * [-1, 1]


def ridge(score, offsets, prior, scale):
    """Trace a connected paint ridge through intermittent shadows and skips."""
    cost = (offsets - prior) ** 2 / scale**2 - score
    parent = np.zeros(cost.shape, dtype=np.int16)
    for row in range(1, len(cost)):
        last = np.pad(cost[row - 1], 3, constant_values=np.inf)
        options = (
            np.lib.stride_tricks.sliding_window_view(last, 7)
            + 0.45 * np.arange(-3, 4) ** 2
        )
        parent[row] = np.argmin(options, axis=1) - 3
        cost[row] += np.min(options, axis=1)
    path = np.zeros(len(cost), dtype=int)
    path[-1] = cost[-1].argmin()
    for row in range(len(cost) - 1, 0, -1):
        path[row - 1] = path[row] + parent[row, path[row]]
    return offsets[path], score[np.arange(len(path)), path]


def markings(rgb, offsets):
    r, g, b = rgb.astype(float).transpose(2, 0, 1)
    y = (r + g + b) / 3
    local = gaussian_filter1d(y, 5, axis=1)
    # Yellow centre paint is both bright and redder than neighbouring asphalt.
    yellow = (r - b) - gaussian_filter1d(r - b, 7, axis=1)
    contrast = (y - local) / (local + 15)
    center, cs = ridge(
        gaussian_filter1d(np.clip(contrast * 7 + yellow / 13, 0, 6), 2, axis=0),
        offsets,
        0,
        1.45,
    )
    edge = gaussian_filter1d(
        np.clip(contrast * 9 - np.maximum(yellow, 0) / 15, 0, 5), 2, axis=0
    )
    left, ls = ridge(edge, offsets, center[:, None] + 3.25, 0.78)
    right, rs = ridge(edge, offsets, center[:, None] - 3.25, 0.78)
    return np.column_stack([right, center, left]), np.column_stack([rs, cs, ls])


def guide_prior(base, s, priors):
    """Registered horizontal priors in original guide metres, positive left."""
    delta = np.zeros(len(s))
    last = s[0]
    for item in priors:
        pairs = np.asarray(item["anchors"], dtype=float)
        if (
            pairs.ndim != 2
            or pairs.shape[1] != 2
            or len(pairs) < 3
            or not np.isfinite(pairs).all()
            or not item.get("source", "").strip()
        ):
            raise ValueError("Expected sourced station and offset pairs")
        x, y = pairs.T
        if (
            x[0] < last
            or x[-1] > s[-1]
            or np.any(np.diff(x) <= 0)
            or y[0] != 0
            or y[-1] != 0
            or max(abs(y)) > 5
            or x[-1] - x[0] < 30
        ):
            raise ValueError("Check centre prior range, ordering and endpoint offsets")
        delta += np.interp(s, x, y)
        last = x[-1]
    offset = smooth(delta, 7)
    return base + frame(base)[1] * offset[:, None], offset != 0


def trace(line, start, length, photos, *, priors=()):
    # Trace on a half-metre grid. Keep the observation and the inferred edge separate.
    s = np.linspace(start, start + length, round(length * 2) + 1)
    base = smooth(stations(line, s), 10)
    if priors:
        base, reviewed = guide_prior(base, s, priors)
    _, n = frame(base)
    d = np.arange(-7, 7.01, 0.1)
    rgb = orthophoto(photos, base[:, None] + n[:, None] * d[None, :, None])
    paint, confidence = markings(rgb, d)
    middle = (paint[:, 0] + paint[:, 2]) / 2
    mid = smooth(base + middle[:, None] * n, 7)
    width = smooth(median_filter(paint[:, 2] - paint[:, 0], 9), 10)
    poor = (confidence[:, [0, 2]].min(1) < 0.6) | (abs(middle - paint[:, 1]) > 0.55)
    if np.mean(confidence[:, 1] > 0.5) < 0.3 or np.any((width < 4) | (width > 11)):
        raise ValueError(
            "Ambiguous paint. Supply better source geometry or inspect this section."
        )
    return {
        "s": s,
        **({"reviewed_guide": reviewed} if priors else {}),
        "xy": mid,
        "width": width,
        "paint": base[:, None] + n[:, None] * paint[:, :, None],
        "poor": poor,
        "signal": confidence,
        "photo": rgb,
    }


def project(xy, p):
    """Closest station with sub-sample tangent distance and signed offset."""
    t, n = frame(xy)
    _, idx = cKDTree(xy).query(p[:, :2])
    delta = p[:, :2] - xy[idx]
    along = (delta * t[idx]).sum(1)
    lateral = (delta * n[idx]).sum(1)
    return idx, along, lateral


def robust_fit(x, y, z):
    # A quadratic crown with locally linear longitudinal and cross gradients.
    a = np.column_stack([np.ones_like(x), x, y, y * y])
    w = np.exp(-0.5 * (x / 1.25) ** 2)
    weights = w
    for _ in range(4):
        coef = np.linalg.lstsq(a * weights[:, None], z * weights, rcond=None)[0]
        diff = abs(z - a @ coef)
        weights = w * np.minimum(1, 0.045 / np.maximum(diff, 1e-6))
    return coef, np.median(diff)


def holdout(points):
    key = np.rint(points[:, :2] * 1000).astype(np.int64)
    return ((key[:, 0] * 73856093 ^ key[:, 1] * 19349663) % 5) == 0


def fit(trace, points, *, roofs=()):
    xy, width = trace["xy"], trace["width"]
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    idx, delta, y = project(xy, points)
    s = arc[idx] + delta
    limit = (
        trace["fit_edges"][idx, (y > 0).astype(int)]
        if "fit_edges" in trace
        else width[idx] / 2
    )
    mask = (s >= 0) & (s <= arc[-1]) & (abs(y) < limit - 0.12)
    p = points[mask]
    s, y = s[mask], y[mask]
    if len(p) < len(xy) * 3:
        raise ValueError("Insufficient classified ground near the roadway")
    # Stable point split prior to fitting. Identical locations stay in the same split.
    test = holdout(p)
    order = np.flatnonzero(~test)
    order = order[np.argsort(s[order])]
    sorted_s = s[order]
    coef = np.full((len(xy), 4), np.nan)
    mad = np.full(len(xy), np.nan)
    counts = np.zeros(len(xy), dtype=int)
    covered = np.zeros(len(xy), dtype=bool)
    for a, b in roofs:
        if not 0 < b - a <= 18 or a < trace["s"][0] + 5 or b > trace["s"][-1] - 5:
            raise ValueError("Roof interpolation needs a short, supported interval")
        covered |= (trace["s"] >= a) & (trace["s"] <= b)
    for i, d in enumerate(arc):
        a, b = np.searchsorted(sorted_s, [d - 2.5, d + 2.5])
        take = order[a:b]
        counts[i] = len(take)
        if covered[i] or len(take) < 30 or np.ptp(y[take]) < width[i] * 0.65:
            continue
        coef[i], mad[i] = robust_fit(s[take] - d, y[take], p[take, 2])
    missing = ~np.isfinite(coef[:, 0])
    valid = np.flatnonzero(~missing)
    if covered.any():
        for a, b in np.flatnonzero(np.diff(np.r_[False, covered, False])).reshape(
            -1, 2
        ):
            if arc[b] - arc[a - 1] > 20 or missing[a - 1] or missing[b]:
                raise ValueError("Unmeasured road at the edge of a reviewed roof")
    supported = np.flatnonzero(~missing | covered)
    if len(valid) < 2 or max(np.diff(np.r_[-1, supported, len(xy)])) > 10:
        raise ValueError(
            "Unsupported road span > 5 m. Inspect for gaps, bridges or tunnels."
        )
    for j in range(4):
        coef[:, j] = np.interp(arc, arc[valid], coef[valid, j])
    z = smooth(coef[:, 0], 2.5)
    bank = smooth(coef[:, 2], 5)
    crown = smooth(coef[:, 3], 6)
    flags = trace["poor"] | missing | (mad > 0.06) | (abs(bank) > 0.13)
    return dict(
        arc=arc,
        z=z,
        bank=bank,
        crown=crown,
        flags=flags,
        missing=missing,
        samples=counts,
        mad=mad,
        ground=p,
        offset=y,
        distance=s,
        test=test,
        **trace,
    )


def mesh(road, spacing=0.2, across=0.2):
    arc = road["arc"]
    if not (0.05 <= spacing <= 2 and 0.05 <= across <= 2):
        raise ValueError("Invalid sampling distance")
    s = np.linspace(0, arc[-1], int(np.ceil(arc[-1] / spacing)) + 1)

    def at(key):
        return CubicSpline(arc, road[key])(s)

    xy = at("xy")
    z, bank, crown, width = map(at, ("z", "bank", "crown", "width"))
    tangent, n = frame(xy)
    sections = 2 * int(np.ceil(width.max() / (2 * across)))
    # Asymmetric limits move the grid midpoint, never the fitted road profile.
    shift = (
        np.diff(at("edges"), axis=1).ravel() / 2
        if "edges" in road
        else np.zeros(len(s))
    )
    lateral = np.linspace(-0.5, 0.5, sections + 1) * width[:, None] + shift[:, None]
    surface = xy[:, None] + n[:, None] * lateral[:, :, None]
    height = z[:, None] + bank[:, None] * lateral + crown[:, None] * lateral**2
    grid = np.dstack([surface, height])
    origin = grid[0, sections // 2].copy()
    grid -= origin
    ids = np.arange(grid.shape[0] * grid.shape[1]).reshape(grid.shape[:2])
    a, b, c, d = (
        x.ravel() for x in (ids[:-1, :-1], ids[1:, :-1], ids[1:, 1:], ids[:-1, 1:])
    )
    faces = np.vstack([np.column_stack([a, b, c]), np.column_stack([a, c, d])]).astype(
        "i4"
    )
    middle = grid[:, sections // 2]
    actual_s = np.r_[
        0, np.cumsum(np.linalg.norm(np.diff(middle[:, :2], axis=0), axis=1))
    ]
    return {
        "vertices": grid.reshape(-1, 3),
        "faces": faces,
        "centerline": grid[:, sections // 2],
        "widths": width,
        "origin": origin,
        "station": s,
        "bank": bank + 2 * crown * shift,
        "crown": crown,
        "curvature": (np.gradient(tangent, s, axis=0) * n).sum(1),
        "grade": np.gradient(middle[:, 2], actual_s),
    }


def check(road, m):
    f, v = m["faces"], m["vertices"]
    a, b, c = v[f.T]
    normal = np.cross(b - a, c - a)
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    if not np.isfinite(normal).all() or normal[:, 2].min() < 0.85:
        raise ValueError("Invalid normal, folded or steep road grid")
    # Estimate the containing triangle in strip coordinates and solve its plane for Z.
    p = road["ground"][road["test"]] - m["origin"]
    s = m["station"]
    axis = CubicSpline(road["arc"], road["xy"])(s) - m["origin"][:2]
    idx, ds, lateral = project(axis, p)
    across_center = ((m["centerline"][:, :2] - axis) * frame(axis)[1]).sum(1)
    lateral -= np.interp(s[idx] + ds, s, across_center)
    u = (s[idx] + ds) / s[1]
    ncol = len(v) // len(s)
    fraction = lateral / np.interp(u, np.arange(len(s)), m["widths"]) + 0.5
    covered = (fraction >= 0) & (fraction <= 1)
    right = np.clip(
        fraction * (ncol - 1),
        0,
        ncol - 1.000001,
    )
    base = np.clip(u.astype(int), 0, len(s) - 2)

    def eval_faces(row, col, other):
        face = row * (ncol - 1) + col + other * (len(f) // 2)
        delta = ((p - a[face]) * normal[face]).sum(1) / normal[face, 2]
        return delta

    dy = right - np.floor(right)
    error = eval_faces(base, right.astype(int), dy > (u - base))
    if not np.any(covered):
        raise ValueError("No held-out returns fall within the road mesh")
    error[~covered] = np.nan
    interior = road["fit_edges"].sum(axis=1) if "fit_edges" in road else road["width"]
    right_limit = road["fit_edges"][:, 0] if "fit_edges" in road else interior / 2
    cells = np.unique(
        np.column_stack(
            [
                np.minimum(road["distance"].astype(int), int(np.ceil(s[-1])) - 1),
                np.clip(
                    np.floor(
                        (
                            (
                                road["offset"]
                                + np.interp(road["distance"], road["arc"], right_limit)
                            )
                            / np.interp(road["distance"], road["arc"], interior)
                        )
                        * 6
                    ).astype(int),
                    0,
                    5,
                ),
            ]
        ),
        axis=0,
    )
    length = float(s[-1])
    area = float(np.trapezoid(interior - 0.24, road["arc"]))
    metrics = {
        "length_m": length,
        "area_m2": area,
        "ground_points": len(road["ground"]),
        "ground_per_m2": len(road["ground"]) / area,
        "coverage_fraction": len(cells) / (6 * int(np.ceil(length))),
        "held_out": int(covered.sum()),
        "outside_mesh": int((~covered).sum()),
        "median_abs_m": float(np.nanmedian(abs(error))),
        "p95_abs_m": float(np.nanpercentile(abs(error), 95)),
        "rmse_m": float(np.sqrt(np.nanmean(error**2))),
        "flagged_fraction": float(road["flags"].mean()),
        "interpolated_stations": int(road["missing"].sum()),
        "min_normal_z": float(normal[:, 2].min()),
        "triangles": len(f),
        "vertices": len(v),
        "max_step_m": float(np.max(abs(np.diff(v[:, 2].reshape(-1, ncol), axis=0)))),
    }
    for key in ("widths", "grade", "curvature", "bank"):
        metrics[key] = np.percentile(m[key], [0, 50, 100]).tolist()
    metrics["elevation_m"] = np.percentile(road["z"], [0, 50, 100]).tolist()
    return metrics, error
