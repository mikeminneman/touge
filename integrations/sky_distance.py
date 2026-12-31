"""Preview the distant landscape from the registered growth camera, CPU only.

Display-referred estimates, full-resolution bilinear texture samples. Geometry
and occlusion use the actual display triangles before individual plant draws.
See docs/SKY_DISTANCE.md for controls and transfer to other roads.
"""

import json
from pathlib import Path

import numpy as np

from integrations import sky_distance_raster as camera
from integrations.growth_hills_ashi import smooth
from integrations.growth_ridge_trace import MASK, packet
from scripts import growth_view
from scripts.ground_survey import require
from touge.project import sha

HOME = Path(".work/skyline/lab/distance")
WOODS = "9b0fd3972577cd19ee0ff38c547345e932381856d0ff17b9b071e92477763c77"
SUN = np.array([0.29, -0.51, 0.805])
SUN /= np.linalg.norm(SUN)
LUMA = np.array([0.21, 0.72, 0.07])
POSES = {
    6: (3430, 33, 2),
    9: (6840, 20, -4),
    12: (11250, -39, -10),
    13: (11940, -66, 0),
    15: (13540, -50, -2),
    11742: (11742, 0, -4),
}


def masks(doc):
    path = growth_view.SITE / "woods.json"
    require(sha(path) == WOODS, "Different east shore mask")
    desc = json.loads(path.read_bytes())
    require(
        desc["mesh"] == doc["mesh"]
        and desc["frame"] == doc["frame"]
        and desc["origin"] == [1600, -8000]
        and desc["cell"] == 10
        and desc["size"] == [672, 608],
        "Different east shore registration",
    )
    near = json.loads((growth_view.SITE / "ridge.json").read_bytes())
    require(
        near["packet"]["file"] == MASK + ".bin"
        and near["mesh"] == doc["mesh"]
        and near["frame"] == doc["frame"]
        and near["origin"] == [2144, -8664]
        and near["cell"] == 3
        and near["size"] == [672, 608],
        "Different foreground registration",
    )
    return tuple(
        np.frombuffer(packet(entry["packet"]), "u1").reshape(608, 672, 2)
        for entry in (desc, near)
    )


def mix(a, b, t):
    w = np.asarray(t)[..., None]
    return (1 - w) * np.asarray(a) + w * np.asarray(b)


def noise(p):
    """Match art-pass-shaders.mjs with 32-bit wrap, including negative cells."""

    def h(x, y):
        v = x * np.uint32(1664525) ^ y * np.uint32(22695477)
        v ^= v >> 16
        v *= np.uint32(2246822519)
        v ^= v >> 13
        v *= np.uint32(3266489917)
        return ((v ^ (v >> 16)) >> 8) / 16777216.0

    xy = np.floor(p)
    x, y = xy.astype("i4").view("u4").T
    a, b = smooth(0, 1, p - xy).T
    return ((1 - a) * h(x, y) + a * h(x + 1, y)) * (1 - b) + (
        (1 - a) * h(x, y + 1) + a * h(x + 1, y + 1)
    ) * b


def support(field, point, uv, normal, d, y):
    t = (point[:, :2] - [1600, -8000]) / [6720, 6080]
    mask, detail = camera.sample(field, t).T
    slope = np.linalg.norm(normal[:, :2], axis=1)
    w = mask * smooth(0.043, 0.18, slope) * (1 - smooth(0.72, 0.88, slope))
    w *= smooth(950, 1570, d) * (1 - smooth(4150, 5000, d))
    w *= (1 - smooth(270, 448, point[:, 2])) * (1 - smooth(0.31, 0.42, y))
    return np.where((uv[:, 0] < 0.5) & ((t >= 0) & (t <= 1)).all(1), w, 0.0), detail


def atmosphere(rgb, d):
    """V9 with Clear Ridge on."""
    front = mix([0.47, 0.51, 0.62], [0.715, 0.785, 0.816], smooth(120, 2300, d))
    old = mix(rgb, front, np.minimum(0.85, 1 - np.exp(-0.000149 * d)))
    grey = mix([0.358, 0.417, 0.482], [0.646, 0.709, 0.769], smooth(850, 7900, d))
    h = 0.18 + 0.41 * (1 - np.exp(-0.000079 * d))
    h += 0.14 * (1 - smooth(0.10, 0.34, rgb @ LUMA))
    return mix(old, mix(rgb, grey, np.minimum(0.66, h)), smooth(245, 940, d))


def original(source, pt, norm, d, uv, fields, light=SUN, woodland=True):
    """The slot 38 control with both existing masks and the V9 atmosphere."""
    rgb = source.copy()
    p = pt[:, :2] + pt[:, 2:3] * [0.12, -0.13]
    if woodland:
        w, k = camera.sample(fields[1], (pt[:, :2] - [2144, -8664]) / [2016, 1824]).T
        w *= smooth(100, 175, d) * (1 - smooth(660, 950, d))
        ix = (w > 0.001) & (uv[:, 0] < 0.5)
        q = p[ix]
        t = k[ix]
        delta = 0.079 * (noise(q / 39.7) - 0.5) + (0.048 + 0.056 * t) * (
            noise(q / 10.8) - 0.5
        )
        delta += (0.032 + 0.063 * t) * (noise(q / 4.35) - 0.5) + 0.28 * np.clip(
            rgb[ix] @ LUMA - 0.25, -0.055, 0.065
        )
        tint = mix([0.302, 0.313, 0.175], [0.144, 0.208, 0.139], t)
        rgb[ix] = mix(rgb[ix], tint + delta[:, None] * [0.97, 1.0, 0.78], w[ix])
    y = rgb @ LUMA
    w, k = support(fields[0], pt, uv, norm, d, y)
    if not woodland:
        w[:] = 0
    ix = w > 0.001
    q = p[ix]
    stand = np.zeros(len(y))
    crown = 0.54 * noise(q / 24.7) + 0.46 * noise(q / 12.6) - 0.50
    fold = 0.44 * noise(q / 114.3) + 0.56 * noise(q / 61.8) - 0.50
    stand[ix] = w[ix] * np.clip(
        (k[ix] - 0.502) * 0.064 + crown * 0.061 + fold * 0.069, -0.055, 0.055
    )
    rgb = mix(
        rgb, y[:, None] * [0.93, 0.987, 1.08], (0.60 - 0.22 * w) * smooth(225, 1190, d)
    )
    rgb = mix(
        rgb,
        [0.31, 0.39, 0.408],
        0.34 * (1 - smooth(0.11, 0.32, y)) * smooth(110, 495, d),
    )
    rgb += w[:, None] * [-0.002, 0.006, -0.008]
    rgb *= (0.81 + 0.29 * np.maximum(0, norm @ light))[:, None]
    return atmosphere(rgb, d) + stand[:, None] * [0.938, 1.0, 0.845]


def trial(
    before, source, pt, norm, d, uv, eye, field, light=SUN, woodland=True, air=True
):
    """Vector evaluation of site/sky-distance.mjs in local ENU, display RGB."""
    if not air:
        return before.copy()
    y = source @ LUMA
    z = pt[:, 2] - eye[2]
    direct = np.maximum(0, norm @ light)
    side = np.clip(direct - light[2], -0.48, 0.34)
    far = smooth(5100, 13800, d)
    high = smooth(80, 1850, z)
    valley = (1 - smooth(-380, 140, z)) * smooth(2200, 8200, d)
    land = mix(source, y[:, None] * [0.925, 1.01, 1.07], 0.46)
    if woodland:
        w, k = support(field, pt, uv, norm, d, y)
        ix = w > 0.001
        p = pt[ix, :2] + pt[ix, 2:3] * [0.47, -0.33]
        group = noise(p / 73) - 0.5
        crown = noise(p / 19.1) - 0.5
        spray = (noise(p / 10.4) - 0.5) * (1 - smooth(2250, 4270, d[ix]))
        detail = np.clip(
            0.124 * (k[ix] - 0.502) + 0.116 * group + 0.107 * crown + 0.088 * spray,
            -0.085,
            0.093,
        )
        rim = np.maximum(0, crown - (noise((p + light[:2] * 14) / 19.1) - 0.5) - 0.024)
        gleam = (
            rim * (0.107 + 0.154 * direct[ix]) * (1.0 - smooth(3000.0, 5300.0, d[ix]))
        )
        leaves = [0.138, 0.211, 0.149] + (0.59 * (y[ix] - 0.237) + detail)[:, None] * [
            0.93,
            1.0,
            0.77,
        ]
        leaves += gleam[:, None] * [1.12, 1.05, 0.60]
        land[ix] = mix(land[ix], leaves, w[ix] * 0.90)
    pool = noise(pt[:, :2] / 983) - 0.5
    local = np.clip(0.324 * side + 0.165 * pool, -0.102, 0.145)
    land += local[:, None] * [0.99, 0.95, 0.80] + np.maximum(0, local[:, None]) * [
        0.21,
        0.13,
        -0.11,
    ]
    land = mix(
        land,
        [0.220, 0.238, 0.317] + (0.51 * (y - 0.25) + 0.61 * local)[:, None],
        0.76 * far,
    )
    path = 0.000183 * d / (1.0 + d * 0.000122) + 0.158 * smooth(1990, 4360, d)
    haze = 1.0 - np.exp(-path * (1.0 + 0.15 * valley - 0.56 * high))
    sky = mix([0.588, 0.710, 0.860], [0.716, 0.794, 0.937], smooth(1300, 4700, d))
    sky += valley[:, None] * [0.048, 0.005, -0.029] + high[:, None] * [
        -0.101,
        -0.072,
        -0.041,
    ]
    lit = mix(land, sky, haze)
    sun = np.clip(side - 0.055, -0.177, 0.146)
    snow = (
        [0.618, 0.694, 0.813]
        + sun[:, None] * [0.76, 0.59, 0.33]
        + (y - 0.74)[:, None] * [0.42, 0.40, 0.28]
    )
    lit = mix(lit, snow, high * smooth(0.45, 0.72, y))
    return np.where(
        (d > 585)[:, None],
        np.clip(mix(before, lit, 0.89 * smooth(585, 1420, d)), 0, 1),
        before,
    )


def sky(ray):
    """Procedural daytime sky, common to both panels."""
    a = smooth(-0.11, 0.19, ray[:, 2]) * 0.11 + np.maximum(0, ray[:, 2] - 0.11)
    base = mix([0.803, 0.836, 0.863], [0.373, 0.578, 0.74], a**0.42)
    uv = ray[:, :2] / (0.155 + a[:, None])
    cloud = sum(
        weight * noise(uv * freq)
        for freq, weight in [(1.25, 0.54), (2.8, 0.26), (7.0, 0.14), (15.0, 0.06)]
    )
    out = mix(
        base,
        [0.961, 0.96, 0.93],
        smooth(0.34, 0.75, cloud) * (0.14 + 0.78 * smooth(0, 0.25, a)),
    )
    return out + (np.maximum(0, ray @ SUN) ** 5)[:, None] * [0.15, 0.12, 0.08]


def paint(frame, tex, fields):
    slot = frame["slot"]
    before = np.empty((len(slot), 3))
    before[:] = [0.138, 0.157, 0.154]  # hold out non-landscape materials
    ia = slot == 0
    before[ia] = sky(frame["ray"][ia])
    # Approximate distant grove pass. Water will be replaced by its own mip probe.
    for layer in (15, 21):
        ia = slot == layer
        rgb = camera.sample(tex[layer], frame["uv"][ia], "grid-wrap")
        before[ia] = atmosphere(rgb, frame["dist"][ia])
    ix = slot == 38
    src = camera.sample(tex[38], frame["uv"][ix])
    args = [frame[k][ix] for k in ("xyz", "norm", "dist", "uv")]
    before[ix] = original(src, *args, fields)
    after = before.copy()
    after[ix] = trial(before[ix], src, *args, frame["eye"], fields[0])
    return np.rint(np.clip([before, after], 0, 1) * 255).astype("u1")
