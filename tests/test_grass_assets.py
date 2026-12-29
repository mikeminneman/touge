"""Check the cutout after BC compression and after exchanging Y and Z for glTF."""

import json
import struct
from pathlib import Path

import numpy as np
import pytest
import trimesh
from PIL import Image


@pytest.fixture(scope="module")
def grass(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
        from integrations import grass_assets

        folder = tmp_path_factory.mktemp("grass") / "patch"
        manifest = grass_assets.prepare(folder)
        assert len(manifest) == 10
        yield grass_assets, folder


def test_grass_bounded_and_upright(grass):
    art, folder = grass
    for lod, count in enumerate((120, 56, 24)):
        mesh = json.loads((folder / f"grass-{lod}.json").read_text("ascii"))
        assert mesh == art.mesh(lod)
        xyz, uv = np.array(mesh["pos"]) / 100, np.array(mesh["uv"])
        faces = np.array(mesh["indices"]).reshape(-1, 3)
        assert len(faces) == len(np.unique(np.sort(faces), axis=0)) == count
        np.testing.assert_array_equal(np.unique(faces), np.arange(len(xyz)))
        assert np.isfinite(xyz).all() and ((uv > 0) & (uv < 1)).all()
        assert np.all(np.ptp((uv[faces] * 2).astype(int), axis=1) == 0)
        z = xyz[:, 2]
        radius = np.linalg.norm(xyz[:, :2], axis=1)
        assert radius.max() <= 1.45 and radius[z < 0].max() <= 1.12
        assert z.min() == -0.10 and z.max() == 1.05
        # Each tuft has its own connected bottom and top. Check that shortening
        # a far tuft cannot invert UVs or insert a degenerate or horizontal face.
        a, b, c = xyz[faces].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        assert np.all(np.linalg.norm(n[:, :2], axis=1) > 0.08)
        assert np.all(np.ptp(z[faces], axis=1) > 0.12)
        vv = uv[faces, 1]
        assert np.all(vv.argmin(axis=1) == z[faces].argmax(axis=1))
        assert np.all(vv.argmax(axis=1) == z[faces].argmin(axis=1))


def test_glb_material_and_axes(grass):
    art, folder = grass
    model = trimesh.load(folder / "grass.glb", process=False).to_mesh()
    material = model.visual.material
    assert (
        material.doubleSided
        and material.alphaMode == "MASK"
        and material.alphaCutoff == 0.10
    )
    mesh = art.mesh(0)
    np.testing.assert_allclose(
        model.vertices, np.array(mesh["pos"])[:, [0, 2, 1]] / 100, atol=1e-6
    )
    np.testing.assert_array_equal(model.faces.ravel(), mesh["indices"])
    uv = model.visual.uv.copy()
    uv[:, 1] = 1 - uv[:, 1]
    np.testing.assert_allclose(uv, mesh["uv"], atol=1e-6)
    np.testing.assert_array_equal(
        material.baseColorTexture, Image.open(folder / "color.png")
    )
    nra = np.array(Image.open(folder / "normal.png"))
    np.testing.assert_array_equal(
        np.asarray(material.normalTexture)[:, :, 1], 255 - nra[:, :, 1]
    )
    np.testing.assert_array_equal(
        np.asarray(material.metallicRoughnessTexture)[:, :, 1], nra[:, :, 3]
    )


def test_original_maps_have_leaf_bleed_and_directx_normals(grass):
    _, folder = grass
    rgba = np.array(Image.open(folder / "color.png"))
    assert rgba.shape == (1024, 1024, 4)
    assert np.all(rgba[:, :, :3] > 0)
    for tile in (
        rgba.reshape(2, 512, 2, 512, 4).transpose(0, 2, 1, 3, 4).reshape(4, 512, 512, 4)
    ):
        assert not tile[[0, -1], :, 3].any() and not tile[:, [0, -1], 3].any()
        assert 0.25 < (tile[:, :, 3] > 25).mean() < 0.48
        assert tile[384:, :, 1].mean() < tile[128:256, :, 1].mean()
    normal = np.array(Image.open(folder / "normal.png"))
    assert normal.shape == (512, 512, 4)
    lengths = np.linalg.norm(normal[:, :, :3] / 127.5 - 1, axis=2)
    np.testing.assert_allclose(lengths, 1, atol=0.007)
    assert normal[:, :, 3].min() >= 165 and normal[:, :, 3].max() < 240
    spec = np.asarray(Image.open(folder / "spec.png"))
    assert spec.shape == (512, 512, 3)
    assert np.ptp(spec, axis=2).max() == 0


@pytest.mark.parametrize(
    "name,size,fmt", [("color", 1024, 0), ("normal", 512, 77), ("spec", 512, 71)]
)
def test_complete_mip_chains_and_clip_coverage(grass, name, size, fmt):
    _, folder = grass
    data = (folder / f"{name}.dds").read_bytes()
    assert data[:4] == b"DDS "
    assert struct.unpack_from("<II", data, 12) == (size, size)
    assert struct.unpack_from("<I", data, 28)[0] == size.bit_length()
    assert data[84:88] == (b"DX10" if fmt else b"DXT5")
    if fmt:
        assert struct.unpack_from("<5I", data, 128) == (fmt, 3, 0, 1, 0)
    start = 148 if fmt else 128
    original = np.asarray(Image.open(folder / f"{name}.png"))
    image = np.asarray(Image.open(folder / f"{name}.dds"))
    assert np.abs(image[:, :, :3].astype(float) - original[:, :, :3]).mean() < 7
    if not fmt:
        np.testing.assert_array_equal(image[:, :, 3] > 25, original[:, :, 3] > 25)
        target = np.mean(original[:, :, 3] > 25)
    while size:
        n = ((size + 3) // 4) ** 2 * (8 if fmt == 71 else 16)
        if not fmt:
            pixels = Image.frombytes(
                "RGBA", (size, size), data[start : start + n], "bcn", 3
            )
            # One rounding decision per tile. At the final two levels,
            # the nearest representable count is rounded across the atlas.
            covered = np.count_nonzero(np.asarray(pixels)[:, :, 3] > 25)
            assert abs(covered - size**2 * target) <= (3 if size >= 4 else 0.5)
        start += n
        size //= 2
    assert start == len(data)


def _area(mesh, mask, angle):
    """Orthographic projected fill across a fixed 3.0 m by 1.1 m window."""
    x, y, z = np.asarray(mesh["pos"]).T / 100
    screen = np.array([x * np.cos(angle) + y * np.sin(angle) + 1.5, 1.1 - z]) * 60
    uv = np.asarray(mesh["uv"])
    filled = np.zeros((66, 180), bool)
    for face in np.asarray(mesh["indices"]).reshape(-1, 3):
        vertices = screen[:, face]
        left, top = np.maximum(0, vertices.min(axis=1).astype(int))
        right, bottom = np.minimum([180, 66], vertices.max(axis=1).astype(int) + 1)
        j, i = np.mgrid[top:bottom, left:right] + 0.5
        transform = np.linalg.inv(np.vstack([vertices, np.ones(3)]))
        bary = transform @ np.vstack([i.ravel(), j.ravel(), np.ones(i.size)])
        inside = np.all(bary >= 0, axis=0)
        u, v = (uv[face].T @ bary[:, inside] * len(mask)).astype(int)
        filled[j.ravel()[inside].astype(int), i.ravel()[inside].astype(int)] |= mask[
            v, u
        ]
    return filled.mean()


def test_twelve_views_retain_meadow_mass(grass):
    art, folder = grass
    mask = np.asarray(Image.open(folder / "color.dds"))[:, :, 3] > 25
    areas = [
        np.mean(
            [_area(art.mesh(lod), mask, angle) for angle in np.arange(12) * np.pi / 12]
        )
        for lod in range(3)
    ]
    assert 0.32 < areas[0] < 0.45
    assert areas[1] / areas[0] > 0.95
    assert areas[2] / areas[0] > 0.88


def test_bad_lod_and_truncated_chain_rejected(grass):
    art, folder = grass
    with pytest.raises(ValueError, match="LOD"):
        art.mesh(3)
    with pytest.raises(ValueError, match="mip"):
        art.tex.dds([np.zeros((4, 4, 4), dtype="u1")], "color")
    with pytest.raises(FileExistsError):
        art.prepare(folder)
