"""Two intersecting Hakone bamboo cards for a standalone masked glTF trial."""

import argparse
import json
from io import BytesIO
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image
from scipy.ndimage import distance_transform_edt

from touge.acr import _require
from touge.project import sha

ATLAS = "ba2dc933365515a2d4f21830486aa92daa17d752050fe9056bb145c54010e8f7"
CUTOFF = 0.40
NAME = "bamboo_cards"


def straight(rgba):
    """Unpremultiply in the source code space. Bleed colour within each tile."""
    _require(
        rgba.shape == (512, 2048, 4)
        and rgba.dtype == np.uint8
        and (rgba[..., :3] <= rgba[..., 3:]).all(),
        "Expected a premultiplied 2048 x 512 RGBA atlas",
    )
    result = rgba.copy()
    for tile in np.hsplit(result, 4):
        alpha = tile[..., 3:]
        rgb = tile[..., :3]
        rgb[:] = np.rint(rgb.astype(float) * 255 / np.maximum(alpha, 1))
        # Filtered samples at a transparent edge should retain the leaf hue.
        hidden = alpha[..., 0] == 0
        _require(not hidden.all(), "Empty bamboo tile")
        near = distance_transform_edt(
            hidden, return_distances=False, return_indices=True
        )
        rgb[hidden] = rgb[tuple(near[:, hidden])]
    return result


def geometry(far):
    # Normalised horizontal position and height. The clipped corners stay
    # outside the mask in both views. The far version uses whole rectangles.
    corners = [(0, 0), (1, 0)]
    corners += [(1, 1), (0, 1)] if far else [(1, 0.70), (0.70, 1), (0.40, 1), (0, 0.60)]
    s, h = np.asarray(corners).T
    axis, up = (s - 0.5) * 2.88, h * 1.72
    zero = np.zeros_like(axis)
    # ENU -> glTF east, up, south. Tile horizontals are east and south.
    xyz = np.vstack((np.c_[axis, up, zero], np.c_[zero, up, axis]))
    # Sample texel centres including the bottom row. V=0 is the PNG top.
    uv = np.vstack(
        [
            np.c_[(tile * 512 + 0.5 + s * 511) / 2048, (0.5 + (1 - h) * 511) / 512]
            for tile in (0, 2)
        ]
    )
    plane = np.array([(0, i + 1, i) for i in range(1, len(s) - 1)])
    return xyz, uv, np.vstack((plane, plane + len(s)))


def model(pixels, far=False):
    xyz, uv, faces = geometry(far)
    material = trimesh.visual.material.PBRMaterial(
        name=NAME,
        baseColorTexture=Image.fromarray(pixels),
        metallicFactor=0.0,
        roughnessFactor=0.91,
        doubleSided=True,
        alphaMode="MASK",
        alphaCutoff=CUTOFF,
    )
    mesh = trimesh.Trimesh(
        vertices=xyz,
        faces=faces,
        process=False,
        visual=trimesh.visual.TextureVisuals(
            uv=uv * [1, -1] + [0, 1], material=material
        ),
    )
    scene = trimesh.Scene()
    scene.add_geometry(mesh, geom_name=NAME, node_name=NAME)

    def clamp(doc):
        doc["samplers"] = [{"wrapS": 33071, "wrapT": 33071}]
        doc["textures"][0]["sampler"] = 0

    binary = trimesh.exchange.gltf.export_glb(
        scene, include_normals=True, tree_postprocessor=clamp
    )
    saved = trimesh.load_scene(
        BytesIO(binary), file_type="glb", process=False
    ).geometry[NAME]
    mat = saved.visual.material
    _require(
        np.array_equal(saved.faces, faces)
        and np.allclose(saved.vertices, xyz)
        and np.allclose(saved.visual.uv * [1, -1] + [0, 1], uv, atol=1e-7)
        and mat.name == NAME
        and mat.alphaMode == "MASK"
        and mat.doubleSided
        and mat.alphaCutoff == CUTOFF
        and np.array_equal(mat.baseColorTexture, pixels),
        "Masked bamboo readback failed",
    )
    return binary


def export(source: Path, output: Path, *, far=False):
    _require(sha(source) == ATLAS, "Expected the original bamboo cards")
    info = output.with_suffix(".json")
    _require(
        output.suffix == ".glb" and not output.exists() and not info.exists(),
        "Expected fresh GLB and receipt paths",
    )
    with Image.open(source) as image:
        pixels = straight(np.asarray(image))
    binary = model(pixels, far)
    xyz, _, faces = geometry(far)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        stream.write(binary)
    report = {
        "glb": output.name,
        "glb_sha256": sha(output),
        "glb_bytes": len(binary),
        "source_sha256": ATLAS,
        "vertices": len(xyz),
        "triangles": len(faces),
        "collision": False,
        "frame": "east, up, south in m, root at ground centre",
        "width_m": 2.88,
        "height_m": 1.72,
        "tiles": [0, 2],
        "material": {
            "name": NAME,
            "alphaMode": "MASK",
            "alphaCutoff": CUTOFF,
            "doubleSided": True,
            "texture": "2048 x 512 sRGB PNG with straight alpha",
        },
    }
    with info.open("x", encoding="utf8") as stream:
        json.dump(report, stream, indent=2)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--far", action="store_true")
    args = parser.parse_args()
    print(json.dumps(export(args.source, args.output, far=args.far)))
