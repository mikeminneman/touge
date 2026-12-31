"""Seams, source controls and negative checks for roadside field colour."""

import numpy as np
import pytest

from integrations import growth_inset as inset
from integrations import growth_surface_tone as color


def test_adjacent_tones_use_the_same_support_even_at_negative_cells():
    rng = np.random.default_rng(1)
    xy = rng.uniform([-45.0, -17.0], [10.0, 20.0], size=(5000, 2))
    val = rng.random((len(xy), 3))
    val[:, 1:] *= val[:, :1]
    raw = np.c_[xy, val]
    x0 = np.array([-32.0, -16.0])
    full = color.tone(raw, x0, n=64)
    for i, j in [(0, 0), (0, 1), (1, 0), (1, 1)]:
        origin = x0 + np.array([i, j]) * 16.0
        supplied = raw[((xy >= origin - 12.0) & (xy < origin + 28.0)).all(1)]
        tile = color.tone(supplied, origin, n=32)
        assert np.array_equal(tile, full[32 * j : 32 * (j + 1), 32 * i : 32 * (i + 1)])
    with pytest.raises(ValueError, match="halo"):
        color.tone(raw, x0, n=64, halo=20)


def test_single_shelter_does_not_cross_a_hard_border():
    raw = np.array([[0.25, 0.25, 1.0, 0.75, 0.5], [0.42, 0.75, 0.25, 0.19, 0.13]])
    tone = color.tone(raw, np.array([0.0, 0.0]), n=64)
    assert tone[0, 0, 0] > tone[4, 4, 0] > 0 and tone[60, 60, 0] == 0
    assert abs(int(tone[0, 0, 1]) - 192) <= 1

    class Road:
        def allowed(self, p, r, h):
            assert r >= np.sqrt(0.5)
            assert h < 0.18
            return p[:, 0] > 1.0 + r

    rgb = np.full((10, 10, 3), 155, np.uint8)
    color.protect(rgb, np.zeros(2), Road())
    assert not rgb[:, :3].any()
    assert np.all(rgb[:, 3:] == 155)


def test_intervals_direct_resurvey_to_the_requested_side_only():
    record = {
        "offset_min_m": "4",
        "signal_low": "5",
        "signal_mid": "1",
        "samples": "100",
        "reference_seen_exposed": "4",
        "reference_seen_no_measured_low": "1",
    }
    assert inset.needs_growth(record)
    assert not inset.needs_growth(dict(record, signal_low="0"))
    assert not inset.needs_growth(dict(record, offset_min_m="16"))
    assert not inset.needs_growth(dict(record, reference_seen_exposed="0"))
    d = {
        "guide": np.array([10.0, 30.0, 8.0, 40.0, 8.0]),
        "left": np.array([True, False, False, True, True]),
        "pavement_m": np.array([5.0, 5.0, 5.0, 5.0, 15.0]),
    }
    assert inset.guide_band(d, [(8.0, 18.0, True, 4.0, 8.0)]).tolist() == [
        True,
        False,
        False,
        False,
        False,
    ]
