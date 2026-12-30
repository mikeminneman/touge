"""A leafy Hakone bamboo stand fitted to the 64 registered Minami roots."""

import argparse
import json
from math import pi
from pathlib import Path
from random import Random

import numpy as np

from integrations import brush_assets as assets
from integrations.brush_grasses import UP, Sprays, direction
from touge.acr import _require
from touge.project import sha

ORIGINAL = "1dd48fe5421a164cc033a91e8ae7ce8def0103bd4e4cb268e0d359d039cdc2e3"
PLAN = "349594b3c10993b522647f5b32c412c49c899ff97b2d512f8912c44d3f7df42a"


def stand(lod):
    """Interleaved cohorts with identical attachment points at both detail levels."""
    _require(lod in (0, 1), "Unknown thicket detail")
    mesh = Sprays()
    for i in range(36):
        rng = Random(326975 + i * 1357)
        az = i * 2.39996 + rng.uniform(-0.18, 0.18)
        # Shorter canes lean towards the light around the tall core. The
        # underground pivot and seating allowance limit root spread to 31 cm.
        r = (i / 36) ** 0.72
        start = direction(az) * (0.30 * r)
        height = rng.uniform(1.26, 1.49) - 0.79 * r**2
        drift = direction(az) * (0.07 + 0.56 * r) + direction(-0.55) * 0.095
        tip = start + UP * height + drift
        bend = start + UP * height * 0.43 + drift * 0.29
        bark = np.array([0.28, 0.31, 0.13]) * rng.uniform(0.62, 1.13)
        if not lod:
            mesh.rod(start, bend, 0.006, bark)
            mesh.rod(bend, tip, 0.005, bark)
        else:
            edge = direction(az + 1.2) * 0.013
            mesh.add(
                [start - edge, start + edge, tip], bark, [0.48, 0.76, 1.15], [(0, 1, 2)]
            )
        for j in range(6):
            f = 0.19 + j * 0.16
            point = (
                (start + (bend - start) * f / 0.43)
                if f < 0.43
                else bend + (tip - bend) * (f - 0.43) / 0.57
            )
            a = az + 2.59 * j + rng.uniform(-0.32, 0.32)
            branch = direction(a) * rng.uniform(0.125, 0.229) + UP * rng.uniform(
                0.061, 0.125
            )
            light = (0.47 + 0.52 * point[2] + 0.18 * r) * rng.uniform(0.82, 1.15)
            wood = direction(a + pi / 2) * 0.004
            if not lod:
                mesh.add(
                    [point - wood, point + wood, point + branch],
                    bark,
                    [0.69, 0.60, 0.99],
                    [(0, 1, 2)],
                )
            # The reduced mesh groups neighbouring blades into tapered fans.
            # Each shoot has its own seed so simplification never shifts a node.
            leaves = Random(i * 6361 + j * 71 + 40)
            count = 4 if lod else 9
            for k in range(count):
                frac = k / (count - 1)
                base = point + branch * (1 - 0.94 * frac)
                angle = (
                    a
                    + (-1 if k % 2 else 1) * (0.18 + 1.45 * frac)
                    + leaves.uniform(-0.25, 0.25)
                )
                axis = direction(angle)
                length = leaves.uniform(0.165, 0.272)
                slope = leaves.uniform(-0.76, 0.28) + 0.34 * f
                delta = axis * length + UP * max(
                    -base[2] + 0.035, min(length * slope, 1.655 - base[2])
                )
                side = direction(angle + pi / 2) + UP * leaves.uniform(-0.83, 0.83)
                width = leaves.uniform(0.019, 0.034)
                tint = (
                    [0.316, 0.44, 0.203]
                    if leaves.random() > 0.044
                    else [0.51, 0.474, 0.225]
                )
                c = np.array(tint) * light * leaves.uniform(0.74, 1.18)
                if lod:
                    edge = side * width * 2.42
                    mesh.add(
                        [base - edge, base + edge, base + delta],
                        c,
                        [0.78, 0.94, 1.11],
                        [(0, 1, 2)],
                    )
                elif k % 2:
                    edge = side * width * 0.90
                    mesh.add(
                        [base - edge, base + edge, base + delta],
                        c,
                        [0.64, 1.0, 1.12],
                        [(0, 1, 2)],
                    )
                else:
                    mid = base + 0.42 * delta + UP * 0.026
                    edge = side * width
                    mesh.add(
                        [base, mid - edge, mid + edge, base + delta],
                        c,
                        [0.52, 0.87, 1.13, 1.06],
                        [(0, 1, 2), (2, 1, 3)],
                    )
    return mesh.result()


def verify(geometry, positions, sites):
    pts = geometry[0].astype(np.float32)
    radius = np.linalg.norm(pts[:, :2], axis=1).max()
    low, high = pts[:, 2].min(), pts[:, 2].max()
    _require(
        low >= 0 and high <= 1.69 and radius <= 1.59, "Prototype outside test bounds"
    )
    for x, y, z, _, scale in positions:
        s = sites[(x, y)]
        _require(
            scale > 0
            and radius * scale < s[3]
            and z + low * scale >= s[2] - 0.27
            and z + high * scale < s[2] + s[4],
            "Thicket leaves registered envelope",
        )


def build(original, full, out):
    _require(sha(original) == ORIGINAL and sha(full) == PLAN, "Wrong Minami study")
    data = json.loads(original.read_bytes())
    sites = {tuple(s[:2]): s for s in json.loads(full.read_bytes())["plan"]["sites"]}
    models = [stand(0), stand(1)]
    for model in models:
        verify(model, data["positions"], sites)
    out.mkdir(parents=True)
    for key, model in zip(("mesh", "reduced"), models, strict=True):
        name = f"thicket-{key}.glb"
        path = out / name
        path.write_bytes(assets.glb("bamboo", *model))
        data[key] = name
        data[key + "_sha256"] = sha(path)
    pts = np.vstack([m[0] for m in models])
    data.update(
        vertices=len(models[0][0]),
        triangles=len(models[0][2]),
        bounds=np.r_[pts.min(0), pts.max(0)].tolist(),
        original=ORIGINAL,
    )
    assets.dump(out / "instances.json", data)
    print(
        sha(out / "instances.json"),
        data["vertices"],
        data["triangles"],
        len(models[1][2]),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "full", "out"):
        parser.add_argument(name, type=Path)
    build(**vars(parser.parse_args()))
