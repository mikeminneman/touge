"""Diffuse transition below surveyed trees at the near edge of a relief atlas."""

import numpy as np
import shapely as sh

from . import grove, visual_relief


def _smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def shade(rgb, origin, relief, rim, lake, box, grid):
    """Darken exposed verge under measured canopy. All distances are in metres.

    Origin and canopy use absolute east/north. The survey rim, lake and
    relief projection are local to the stage. Leave outer terrain, water
    and unsupported clearings alone. The input raster stays untouched.
    """
    n = len(rgb)
    if rgb.shape != (n, n, 3) or rgb.dtype != np.uint8 or n < 64:
        raise ValueError("Expected square RGB8 relief atlas")
    origin = np.asarray(origin, dtype=float)
    edge = np.asarray(rim)[:, :2]
    bounds = np.asarray(box, dtype=float).reshape(2, 2)
    if (
        origin.shape != (2,)
        or not np.isfinite(origin).all()
        or not np.isfinite(bounds).all()
        or np.any(bounds[1] <= bounds[0])
        or not np.isfinite(edge).all()
        or len(edge) < 3
    ):
        raise ValueError("Invalid canopy or survey boundary")
    # Invert the final atlas projection. At Nagao each texel spans about
    # 7 m east and 18 m north. One source pixel can straddle a clearing.
    centre = origin + np.asarray(relief["center_en_m"])

    def axes(sub):
        q = (np.arange(n)[:, None] + 0.5 + sub) / n
        return visual_relief.offsets(q, relief) * [1, -1] + centre

    axis = axes(0)
    keep = (axis >= bounds[0]) & (axis <= bounds[1])
    row, col = np.nonzero(keep[:, None, 1] & keep[None, :, 0])
    if len(row) == 0:
        raise ValueError("Reviewed trees lie beyond the relief atlas")
    xy = np.column_stack([axis[col, 0], axis[row, 1]])
    covered = np.zeros(len(xy))
    taps = [axes(t / 3) for t in (-1, 0, 1)]
    for x in taps:
        for y in taps:
            at = np.column_stack([x[col, 0], y[row, 1]])
            _, _, valid, density = grove._sample(grid, at)
            covered += valid * _smooth((density - 0.35) / 0.5) / 9
    # Apply a feather at the edge of the reviewed region. Use the actual
    # closed boundary so a long edge between sparse samples is still found.
    boundary = sh.LineString(np.vstack([edge, edge[0]]))
    d = sh.distance(sh.points(xy - origin), boundary)
    inside = np.min(np.minimum(xy - bounds[0], bounds[1] - xy), axis=1)
    weight = covered * _smooth(inside / 18) * (1 - _smooth((d - 15) / 23))
    if lake is not None:
        wet = sh.contains_xy(lake, *(xy - origin).T)
        weight[wet] = 0
    # The native grass and the regional material respond differently to
    # noon lighting. Keep the existing colour variation under a warmer,
    # lower-reflectance edge. The multiplier is an art setting.
    local = rgb[row, col]
    shaded = local * [0.70, 0.74, 0.52]
    result = rgb.copy()
    result[row, col] = np.rint(local + weight[:, None] * (shaded - local))
    changed = (result[row, col] != local).any(axis=1)
    if not changed.any():
        raise ValueError("No supported woodland transition in review area")
    return result, {
        "changed_texels": int(changed.sum()),
        "max_distance_m": round(float(d[changed].max()), 3),
        "sample_count": 9,
        "box_en_m": list(box),
        "warning": "Artistic ground response beneath survey-supported trees. Lighting varies.",
    }
