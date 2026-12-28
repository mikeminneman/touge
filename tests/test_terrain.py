import numpy as np
import pytest

from touge.terrain import strips


def example():
    x = np.arange(25.0)
    y = np.array([-1.0, 0.0, 1.0])
    grid = np.zeros((len(x), 3, 3))
    grid[:, :, 0] = x[:, None]
    grid[:, :, 1] = 500 + 0.05 * x[:, None] + 0.02 * y
    grid[:, :, 2] = -y
    east, north = np.mgrid[-1:26:0.125, -14:14:0.125].reshape(2, -1)
    ground = np.c_[east + 200, north - 740, 500 + 0.05 * east + 0.02 * north]
    return grid, ground


def test_verges_join_bit_exactly_and_follow_measurements_in_both_directions():
    grid, ground = example()
    r, l, stats = strips(grid, [200, -740], ground)
    assert stats["nearest_ground_m"][2] < 0.1
    np.testing.assert_array_equal(r[:, -1], grid[:, 0])
    np.testing.assert_array_equal(l[:, 0], grid[:, -1])
    reverse_r, reverse_l, _ = strips(grid[::-1, ::-1], [200, -740], ground)
    np.testing.assert_array_equal(l, reverse_r[::-1, ::-1])
    np.testing.assert_array_equal(r, reverse_l[::-1, ::-1])
    for mesh in (r, l):
        x, z, s = mesh.transpose(2, 0, 1)
        np.testing.assert_allclose(z, 500 + 0.05 * x - 0.02 * s, atol=0.004)
        assert np.all(np.diff(s, axis=1) < 0)


def test_refuse_missing_or_misaligned_terrain():
    grid, ground = example()
    with pytest.raises(ValueError, match="Unsupported"):
        strips(grid, [0, 0], ground)
    with pytest.raises(ValueError, match="offsets"):
        strips(grid, [200, -740], ground, [0, 1, 0.5])
