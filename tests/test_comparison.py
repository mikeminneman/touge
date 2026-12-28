import numpy as np
import pytest

from touge.comparison import aggregate, at_mobile, compare


def test_matching_on_known_grade_crossfall_and_height():
    rng = np.random.default_rng(317)
    xy = np.column_stack([np.arange(0, 30, 0.25), np.zeros(120)])

    def survey(n, offset=0):
        x = rng.uniform(1, 29, n)
        y = rng.uniform(-2.7, 2.7, n)
        return np.c_[x, y, 85 + 0.025 * x + 0.07 * y + offset]

    air = survey(6900)
    mms = survey(50000, 0.032)
    stats, matched, sections = compare(air, mms, xy, xy[:, 0])
    assert len(matched) > 1550
    assert len(sections) > 8
    assert abs(stats["median_mobile_minus_air_m"] - 0.032) < 0.001
    assert stats["median_abs_crossfall_difference_pp"] < 0.04
    assert stats["second_half_median_abs_after_m"] < 0.002
    assert stats["mobile_vs_fitted_air_median_abs_m"] == pytest.approx(0.032, abs=0.002)


def test_no_plane_extrapolation_across_void():
    p = np.array([[1.0, 2.0, 3.0]] * 20)
    assert np.isnan(at_mobile(p, np.array([[1.0, 2.0, 0.0], [2.0, 2.0, 0.0]]))).all()
    with pytest.raises(ValueError):
        aggregate(p[:3])
