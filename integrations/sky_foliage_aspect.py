"""Fit a stationary ENU projection to a registered terrain patch.

The projection is fixed in the landscape. Never aim it from the current
viewpoint at run time. Keep the original fit and proof separate.
"""

import json

import numpy as np

from integrations import sky_foliage as grade
from integrations import sky_foliage_flank as flank
from scripts.ground_survey import require
from touge.project import sha

sky = flank.sky
HOME = flank.trace.HOME
CONTROL = "c248dac68ab1e84eab3d3118976421a8a3221fe905bf9a28920ec79f0a978cd1"
ASPECT = {
    "origin": [92.76, -2511.983, 43.318],
    "direction": [-0.6244, 0.76839, -0.14038],
    "across": [0.77607, 0.63064, 0.0],
    "rise": [-0.08853, 0.10895, 0.99010],
    "distance": 600.0,
}
SAMPLE = (706, 306, 749, 360)


def aim(origin, points):
    require(
        origin.shape == (3,)
        and points.ndim == 2
        and points.shape[1] == 3
        and len(points) >= 500
        and np.isfinite(origin).all()
        and np.isfinite(points).all(),
        "Invalid projection sample",
    )
    v = points - origin
    d = np.linalg.norm(v, axis=1)
    require(d.min() > 220.0 and d.max() < 900.0, "Wrong surface depth")
    axis = np.median(v / d[:, None], axis=0)
    require(np.linalg.norm(axis[:2]) > 0.5, "Unstable projection bearing")
    axis /= np.linalg.norm(axis)
    require(np.min((v / d[:, None]) @ axis) > 0.97, "Excessive opening")
    across = np.cross(axis, [0, 0, 1])
    across /= np.linalg.norm(across)
    return {
        "origin": origin.round(3).tolist(),
        "direction": axis.round(5).tolist(),
        "across": across.round(5).tolist(),
        "rise": np.cross(across, axis).round(5).tolist(),
        "distance": float(np.rint(np.median(d) / 10) * 10),
    }


def aspect(frame):
    return aim(frame["eye"], frame["xyz"][flank.camera_rect(frame, SAMPLE)])


def coordinates(points):
    q = points - ASPECT["origin"]
    return (
        q
        @ np.column_stack((ASPECT["across"], ASPECT["rise"]))
        * (ASPECT["distance"] / np.maximum(220.0, q @ ASPECT["direction"]))[:, None]
    )


def shade(rgb, pt, norm, d, sun):
    uv = (pt[:, :2] - [-280, -2070]) / [290, 210]
    r2 = (uv**2).sum(1)
    k = (d > 116) & (d < 1430) & (r2 < 1)
    out = rgb.copy()
    out[k] = apply(rgb[k], pt[k], norm[k], d[k], sun, r2[k])
    return out


def apply(rgb, p, n, d, sun, r2):
    smooth = sky.smooth
    noise = sky.noise
    amount = (
        (1 - smooth(0.42, 1, r2)) * smooth(116, 218, d) * (1 - smooth(875, 1430, d))
    )
    measured = smooth(-270, -190, p[:, 0])
    t = coordinates(p)
    rot = np.array([[0.6, 0.8], [-0.8, 0.6]])
    group = noise(t / 42.3) - 0.5
    q = t @ rot + group[:, None] * [14, -17]
    canopy = noise(q / 11.6) - 0.5
    spray = q @ rot + canopy[:, None] * [5.0, 4.0]
    bough = noise(spray / 4.8) - 0.5
    light = np.maximum(0, n @ sun)
    value = 0.082 * group + 0.088 * canopy + 0.125 * bough
    direction = sun @ np.column_stack([ASPECT["across"], ASPECT["rise"]]) @ rot
    tuft = noise(q / 2.9) - 0.5
    other = noise((q + direction * 3.1) / 2.9) - 0.5
    relief = 0.071 * tuft + 0.142 * (tuft - other)
    value += np.where(
        measured > 0.001, measured * (1 - smooth(595, 965, d)) * relief * 0.69, 0.0
    )
    depth = smooth(180, 1280, d)
    leaves = (0.92 + 0.29 * light[:, None]) * [0.164, 0.229, 0.182] + value[:, None] * [
        0.95,
        1.0,
        0.81,
    ]
    sky_light = sky.mix([0.48, 0.55, 0.66], [0.63, 0.68, 0.77], depth)
    colour = sky.mix(leaves, sky_light, 0.094 + 0.27 * depth)
    return sky.mix(rgb, np.clip(colour, 0.055, 0.68), amount * (0.72 + 0.10 * measured))


def texture(values):
    """Directional contrast ratio from principal horizontal and vertical differences."""
    h = np.stack(
        [values[:-1, 1:] - values[:-1, :-1], values[1:, :-1] - values[:-1, :-1]]
    ).reshape(2, -1)
    h = h[:, np.isfinite(h).all(0)]
    require(h.shape[1] >= 100, "Insufficient gradient pairs")
    small, large = np.linalg.eigvalsh(np.cov(h))
    require(small > 1e-11, "Rank-deficient texture")
    return {
        "mean": float(np.nanmean(values)),
        "sigma": float(np.nanstd(values)),
        "detail": float(np.std(h)),
        "ratio": float(np.sqrt(large / small)),
    }


def active(frame):
    uv = (frame["xyz"][:, :2] - [-280, -2070]) / [290, 210]
    return (
        (frame["slot"] == 38)
        & (frame["dist"] > 116)
        & (frame["dist"] < 1430)
        & (np.linalg.norm(uv, axis=1) < 1)
    )


def contour(frame, mask, width=1056):
    """Near skyline above a valley. Discard the silhouette of the close trees."""
    depth = frame["dist"]
    x = ((np.arange(len(mask)) % width) + 0.5) * 1002 / width
    hit = np.flatnonzero(
        mask & (x > 621) & (x < 813) & (np.roll(depth, width) - depth > 200)
    )
    require(
        len(hit) > 100 and hit.min() >= width and hit.max() + width < len(mask),
        "Missing valley transition",
    )
    return hit


def pixel_summary(frame, ids):
    def span(x):
        return np.percentile(x, [5, 50, 95]).round(3).tolist()

    p = frame["xyz"][ids]
    incidence = np.abs((frame["ray"][ids] * frame["norm"][ids]).sum(1))
    return {
        "count": len(ids),
        "depth": span(frame["dist"][ids]),
        "incidence": span(incidence),
        "dx": span(np.linalg.norm(frame["xyz"][ids + 1] - p, axis=1)),
        "dy": span(np.linalg.norm(frame["xyz"][ids + 1056] - p, axis=1)),
    }


def compare(frame, tex, masks, mask, sun):
    keys = [frame[k][mask] for k in ("xyz", "norm", "dist", "uv")]
    source = sky.camera.sample(tex, keys[-1])
    original = sky.original(source, *keys, masks, light=sun)
    base = sky.trial(original, source, *keys, frame["eye"], masks[0], light=sun)
    first = flank.shade(base, *keys[:3], sun, frame["eye"])
    final = shade(base, *keys[:3], sun)

    def measures(rgb):
        v = np.full(len(mask), np.nan)
        v[mask] = rgb @ sky.LUMA * 255
        screen = v.reshape(594, 1056)
        return [texture(screen[323:379, 744:789]), texture(screen[359:411, 737:804])]

    return [measures(rgb) for rgb in (base, first, final)]


def review():
    require(sha(HOME / "flank.json") == CONTROL, "Changed footprint proof")
    source = flank.SHADER.read_text(encoding="utf8")
    recipe = json.loads((HOME / "flank.json").read_bytes())
    for block in source.split("export const ")[1:]:
        flank.validate(recipe, block)
    doc = sky.camera.trace.control()
    masks = sky.masks(doc)
    tex = sky.camera.textures(doc)[38]
    frame = sky.camera.raster(doc, flank.POSE, 1056)
    projection = aspect(frame)
    require(projection == ASPECT, "Changed projection")
    mask = active(frame)
    ids = contour(frame, mask)
    return {
        "control": CONTROL,
        "projection": projection,
        "region": SAMPLE,
        "flank": sha(flank.SHADER),
        "crest": pixel_summary(frame, ids),
        "day": compare(frame, tex, masks, mask, grade.SUN),
        "low": compare(frame, tex, masks, mask, grade.LOW),
    }


if __name__ == "__main__":
    print(json.dumps(review(), allow_nan=False, indent=2))
