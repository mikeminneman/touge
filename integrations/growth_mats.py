"""Original low foliage for banks, cut edges and dry, mown ground.

Use real curved planes that lie across the slope and cross upright shoots at
different heights. Distinct spray shapes keep the mitred ends from tiling.
All coordinates are ESU centimetres at export. No photographed textures.
"""

import argparse
import json
from math import cos, pi, sin
from pathlib import Path
from random import Random

import numpy as np
from PIL import Image

from integrations import grass_textures as tex
from integrations.growth_hedges import Branch
from touge.project import sha

KIT = Path(".work/skyline/growth/mat-kit")
PLANTS = ("Skirt", "Leaf", "Straw")


class Meadow(Branch):
    """Four small fields, painted from individual leaves and bent stems."""

    def draw(self):
        r = self.rng.uniform
        dry = self.kind == 1
        seed = self.kind == 0
        leaf = self.kind == 2
        old = ((137, 104, 54), (157, 126, 78), (143, 122, 76), (176, 154, 103))
        low = ((68, 82, 35), (92, 107, 46), (112, 118, 52), (76, 92, 48))
        woody = ((70, 91, 49), (45, 66, 36), (86, 102, 55), (60, 84, 39))
        # The basal weave reads from above. Feather margins on each spray,
        # then carry the silhouette with larger isolated strands.
        for i in range(410 if not leaf else 225):
            a = r(0.10, 0.90)
            edge = abs(a - 0.5)
            b = r(0.04, 0.80 - 0.25 * edge)
            ang = r(-1.1, 1.58) if i % 2 else r(1.58, 4.2)
            tip = np.array([cos(ang), sin(ang)]) * r(0.055, 0.24)
            start = np.array([a, b])
            end = np.clip(start + tip, 0.03, 0.945)
            if np.linalg.norm(end - start) < 0.024:
                continue
            hue = self.rng.choice(
                old if dry or r(0, 1) < 0.19 else woody if leaf else low
            )
            self.blade_pair(start, end - start, r(0.005, 0.033), hue, 0.57 + 0.28 * b)

        if leaf:
            # Branched fronds in a fan, paired lanceolate pinnae getting
            # progressively smaller at the free end of each spine.
            for i in range(16):
                x = r(0.16, 0.84)
                origin = (x, r(0.025, 0.20))
                top = (np.clip(x + r(-0.33, 0.33), 0.09, 0.91), r(0.55, 0.91))
                path = tex._curve(
                    origin, (x, 0.43), (top[0], top[1] - 0.13), top, steps=18
                )
                self.blade(path, 0.006, (136, 141, 68), culm=True)
                for j in range(2, 18):
                    tip = path[j]
                    f = j / 18
                    size = 0.145 * (0.36 + 0.64 * sin(f * pi)) * (1 - 0.47 * f)
                    for sign in (-1, 1):
                        vec = np.array([sign * r(0.85, 1.12), r(0.15, 0.85)]) * size
                        vec = np.clip(tip + vec, 0.026, 0.973) - tip
                        if np.linalg.norm(vec) < 0.015:
                            continue
                        self.blade_pair(
                            tip,
                            vec,
                            r(0.019, 0.039),
                            self.rng.choice(woody),
                            0.57 + 0.62 * f,
                        )
        else:
            for i in range(350 if not dry else 275):
                x = r(0.05, 0.95)
                y = r(0.019, 0.33)
                rise = r(0.26, 0.95) * (0.77 + 0.23 * sin(x * pi))
                reach = r(-0.21, 0.23) if seed else r(-0.39, 0.39)
                t = np.clip(x + reach, 0.018, 0.982)
                tip = rise * r(0.87, 1.04) if not dry else rise * r(0.62, 0.94)
                path = tex._curve(
                    (x, y),
                    (x + r(-0.06, 0.06), y + 0.28),
                    (x + 0.52 * (t - x), rise + 0.05),
                    (t, tip),
                    steps=8,
                )
                dead = r(0, 1) < (0.89 if dry else 0.12 if seed else 0.2)
                hue = self.rng.choice(old if dead else low)
                self.blade(
                    path,
                    r(0.003, 0.015) if seed else r(0.005, 0.018),
                    hue,
                    culm=dry and i % 3 == 0,
                )
                if not dry and i % 8 == 0:
                    floret = r(0.007, 0.015)
                    for sign in (-1, 1):
                        self.blade_pair(
                            path[-3],
                            np.array([sign * r(0.015, 0.04), 0.046]),
                            floret,
                            (169, 154, 86) if seed else (111, 121, 46),
                            0.9,
                        )
        return self.color, self.surface, self.spec


def atlas(scale=3):
    tiles = []
    for kind in range(4):
        c, n, s = Meadow(kind, scale).draw()
        rgb = np.asarray(c, dtype="f") / 255
        rgb[:, :, :3] = ((rgb[:, :, :3] + 0.055) / 1.055) ** 2.4 * rgb[:, :, 3:]
        tiles.append(
            np.dstack(
                (
                    tex._average(rgb, scale),
                    tex._average(np.asarray(n, dtype="f"), scale) / 255,
                    tex._average(np.asarray(s, dtype="f"), scale) / 255,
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


def axis(a):
    return np.array([cos(a), sin(a)])


def model(plant, lod):
    if plant not in PLANTS or lod not in (0, 1, 2):
        raise ValueError("Unknown mat or level")
    leaf = plant == "Leaf"
    dry = plant == "Straw"
    size = 1.22 if leaf else 1.0
    high = 0.39 if leaf else 0.115 if dry else 0.138
    rng = Random(55016 + PLANTS.index(plant))
    r = rng.uniform
    vertices, uv, indices = [], [], []
    for i in range((13, 8, 5)[lod]):
        # Five main fans, then angled seam fillers and fine upright details.
        # Set the basal tangents across the crown so there is no radial hole.
        phase = 2 * pi * ((i % 5) / 5) + 0.27 * (i // 5) + r(-0.19, 0.19)
        angle = phase + pi / 2 + r(-0.26, 0.26)
        out = axis(phase)
        drift = axis(1.1) * r(0.005, 0.115)
        root = out * r(-0.19, 0.06)
        reach = r(0.49, 0.69) if i < 5 else r(0.17, 0.48)
        w = r(0.55, 0.83)
        if i >= 8:
            w *= 0.76
            reach *= 0.50
            root = out * r(0.025, 0.28)
        height = high * r(0.54, 1.02)
        twist = r(-0.26, 0.26)
        # Two sweep back over the heart instead of forming a ring. Three
        # irregular, more upright fronds break up the top on the leafy form.
        heart = i in (0, 3, 6, 9, 10, 12)
        if heart:
            root = -out * (0.19 if i < 5 else 0.115)
            reach = 0.34 if i < 5 else 0.235
            twist += 0.38
            height = high * (1.09 if i in (3, 9, 12) else 0.89)
            if leaf:
                w *= 0.78
        tile = 1 if dry else (2 if i % 4 != 3 else 3) if leaf else (0 if i % 3 else 3)
        # Near tips rise, arc out and curl toward the soil. Keep an arch on
        # the five largest leaves at the middle level for grazing-angle views.
        arc = i < (10, 5, 0)[lod]
        for t in (0, 0.53, 1.0) if arc else (0, 1.0):
            centre = root + out * (reach * t) + drift * t
            across = axis(angle + twist * t)
            span = w * (0.81 + (0.27 + 0.07 * lod) * t)
            if not t:
                span = w * 0.73
            z = (
                -0.058
                if not t
                else height
                * (
                    0.57 + 0.47 * t
                    if heart
                    else 0.84
                    if t < 1
                    else (0.59 if i < 5 and arc else 0.94)
                )
            )
            if t:
                k = len(vertices)
                indices.extend((k - 2, k, k - 1, k - 1, k, k + 1))
            for j in (0, 1):
                curl = (j - 0.5) * 0.52 * height * t * sin(phase * 4)
                p = centre + across * span * (j - 0.5)
                vertices.append([*(size * p), z + curl])
                u = j if i % 2 else 1 - j
                uv.append(
                    [
                        (0.006 + 0.988 * u + tile % 2) * 0.5,
                        (0.006 + 0.988 * (1 - t) + tile // 2) * 0.5,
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
            path = output / plant / f"grass-{lod}.json"
            path.write_text(
                json.dumps(model(plant, lod), separators=(",", ":")), encoding="utf8"
            )
            hashes[path.relative_to(output).as_posix()] = sha(path)
    for name, levels in atlas().items():
        path = output / (name + ".dds")
        path.write_bytes(tex.dds(levels, name))
        hashes[path.name] = sha(path)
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
