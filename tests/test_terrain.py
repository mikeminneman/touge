import numpy as np
import pytest
import shapely as sh

from touge.terrain import perimeter, strips, terrain_mesh
from touge.terrain_ir import _check_tin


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


@pytest.mark.parametrize("reverse", [False, True])
def test_hairpin_uses_one_surface_between_bends_and_clips_to_survey(reverse):
    # A 15 m extension along either side's normal would fold through the
    # inside of this 6 m radius U-turn. The TIN has a single positive cover.
    theta = np.linspace(-np.pi / 2, np.pi / 2, 101)[:, None]
    radii = np.linspace(7, 5, 11)
    x, y = np.cos(theta) * radii, np.sin(theta) * radii
    grid = np.stack((x, 500 + 0.05 * x + 0.02 * y, -y), axis=-1)
    if reverse:
        grid = grid[::-1, ::-1]
    east, north = np.mgrid[-10:26:0.25, -25:25:0.25].reshape(2, -1)
    ground = np.c_[east + 200, north - 740, 500 + 0.05 * east + 0.02 * north]
    mesh, stats = terrain_mesh(
        grid, [200, -740], ground, sh.box(190, -765, 226, -715), reach=15
    )
    v, f = mesh["positions"], mesh["faces"]
    edge = perimeter(grid.astype("<f4"))
    np.testing.assert_array_equal(v[: len(edge)], edge)
    assert _check_tin(grid.astype("<f4"), v, f, mesh["outer_count"])[1] == len(edge)
    assert 8.9 < stats["minimum_reach_m"] < 9.1
    # No omitted land inside the turn, no triangles in the road interior.
    xy = v[:, [0, 2]] * [1, -1]
    land = sh.coverage_union_all(sh.polygons(xy[f]))
    assert land.is_valid
    assert land.contains(sh.Point(0, 0))
    assert not land.intersects(sh.Point(6, 0))
    assert land.area == pytest.approx(stats["terrain_area_m2"])
    np.testing.assert_allclose(
        v[:, 1], 500 + 0.05 * v[:, 0] - 0.02 * v[:, 2], atol=0.005
    )


def test_tin_rejects_truncated_and_unsupported_surveys():
    grid, ground = example()
    with pytest.raises(ValueError, match="contain the entire road"):
        terrain_mesh(grid, [200, -740], ground, sh.box(190, -755, 215, -725), reach=10)
    with pytest.raises(ValueError, match="Unsupported terrain"):
        terrain_mesh(
            grid, [200, -740], ground[:30], sh.box(175, -755, 250, -725), reach=10
        )
