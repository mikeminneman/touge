"""Seeded bank microstructure. Original procedural material, no source images.

The same strip of litter at two densities is evaluated against the same ground
weights. Directional groups of curved fragments form the seasonal second layer.
Both axes are periodic; the relief is baked into albedo for the visual trial.
"""

import math

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter


def band(rng, n, sigma):
    v = gaussian_filter(rng.standard_normal((n, n)), sigma, mode="wrap")
    return v / max(1.0e-8, v.std())


def _stroke(canvas, n, xyz, ink):
    """Draw every wrapped portion including the diagonal at tile corners."""
    x, y = xyz[0]
    xx = (0, n) if x < n * 0.2 else ((0, -n) if x > n * 0.8 else (0,))
    yy = (0, n) if y < n * 0.2 else ((0, -n) if y > n * 0.8 else (0,))
    for dx in xx:
        for dy in yy:
            canvas.polygon([(round(a + dx), round(b + dy)) for a, b in xyz], fill=ink)


def strokes(rng, n, straw):
    layer = Image.new("L", (n, n), 128)
    paint = ImageDraw.Draw(layer)
    angle = band(rng, n, n * 0.075)
    for i in range(2300 if straw else 3850):
        x, y = rng.uniform(0, n, 2)
        phase = 0.48 * angle[int(y), int(x)] if straw else rng.uniform(0, math.tau)
        count = int(rng.integers(3, 9)) if straw else int(rng.integers(1, 5))
        for _ in range(count):
            a = phase + rng.normal(0, 0.43 if straw else 0.86)
            t = rng.uniform(0.2, 1.0) ** 2
            length = n * (0.007 + t * (0.091 if straw else 0.028))
            w = n * rng.uniform(0.00065, 0.0021 if straw else 0.0037)
            u, v = math.cos(a), math.sin(a)
            z = rng.normal(0, 0.005 * n)
            offset = rng.normal(0, 0.013 * n)
            sx, sy = x - z * v + offset * u, y + z * u + offset * v
            x1, y1 = sx + u * length, sy + v * length
            bend = length * rng.uniform(-0.15, 0.15)
            mx, my = (sx + x1) * 0.5 - bend * v, (sy + y1) * 0.5 + bend * u
            shape = [
                (sx, sy),
                (mx - w * v, my + w * u),
                (x1, y1),
                (mx + w * v, my - w * u),
            ]
            _stroke(
                paint,
                n,
                [(px, py + 1.8 * w) for px, py in shape],
                int(rng.uniform(43, 101)),
            )
            tone = int(rng.uniform(100, 235))
            _stroke(paint, n, shape, tone)
    return (np.asarray(layer, dtype=float) - 128) / 128.0


def grain(kind="floor", size=512, seed=3199):
    """Produce a periodic RGB reflectance tile at 128, 256 or 512 px."""
    if kind not in {"floor", "straw", "stone"} or size not in {128, 256, 512}:
        raise ValueError("Unknown detail profile")
    rng = np.random.default_rng(seed)
    n = 1024
    if kind == "stone":
        coarse, medium, fine = [band(rng, n, r) for r in (38.0, 7.0, 1.8)]
        joint = np.exp(-np.abs(coarse + 0.2 * medium + 0.06 * fine) * 21)
        shades = 8 * coarse + 7 * medium + 5 * fine - 32 * joint + 5 * band(rng, n, 0)
        base = [73, 69, 62]
        warm = medium * 3.0
    else:
        straw = kind == "straw"
        large = band(rng, n, 38.0)
        fibre = strokes(rng, n, straw)
        warm = band(rng, n, 12.0) * 4 + fibre * 9
        shades = (
            large * 6
            + band(rng, n, 7.0) * 5
            + band(rng, n, 1.8) * 4
            + band(rng, n, 0.3) * 6
            + fibre * 49
        )
        base = [118, 95, 68] if straw else [83, 85, 50]
    raw = base + shades[:, :, None] + warm[:, :, None] * np.array([1, 0.08, -0.37])
    pixels = np.rint(raw).clip(10, 236).astype("u1")
    # Power-of-two box filtering has no unpaired edge pixels.
    m = n // size
    return np.rint(pixels.reshape(size, m, size, m, 3).mean(axis=(1, 3))).astype("u1")


def bamboo(size=256, seed=3784):
    """Original lanceolate leaf groups. Fully periodic on a 2.2 m square."""
    if size not in (128, 256, 512):
        raise ValueError("Invalid foliage size")
    n = 1024
    rng = np.random.default_rng(seed)
    depth = band(rng, n, 49.0)
    wash = band(rng, n, 19.0)
    base = np.array([45.0, 57.0, 36.0]) + (5 * depth + 2 * wash)[:, :, None]
    layer = Image.fromarray(np.rint(base).clip(0, 255).astype("u1"))
    brush = ImageDraw.Draw(layer)
    flow = band(rng, n, 95.0) * 0.57
    for k in range(1340):
        p = rng.uniform(0, n, size=2)
        i, j = int(p[1]), int(p[0])
        theta = flow[i, j] + rng.normal(0.35, 0.66)
        if rng.random() > 0.55:
            theta += math.pi
        scale = rng.uniform(0.63, 1.16)
        tone = rng.uniform(0.71, 1.2) + depth[i, j] * 0.063 + wash[i, j] * 0.09
        colour = (
            np.array([91.0, 105.0, 53.0]) if k % 14 else np.array([133.0, 116.0, 75.0])
        )
        for blade in range(int(rng.integers(3, 7))):
            a = theta + (blade % 2 * 2 - 1) * (
                0.34 + 0.19 * blade + rng.normal(0, 0.13)
            )
            axis = np.array([math.cos(a), math.sin(a)])
            cross = np.array([-axis[1], axis[0]])
            length = scale * rng.uniform(39.0, 83.0)
            w = length * rng.uniform(0.082, 0.135)
            bend = w * rng.uniform(-1.0, 1.0)
            start = p + (3.1 * blade) * np.array([math.cos(theta), math.sin(theta)])
            mid = start + length * 0.51 * axis + bend * cross
            tip = start + length * axis
            flank = start + length * 0.22 * axis
            shape = np.array(
                [
                    start,
                    flank + 0.69 * w * cross,
                    mid + w * cross,
                    tip,
                    mid - w * cross,
                    flank - 0.69 * w * cross,
                ]
            )
            light = colour * tone * rng.uniform(0.78, 1.15)

            def pigment(f, light=light):
                return tuple(int(v) for v in (light * f).clip(10, 187))

            _stroke(brush, n, shape + [2, 3], pigment(0.49))
            _stroke(brush, n, shape, pigment(0.89))
            _stroke(brush, n, shape[[0, 1, 2, 3]], pigment(1.08))
            _stroke(
                brush,
                n,
                [start, mid + 0.65 * cross, tip, mid - 0.65 * cross],
                pigment(1.21),
            )
    pixels = np.asarray(layer, dtype=float) + 2.6 * band(rng, n, 0.7)[:, :, None]
    side = n // size
    return (
        np.rint(pixels.reshape(size, side, size, side, 3).mean(axis=(1, 3)))
        .clip(0, 255)
        .astype("u1")
    )
