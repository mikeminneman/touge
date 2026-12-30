"""Original crossed cards, decoded in the stored glTF coordinate system."""

import json
import struct
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from PIL import Image


@pytest.fixture
def cards(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import brush_masked

    return brush_masked


def test_straight_alpha_and_edge_bleed_stay_inside_tiles(cards):
    rgba = np.zeros((512, 2048, 4), dtype="u1")
    rgba[511, ::512] = [30, 50, 10, 85]
    rgba[511, 512] = [4, 90, 8, 255]
    out = cards.straight(rgba)
    assert out[511, 0].tolist() == [90, 150, 30, 85]
    assert out[511, 511].tolist() == [90, 150, 30, 0]
    assert out[511, 512].tolist() == [4, 90, 8, 255]
    assert np.array_equal(out[..., 3], rgba[..., 3])
    rgba[0, 0] = [128, 0, 0, 127]
    with pytest.raises(ValueError, match="premultiplied"):
        cards.straight(rgba)


@pytest.mark.parametrize("far,n", [(True, 4), (False, 6)])
def test_masked_planes_and_texel_centres(cards, far, n):
    pixels = np.zeros((512, 2048, 4), dtype="u1")
    pixels[-1, 255:257] = [7, 70, 28, 230]
    data = cards.model(pixels, far)
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + size])
    raw = memoryview(data)[28 + size :]

    def view(i):
        b = doc["bufferViews"][i]
        start = b.get("byteOffset", 0)
        return raw[start : start + b["byteLength"]]

    def values(index):
        acc = doc["accessors"][index]
        dtype = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[acc["componentType"]]
        return np.frombuffer(view(acc["bufferView"]), dtype).reshape(acc["count"], -1)

    (prim,) = doc["meshes"][0]["primitives"]
    mat = doc["materials"][prim["material"]]
    assert (
        mat["doubleSided"] and mat["alphaMode"] == "MASK" and mat["alphaCutoff"] == 0.4
    )
    tex = doc["textures"][mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
    assert doc["samplers"][tex["sampler"]] == {"wrapS": 33071, "wrapT": 33071}
    with Image.open(BytesIO(view(doc["images"][tex["source"]]["bufferView"]))) as im:
        assert np.array_equal(im, pixels)
    xyz = values(prim["attributes"]["POSITION"])
    uv = values(prim["attributes"]["TEXCOORD_0"])
    tri = values(prim["indices"]).reshape(-1, 3)
    assert len(xyz) == 2 * n and len(tri) == 2 * (n - 2)
    for k, axis in enumerate((0, 2)):
        points = xyz[k * n : (k + 1) * n]
        texels = uv[k * n : (k + 1) * n] * [2048, 512]
        assert (points[:, 2 - axis] == 0).all()
        np.testing.assert_allclose(points[:2, axis], [-1.44, 1.44])
        assert points[:, 1].max() == pytest.approx(1.72)
        np.testing.assert_allclose(texels[:2].mean(0), [256 + 1024 * k, 511.5])
        np.testing.assert_allclose(texels[:, 1].min(), 0.5)
        assert (tri[k * (n - 2) : (k + 1) * (n - 2)] // n == k).all()
    a, b, c = xyz[tri].transpose(1, 0, 2)
    cross = np.cross(b - a, c - a)
    assert (cross[: n - 2, 2] < 0).all() and (cross[n - 2 :, 0] > 0).all()


def test_reject_changed_or_unrelated_atlas(cards, tmp_path):
    path = tmp_path / "cards.png"
    path.write_bytes(b"other")
    with pytest.raises(ValueError, match="original"):
        cards.export(path, tmp_path / "stand.glb")
    assert list(tmp_path.iterdir()) == [path]
