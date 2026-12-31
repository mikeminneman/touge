"""Original Japanese roadside foliage. No imagery or game art in the atlas.

Two asymmetric clumps, each with two botanical sprays. Geometry in UE ESU
centimetres, top-down UVs, masked two-sided material. Lobes share the same
root cluster and the dominant branch tips survive both simplifications.
"""

import argparse
import json
from math import cos, pi, sin
from pathlib import Path
from random import Random

import numpy as np
from PIL import Image

from integrations import grass_textures as tex
from touge.project import sha

KIT = Path(".work/skyline/growth/hedge-kit")
PLANTS = ("Bamboo", "Coppice")


class Branch(tex._Spray):
    """Draw folded lanceolate and elliptical blades on tapered woody shoots."""

    def __init__(self, kind, scale):
        super().__init__(kind, scale)
        self.kind = kind
        self.bamboo = kind < 2

    def blade_pair(self, base, delta, width, hue, shade):
        """Slice a bent leaf along its rib, with two distinct normal lobes."""
        rng = self.rng
        t = np.linspace(0, 1, 9)
        a, b = delta
        n = np.array([-b, a]) / np.hypot(a, b)
        sag = rng.uniform(0.06, 0.29) * np.hypot(a, b)
        mid = base + t[:, None] * delta + np.outer(4 * t * (1 - t), [0, sag])
        taper = np.maximum(0, np.sin(t * pi)) ** (0.90 if self.bamboo else 0.69)
        taper *= (1.22 - 0.55 * t) if self.bamboo else (0.86 + 0.34 * t)
        roll = rng.uniform(-0.5, 0.5)
        center = mid * [self.size, -self.size] + [0, self.size]
        variant = rng.uniform(0.86, 1.16)
        for side in (-1, 1):
            w = 0.5 * width * side * (1 + roll * side)
            rim = center + (w * self.size * taper[:, None]) * n * [1, -1]
            tilt = side * 0.34 + roll * 0.52
            normal = (
                int(127 * (1 + tilt * n[0])),
                int(127 * (1 - tilt * n[1])),
                int(127 * (1 + np.sqrt(1 - tilt * tilt))),
                rng.randint(150, 203),
            )
            spec = rng.randint(43, 78)
            for k in range(len(t) - 1):
                polygon = [
                    tuple(x) for x in (center[k], rim[k], rim[k + 1], center[k + 1])
                ]
                light = variant * shade * (0.87 + 0.26 * t[k]) * (1 + tilt * 0.40)
                rgb = tuple(min(255, round(v * light)) for v in hue)
                self.albedo.polygon(polygon, (*rgb, 255))
                self.nra.polygon(polygon, normal)
                self.reflection.polygon(polygon, spec)

    def draw(self):
        r = self.rng.uniform
        count = 10 if self.bamboo else 8
        greens = (
            ((67, 95, 46), (78, 101, 49), (100, 116, 58), (62, 83, 42))
            if self.bamboo
            else ((54, 81, 44), (73, 91, 40), (67, 89, 49), (93, 107, 49))
        )
        warmer = (self.kind % 2) * 0.075
        # A warmer ochre underlayer, mottled dark older leaves and lit tips.
        # From the road the lower inch is almost always seen in self-shadow.
        stems = []
        for i in range(count):
            root = np.array([r(0.36, 0.64), -0.02])
            lean = 0.37 * ((i + 0.25) / count * 2 - 1) + r(-0.045, 0.045)
            tip = np.array([0.5 + lean, 0.9 - 0.92 * lean * lean + r(-0.14, 0.017)])
            bend = r(0.036, 0.12)
            track = tex._curve(root, [root[0], 0.23], tip - [bend, 0.19], tip, steps=16)
            stems.append(track)
        self.rng.shuffle(stems)
        for path in stems:
            self.blade(
                path,
                r(0.005, 0.013),
                self.rng.choice(((99, 85, 54), (87, 74, 54), (106, 110, 54))),
                culm=True,
            )
            for k in range(3, 17, 2 if self.bamboo else 1):
                node = path[k]
                sign = (-1 if (k // 2) % 2 == 0 else 1) * self.rng.choice([-1, 1])
                tip = node + [
                    sign * r(0.025, 0.165),
                    r(0.015, 0.097) * (1 - 0.6 * (k == 16)),
                ]
                tip[0] = np.clip(tip[0], 0.08, 0.92)
                twig = tex._curve(
                    node, node + [0, 0.018], tip - [sign * 0.045, 0.016], tip, steps=5
                )
                self.blade(twig, 0.0046, (101, 95, 57), culm=True)
                shade = (0.47 + 0.54 * tip[1]) + warmer
                hue = self.rng.choice(greens)
                if self.rng.random() < 0.07 + 0.39 * max(0, 0.55 - tip[1]):
                    hue = self.rng.choice(
                        ((149, 127, 75), (140, 132, 73), (124, 108, 63))
                    )
                for j in range(6 if self.bamboo else 9):
                    src = twig[self.rng.choice([2, 3, 4, 5, 5])]
                    angle = r(-1.27, 1.16)
                    if j == 0:
                        angle = r(1.18, 1.62)
                    length = r(0.085, 0.183) if self.bamboo else r(0.037, 0.093)
                    vec = np.array([sign * cos(angle), sin(angle)]) * length
                    if self.rng.random() < 0.24:
                        vec[0] *= -1
                    vec = np.clip(src + vec, 0.019, 0.975) - src
                    width = r(0.012, 0.033) if self.bamboo else r(0.019, 0.046)
                    self.blade_pair(src, vec, width, hue, shade)
        return self.color, self.surface, self.spec


def atlas(scale=3):
    # Supersample in linear light. Keep a distinct coverage target for each
    # botanical spray through the mip chain and bleed only inside its own tile.
    tiles = []
    for kind in range(4):
        color, normal, spec = Branch(kind, scale).draw()
        rgb = np.asarray(color, dtype="f") / 255
        rgb[:, :, :3] = ((rgb[:, :, :3] + 0.055) / 1.055) ** 2.4 * rgb[:, :, 3:]
        tiles.append(
            np.dstack(
                (
                    tex._average(rgb, scale),
                    tex._average(np.asarray(normal, dtype="f"), scale) / 255,
                    tex._average(np.asarray(spec, dtype="f"), scale) / 255,
                )
            )
        )
    areas = [float(t[:, :, 3].mean()) for t in tiles]
    levels = {"color": [], "normal": [], "spec": []}
    while len(tiles[0]) > 1:
        maps = [tex._tile(t, a) for t, a in zip(tiles, areas, strict=True)]
        for name, (a, b, c, d) in zip(levels, zip(*maps), strict=True):
            levels[name].append(np.vstack((np.hstack((a, b)), np.hstack((c, d)))))
        tiles = [tex._average(t, 2) for t in tiles]
    tiny = np.vstack(tiles).reshape(2, 2, -1)
    for pixels in (tiny, tex._average(tiny, 2)):
        for chain, mip in zip(
            levels.values(), tex._tile(pixels, sum(areas) / 4), strict=True
        ):
            chain.append(mip)
    return levels


def axis(angle):
    return np.array([cos(angle), sin(angle)])


def model(plant, lod):
    """Fan from a narrow soil footprint into a discontinuous 1.5 m crown."""
    if plant not in PLANTS or lod not in (0, 1, 2):
        raise ValueError("Unknown hedge or LOD")
    bamboo = plant == "Bamboo"
    rng = Random(121643 + PLANTS.index(plant))
    r = rng.uniform
    vertices, uv, indices = [], [], []
    for i in range((24, 14, 8)[lod]):
        angle = i * 2.399963 + r(-0.17, 0.17)
        branch = axis(angle)
        crown = r(0.33, 0.49) if i % 4 else r(0.03, 0.18)
        height = (
            (1.94 if bamboo else 1.74)
            + r(-0.18, 0.095)
            - (0.32 if bamboo else 0.62) * crown**2
        )
        if i in (0, 4):
            height = 2 if bamboo else 1.89
        if i >= 14:
            height *= r(0.51, 0.84)
        yaw = angle + pi / 2 + r(-0.51, 0.51)
        twist = r(-0.47, 0.47)
        root = branch * r(0.045, 0.15)
        breadth = r(0.80, 1.09)
        tile = (0 if bamboo else 2) + rng.randrange(2)
        # A narrow skirt and an outstretched crown avoid a crossed-quad
        # silhouette while allowing the lower stems to seat on a real bank.
        fractions = (
            (0, 0.32, 0.72, 1) if lod == 0 else ((0, 0.57, 1) if lod == 1 else (0, 1))
        )
        for t in fractions:
            center = (
                (1 - t) * root + branch * crown * (t**0.72) + axis(0.58) * 0.057 * t
            )
            w = breadth * (0.36 + 0.78 * np.sin(pi * 0.64 * t)) * (1 + 0.07 * lod)
            if t == 0:
                w = 0.29
            if t > 0:
                k = len(vertices)
                indices.extend((k - 2, k, k - 1, k - 1, k, k + 1))
            for j in (0, 1):
                xy = center + (j - 0.5) * w * axis(yaw + twist * t)
                z = -0.175 + t * (height + 0.175)
                vertices.append([*xy, z])
                # Reverse selected sprays to break up repetition at the tips.
                u = 1 - j if i % 3 == 0 else j
                uv.append(
                    [
                        (tile % 2 + 0.008 + 0.984 * u) / 2,
                        (tile // 2 + 0.008 + 0.984 * (1 - t)) / 2,
                    ]
                )
    return {
        "pos": np.round(np.array(vertices) * 100, 5).tolist(),
        "uv": np.round(uv, 8).tolist(),
        "indices": indices,
    }


def prepare(output=KIT):
    output.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for plant in PLANTS:
        (output / plant).mkdir(exist_ok=True)
        for lod in range(3):
            file = output / plant / f"grass-{lod}.json"
            file.write_text(
                json.dumps(model(plant, lod), separators=(",", ":")), encoding="utf8"
            )
            hashes[file.relative_to(output).as_posix()] = sha(file)
    for name, levels in atlas().items():
        file = output / (name + ".dds")
        file.write_bytes(tex.dds(levels, name))
        hashes[file.name] = sha(file)
        if name == "color":
            Image.fromarray(levels[0]).save(output / "cutouts.png")
    manifest = output / "hashes.json"
    manifest.write_text(
        json.dumps(hashes, sort_keys=True, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(sha(manifest), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=KIT)
    prepare(parser.parse_args().output)
