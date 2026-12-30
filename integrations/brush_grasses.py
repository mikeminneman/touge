"""Original folded leaves and plumes. ENU metres with a ground pivot."""

from math import cos, pi, sin
from random import Random

import numpy as np

UP = np.array([0.0, 0.0, 1.0])


def direction(a):
    return np.array([cos(a), sin(a), 0.0])


class Sprays:
    def __init__(self):
        self.xyz = []
        self.rgb = []
        self.faces = []

    def add(self, pts, colour, light, faces):
        base = len(self.xyz)
        self.xyz.extend(pts)
        self.rgb.extend(np.array(colour) * np.array(light)[:, None])
        self.faces.extend(tuple(base + i for i in f) for f in faces)

    def rod(self, p, q, width, c):
        # Crossed tapered stems stay legible from the side.
        for axis in (direction(0.34), direction(1.91)):
            a = width * axis
            self.add(
                [p - a, p + a, q - 0.6 * a, q + 0.6 * a],
                c,
                [0.52, 0.85, 0.85, 1.1],
                [(0, 1, 2), (2, 1, 3)],
            )

    def leaf(self, p, a, length, width, lift, c, low):
        f = direction(a)
        out = direction(a + pi / 2) + UP * sin(3 * a) * 0.54
        tip = p + length * (f + UP * lift)
        mid = 0.55 * p + 0.45 * tip + UP * length * 0.143
        edge = width * out * 0.5
        if low:
            self.add(
                [p, mid - edge, mid + edge, tip],
                c,
                [0.64, 0.86, 1, 1.15],
                [(0, 1, 2), (2, 1, 3)],
            )
        else:
            self.add(
                [p, mid - edge, mid + edge, tip, mid + UP * width * 0.15],
                c,
                [0.62, 0.78, 1.11, 1.07, 1.16],
                [(0, 1, 4), (0, 4, 2), (2, 4, 3), (4, 1, 3)],
            )

    def result(self):
        return (
            np.array(self.xyz),
            np.clip(np.array(self.rgb), 0, 1),
            np.array(self.faces, dtype=int),
        )


def bamboo(variant, lod):
    """Short side branches alternate up a collection of leaning culms."""
    mesh = Sprays()
    wind = direction(-0.55 + variant * 1.4) * (0.12 + 0.11 * variant)
    for i in range(14):
        rng = Random(19281 + 321 * variant + i * 1153)
        a = i * 2.399 + rng.uniform(-0.3, 0.3)
        r = (i / 14) ** 0.6
        root = direction(a) * 0.31 * r
        top = rng.uniform(1.18, 1.65) - 0.42 * r * r
        lean = direction(a) * (0.05 + 0.22 * r) + wind
        n = 4 if not lod else 3

        def culm(t, root=root, top=top, lean=lean):
            return root + UP * top * t + lean * (0.42 * t + 0.58 * t * t)

        bark = np.array([0.40, 0.395, 0.20]) * rng.uniform(0.61, 0.97)
        for j in range(n):
            mesh.rod(culm(j / n), culm((j + 1) / n), 0.0065 if not lod else 0.011, bark)
        for j in range(6):
            if lod and (j == 1 or j == 3):
                continue
            t = 0.37 + 0.125 * j
            angle = a + j * 2.95 + rng.uniform(-0.4, 0.4)
            p = culm(t)
            shoot = direction(angle) * rng.uniform(0.12, 0.22) + UP * rng.uniform(
                0.06, 0.15
            )
            mesh.rod(p, p + shoot, 0.003 if not lod else 0.005, bark)
            for k in range(7 if not lod else 5):
                origin = p + shoot * (1 - 0.125 * k)
                azimuth = (
                    angle
                    + (-1 if k % 2 else 1) * (0.17 + k * 0.17)
                    + rng.uniform(-0.25, 0.25)
                )
                colour = (
                    [0.285, 0.406, 0.203]
                    if rng.random() > 0.057
                    else [0.48, 0.46, 0.235]
                )
                shade = (0.58 + 0.48 * t) * rng.uniform(0.69, 1.25)
                mesh.leaf(
                    origin,
                    azimuth,
                    rng.uniform(0.111, 0.208),
                    rng.uniform(0.020, 0.039) * (1.75 if lod else 1),
                    rng.uniform(-0.83, 0.45) + 0.36 * (t - 0.5),
                    np.array(colour) * shade,
                    lod,
                )
    return mesh.result()


def susuki(variant, lod):
    """Curved drooping blades and early pale or bronze seed heads."""
    mesh = Sprays()
    wind = direction(0.1 - variant) * (0.11 + 0.08 * variant)
    for i in range(225 if not lod else 100):
        rng = Random(i * 132 + variant * 415 + 71)
        a = i * 2.399 + rng.uniform(-0.21, 0.21)
        radial = rng.random() ** 0.65
        axis = direction(a)
        start = axis * radial * 0.20
        side = direction(a + pi * 0.5)
        span = 0.07 + radial * 0.50
        rise = rng.uniform(1.01, 1.49) - 0.34 * radial
        bow = 0.27 + radial**2 * rng.uniform(0.83, 1.68)
        w = rng.uniform(0.005, 0.012) * (2.0 if lod else 1)
        dry = rng.random() < 0.07 + 0.12 * variant
        base = [0.62, 0.476, 0.245] if dry else [0.419, 0.47, 0.204]
        c = np.array(base) * rng.uniform(0.63, 1.16)
        last, le, shade = start, side, 0.48
        n = 3 if lod else 6
        for j in range(n + 1):
            t = j / n
            p = (
                start
                + axis * span * t**1.62
                + wind * t * t
                + UP * rise * t * (1 - bow * t * 0.42)
            )
            edge = side * w * (1 - 0.88 * t) + axis * w * 0.48 * sin(4 * t + a)
            if j:
                mesh.add(
                    [last - le, last + le, p - edge, p + edge],
                    c,
                    [shade * 0.85, shade, 0.85 * (0.48 + 0.62 * t), 0.48 + 0.62 * t],
                    [(0, 1, 2), (2, 1, 3)],
                )
            last, le, shade = p, edge, 0.48 + 0.62 * t
    for i in range(7 if variant else 4):
        rng = Random(6508 + i * 243 + variant * 13)
        a = i * 2.399 + variant
        p = direction(a) * 0.117
        shoulder = p + UP * rng.uniform(1.17, 1.55) + direction(a) * 0.24 + wind * 0.87
        mesh.rod(p, shoulder, 0.004, [0.56, 0.53, 0.31])
        stem = wind * 0.82 + UP * 0.226
        mesh.rod(shoulder, shoulder + stem, 0.003, [0.71, 0.65, 0.42])
        for k in range(16 if not lod else 7):
            t = rng.uniform(0, 0.88)
            end = shoulder + t * stem
            length = 0.085 * (1.31 - t * 0.6)
            plume = (
                direction(k * 2.399) * length * 0.63 + wind * 0.27 + UP * (length * 0.8)
            )
            c = [0.86, 0.76, 0.55] if variant else [0.76, 0.65, 0.46]
            cross = direction(k * 2.399 + pi / 2) * (0.006 if not lod else 0.012)
            q = end + plume * 0.58 + UP * 0.021
            mesh.add(
                [end, q - cross, q + cross, end + plume],
                c,
                [0.74, 0.96, 1.1, 1.16],
                [(0, 1, 2), (2, 1, 3)],
            )
    return mesh.result()


def build(species, variant, lod):
    if (
        species not in ("bamboo", "susuki")
        or variant not in (0, 1)
        or lod not in (0, 1)
    ):
        raise ValueError("Unknown plant, variation or detail")
    return (bamboo if species == "bamboo" else susuki)(variant, lod)
