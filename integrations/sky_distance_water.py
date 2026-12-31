"""Lake-only CPU probe. The offline reflection rays calibrate the preview approximation."""

import numpy as np

from integrations import sky_distance as s
from integrations.visual_lake import TEXTURE_SHA256


def baseline(doc, frame):
    require = s.require
    desc = doc["textures"]["21"]
    require(desc["file"] == TEXTURE_SHA256 + ".dds", "Not the approved Deep Blue")
    raw = s.packet(desc)
    ok = frame["slot"] == 21
    d = frame["dist"][ok]
    uv = frame["uv"][ok]
    require(
        np.allclose(frame["xyz"][ok, 2] + doc["origin"][2], 723, rtol=0, atol=0.005),
        "Lake surface changed",
    )
    # Approximate a 4x anisotropic sample at the camera's 81 degree field.
    width = np.sqrt(len(ok) * 16 / 9)
    down = np.maximum(0.02, -frame["ray"][ok, 2])
    scale = (2 * np.tan(np.deg2rad(40.5)) * d / width) * np.maximum(1, 0.25 / down)
    lod = np.clip(np.log2(scale * 256 / 96), 0, 6)
    decode = s.camera.trace.g.av.valley_trial._encoder().__globals__["decode_bc1"]
    out = np.zeros((len(uv), 3))
    start = 128
    for j, n in enumerate([256, 128, 64, 32, 16, 8, 4]):
        end = start + n * n // 2
        tex = decode(raw[start:end], n, n)
        w = np.maximum(0.0, 1.0 - np.abs(lod - j))
        out += s.camera.sample(tex, uv, "grid-wrap") * w[:, None]
        start = end
    return s.atmosphere(out, d)


def reflected(doc, frame, pose, width):
    ok = frame["slot"] == 21
    require = s.require
    require(ok.any(), "No visible water")
    z = 723 - doc["origin"][2]
    mirror = s.camera.raster(doc, pose, width, z)
    require(np.allclose(mirror["eye"], frame["eye"]), "Reflected camera mismatch")
    land = mirror["slot"][ok] != 0
    require(np.all(mirror["dist"][ok][land] > frame["dist"][ok][land]), "Pre-water hit")
    return land


def bands(pt, eye, d):
    v = (pt - eye) / d[:, None]
    mu = np.clip(-v[:, 2], 0.0, 1.0)
    wind = np.array([[0.8, -0.6], [0.6, 0.8]])
    p = pt[:, :2] @ wind
    direction = v[:, :2] @ wind
    gust = s.noise(p / [411, 262]) - 0.5
    # World-space wind lanes. Reduce contrast over a grazing pixel footprint.
    stretch = 0.00158 * d / np.maximum(0.02, mu)

    def streak(scale):
        footprint = np.linalg.norm(direction / scale, axis=1) * stretch
        return (s.noise(p / scale) - 0.5) * (1 - s.smooth(0.38, 1.34, footprint))

    long = streak([163, 64])
    short = streak([46, 22])
    ripple = (s.noise(p / [16.6, 13.4]) - 0.5) * (1 - s.smooth(13, 46, stretch))
    return v, mu, gust, long, short, ripple


def water(base, pt, eye, d, axis=s.SUN):
    v, mu, gust, swell, short, ripple = bands(pt, eye, d)
    fresnel = 0.02 + 0.98 * (1 - mu) ** 5
    rough = 0.38 * swell + 0.62 * short + 0.72 * ripple
    sky = s.smooth(0.104, 0.209, mu + 0.055 * gust + 0.082 * rough)
    reflected = v.copy()
    reflected[:, 2] = mu
    sun = np.maximum(0, reflected @ axis) ** 12
    shore = s.mix(
        [0.116, 0.178, 0.246],
        [0.277, 0.389, 0.489],
        s.smooth(0.01, 0.185, mu + 0.061 * gust),
    )
    cloud = s.mix(
        [0.479, 0.62, 0.721], [0.727, 0.789, 0.841], s.smooth(-0.21, 0.29, gust)
    )
    env = s.mix(shore, cloud, sky * 0.67)
    lit = s.mix(base, env, 0.22 + 0.31 * fresnel)
    delta = 0.073 * gust + 0.081 * rough + 0.068 * np.maximum(0, ripple + 0.23 * swell)
    lit += delta[:, None] * [0.85, 1.0, 1.02]
    lit += sun[:, None] * (0.084 + 0.084 * rough[:, None]) * [1.0, 0.89, 0.72]
    return np.clip(lit, 0.0, 1.0)
