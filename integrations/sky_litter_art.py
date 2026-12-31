"""Original, seeded ground materials in physical units. No photographs or extracted art.

Each pair carries greyscale relief and a warm-leaf mask. All stamp positions,
widths, bends and heights are generated in metres on a torus. The two printed
fields represent alternative small surface patterns, not specific species.
"""

import math

import numpy as np
from scipy.ndimage import gaussian_filter

N = 512
SUPERSAMPLE = 2
SIZE = N * SUPERSAMPLE
SPAN = 3.6
SEED = 711703


def relief(dry):
    rng = np.random.default_rng(SEED + int(dry))
    random = rng.random
    scale = SIZE / SPAN
    tile = rng.normal(0, 0.072, (SIZE, SIZE))
    for sigma, amplitude in ((1.6, 0.059), (6.1, 0.056), (18, 0.03)):
        coat = gaussian_filter(rng.normal(size=tile.shape), sigma, mode="wrap")
        tile += coat / coat.std() * amplitude
    pigment = np.zeros_like(tile)
    counts = {"twig": 0, "straw": 0, "leaf": 0}
    tau = 2 * math.pi

    def press(x, y, heading, length, width, bend, style):
        x *= scale
        y *= scale
        length *= scale
        width *= scale * 0.5
        bend *= length
        tip = math.cos(heading)
        turn = math.sin(heading)
        u, v = tip * length, turn * length
        padding = abs(bend) + width * 1.6 + 4
        xx = np.arange(
            math.floor(x + min(0, u) - padding), math.ceil(x + max(0, u) + padding)
        )
        yy = np.arange(
            math.floor(y + min(0, v) - padding), math.ceil(y + max(0, v) + padding)
        )
        a, b = xx[None, :] - x, yy[:, None] - y
        t = (tip * a + turn * b) / length
        arch = np.clip(4 * t * (1 - t), 0.0, 1.0)
        s = tip * b - turn * a - bend * arch
        side = rng.choice([-1, 1])
        tone = random()
        if style == "leaf":
            # Broad, asymmetric dead leaf. One depressed central vein with
            # alternating curled lobes. The tip and stem are different shapes.
            teeth = np.sin((12 + random() * 20) * t + 1.4 * np.sign(s))
            w = width * np.sqrt(arch) * (1.21 - 0.46 * t + 0.085 * teeth)
            ridge = np.abs(s) / max(0.25, width)
            folded = 0.36 * side * s / max(0.25, width)
            vein = np.maximum(0.0, 1.0 - np.abs(s) * 1.42)
            ribs = 0.106 * np.sin(t * 43.0 - ridge * 7.0)
            value = 0.11 + 0.62 * tone + folded - 0.31 * vein - 0.16 * ridge + ribs
            color = 0.37 + 0.58 * random()
        elif style == "straw":
            w = width * (0.5 + 0.65 * arch) * (1.0 - 0.58 * t)
            value = (
                0.22
                + 0.63 * tone
                + 0.20 * np.sin(t * 9.0)
                + 0.14 * side * s / max(0.25, width)
            )
            color = 0.32 + 0.56 * random()
        else:
            w = width * (1.0 - 0.59 * t)
            value = -0.68 + 0.49 * tone + 0.31 * side * s / max(0.25, width)
            color = 0.075
        # Soft contact at the organic edge, no baked directional cast shadow.
        edge = np.minimum.reduce([w - np.abs(s), t * length, (1.0 - t) * length])
        ink = np.clip(edge + 0.5, 0.0, 1.0)
        shade = np.clip(1.0 + edge / (1.42 + 0.34 * width), 0.0, 1.0)
        address = np.ix_(yy % SIZE, xx % SIZE)
        prior = tile[address] - 0.46 * shade
        tile[address] = prior + ink * (value - prior)
        before = pigment[address]
        pigment[address] = before + ink * (color - before)
        counts[style] += 1

    # A few snapped twigs and a shorter fork, with short clear gaps between.
    for _ in range(53 if dry else 81):
        x, y = rng.uniform(0, SPAN, 2)
        angle = random() * tau
        reach = rng.uniform(0.12, 0.36)
        width = rng.uniform(0.008, 0.022)
        bend = rng.uniform(-0.06, 0.06)
        press(x, y, angle, reach, width, bend, "twig")
        if random() < 0.61:
            s = reach * rng.uniform(0.39, 0.72)
            t = 4 * s / reach * (1 - s / reach) * bend * reach
            c, d = math.cos(angle), math.sin(angle)
            press(
                x + s * c - t * d,
                y + s * d + t * c,
                angle + rng.choice([-1, 1]) * 0.62,
                reach * 0.41,
                width * 0.54,
                0.11,
                "twig",
            )

    for _ in range(124 if dry else 176):
        x, y = rng.uniform(0, SPAN, 2)
        aim = random() * tau
        radius = rng.uniform(0.026, 0.19)
        leaf = random() < (0.17 if dry else 0.81)
        for j in range(int(rng.integers(3, 11) if leaf else rng.integers(5, 18))):
            reach = rng.uniform(0.078, 0.162) if leaf else rng.uniform(0.09, 0.30)
            extent = radius if leaf or j % 4 == 0 else radius * 0.20
            a, b = rng.normal(0.0, extent, 2)
            heading = aim + rng.normal(0, 1.87 if leaf else 0.56)
            width = (
                reach * rng.uniform(0.21, 0.56) if leaf else rng.uniform(0.006, 0.016)
            )
            press(
                x + a,
                y + b,
                heading,
                reach,
                width,
                rng.uniform(-0.24, 0.24),
                "leaf" if leaf else "straw",
            )

    def downsample(t):
        raw = np.clip(t, 0.0, 1.0).reshape(N, SUPERSAMPLE, N, SUPERSAMPLE)
        return np.rint(255 * raw.mean((1, 3))).astype("u1")

    # Preserve mean brightness across the far mips. Chromatic fade is
    # a separate operation and cannot turn a whole hillside ochre.
    level = downsample(0.5 + 0.56 * (tile - tile.mean()))
    tint = downsample(pigment)
    return level, tint, counts


def place(atlas, planes):
    """Each channel has a 48+ texel wrap margin through mip level four."""
    for y, (grey, warm) in zip([64, 704], planes, strict=True):
        for x, band in zip([832, 1472], [grey, warm], strict=True):
            if band.shape != (N, N) or band.dtype != np.uint8:
                raise ValueError("Expected two 512 square R8 planes")
            atlas[y - 48 : y + N + 48, x - 48 : x + N + 48] = np.pad(
                band, 48, mode="wrap"
            )
