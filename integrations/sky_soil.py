"""Bounded neutral grain and diffuse response on the existing mixed soil.

CPU reference for the optional shader in the local V9 viewer. Positions
and full pixel differentials in local east, north, up metres. Slot and
colour weights use the exact packed Detailed preview order.
"""

import json
from pathlib import Path

import numpy as np

from integrations import sky_tufts
from integrations.sky_asphalt import corner, smooth
from scripts import growth_view
from touge.acr import _require
from touge.project import sha

LAB = sky_tufts.LAB.parent / "soil"
SHADER = Path("site/sky-soil.mjs")
PROFILE = "054161e6bb498f891339398b3df0870a3b85f0b28d5bd189ace5050f363b185a"
F = np.float32
SUN = np.array([0.29, -0.51, 0.805], F)
SUN /= np.linalg.norm(SUN)
BANDS = (
    ((0.8, 0.6, 0), (-0.576, 0.768, 0.28), 1.93),
    ((-0.6, 0.8, 0), (0.64, 0.48, 0.6), 6.71),
    ((0.96, -0.28, 0), (0.224, 0.768, -0.6), 17.17),
    ((0.28, 0.96, 0), (-0.9216, 0.2688, 0.28), 41.9),
)
SOFT = {1: ("terrain", 978129), 12: ("road:verge_tarmac_alsace_dark_grass_0", 169360)}


def cell(pos):
    """Return signed value and two continuous derivatives in cell units."""
    grid = np.floor(pos)
    q = pos - grid
    t = q * q * q * (q * (6 * q - 15) + 10)
    g = 30 * q * q * (1 - q) * (1 - q)
    x, y = grid.astype("i4").astype("u4").T
    a, b, c, d = corner(x, y), corner(x + 1, y), corner(x, y + 1), corner(x + 1, y + 1)
    lo = a + (b - a) * t[:, 0]
    hi = c + (d - c) * t[:, 0]
    dx = ((1 - t[:, 1]) * (b - a) + t[:, 1] * (d - c)) * g[:, 0]
    return np.column_stack((lo + (hi - lo) * t[:, 1] - 0.5, dx, (hi - lo) * g[:, 1]))


def band(xyz, dx, dy, axes):
    """Band response with a smooth two-sample footprint on grazing slopes."""
    u, v, rate = axes
    projection = np.array([u, v], F)
    a = (dx @ projection.T) * rate
    b = (dy @ projection.T) * rate
    xx, yy, xy = [np.sum(t, axis=1) for t in (a * a, b * b, a * b)]
    disc = np.hypot(xx - yy, 2 * xy)
    major = np.sqrt(np.maximum(0, 0.5 * (xx + yy + disc)))
    minor = np.sqrt(np.maximum(0, 0.5 * (xx + yy - disc)))
    fade = (1 - smooth(0.39, 0.88, minor)) * (1 - smooth(0.55, 1.34, major))
    out = np.zeros((len(xyz), 4), F)
    hit = fade > 0
    if not hit.any():
        return out
    p = (xyz[hit] @ projection.T) * rate
    z = major[hit]
    dual = z > 0.32
    s = np.zeros((len(z), 3), F)
    if (~dual).any():
        s[~dual] = cell(p[~dual])
    if dual.any():
        active = hit & (major > 0.32)
        i, j = a[active], b[active]
        wx = i[:, 0] ** 2 + j[:, 0] ** 2 - i[:, 1] ** 2 - j[:, 1] ** 2
        wy = 2 * (i[:, 0] * i[:, 1] + j[:, 0] * j[:, 1])
        c = np.clip(wx / np.maximum(1e-8, disc[active]), -1, 1)
        axis = np.sqrt(0.5 * np.column_stack((1 + c, 1 - c)))
        axis[wy < 0, 1] *= -1
        r = (
            0.25
            * major[active]
            * smooth(0.32, 0.75, major[active])
            * smooth(0, 0.19, major[active] - minor[active])
        )
        offset = axis * r[:, None]
        s[dual] = 0.5 * (cell(p[dual] - offset) + cell(p[dual] + offset))
    out[hit] = fade[hit, None] * np.column_stack((s[:, 0], s[:, 1:] @ projection))
    return out


def weight(norm, shares, slot, dist):
    """Stone, steep cuts and foreign material slots are held out."""
    earth = (1 - smooth(0.29, 0.68, shares[:, 3])) * smooth(0.2, 0.47, norm[:, 2])
    material = 0.76 + 0.24 * shares[:, 0] - 0.08 * shares[:, 1]
    return np.where(
        (slot == 1) | (slot == 12), earth * material * (1 - smooth(20, 38, dist)), 0.0
    )


def response(xyz, dx, dy, norm, shares, slot, dist, sun=SUN):
    """Fractional neutral brightness change, slope size and diffuse component."""
    power = weight(norm, shares, slot, dist)
    cluster, crumb, grit, fine = [band(xyz, dx, dy, axes) for axes in BANDS]
    pack = 0.66 + 0.50 * smooth(-0.26, 0.33, cluster[:, 0] + 0.24 * crumb[:, 0])
    grain = (
        0.118 * cluster[:, 0]
        + 0.172 * crumb[:, 0]
        + pack * (0.186 * grit[:, 0] + 0.148 * fine[:, 0])
    )
    slope = (
        0.032 * cluster[:, 1:]
        + 0.067 * crumb[:, 1:]
        + pack[:, None] * (0.093 * grit[:, 1:] + 0.085 * fine[:, 1:])
    )
    slope -= norm * np.sum(norm * slope, axis=1, keepdims=True)
    slope *= np.minimum(
        1, 0.24 / np.maximum(1e-6, np.linalg.norm(slope, axis=1, keepdims=True))
    )
    apparent = norm - slope
    apparent /= np.linalg.norm(apparent, axis=1, keepdims=True)
    before = np.maximum(0, norm @ sun)
    after = np.maximum(0, apparent @ sun)
    relief = 0.42 * (after - before) / (0.61 + 0.42 * before)
    return np.column_stack(
        (
            power * np.clip(grain + relief, -0.195, 0.195),
            np.linalg.norm(slope, axis=1),
            power * relief,
        )
    )


def describe(values):
    _require(len(values) > 0 and np.isfinite(values).all(), "Empty or invalid samples")
    _require(
        np.max(np.abs(values[:, 0])) <= 0.19501 and np.max(values[:, 1]) <= 0.24001,
        "Escaped soil response",
    )
    return {
        "samples": len(values),
        "mean_pct": round(float(values[:, 0].mean() * 100), 4),
        "sd_pct": round(float(values[:, 0].std() * 100), 4),
        "absolute_pct_p50_p95_max": np.percentile(
            np.abs(values[:, 0]) * 100, [50, 95, 100]
        )
        .round(4)
        .tolist(),
        "relief_sd_pct": round(float(values[:, 2].std() * 100), 4),
    }


def registration():
    """Confirm material semantics and the exact V9 viewer."""
    web = sky_tufts.wind.WEB
    path = web / "index.json"
    _require(sha(path) == sky_tufts.wind.PROFILE["index"], "Different growth preview")
    meta = json.loads(path.read_bytes())
    _require(
        meta["mesh"] == growth_view.MESH
        and meta["vertices"] == growth_view.VERTEX.itemsize,
        "Changed visual stream",
    )
    _, _, _, visual, _ = growth_view.control._control(growth_view.control.RELEASE)
    for key, (label, count) in SOFT.items():
        n = sum(k for c in meta["terrain"] for s, _, k, *_ in c["parts"] if s == key)
        _require(
            n == 3 * count and visual["sections"][key] == label,
            "Changed material assignment",
        )
    return meta


def triangles(record):
    data = sky_tufts.wind.packet(sky_tufts.wind.WEB, record)
    at = 0
    for slot, n, k, *_ in record["parts"]:
        pts = np.frombuffer(data, growth_view.VERTEX, count=n, offset=at)
        ix = np.frombuffer(data, "<u4", count=k, offset=at + pts.nbytes).reshape(-1, 3)
        at += pts.nbytes + ix.nbytes
        _require(
            (pts["slot"] == slot).all() and len(pts) > ix.max(),
            "Wrong triangle binding",
        )
        yield slot, pts, ix
    _require(at == len(data), "Unused display bytes")


def packed(pts, ix):
    norm = pts["normal"][ix].astype(F).mean(1)
    norm /= np.linalg.norm(norm, axis=1, keepdims=True)
    return pts["xyz"][ix].mean(1), norm, pts["bgra"][ix].astype(F).mean(1) / 255


def study(meta):
    result = {i: [] for i in SOFT}
    excluded = 0
    for record in meta["terrain"]:
        for slot, pts, ix in triangles(record):
            if slot not in SOFT:
                excluded += len(ix)
                continue
            pos, n, shares = packed(pts, ix)
            # A slope-aligned test footprint for all centroids, separate from
            # the actual eye rays in sky_soil_view.py.
            u = np.column_stack((n[:, 2], np.zeros(len(n), F), -n[:, 0]))
            u /= np.linalg.norm(u, axis=1, keepdims=True)
            v = np.cross(n, u)
            effect = response(pos, 0.012 * u, 0.047 * v, n, shares, slot, 7.0)
            result[slot].append(np.column_stack((effect, weight(n, shares, slot, 7.0))))
    out = {"excluded": excluded}
    for i, v in result.items():
        x = np.concatenate(v)
        _require(len(x) == SOFT[i][1], "Missing soil centroids")
        held = x[:, 3] == 0
        _require(np.all(x[held, 0] == 0), "Held triangle changed")
        out[str(i)] = {**describe(x), "held": int(held.sum())}
    _require(
        sum(len_ for _, len_ in SOFT.values()) + excluded == 2985777,
        "Wrong terrain total",
    )
    return out


def main():
    _require(sha(SHADER) == PROFILE, "Unregistered soil shader")
    LAB.mkdir(parents=True, exist_ok=True)
    meta = registration()
    out = {
        "mesh": meta["mesh"],
        "frame": meta["frame"],
        "shader": PROFILE,
        "centroids": study(meta),
    }
    path = LAB / "surface.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf8", newline="\n")
    print(out, sha(path))


if __name__ == "__main__":
    main()
