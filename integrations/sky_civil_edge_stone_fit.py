"""Private thin stone facing hypothesis. The inside remains the original terrain."""

import numpy as np
import shapely as sh
from scipy.ndimage import gaussian_filter1d

from integrations import sky_civil_edge_grade as grade
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_wall as wall
from touge.acr import _require


def profile(p, g):
    line = sh.LineString(p[:, :2])
    ss = grade.walk(p)
    s = np.linspace(0, ss[-1], int(np.ceil(ss[-1] / 0.5)) + 1)
    points = g[sh.dwithin(sh.points(g[:, :2]), line, 0.60)]
    x, y, z = cut.axes(p, points[:, :3])
    keep = (x > 0.025) & (x < ss[-1] - 0.025)
    base = np.stack([np.interp(s, ss, k) for k in p.T], axis=1)

    def smooth(t):
        fit = np.polyval(np.polyfit(s, t, 1), s)
        return gaussian_filter1d(t - fit, 3) + fit

    xy = np.stack([smooth(k) for k in base[:, :2].T], axis=1)
    dx = np.gradient(xy, axis=0)
    n = dx[:, [1, 0]] * [-1, 1]
    n /= np.linalg.norm(n, axis=1)[:, None]
    rows = []
    for a, b in zip(s, base, strict=True):
        take = (abs(x - a) < 1.50) & keep
        zone = take & (y > -0.35) & (y < 0.35)
        bottom = take & (y < -0.19) & (y > -0.44)
        brow = take & (y > 0.11) & (y < 0.42)
        _require(min(bottom.sum(), brow.sum()) >= 3, "Insufficient ground samples")
        lo = np.median(z[bottom])
        hi = np.median(z[brow])
        mid = (lo + hi) * 0.5
        az = zone & (z <= mid)
        bz = zone & (z > mid)
        _require(min(az.sum(), bz.sum()) >= 3 and hi - lo > 0.4, "Missing step")
        m = (np.quantile(y[az], 0.94) + np.quantile(y[bz], 0.06)) / 2
        rows.append([lo + b[2], hi + b[2], m, sum(az), sum(bz)])
    data = np.array(rows)
    off = ((xy - base[:, :2]) * n).sum(1)
    lo, hi, measured, _, _ = data.T
    error = abs(off - measured)
    _require(error.max() < 0.12 and abs(off).max() < 0.025, "Unsupported plan")
    bottom = smooth(lo)
    top = grade.design(s, hi - 0.035, hi + 0.065, 0.16, 16)
    _require(top is not None and (top - bottom).min() > 0.5, "Unresolved grade")
    report = {
        "min_samples": int(data[:, 3:].min()),
        "max_plan_residual_m": float(error.max()),
        "median_plan_residual_m": float(np.median(error)),
        "smooth_plan_m": float(abs(off).max()),
        "max_top_fit_m": float(abs(top - hi).max()),
        "max_base_fit_m": float(abs(bottom - lo).max()),
        "peak_grade": float(np.max(abs(np.diff(top) / np.diff(s)))),
        "knots": np.c_[s, xy, lo, hi, bottom, top, measured].tolist(),
    }
    return np.c_[s, xy, n, bottom, top], report


def back_depth(track, roots):
    lines = sh.linestrings(np.stack((track[:-1, 1:3], track[1:, 1:3]), axis=1))
    side = cut.axes(
        np.c_[track[:, 1:3], track[:, 6]], np.c_[roots[:, :2], np.zeros(len(roots))]
    )[1]
    active = roots[side > 0]
    d = np.full(len(lines), 0.135)
    if len(active):
        gap = (
            sh.distance(lines[:, None], sh.points(active[:, :2])[None, :])
            - active[None, :, 2]
        )
        d = np.minimum(d, gap.min(1) - 0.031)
    limit = np.minimum(np.r_[d[0], d], np.r_[d, d[-1]])
    s = track[:, 0]
    depth = np.min(limit[:, None] + 0.08 * abs(s - s[:, None]), axis=0)
    _require(depth.min() >= 0.015, "No room for return")
    return np.c_[track, depth]


def physical(profile):
    """End points are ENU. The front faces the road. Full lower edge stays buried."""
    _, x, y, nx, ny, lo, hi, depth = profile.T
    face = np.c_[x - 0.010 * nx, y - 0.010 * ny, hi]
    back = np.c_[x + depth * nx, y + depth * ny, hi - 0.005]
    return face, back, np.c_[face[:, :2], lo - 0.135], np.c_[back[:, :2], lo - 0.135]


def contact(profile, surface):
    face, back, base, rear = [p.astype("f4").astype(float) for p in physical(profile)]
    up = wall.overlay(wall.join(face, back), surface, False)
    down = wall.overlay(wall.join(rear, base), surface, False)
    _require(up is not None and down is not None, "Missing supporting terrain")
    roof = surface.profile(np.stack((face[:-1], face[1:]), axis=1))
    _require(roof.ok.all(), "Crest seam")
    return {
        "top_m": float(up[1].min()),
        "seat_m": float(-down[1].max()),
        "min_visible_m": float(roof.lo.min()),
        "max_visible_m": float(roof.hi.max()),
        "median_visible_m": float(np.median((roof.lo + roof.hi) / 2)),
    }
