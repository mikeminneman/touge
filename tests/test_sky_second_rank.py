"""Cross-material projection checks independent of the private terrain files."""

import numpy as np
import pytest

from integrations import sky_second_rank as rank


def test_only_same_surface_depth_and_sustained_ground_side_is_ranked():
    indices = np.array([1, 2, 5, 6])
    slot = np.array([1, 38, 12, 38])
    depth = np.array([700.0, 706.0, 701.0, 704.0])
    eligible = np.array([True] * 4)
    hue = np.array([[12, 15], [2, 1], [12, 0], [2, 1]])
    pair, strong = rank.crossings(indices, slot, depth, eligible, hue, (4, 2))
    assert pair.tolist() == [True, False, True, False]
    assert strong.tolist() == [True, False, False, False]
    depth[1] = 800
    eligible[3] = False
    pair, strong = rank.crossings(indices, slot, depth, eligible, hue, (4, 2))
    assert not pair.any() and not strong.any()


def test_no_row_wrap_or_phantom_sky():
    indices = np.array([2, 3])
    d = np.array([1000.0, 1001.0])
    a = np.array([True, True])
    hue = np.array([[15, 15], [0, 0]])
    s = np.array([1, 38])
    cross, strong = rank.crossings(indices, s, d, a, hue, (3, 3))
    assert not cross.any() and not strong.any()
    cross, strong = rank.crossings(np.array([0, 3]), s, d, a, hue, (3, 3))
    assert cross.tolist() == [True, False] and np.array_equal(strong, cross)
    for bad in ([0, 0], [-1, 1], [3, 9]):
        with pytest.raises(ValueError):
            rank.crossings(np.array(bad), s, d, a, hue, (3, 3))
    for other in [2, 5, 6, 11, 13, 14, 15, 21]:
        assert not rank.crossings(
            np.array([0, 3]), np.array([other, 38]), d, a, hue, (3, 3)
        )[0].any()


def test_grid_signed_keys_and_original_exclusion():
    xy = np.array([[0, -4], [-1, 0], [0, -0.1], [44, 34]])
    k = rank.addresses(xy)
    assert k[0] == k[2] and k[0] != k[1]
    assert np.array_equal(rank.addresses(rank.centres(k)), k)
    with pytest.raises(ValueError):
        rank.addresses(np.array([[0, 1e8]]))
    # Same high support and hue contrast at both locations. Preserve the original study.
    xyz = np.array(
        [[0, -4000, 107], [8, -4000, 109], [1500, -6000, 104], [1508, -6000, 106]]
    )
    src = {
        "key": np.sort(rank.addresses(xyz)),
        "reach": np.zeros(4),
        "blocked": np.zeros(4, bool),
    }
    rgb = np.array([[[91, 96, 60]] * 2, [[62, 78, 81]] * 2] * 2)
    data = {
        "idx": np.arange(4),
        "slot": np.array([12, 38, 12, 38]),
        "xyz": xyz,
        "dist": np.full(4, 780.0),
    }
    _, points, n = rank.rate(data, rgb, src)
    assert n == 1 and np.array_equal(points, xyz[2:3, :2])
    src["blocked"][:] = True
    assert rank.rate(data, rgb, src)[0] == 0
