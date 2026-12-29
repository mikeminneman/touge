"""Author an original three-LOD Miscanthus patch and a masked GLB for review.

Run with uv run --frozen python -m integrations.grass_assets OUTPUT.
The local origin is the centre of the patch at soil height. The JSON arrays
use UE centimetres east, south, up and top-down UVs. GLB is in metres with
east, up, south axes. All surfaces are intended for a two-sided material.
"""

import argparse
import json
from math import cos, pi, sin
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import numpy as np
import trimesh
from PIL import Image

from integrations import grass_textures as tex
from touge.project import sha


def _axis(yaw):
    return np.array([cos(yaw), sin(yaw)])


def _section(center, yaw, width, z):
    across = _axis(yaw) * (width / 2)
    return np.array([[*(center - across), z], [*(center + across), z]])


def _tillers():
    """A dozen persistent broad fans, then narrower leaves breaking their edges."""
    rng = Random(395017)
    r = rng.uniform
    for i in range(30):
        if i < 6:
            angle = 2 * pi * (i + r(-0.115, 0.115)) / 6
            radius = r(0.68, 0.81)
            width = r(1.0, 1.22)
            yaw = angle + pi / 2 + r(-0.24, 0.24)
        elif i < 12:
            angle = i * 2.4
            radius = r(0.08, 0.48)
            width = r(1.00, 1.32)
            yaw = angle + r(-1.8, 1.8)
        elif i < 20:
            angle = 2 * pi * ((i - 12) + 0.42 + r(-0.15, 0.15)) / 8
            radius = r(0.53, 0.81)
            width = r(0.65, 0.91)
            yaw = angle + r(-0.87, 0.87)
        else:
            angle = i * 2.4 + 1
            radius = r(0.69, 0.94)
            width = r(0.34, 0.62)
            yaw = angle + r(-1.75, 1.75)
        head = i in (2, 6, 10, 17)
        tile = 2 if head else rng.choice([0, 1, 3])
        height = (
            1.05
            if i == 6
            else r(0.87, 1.04)
            if head
            else r(0.79, 1.01) - 0.18 * radius**2
        )
        if i >= 20:
            height *= r(0.69, 1.0)
        root = radius * _axis(angle)
        # Common breeze, with the arch of the peripheral leaves turning out.
        bend = _axis(angle) * radius * r(0.16, 0.48) + _axis(0.45) * r(0.035, 0.118)
        twist = r(-0.39, 0.39)
        bottom = _section(root, yaw, width * 0.86, -0.10)
        mid = _section(root + bend * 0.27, yaw + twist * 0.43, width, 0.48 * height)
        top = _section(root + bend, yaw + twist, width * 1.07, height)
        yield tile, bottom, mid, top


def mesh(lod):
    """Split persistent grass sprays at the bend. Share roots and tips between LODs."""
    if lod not in (0, 1, 2):
        raise ValueError("Grass LOD must be 0, 1 or 2")
    pos, uv, indices = [], [], []
    for i, (tile, bottom, mid, top) in enumerate(_tillers()):
        if i == (30, 20, 12)[lod]:
            break
        # Roots stay inside the planting footprint. Soften thinning at distance
        # by broadening the surviving fans a little around their own centres.
        slices = [bottom, mid, top] if i < (30, 8, 0)[lod] else [bottom, top]
        for j, pair in enumerate(slices):
            if j:
                k = len(pos) - 2
                indices.extend([k, k + 2, k + 1, k + 1, k + 2, k + 3])
            z = pair[0, 2]
            fraction = (z + 0.1) / (top[0, 2] + 0.1)
            wide = pair + (pair - pair.mean(axis=0)) * (0, 0.052, 0.14)[lod]
            limit = 1.05 + 0.39 * fraction
            lengths = np.linalg.norm(wide[:, :2], axis=1)
            wide[:, :2] *= np.minimum(1, limit / lengths)[:, None]
            pos.extend(wide * 100)
            for edge in (0, 1):
                u = 1 - edge if i % 3 == 0 else edge
                v = 1 - fraction
                # Inset the sampler by two texels from each half-atlas edge.
                uv.append(
                    [
                        (tile % 2 + (2 + (tex.SIDE - 4) * u) / tex.SIDE) / 2,
                        (tile // 2 + (2 + (tex.SIDE - 4) * v) / tex.SIDE) / 2,
                    ]
                )
    return {
        "pos": np.round(pos, 5).tolist(),
        "uv": np.round(uv, 8).tolist(),
        "indices": indices,
    }


def glb(data, levels):
    """Adapt the authored maps to glTF's +Y tangent and G roughness conventions."""
    uv = np.asarray(data["uv"]).copy()
    uv[:, 1] = 1 - uv[:, 1]  # trimesh writes glTF with the opposite V direction.
    normal = levels["normal"][0]
    tangent = normal[:, :, :3].copy()
    tangent[:, :, 1] = 255 - tangent[:, :, 1]
    orm = np.zeros_like(tangent)
    orm[:, :, 0] = 255
    orm[:, :, 1] = normal[:, :, 3]
    mat = trimesh.visual.material.PBRMaterial(
        name="Miscanthus",
        baseColorTexture=Image.fromarray(levels["color"][0]),
        normalTexture=Image.fromarray(tangent),
        metallicRoughnessTexture=Image.fromarray(orm),
        metallicFactor=0,
        roughnessFactor=1,
        doubleSided=True,
        alphaMode="MASK",
        alphaCutoff=tex.CLIP,
    )
    model = trimesh.Trimesh(
        vertices=np.asarray(data["pos"])[:, [0, 2, 1]] / 100,
        faces=np.asarray(data["indices"]).reshape(-1, 3),
        visual=trimesh.visual.TextureVisuals(uv=uv, material=mat),
        process=False,
    )
    return model.export(file_type="glb", include_normals=True)


def prepare(output):
    """Stage privately so the downstream reader only sees a complete set."""
    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix="make-grass-") as temp:
        folder = Path(temp) / "assets"
        folder.mkdir()
        levels = tex.atlas()
        for name, chain in levels.items():
            Image.fromarray(chain[0]).save(folder / f"{name}.png")
            (folder / f"{name}.dds").write_bytes(tex.dds(chain, name))
        for lod in range(3):
            data = mesh(lod)
            (folder / f"grass-{lod}.json").write_text(
                json.dumps(data, separators=(",", ":")), encoding="ascii"
            )
            if lod == 0:
                (folder / "grass.glb").write_bytes(glb(data, levels))
        hashes = {f.name: sha(f) for f in sorted(folder.iterdir())}
        folder.rename(output)
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(json.dumps(prepare(parser.parse_args().output), indent=2))
