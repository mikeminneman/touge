"""Prepare original Minami bamboo for the private opaque material trial.

Run python -m integrations.bamboo_material THICKET2 NEW_INPUTS ACRMapGenerator.
Two verified GLBs supply the shape and colour registration. No game files are
read. The companion lab consumes the two UE mesh files and the BC1 lookup.
"""

import argparse
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from integrations.brush_thicket import assets, stand
from touge.acr import _require
from touge.project import sha

LAYER = "touge_bamboo"
SIDE = 256
ENCODER = "69fffb51c83274a45ecdef9e9027b679467f101360045db6204afa76ea87b4eb"
TEXTURE = "f6d4e8ac3130c3380b3aa7073e61cafc3cd69668b7002a0ee17d0aa7f6bc6984"
SOURCES = {
    "mesh": "94be6a4c388c8cd3055d391a69bf0964874bef124de1881e8dae46039b0870d3",
    "reduced": "4279fbc1b68446ec002067e347be2e39928ddb706fcb0856bbd3eb43da516886",
}
# Leaf, culm and straw chromaticities in the authored sRGB palette. Repeat
# green in the last quarter so a coarser mip tends towards the foliage.
RAMPS = np.array(
    [
        [0.316, 0.44, 0.203],
        [0.28, 0.31, 0.13],
        [0.51, 0.474, 0.225],
        [0.316, 0.44, 0.203],
    ]
)


def coordinates(rgb, faces):
    """The U axis encodes intensity, with one V band per pigment per face."""
    _require(
        np.isfinite(rgb).all() and (rgb[:, 1] > 0).all(),
        "Invalid bamboo colour",
    )
    ratio = rgb[:, 0] / rgb[:, 1]
    band = np.select([ratio < 0.8, ratio < 0.99], [0, 1], 2)
    _require(
        np.allclose(rgb, RAMPS[band] * rgb[:, 1, None] / RAMPS[band, 1, None])
        and (np.ptp(band[faces], axis=1) == 0).all(),
        "Unrecognised or mixed pigment within a bamboo face",
    )
    uv = np.column_stack((0.05 + rgb[:, 1], 0.125 + band * 0.25))
    _require(uv.min() > 0 and uv.max() < 1, "Bamboo colour would wrap the lookup")
    return uv


def mesh(source, name, lod):
    xyz, rgb, faces = stand(lod)
    path = source / f"thicket-{name}.glb"
    # Regenerate before quantization to retain the original vertex pigment.
    _require(
        sha(path) == SOURCES[name]
        and path.read_bytes() == assets.glb("bamboo", xyz, rgb, faces),
        f"Wrong or changed thicket-{name}.glb",
    )
    # Local metres ENU -> UE centimetres east, south, up. Reflection and
    # UE negative-cross winding cancel. Duplicate the opposite faces so each
    # side can carry its own outward normals with the opaque master.
    pos = (xyz.astype(np.float32) * [100, -100, 100]).astype(np.float32)
    uv = coordinates(rgb, faces)
    return {
        "pos": np.vstack([pos, pos]).tolist(),
        "uv": np.vstack([uv, uv]).tolist(),
        "indices": np.vstack([faces, faces[:, ::-1] + len(xyz)]).ravel().tolist(),
    }


def pigment():
    """256 square sRGB ramp. Compensate the expected 1.5 linear gain of M_Simple."""
    g = np.maximum((np.arange(SIDE) + 0.5) / SIDE - 0.05, 0)
    table = (RAMPS / RAMPS[:, 1, None])[:, None, :] * g[None, :, None]
    linear = (
        np.where(table <= 0.04045, table / 12.92, ((table + 0.055) / 1.055) ** 2.4)
        / 1.5
    )
    rgb = np.where(
        linear <= 0.0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - 0.055
    )
    return np.rint(np.repeat(rgb, SIDE // 4, axis=0) * 255).astype("u1")


def encoder(generator):
    # Only this stand-alone, numpy-only module is needed from the pinned tool.
    path = generator / "src/acr_map_generator/export/dds.py"
    _require(path.is_file() and sha(path) == ENCODER, "Expected pinned BC1 writer")
    spec = importlib.util.spec_from_file_location("bamboo_dds", path)
    dds = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dds)
    return dds


def prepare(source: Path, output: Path, generator: Path):
    """Publish all three files together in a new local input directory."""
    _require(not output.exists(), "Choose a fresh bamboo input directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix="bamboo-") as scratch:
        stage = Path(scratch) / "inputs"
        stage.mkdir()
        for lod, name in enumerate(SOURCES):
            assets.dump(stage / f"thicket-{name}.json", mesh(source, name, lod))
        target = stage / f"{LAYER}.dds"
        encoder(generator).write_bc1_dds(target, pigment())
        _require(sha(target) == TEXTURE, "Unexpected bamboo lookup or mip chain")
        hashes = {f.name: sha(f) for f in sorted(stage.iterdir())}
        stage.rename(output)
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "output", "generator"):
        parser.add_argument(key, type=Path)
    print(json.dumps(prepare(**vars(parser.parse_args())), indent=2))
