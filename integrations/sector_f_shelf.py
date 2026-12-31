"""Geographic proof and a CPU mirror of the optional Skyline shelf shader.

Local X east, Y north, Z up in metres. The procedural surface conveys the
texture of cover, never its height. No new mesh, silhouette or placement.
"""

import json
import zlib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_ridge as ridge
from integrations import sky_distance as sky
from integrations.sky_distance import mix, noise, smooth
from scripts.ground_survey import require
from touge.project import sha

# EN centre, horizontal radii, east shear per metre north, full-weight fraction.
# These windows are fixed only for the registered B43 local frame.
MEADOW = (2751.0, -8054.0, 24.0, 62.4, 0.4, 0.58)
STAND = (2793.0, -7465.0, 109.0, 162.0, 0.0, 0.57)
WINDOWS = {"meadow": MEADOW, "stand": STAND}
SHADER = Path("site/sky-shelf.mjs")
OVERHEAD = np.array([0.18730329670795595, -0.3244188263233282, 0.9271838545667874])
LOW = np.array([0.8445901329136354, -0.30740566853549883, 0.4383711467890774])
ROT = np.array([[0.8, -0.6], [0.6, 0.8]])


def radius(xy, window):
    e, n, a, b, shear, _ = window
    x, y = (xy - [e, n]).T
    return np.hypot((x + shear * y) / a, y / b)


def footprint(window):
    """Conservatively cover all intersected 1 m cells and an outer safety row."""
    e, n, a, b, shear, _ = window
    rough = int(np.ceil((max(a, b) + 6) * (1 + abs(shear))))
    dy, dx = np.mgrid[-rough:rough, -rough:rough]
    xy = np.column_stack([e + dx.ravel() + 0.5, n + dy.ravel() + 0.5])
    # Norm of this shear is at most 1 + |shear|. Exceed a half cell
    # diagonal by another full metre, including when the window is skewed.
    margin = 1.72 * (1 + abs(shear)) / min(a, b)
    keep = radius(xy, window) < 1 + margin
    require(
        not (
            keep & ((abs(dx.ravel()) >= rough - 1) | (abs(dy.ravel()) >= rough - 1))
        ).any(),
        "Clipped proof grid",
    )
    return xy[keep]


def validate(name, xy, rgb, scl, obs, blocked, road):
    reference = footprint(WINDOWS[name])
    require(
        np.array_equal(xy, reference)
        and rgb.shape == (len(xy), 3)
        and obs.shape == (len(xy), 4)
        and scl.shape == blocked.shape == road.shape == (len(xy),),
        "Unregistered shelf samples",
    )
    r, g, b = rgb.astype(float).T
    lum = rgb @ sky.LUMA
    # Open ground may include much brighter grass than the forest limit.
    # Permit this only for the grass response, with separate return checks.
    ok = (
        (scl == 4)
        & (g >= r + 4)
        & (g >= b + 7)
        & (lum <= (126 if name == "meadow" else 112))
    )
    require(
        ok.all()
        and not blocked.any()
        and np.all(road >= 72)
        and np.isfinite(road).all(),
        "Water, cloud, civil or colour hold",
    )
    require(
        np.isin(obs, [0, 1]).all() and np.all(obs[:, 1:] <= obs[:, :1]),
        "Invalid airborne samples",
    )
    ground, low, mid, high = obs.sum(0).astype(int)
    if name == "meadow":
        require(
            ground >= 0.97 * len(xy) and high < 0.2 * ground and mid < 0.24 * ground,
            "Open slope evidence changed",
        )
    else:
        require(
            ground >= 0.89 * len(xy) and high >= 0.87 * ground and mid > 0.55 * ground,
            "Woodland evidence changed",
        )
    return {
        "checked_metre_centres": len(xy),
        "ground": int(ground),
        "low": int(low),
        "middle": int(mid),
        "upper": int(high),
        "min_guide_lower_bound_m": float(road.min()),
        "median_rgb": np.median(rgb, axis=0).tolist(),
        "max_luma": float(lum.max()),
    }


def proof():
    """Verify both windows at 1 m spacing with conservative setbacks."""
    doc = sky.camera.trace.control()
    sky.masks(doc)
    g = ridge.g
    _, info, lake, _, _ = g.av.register()
    register = g.ar.pinned(g.av.HOME / "sheets.json", g.av.SHEETS)
    mos = g.av.coverage(register, info["foothills"]["sheets"])
    route = g.ac.path()[:, 1:3]
    require(np.linalg.norm(np.diff(route, axis=0), axis=1).max() < 2, "Sparse guide")
    tree = cKDTree(route)
    _, excluded = g.obstacles(None, None, None)
    coast = lake.buffer(40.0)
    audit = {}
    for name, window in WINDOWS.items():
        xy = footprint(window)
        q = xy + g.ORIGIN[:2]
        rgb, scl = ridge.sensor(*q.T)
        obs = mos.lookup(q)
        road = tree.query(xy)[0] - 1.0
        blocked = sh.contains_xy(coast, *q.T)
        held = excluded.query(sh.points(xy), predicate="dwithin", distance=7.0)[0]
        blocked[held] = True
        audit[name] = {
            "window": window,
            **validate(name, xy, rgb, scl, obs, blocked, road),
        }
    return {
        "id": doc["id"],
        "mesh": doc["mesh"],
        "frame": doc["frame"],
        "origin": doc["origin"],
        "base_mask": sky.camera.trace.MASK,
        "source": ridge.SOURCE,
        "scene": ridge.SENTINEL,
        "credit": ridge.CREDIT,
        "windows": audit,
        "shader": sha(SHADER),
        "source_bytes": SHADER.stat().st_size,
        "zlib_bytes": len(zlib.compress(SHADER.read_bytes(), 9)),
    }


def shade(rgb, pt, norm, dist, uv, field, sun=OVERHEAD):
    """Slot 38 only. Arguments and return values are already display-referred."""
    t = (pt[:, :2] - ridge.ORIGIN) / [
        ridge.WIDTH * ridge.CELL,
        ridge.HEIGHT * ridge.CELL,
    ]
    active = (dist > 72) & (dist < 1390) & ((t >= 0) & (t <= 1)).all(1)
    canopy, structure = sky.camera.sample(field, t).T
    canopy[uv[:, 0] >= 0.5] = 0
    meadow, stand = [
        1 - smooth(w[-1], 1, radius(pt[:, :2], w)) for w in (MEADOW, STAND)
    ]
    added = np.maximum(stand, meadow)
    cover = np.maximum(added, canopy * smooth(105, 187, dist))
    cover *= smooth(72, 97, dist) * (1 - smooth(916, 1390, dist))
    use = active & (cover > 0.002)
    out = rgb.copy()
    if not use.any():
        return out
    w = added[use]
    forest = np.where(w > 0, 0.90 * (stand[use] > 0), structure[use])
    leaf = smooth(0.06, 0.70, forest)
    pos = pt[use]
    en = pos[:, :2] + pos[:, 2:3] * [0.23, -0.21]
    fold = noise(en / 41.5) - 0.5
    group = noise((en + fold[:, None] * 9) / 12.8) - 0.5
    q = en @ ROT + np.column_stack([6 * group, 7 * fold])
    sunward = sun[:2] @ ROT
    a = noise(q / 4.85)
    b = noise(q / 2.34)
    blade = (1 - smooth(462, 950, dist[use])) * (noise(q / 1.19) - 0.5)
    mass = 0.57 * a + 0.43 * b + 0.15 * group
    clump = smooth(0.31, 0.69, mass + 0.18 * blade)
    slope = mass - (
        0.57 * noise((q + sunward * 3.1) / 4.85)
        + 0.43 * noise((q + sunward * 2) / 2.34)
        + 0.15 * group
    )
    light = np.maximum(0, norm[use] @ sun)
    broad = 0.087 * fold + 0.086 * group
    relief = 0.085 * (clump - 0.5) + 0.186 * slope + 0.056 * blade
    sunlit = 0.035 * np.maximum(0, clump + 0.52 * slope - 0.59) * light
    fine = 1 - 0.52 * smooth(610, 1140, dist[use])
    delta = broad + (0.36 + 0.64 * leaf) * fine * relief
    low = mix([0.292, 0.310, 0.171], [0.304, 0.318, 0.193], meadow[use])
    tone = mix(low, [0.151, 0.217, 0.171], leaf)
    tone *= 0.83 + 0.25 * light[:, None]
    tone += delta[:, None] * [0.96, 1.0, 0.74] + sunlit[:, None] * [1.4, 1.0, 0.45]
    tone = mix(
        tone, [0.493, 0.564, 0.677], 0.045 + 0.224 * smooth(305, 1360, dist[use])
    )
    out[use] = mix(rgb[use], np.clip(tone, 0.052, 0.66), cover[use] * (0.61 + 0.2 * w))
    return out


if __name__ == "__main__":
    print(json.dumps(proof(), indent=2, ensure_ascii=False, allow_nan=False))
