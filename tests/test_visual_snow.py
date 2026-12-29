"""Synthetic 10 m TCI/reflectance and 20 m classification. No network or route data."""

import hashlib
import zlib

import numpy as np
import pytest

from touge import satellite
from touge import visual_snow as snow


def digest(dn):
    return hashlib.sha256(dn.tobytes()).hexdigest()


@pytest.fixture
def source(monkeypatch):
    classes = np.full((16, 18), 5, "u1")
    classes[4:12, 4:14] = 11
    classes[7:9, 7:9] = 7
    y, x = np.indices((32, 36))
    red = (1300 + 300 * x + y).astype("<u2")
    red[15, 21] = 1700
    rgb = np.repeat(np.minimum(1 + (red - 1000) // 10, 255)[:, :, None], 3, 2).astype(
        "u1"
    )
    dn = red[4:28, 4:32].copy()
    scene = {
        "id": "S2A_T54STE_20230517T013459_L2A",
        "epsg": 32654,
        "time": "2023-05-17T01:37:27.351000Z",
        "bounds": [100, 200, 460, 520],
        "sha256": satellite._digest(rgb, classes),
    }
    band = {
        **scene,
        "band": "B04",
        "bounds": [140, 240, 420, 480],
        "origin_en_m": [100, 520],
        "scale": 0.0001,
        "offset": -0.1,
        "pixel_m": 10,
        "sha256": digest(dn),
    }
    monkeypatch.setattr(snow, "_window", lambda *_: dn)
    return rgb, classes, scene, band, dn


def test_repeatable_and_confined_to_bright_interior(source, tmp_path, monkeypatch):
    rgb, classes, scene, band, _ = source
    result, stats = snow.recover(rgb, classes, scene, band, tmp_path)
    monkeypatch.setattr(snow, "_window", lambda *_: pytest.fail("Expected cache hit"))
    again, metrics = snow.recover(rgb, classes, scene, band, tmp_path)
    assert np.array_equal(result, again) and metrics == stats
    assert satellite._digest(rgb, classes) == scene["sha256"]
    keep = (classes != 11).repeat(2, 0).repeat(2, 1)
    assert np.array_equal(result[keep], rgb[keep])
    assert np.array_equal(result[8], rgb[8])  # first pixel inside the snowline
    assert np.array_equal(result[15, 21], rgb[15, 21])  # dark rock inside SCL 11
    assert np.all(result <= rgb)
    assert np.all(rgb[16, 21:25, 0] == 255)
    assert np.all(np.diff(result[16, 21:25, 0].astype(int)) > 0)
    assert 0 < stats["changed_pixels"] < stats["snow_pixels"] == int((~keep).sum())
    assert stats["white_pixels"] == int((~keep & (rgb == 255).all(2)).sum())


def test_stale_scene_and_band_pins_and_shifted_cache(source, tmp_path):
    rgb, classes, scene, band, dn = source
    snow.recover(rgb, classes, scene, band, tmp_path)
    with pytest.raises(ValueError, match="Unregistered TCI"):
        snow.recover(np.roll(rgb, 1, 0), classes, scene, band, tmp_path)
    with pytest.raises(ValueError, match="changed B04"):
        snow.recover(rgb, classes, scene, {**band, "sha256": "0" * 64}, tmp_path)
    with pytest.raises(ValueError, match="registration"):
        snow.recover(rgb, classes, scene, {**band, "origin_en_m": [80, 520]}, tmp_path)
    path = next(tmp_path.glob("*.npz"))
    wrong = np.roll(dn, 1, 1)
    np.savez(path, dn=wrong, origin_en_m=band["origin_en_m"], bounds=band["bounds"])
    with pytest.raises(ValueError, match="changed B04"):
        snow.recover(rgb, classes, scene, band, tmp_path)
    # Even a new hash cannot make a one-pixel shift agree with the TCI landmarks.
    with pytest.raises(ValueError, match="TCI red"):
        snow.recover(rgb, classes, scene, {**band, "sha256": digest(wrong)}, tmp_path)


@pytest.mark.parametrize(
    "bad",
    [
        {"id": "S2A_T54SUE_20230517T013459_L2A"},
        {"time": "2023-05-17T01:37:26Z"},
        {"band": "B08"},
        {"pixel_m": 20},
        {"offset": 0},
        {"scale": 0.001},
        {"bounds": [150, 240, 430, 480]},
        {"bounds": [220, 240, 420, 480]},
        {"origin_en_m": [90, 520]},
    ],
)
def test_invalid_grid_or_mixed_sources_stop_before_io(
    source, tmp_path, monkeypatch, bad
):
    rgb, classes, scene, band, _ = source
    monkeypatch.setattr(snow, "_window", lambda *_: pytest.fail("Unexpected fetch"))
    with pytest.raises(ValueError):
        snow.recover(rgb, classes, scene, {**band, **bad}, tmp_path)
    assert not list(tmp_path.iterdir())


def test_transfer_is_monotonic_in_a_clipped_snow_field():
    rho = np.broadcast_to(np.linspace(0, 1.2, 121), (12, 121))
    expected = np.clip(1 + 1000 * rho, 1, 255)
    rgb = np.repeat(np.rint(expected).astype("u1")[:, :, None], 3, 2)
    result = snow._transfer(rgb, np.ones(rho.shape, bool), rho, expected)
    middle = result[6, 4:-4, 0].astype(int)
    assert np.all(np.diff(middle) >= 0)
    assert len(np.unique(middle[26:])) > 64
    assert 245 <= middle.max() < 255


def test_north_up_window_and_16_bit_prediction(monkeypatch):
    band = {
        "id": "S2A_T54STE_20230517T013459_L2A",
        "epsg": 32654,
        "origin_en_m": [100, 520],
        "bounds": [140, 480, 180, 500],
        "offset": -0.1,
        "scale": 0.0001,
    }
    expected = np.array([[7000, 1424, 12000, 1100], [6502, 7025, 1444, 5555]], "<u2")
    tile = np.zeros((1024, 1024), "<u2")
    tile[2:4, 4:8] = expected
    tile[:, 1:] -= tile[:, :-1]
    payload = zlib.compress(tile.tobytes())

    class Tags(dict):
        next = 8

        def load(self, buf):
            self.update(
                {
                    34735: (1, 1, 0, 2, 3072, 0, 1, 32654, 1025, 0, 1, 1),
                    42112: '<m><i role="scale">.0001</i><i role="offset">-.1</i></m>',
                    33550: (10, 10, 0),
                    33922: (0, 0, 0, 100, 520, 0),
                    256: 10980,
                    257: 10980,
                    258: (16,),
                    339: (1,),
                    277: 1,
                    284: 1,
                    259: 8,
                    317: 2,
                    42113: "0",
                    322: 1024,
                    323: 1024,
                    324: [50000],
                    325: [len(payload)],
                }
            )

    def part(session, href, start, size):
        assert href.endswith("/S2A_T54STE_20230517T013459_L2A/B04.tif")
        if start == 0:
            return b"II*\0" + bytes(size - 4)
        assert (start, size) == (50000, len(payload))
        return payload

    monkeypatch.setattr(snow, "ImageFileDirectory_v2", lambda header: Tags())
    monkeypatch.setattr(satellite, "_part", part)
    np.testing.assert_array_equal(snow._window(None, band), expected)
    with pytest.raises(ValueError, match="registration"):
        snow._window(None, {**band, "origin_en_m": [80, 520]})
    with pytest.raises(ValueError, match="Invalid B04 block"):
        snow._block(payload[:-1], 1024)
