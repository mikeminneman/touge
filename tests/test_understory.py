"""The colour pass is local, registered, deterministic and canopy-dependent."""

import numpy as np
import pytest
import shapely as sh

from touge import understory, visual_relief


def case():
    origin = np.array([42100.0, -82000.0])
    h = np.full((160, 160), 12.0)
    mask = np.ones_like(h, dtype=bool)
    return {
        "rgb": np.full((256, 256, 3), [91, 98, 75], dtype=np.uint8),
        "origin": origin,
        "relief": {
            "center_en_m": [0, 0],
            "core_span_m": 400,
            "band": 0.125,
            "north_m": 400,
            "west_m": 400,
        },
        "rim": np.array([[-60, 0], [60, 0], [60, -70], [-60, -70]], float),
        "lake": None,
        "box": [42036, -82064, 42164, -81936],
        "grid": (origin - 80, h, np.zeros_like(h), h, mask),
    }


def pixel(data, x, y):
    uv = visual_relief.uv(np.array([[x, y]], float), data["relief"])
    return tuple(np.floor(uv[0, ::-1] * len(data["rgb"])).astype(int))


def test_local_understory_and_feather():
    data = case()
    source = data["rgb"].copy()
    rgb, stats = understory.shade(**data)
    again, meta = understory.shade(**data)
    assert meta == stats and np.array_equal(rgb, again)
    assert np.array_equal(source, data["rgb"])
    assert rgb.dtype == np.uint8 and np.all(rgb <= source)
    assert stats["changed_texels"] == np.count_nonzero((rgb != source).any(axis=2))
    assert 0 < stats["max_distance_m"] < 38
    assert np.array_equal(rgb[pixel(data, 0, 5)], [64, 73, 39])
    assert 64 < rgb[pixel(data, 0, 27)][0] < 91
    for x, y in [(0, 50), (70, 0), (64, 64), (-80, 20), (0, 120)]:
        assert np.array_equal(rgb[pixel(data, x, y)], [91, 98, 75])


def test_protect_water_and_observed_hole():
    data = case()
    data["lake"] = sh.box(8, 0, 28, 10)
    data["grid"][-1][40:70, 70:100] = False
    out, _ = understory.shade(**data)
    for x in (-25, 18):
        pos = pixel(data, x, 5)
        assert np.array_equal(data["rgb"][pos], out[pos])
    assert out[pixel(data, 42, 5)][0] < 91


@pytest.mark.parametrize("kind", ["missing", "short", "unregistered", "distant"])
def test_unsupported_transition_is_not_faked(kind):
    data = case()
    if kind == "missing":
        data["grid"][-1][:] = False
    elif kind == "short":
        data["grid"][-2][:] = 3.9
    elif kind == "unregistered":
        data["origin"] += 1000
    else:
        data["rim"] += 900
    with pytest.raises(ValueError, match="supported|beyond"):
        understory.shade(**data)


@pytest.mark.parametrize(
    ("key", "invalid"),
    [
        ("rim", [[0, 1], [0, 2]]),
        ("box", [0, 0, -1, 1]),
        ("origin", [np.nan, 0]),
        ("rgb", np.zeros((64, 64, 3))),
        ("rgb", np.zeros((64, 80, 3), np.uint8)),
    ],
)
def test_incomplete_registration_rejected(key, invalid):
    data = case()
    data[key] = invalid
    with pytest.raises(ValueError):
        understory.shade(**data)
