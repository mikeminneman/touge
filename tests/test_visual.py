import numpy as np
import pytest

from touge.visual import atlas, ridge


def test_ridge_preserves_shadows_neutrals_water_and_highlights():
    protected = np.array(
        [[10, 24, 8], [82, 82, 82], [42, 78, 90], [143, 202, 134], [120, 90, 50]],
        dtype="u1",
    )
    assert np.array_equal(ridge(protected), protected)
    neutral = np.repeat(np.arange(256, dtype="u1")[:, None], 3, axis=1)
    assert np.array_equal(ridge(neutral), neutral)


def test_vegetated_midtones_keep_contrast_without_station_or_batch_dependence():
    forest = np.array([[57, 95, 58], [65, 103, 66], [73, 111, 74]], dtype="u1")
    original = forest.copy()
    result = ridge(forest)
    assert np.array_equal(original, forest)
    assert np.array_equal(result, np.vstack([ridge(a) for a in np.split(forest, 3)]))
    assert np.all(result[1:] > result[:-1])
    assert np.all(result[:, 2] > result[:, 1])
    assert np.all(result[:, 1] < forest[:, 1])
    assert np.all(np.ptp(result, axis=1) < np.ptp(forest, axis=1))
    with pytest.raises(ValueError, match="RGB"):
        ridge(forest.astype(float))


def test_lean_preserves_quadrants_and_averages_not_subsamples():
    pattern = np.zeros((8, 8, 3), dtype="u1")
    pattern[::2, ::2] = 100
    pattern[:4, :4, 0] = 120
    pattern[4:, 4:, 2] = 160
    for full in ["source", "balanced"]:
        assert atlas(pattern, full) is pattern
    lean = atlas(pattern, "lean")
    assert lean.shape == (4, 4, 3)
    assert (lean[:2, :2] == [120, 25, 25]).all()
    assert (lean[2:, 2:] == [25, 25, 160]).all()
    assert (lean[:2, 2:] == 25).all()
    with pytest.raises(ValueError, match="square"):
        atlas(pattern[1:], "lean")
    with pytest.raises(ValueError, match="profile"):
        atlas(pattern, "unreviewed")
