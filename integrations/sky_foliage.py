"""Offline lighting probe. Record plausible crown response without editing captures."""

import hashlib
import json
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

from integrations import growth_field
from integrations import growth_ridge as geo
from integrations import sky_distance as sky
from integrations import sky_foliage_trace as tr
from integrations.sky_distance import smooth
from scripts.ground_survey import require
from touge.project import sha

REFERENCE = "bb13a14d7c296e396e5a08983e55040cc4abae4734a90c9015480e3e20fd8786"
ROOT = tr.HOME.parent / "weather2"
TREE_VIEWS = "b38ce50f5293e33cdadd24547dc677ff90926f7aae0c0b4ddd4134c13aff28bb"
DRIVE = Path("data/raw/vegetation-video/minami-ride/3644.jpg")
DRIVE_SOURCE = "c29fabd2c5076955f42e03ca13ddb5fecc0857c255410ba87879fb0403b8ef25"
SHADER = Path("site/sky-foliage.mjs")
SUN = np.array([0.18730329670795595, -0.3244188263233282, 0.9271838545667874])
LOW = np.array([0.8445901329136354, -0.30740566853549883, 0.4383711467890774])
BOXES = {
    "birch": (6, (824, 205, 947, 344)),
    "maples": (6, (470, 223, 521, 289)),
    "bend": (6, (175, 284, 227, 310)),
    "far": (12, (529, 136, 653, 152)),
    "slope": (12, (251, 160, 339, 172)),
    "cut": (7, (844, 170, 954, 200)),
    "lake": (15, (240, 280, 309, 329)),
    "finish": (16, (0, 0, 1002, 564)),
}


def grade(rgb, v, height, beam, sun, fine=False):
    """Match the pre-atmosphere sky-foliage.mjs transform, floating point RGB."""
    green = rgb[:, 1] - rgb[:, 2]
    start, full = (0.034, 0.126) if fine else (0.015, 0.096)
    live = smooth(start, full, green) * smooth(-0.038, 0.024, rgb[:, 1] - rgb[:, 0])
    d = np.linalg.norm(v, axis=1)
    y = rgb @ sky.LUMA
    h = smooth(0.13, 0.93, height)
    chroma, intensity = (
        ((0.061, 0.248), (0.081, 0.343)) if fine else ((0.115, 0.247), (0.177, 0.408))
    )
    bright = smooth(*chroma, green) * smooth(*intensity, y)
    far = smooth(36, 124, d)
    rim = smooth(0.44, 0.98, (v @ sun) / np.maximum(0.01, d))
    glow = rim * rim * h * np.clip(beam, 0, 1)
    down = smooth(4, 76, -v[:, 2])
    if fine:
        veil = 0.079 + 0.153 * bright + 0.128 * far + 0.043 * down - 0.069 * glow
        base = rgb * [0.971, 0.995, 1.033]
        base[:, 0] -= rgb[:, 0] * 0.067 * bright
        cool = sky.mix(base, y[:, None] * [0.922, 1.0, 1.121], veil)
        fill = far * (0.059 + 0.099 * (1 - h) + 0.033 * down)
        shoulder = (0.050 + 0.046 * bright + 0.049 * (1 - h)) * (1 - 0.46 * glow)
    else:
        veil = 0.103 + 0.176 * bright + 0.114 * far + 0.043 * down - 0.091 * glow
        base = rgb * [0.937, 0.995, 1.05]
        base[:, 0] -= rgb[:, 0] * 0.053 * bright
        cool = sky.mix(base, y[:, None] * [0.888, 1.0, 1.125], veil)
        fill = far * (0.067 + 0.122 * (1 - h) + 0.033 * down)
        shoulder = 0.133 * bright * (1 - 0.46 * glow)
    gain = 1 - (0.66 + 0.34 * np.clip(beam, 0, 1)) * (shoulder + fill)
    return sky.mix(rgb, cool * gain[:, None], np.where(live > 0.001, live, 0))


def invert(target, d):
    """Numerical inverse of the clear V9 atmosphere, for bounds on opaque samples."""
    value = target.copy()
    for _ in range(14):
        value += target - sky.atmosphere(value, d)
    return value


def records(m, folder):
    with np.load(folder / f"trees{m}.npz") as archive:
        data = dict(archive)
    x, y = data["xm"], data["ym"]
    with Image.open(ROOT / f"0-{m}.png") as image:
        require(image.size == tr.SIZE, "Changed view")
        pixels = np.asarray(image)[y, x, :3].astype("f8") / 255
    r, g, b = pixels.T
    good = (g > b + 6.5 / 255) & (g > r + 1.5 / 255) & (data["height"] > 0.11)
    delta = data["delta"][good].astype(float)
    d = np.linalg.norm(delta, axis=1)
    value = invert(pixels[good], d)
    credible = ((value >= 0) & (value <= 1)).all(axis=1)
    credible &= np.max(abs(sky.atmosphere(value, d) - pixels[good]), axis=1) < 1 / 255
    return (
        x[good][credible],
        y[good][credible],
        delta[credible],
        data["height"][good][credible],
        value[credible],
    )


def stats(rgb):
    values = rgb * 255
    return {
        "median": np.median(values, axis=0).round(2).tolist(),
        "y": np.percentile(values @ sky.LUMA, [10, 50, 90]).round(2).tolist(),
        "green_blue": np.percentile(values[:, 1] - values[:, 2], [50, 90])
        .round(2)
        .tolist(),
    }


def trial(data, fine=False):
    x, y, v, h, source = data
    d = np.linalg.norm(v, axis=1)
    result = [sky.atmosphere(source, d)]
    # Unknown exact seed drift and beam in the static captures. Compare
    # daylight and an indirect-lit bound independently of the source shader.
    for beam in (1.0, np.where(d < 60, 0.1, 1.0)):
        result.append(sky.atmosphere(grade(source, v, 0.92 * h, beam, SUN, fine), d))
    return x, y, d, *result


def boxes(raw, rect):
    x, y, d, before, lit, shade = raw
    x0, y0, x1, y1 = rect
    take = (x >= x0) & (x < x1) & (y >= y0) & (y < y1)
    require(take.sum() >= 100, "Insufficient pixels")
    return {
        "n": int(take.sum()),
        "d": np.percentile(d[take], [5, 50, 95]).round(1).tolist(),
        "before": stats(before[take]),
        "direct": stats(lit[take]),
        "indirect": stats(shade[take]),
    }


def reference():
    sites = growth_field.read_sites()
    xy = sites["xy"] + geo.g.ORIGIN[:2]
    height = sites["terrain"][:, 0] + geo.g.ORIGIN[2]
    keep = (abs(sites["residual"]) <= 0.265) & (sites["obs"][:, 0] >= 8)
    e, n = geo.Transformer.from_crs(6676, 32654, always_xy=True).transform(
        *xy.T, errcheck=True
    )
    # Select a single representative per Sentinel 10 m pixel. Favour
    # reliable high cover, so open samples must have no stronger neighbour.
    idx = np.flatnonzero(keep)
    idx = idx[np.argsort(-sites["obs"][idx, 3].astype(int), kind="stable")]
    _, u = np.unique(
        np.floor(np.column_stack([e[idx], n[idx]]) / 10), axis=0, return_index=True
    )
    idx = idx[u]
    rgb, scl = geo.sensor(*xy[idx].T)
    altitude = height[idx]
    upper = sites["obs"][idx, 3]
    detail = {}
    for group, which in [("stand", upper >= 7), ("open", upper <= 1)]:
        for lo, hi in [(800, 900), (900, 1000), (1000, 1100)]:
            valid = (scl == 4) & which & (altitude >= lo) & (altitude < hi)
            require(valid.sum() > 50, "No representative cells")
            detail[f"{group}_{lo}"] = {
                "n": int(valid.sum()),
                "rgb": np.median(rgb[valid], axis=0).tolist(),
            }
    return {
        "height": [float(altitude.min()), float(altitude.max())],
        "source": geo.SOURCE,
        "digest": geo.SENTINEL,
        "sites": growth_field.SITE_PIN,
        "detail": detail,
    }


def driving_check():
    """Read-only colour medians. Never publish or store source pixels."""
    require(sha(DRIVE) == DRIVE_SOURCE, "Changed field match")
    with Image.open(DRIVE) as image:
        rgb = np.asarray(image)
    rectangles = {
        "upper_face": [65, 504, 282, 105],
        "understory": [42, 697, 186, 100],
        "right_verge": [1620, 624, 280, 92],
        "fields": [692, 587, 76, 37],
        "far_hill": [1275, 536, 240, 26],
    }
    return {
        name: {
            "xywh": rect,
            "median": np.median(rgb[y : y + h, x : x + w, :3], axis=(0, 1)).tolist(),
        }
        for name, rect in rectangles.items()
        for x, y, w, h in [rect]
    }


def series_pin(packets):
    digest = hashlib.sha256(json.dumps(packets, sort_keys=True).encode()).hexdigest()
    require(digest == TREE_VIEWS, "Changed camera, root order or depth record")
    return digest


def audit(folder=tr.HOME, fine=False):
    images = [sha(ROOT / f"0-{m}.png") for m in tr.VIEWS]
    require(
        hashlib.sha256(json.dumps(images).encode()).hexdigest() == REFERENCE,
        "Changed series",
    )
    crops = {}
    series_summary = {}
    packets = {m: sha(folder / f"trees{m}.npz") for m in tr.VIEWS}
    series_pin(packets)
    for m in tr.VIEWS:
        # Green pixels intersecting a leaf card are candidate measurements only.
        series = trial(records(m, folder), fine)
        _, _, d, old, new, _ = series
        series_summary[m] = {}
        for lo, hi in [(0, 42), (42, 60), (60, 150), (150, 400), (400, 1200)]:
            take = (d >= lo) & (d < hi)
            if take.sum() >= 100:
                series_summary[m][lo] = {
                    "count": int(take.sum()),
                    "before": stats(old[take]),
                    "estimate": stats(new[take]),
                }
        for label, (i, rect) in BOXES.items():
            if i == m:
                crops[label] = boxes(series, rect)
    return {
        "captures": REFERENCE,
        "packets": packets,
        "crops": crops,
        "reference": reference(),
        "drive": driving_check(),
        "views": series_summary,
        "shader": sha(SHADER),
        "export": "foliageShaderFine" if fine else "foliageShader",
        "bytes": SHADER.stat().st_size,
        "zlib9": len(zlib.compress(SHADER.read_bytes(), 9)),
    }


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, allow_nan=False))
