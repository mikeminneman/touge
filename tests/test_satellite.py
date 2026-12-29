"""Exercise the satellite pass with synthetic raster cells and no network."""

import json
import zlib
from pathlib import Path

import numpy as np
import pytest

from touge import satellite as sat


def test_prediction_resets_at_rows_and_honors_interleaved_rgb():
    data = np.array(
        [[[240, 0, 14], [13, 5, 40]], [[81, 112, 8], [70, 24, 253]]], dtype=np.uint8
    )
    delta = data.copy()
    delta[:, 1:] -= data[:, :-1]
    raw = zlib.compress(delta.tobytes())
    np.testing.assert_array_equal(sat._block(raw, 2, 3), data)
    with pytest.raises(ValueError, match="Invalid Sentinel tile"):
        sat._block(raw, 1, 3)


def tile(value, n=32):
    return np.full((2 * n, 2 * n, 3), value, np.uint8), np.full((n, n), 4, np.uint8)


def test_overlapping_tiles_are_balanced_on_corresponding_clear_pixels():
    a, b = tile(50), tile(60)
    a[1][:9] = 0
    b[1][-9:] = 0
    a[0][18:24, 12:18] = 255
    a[1][9:12, 6:9] = 8
    image, metrics = sat.compose([a, b])
    assert metrics["bias"] == [10, 10, 10]
    assert metrics["before"] == 10 and metrics["after"] == 0
    assert metrics["filled_cells"] == 0
    assert np.all(image == image[0, 0])


def test_sparse_bad_cells_reported_and_disconnected_area_rejected():
    a = tile(75)
    a[1][10, 10] = 3
    a[0][20:22, 20:22] = 0
    image, metrics = sat.compose([a])
    assert metrics["filled_cells"] == 1 and metrics["fill_max_m"] == 20
    assert np.all(image == image[0, 0])
    a[1][15, :] = 11
    with pytest.raises(ValueError, match="Too many"):
        sat.compose([a])
    a[1][0] = 0
    with pytest.raises(ValueError, match="Incomplete"):
        sat.compose([a])
    with pytest.raises(ValueError, match="overlap agreement"):
        sat.compose([tile(20), tile(80)])


def test_rejects_mixed_acquisition_and_stale_cache(tmp_path):
    data = json.loads(Path("routes/hakone.satellite.json").read_bytes())
    assert sat.load("no-photo", tmp_path) is None
    data["scenes"][0]["id"] = data["scenes"][0]["id"].replace("2023", "2024")
    with pytest.raises(ValueError, match="one Sentinel overpass"):
        sat.Satellite(data, tmp_path)
    item = data["scenes"][1]
    assert sat.url(item["id"], "TCI").endswith(
        "/54/S/UE/2023/5/" + item["id"] + "/TCI.tif"
    )
    with pytest.raises(ValueError, match="Invalid Sentinel asset"):
        sat.url("../bad", "SCL")
    name = (
        item["id"] + "_" + "_".join(map(str, [data["epsg"], *data["bounds"]])) + ".npz"
    )
    a, b = tile(60)
    np.savez(tmp_path / name, rgb=a, scl=b)
    with pytest.raises(ValueError, match="pixels changed"):
        sat.acquire(item, data["epsg"], data["bounds"], tmp_path)


def test_sampling_uses_north_up_pixel_centres_and_never_wraps():
    class Identity:
        def transform(self, x, y, errcheck):
            return x, y

    s = sat.Satellite.__new__(sat.Satellite)
    s.left, s.top = 100, 200
    s.transform = Identity()
    s.rgb = np.arange(12, dtype=np.uint8).reshape(2, 2, 3)
    np.testing.assert_array_equal(
        s(np.array([[105.0, 195.0], [115.0, 185.0]])), [[0, 1, 2], [9, 10, 11]]
    )
    with pytest.raises(ValueError, match="exceeds"):
        s(np.array([[121.0, 185.0]]))


def test_review_proposes_new_hash_but_build_requires_explicit_pin(
    tmp_path, monkeypatch
):
    source = json.loads(Path("routes/hakone.satellite.json").read_bytes())
    item = source["scenes"][0]
    item.pop("sha256")
    source.update(bounds=[300000, 3880000, 300640, 3880640], scenes=[item])
    rgb, scl = tile(80)
    scl[1, 2] = 7
    monkeypatch.setattr(sat, "_fetch", lambda *args: (rgb, scl))
    review = sat.inspect(source, tmp_path)
    assert review["unclassified_cells_by_scene"] == [1]
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError, match="pin Sentinel"):
        sat.Satellite(source, tmp_path)
    checked = review["candidate"]
    sat.Satellite(checked, tmp_path)
    entry = next(tmp_path.glob("*.npz"))
    np.savez(entry, rgb=rgb.reshape(32, 128, 3), scl=scl.reshape(16, 64))
    with pytest.raises(ValueError, match="grid dimensions"):
        sat.Satellite(checked, tmp_path)
    with pytest.raises(ValueError, match="UTM zone"):
        sat.inspect({**source, "epsg": 32653}, tmp_path)
    item["time"] = "2022-05-17T01:37:37Z"
    with pytest.raises(ValueError, match="acquisition time"):
        sat.inspect(source, tmp_path)


def test_full_footprint_blend_has_no_corner_gradient():
    a, b = tile(50), tile(60)
    b[0][:, :20] = 70
    result, _ = sat.compose([a, b])
    np.testing.assert_array_equal(result[0], result[-1])
