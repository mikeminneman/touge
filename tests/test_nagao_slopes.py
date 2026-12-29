"""The slope review preserves all previous production exclusions by default."""

import numpy as np
import pytest

from integrations import nagao_slopes as slopes


def test_approach_keeps_whole_envelopes_clear_of_supports_and_access():
    s = np.array([600, 600, 600, 673, 749, 825, 826])
    d = np.array([10, 9, 10, 10, 10, 10, 10])
    parking = np.array([8, 8, 7, 8, 8, 8, 8])
    np.testing.assert_array_equal(
        slopes.clearance(s, np.ones_like(s), d, parking),
        [True, False, False, False, False, False, True],
    )


def test_changed_approach_registration_stops_before_placement():
    with pytest.raises(ValueError, match="parking survey"):
        slopes.approach_guard(None, None, None, None, [], None, None, None, None)


def test_shade_requires_both_local_ground_and_raised_returns():
    n = 81
    count = np.full(n, 8)
    count[38] = 0
    mask = np.ones(n, bool)
    mask[30] = False
    ground = np.full((n, 16), 900.0)
    upper = ground + 1
    upper[40] = -np.inf
    upper[42] = 900.03
    upper[48] = 950
    img = slopes.shade_layer(count, count * 900, ground, upper, mask, 9).ravel()
    assert not img[[0, 30, 38, 39, 40, 42, 48]].any()
    assert img[50] > 0
    with pytest.raises(ValueError, match="grid"):
        slopes.shade_layer(count, count * 900, ground, upper[:-1], mask, 9)
