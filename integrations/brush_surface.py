"""Standalone opaque brush study. No stage, collision or builder writes."""

import os
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import trimesh
from PIL import Image

from integrations import grove_builder
from touge import acr, project
from touge.acr import _require

MAX_TRIANGLES = 15_000
LAYER = "touge_brush"


def _palette(means):
    """Quantise the sRGB face means once. One solid 8 x 8 BC1 tile per colour."""
    codes = np.rint(means * [31, 63, 31]).astype(np.uint8)
    colours, index = np.unique(codes, axis=0, return_inverse=True)
    # Expand the RGB565 endpoints as a BC1 sampler does.
    pixels = ((colours << [3, 2, 3]) | (colours >> [2, 4, 2])).astype("u1")
    side = 1 << (((len(colours) - 1).bit_length() + 1) // 2)
    grid = np.resize(pixels, (side, side, 3))
    texture = Image.fromarray(grid).resize(
        (8 * side, 8 * side), Image.Resampling.NEAREST
    )
    uv = (np.column_stack((index % side, index // side)) + 0.5) / side
    return texture, uv, len(colours)


def _dds(image):
    """Legacy DXT1 with every mip inline, as for the grove's sRGB texture."""
    size = image.width
    levels = []
    while True:
        levels.append(image.tobytes("bcn", 1))
        if image.width == 1:
            break
        image = image.reduce(2)
    # DDSD_LINEARSIZE | DDSD_MIPMAPCOUNT and DDSCAPS_TEXTURE | COMPLEX | MIPMAP.
    header = struct.pack(
        "<4s7I44xII4s20xI16x",
        b"DDS ",
        124,
        0xA1007,
        size,
        size,
        len(levels[0]),
        0,
        len(levels),
        32,
        4,
        b"DXT1",
        0x401008,
    )
    return header + b"".join(levels)


def _glb(vertices, uv):
    # Trimesh flips V on glTF export. Store row zero at the top of the DDS.
    visual = trimesh.visual.TextureVisuals(
        uv=uv * [1, -1] + [0, 1],
        material=trimesh.visual.material.PBRMaterial(
            name="brush", metallicFactor=0.0, roughnessFactor=1.0, doubleSided=False
        ),
    )
    mesh = trimesh.Trimesh(
        vertices=vertices,
        faces=np.arange(len(vertices)).reshape(-1, 3),
        visual=visual,
        process=False,
    )
    scene = trimesh.Scene()
    scene.add_geometry(mesh, geom_name="brush", node_name="brush")
    return trimesh.exchange.gltf.export_glb(scene, include_normals=False)


def _readback(glb, dds, vertices, uv, means, size):
    scene = trimesh.load_scene(glb, process=False)
    _require(list(scene.geometry) == ["brush"], "Expected a single brush mesh")
    mesh = scene.geometry["brush"]
    _require(
        np.array_equal(mesh.vertices, vertices)
        and np.array_equal(mesh.faces.ravel(), np.arange(len(vertices)))
        and mesh.visual.material.name == "brush"
        and np.array_equal(mesh.visual.uv * [1, -1] + [0, 1], uv),
        "Brush positions, winding, palette or material changed",
    )
    grove_builder._texture(dds)
    with Image.open(dds) as image:
        _require(image.size == (size, size), "Wrong brush texture size")
        rgba = np.asarray(image.convert("RGBA"))
    x, y = (uv[::3] * size).astype(int).T
    samples = rgba[y, x]
    error = np.abs(samples[:, :3] - np.rint(np.tile(means, (2, 1)) * 255))
    _require(
        (samples[:, 3] == 255).all() and error.max() <= 5,
        "Unexpected brush opacity or palette error",
    )
    return int(error.max())


def export(folder: Path, xyz, rgb, triangles) -> dict:
    """Bake single-sided triangles into a two-sided, flat-colour GLB and BC1 pair.

    Input is local east, local north and absolute survey elevation in metres.
    Colours are sRGB vertex values in [0, 1]. Both output paths are folder-relative.
    """
    xyz, rgb, faces = map(np.asarray, (xyz, rgb, triangles))
    _require(
        xyz.ndim == 2
        and xyz.shape[1] == 3
        and xyz.dtype.kind in "fiu"
        and np.isfinite(xyz).all(),
        "Expected finite ENU positions",
    )
    _require(
        rgb.shape == xyz.shape
        and rgb.dtype.kind in "fiu"
        and ((rgb >= 0) & (rgb <= 1)).all(),
        "Expected one sRGB triple per vertex in [0, 1]",
    )
    _require(
        faces.ndim == 2
        and faces.shape[1] == 3
        and faces.dtype.kind in "iu"
        and len(faces)
        and faces.min() >= 0
        and faces.max() < len(xyz),
        "Expected valid brush triangle indices",
    )
    _require(2 * len(faces) <= MAX_TRIANGLES, "Over two-sided brush triangle budget")
    # Test the stored float32 positions. A thin blade can collapse at stage scale.
    with np.errstate(over="ignore"):
        ir = acr._ir(xyz.astype(float), 0).astype("<f4")
    _require(np.isfinite(ir).all(), "Invalid float32 brush positions")
    front = ir[faces]
    a, b, c = front.astype(float).transpose(1, 0, 2)
    _require(np.any(np.cross(b - a, c - a), axis=1).all(), "Degenerate brush face")
    # Isolate each side so accumulating normals never cancels opposing faces.
    vertices = np.concatenate((front, front[:, ::-1])).reshape(-1, 3)
    means = rgb[faces].mean(axis=1, dtype=float)
    texture, centres, count = _palette(means)
    uv = np.tile(centres.repeat(3, axis=0), (2, 1))

    folder.mkdir(parents=True, exist_ok=True)
    glb, dds = (folder / (LAYER + ext) for ext in (".glb", ".dds"))
    _require(not any(os.path.lexists(p) for p in (glb, dds)), "Brush output exists")
    with TemporaryDirectory(dir=folder) as temp:
        model, palette = (Path(temp) / p.name for p in (glb, dds))
        model.write_bytes(_glb(vertices, uv))
        palette.write_bytes(_dds(texture))
        error = _readback(model, palette, vertices, uv, means, texture.width)
        os.link(model, glb)
        try:
            os.link(palette, dds)
        except OSError:
            if glb.exists() and glb.samefile(model):
                glb.unlink()
            raise
    return {
        "glb": glb.name,
        "dds": dds.name,
        "glb_sha256": project.sha(glb),
        "dds_sha256": project.sha(dds),
        "glb_bytes": glb.stat().st_size,
        "dds_bytes": dds.stat().st_size,
        "collision": False,
        "source_triangles": len(faces),
        "triangles": 2 * len(faces),
        "vertices": len(vertices),
        "palette_colours": count,
        "texture_size": texture.width,
        "mips": texture.width.bit_length(),
        "max_error_rgb8": error,
    }
