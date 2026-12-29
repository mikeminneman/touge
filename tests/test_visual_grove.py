"""Near-canopy colour and survey registration. No external assets."""

import numpy as np
import pytest

from touge import visual_grove as vg


@pytest.fixture
def data():
    origin = np.array([173, -143])
    xy = np.indices((80, 84))
    soil = 784.1 + xy[0] * 0.3 - xy[1] * 0.9
    grid = (
        origin,
        soil,
        np.zeros_like(soil),
        np.full_like(soil, 8),
        np.ones_like(soil, bool),
    )
    return grid, [180, -134, 244, -70]


def forest(xy):
    return np.tile(np.uint8([53, 73, 47]), (len(xy), 1))


def test_north_up_sampling_repeatable_and_muted_with_no_ground_shadows(data):
    grid, box = data

    def sample(xy):
        assert xy[0].tolist() == [180.5, -70.5]
        assert xy[-1].tolist() == [243.5, -133.5]
        return forest(xy)

    before = [a.copy() for a in grid]
    image = vg.albedo(grid, box, sample, 64)
    assert image.shape == (64, 64, 3) and image.dtype == np.uint8
    assert all(np.array_equal(a, b) for a, b in zip(grid, before, strict=True))
    grid[1][:] *= -1
    assert np.array_equal(image, vg.albedo(grid, box, sample, 64))
    r, g, b = image.mean(axis=(0, 1))
    assert 3 < g - r < 16 and 4 < g - b < 20
    assert image.std() > 6


def test_hollow_and_crown_are_local_in_the_absolute_survey_frame(data):
    grid, box = data
    original = vg.albedo(grid, box, forest, 64)
    grid[3][24:28, 38:42] = 15
    grid[3][41:45, 44:48] = 4
    rgb = vg.albedo(grid, box, forest, 64)
    # Ground origin at 173,-143 and north-up texture at 180,-70.
    assert rgb[32:35, 18:20].mean() > original[32:35, 18:20].mean() + 6
    assert rgb[26:29, 35:37].mean() < original[26:29, 35:37].mean() - 6
    assert np.array_equal(rgb[:5], original[:5])


def test_missing_returns_do_not_become_dark_sockets(data):
    grid, box = data
    grid[4][40, 40] = False
    masked = vg.albedo(grid, box, forest, 64)
    grid[3][40, 40] = 5000
    assert np.array_equal(vg.albedo(grid, box, forest, 64), masked)
    grid[4][:] = False
    with pytest.raises(ValueError, match="heights"):
        vg.albedo(grid, box, forest, 64)


@pytest.mark.parametrize("size", [31, 513, 4096, 64.0])
def test_invalid_sizes_fail_before_sampling(data, size):
    with pytest.raises(ValueError, match="atlas size"):
        vg.albedo(*data, forest, size)


def test_moved_grid_wrong_channels_and_unequal_arrays_rejected(data):
    grid, box = data
    with pytest.raises(ValueError, match="beyond"):
        vg.albedo(grid, np.array(box) + 10, forest, 64)
    with pytest.raises(ValueError, match="RGB"):
        vg.albedo(grid, box, lambda p: forest(p)[:, :2], 64)
    with pytest.raises(ValueError, match="lattice"):
        vg.albedo((*grid[:-1], grid[-1][1:]), box, forest, 64)
