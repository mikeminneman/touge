"""Check the standalone pair in the packed frame and DDS row order."""

import json
import struct
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from touge import project


@pytest.fixture
def surface(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import brush_surface

    return brush_surface


@pytest.fixture
def patch():
    # Upright and tilted faces with a shared seam, well away from the origin.
    xyz = np.array([[0, 0, 0], [0.3, 0, 0], [0.1, 0, 0.7], [0, 0.5, 0.15]])
    xyz += [4310, -1530, 1018]
    rgb = np.vstack((np.eye(3), [1, 1, 0]))
    return xyz, rgb, np.array([[0, 1, 2], [0, 2, 3], [1, 3, 2]])


def test_opaque_surface_winding_coordinates_and_colour(surface, patch, tmp_path):
    xyz, rgb, faces = patch
    receipt = surface.export(tmp_path, *patch)
    assert surface.export(tmp_path / "again", *patch) == receipt
    assert receipt["collision"] is False
    assert receipt["source_triangles"] == 3 and receipt["triangles"] == 6
    assert receipt["vertices"] == 18 and receipt["palette_colours"] == 3
    for kind in ("glb", "dds"):
        file = tmp_path / receipt[kind]
        assert file.name == f"touge_brush.{kind}"
        assert file.stat().st_size == receipt[kind + "_bytes"]
        assert project.sha(file) == receipt[kind + "_sha256"]

    # Read the same packed float and index views as the pinned GLB reader.
    raw = (tmp_path / receipt["glb"]).read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + n])
    assert doc["nodes"] == [{"name": "brush", "mesh": 0}]
    (mesh,) = doc["meshes"]
    (prim,) = mesh["primitives"]
    assert doc["materials"][prim["material"]]["name"] == "brush"

    def packed(index, dtype, width):
        acc = doc["accessors"][index]
        view = doc["bufferViews"][acc["bufferView"]]
        offset = 28 + n + view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        return np.frombuffer(raw, dtype, acc["count"] * width, offset).reshape(
            -1, width
        )

    assert np.array_equal(packed(prim["indices"], "<u4", 1).ravel(), np.arange(18))
    points = packed(prim["attributes"]["POSITION"], "<f4", 3).reshape(-1, 3, 3)
    ir = (xyz[:, [0, 2, 1]] * [1, 1, -1]).astype("<f4")
    np.testing.assert_array_equal(points[:3], ir[faces])
    np.testing.assert_array_equal(points[3:], points[:3, ::-1])
    uv = packed(prim["attributes"]["TEXCOORD_0"], "<f4", 2)
    np.testing.assert_array_equal(uv, uv[::3].repeat(3, axis=0))
    assert ((uv > 0) & (uv < 1)).all()
    dds = tmp_path / receipt["dds"]
    header = dds.read_bytes()[:128]
    assert header[84:88] == b"DXT1"
    assert struct.unpack_from("<I", header, 28)[0] == receipt["mips"] == 5
    with Image.open(dds) as image:
        assert image.size == (16, 16)
        x, y = (uv[::3] * image.width).astype(int).T
        rgba = np.asarray(image)[y, x]
    assert (rgba[:, 3] == 255).all()
    expected = np.tile(np.rint(255 * rgb[faces].mean(axis=1)), (2, 1))
    assert np.abs(rgba[:, :3] - expected).max() == receipt["max_error_rgb8"] <= 5


def test_budget_includes_backs(surface, tmp_path):
    rng = np.random.default_rng(3)
    xyz = rng.random((22503, 3))
    rgb = rng.random(xyz.shape)
    faces = np.arange(len(xyz)).reshape(-1, 3)
    with pytest.raises(ValueError, match="budget"):
        surface.export(tmp_path, xyz, rgb, faces)
    assert not any(tmp_path.iterdir())
    info = surface.export(tmp_path, xyz, rgb, faces[:-1])
    assert info["triangles"] == 15000 and info["vertices"] == 45000


@pytest.mark.parametrize(
    "error", ["position", "rgb", "negative", "high", "float", "thin"]
)
def test_reject_bad_geometry_or_colour(surface, patch, tmp_path, error):
    xyz, rgb, faces = patch
    if error == "position":
        xyz[0, 0] = np.nan
    elif error == "rgb":
        rgb[-1] = [1.1, 0, 0]
    elif error == "negative":
        faces[0, 0] = -1
    elif error == "high":
        faces[0, 1] = len(xyz)
    elif error == "float":
        faces = faces.astype(float)
    else:
        xyz[1] = xyz[0] + [1e-6, 0, 0]  # Collapses after float32 conversion.
    with pytest.raises(ValueError):
        surface.export(tmp_path, xyz, rgb, faces)
    assert not any(tmp_path.iterdir())


@pytest.mark.parametrize("ext", [".dds", ".glb"])
def test_preserve_existing_output(surface, patch, tmp_path, ext):
    existing = tmp_path / ("touge_brush" + ext)
    existing.write_bytes(b"previous")
    with pytest.raises(ValueError, match="exists"):
        surface.export(tmp_path, *patch)
    assert (
        list(tmp_path.iterdir()) == [existing] and existing.read_bytes() == b"previous"
    )


def test_reject_truncated_mips_before_publication(
    surface, patch, tmp_path, monkeypatch
):
    encode = surface._dds
    monkeypatch.setattr(surface, "_dds", lambda texture: encode(texture)[:-8])
    with pytest.raises(ValueError, match="Truncated"):
        surface.export(tmp_path, *patch)
    assert not any(tmp_path.iterdir())
