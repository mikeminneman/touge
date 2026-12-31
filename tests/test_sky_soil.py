import numpy as np
import pytest

from integrations import sky_soil as s
from integrations import sky_soil_view as view
from touge.project import sha


def samples(count):
    random = np.random.default_rng(3619)
    pos = random.uniform([-210, -9000, -220], [3100, 130, 210], (count, 3)).astype("f")
    n = random.normal(size=(count, 3))
    n[:, 2] = np.abs(n[:, 2]) + 1
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    dx = np.tile([0.008, 0.0, 0.0], (count, 1)).astype("f")
    dy = np.tile([0.0, 0.013, -0.003], (count, 1)).astype("f")
    weights = random.uniform(0, 1, (count, 4)).astype("f")
    return pos, dx, dy, n.astype("f"), weights


def test_declared_shader_matches_the_screened_profile():
    assert sha(s.SHADER) == s.PROFILE
    assert sum(n for _, n in s.SOFT.values()) == 1147489


def test_analytic_grain_slopes_match_numerical_derivatives_and_both_sides_of_seam():
    p = np.array([[-17.37, 2.5], [-3.0, -4.3], [0.642, -0.11], [0, 0]])
    field = s.cell(p)
    for i in range(2):
        step = 1e-4 * np.eye(2)[i]
        slope = (s.cell(p + step)[:, 0] - s.cell(p - step)[:, 0]) / (2e-4)
        assert np.allclose(slope, field[:, 1 + i], atol=2e-6)
        boundary = p.copy()
        boundary[:, i] = np.floor(boundary[:, i])
        assert np.allclose(s.cell(boundary + step), s.cell(boundary - step), atol=1e-6)


def test_projection_handles_grazing_and_continuous_density_on_the_same_lattice():
    pos, dx, dy, _, _ = samples(2048)
    for axes in s.BANDS:
        u, v, _ = axes
        assert np.allclose(np.array([u, v]) @ np.array([u, v]).T, np.eye(2))
        values = s.band(pos, dx, dy, axes)
        assert np.isfinite(values).all()
        np.testing.assert_allclose(values, s.band(pos, -dy, dx, axes), atol=0.00001)
        assert np.array_equal(
            values,
            np.vstack(
                (
                    s.band(pos[:700], dx[:700], dy[:700], axes),
                    s.band(pos[700:], dx[700:], dy[700:], axes),
                )
            ),
        )
        assert not s.band(pos, dx * 300, dy * 400, axes).any()


@pytest.mark.parametrize("slot", [1, 12])
def test_soil_and_verge_are_neutral_and_bounded(slot):
    p, x, y, n, w = samples(8192)
    result = s.response(p, x, y, n, w, slot, 7.0)
    assert abs(result[:, 0].mean()) < 0.004
    assert 0.01 < result[:, 0].std() < 0.065
    assert np.max(np.abs(result[:, 0])) <= 0.19501
    assert result[:, 1].max() <= 0.24001
    assert np.max(np.abs(result[:, 2])) > 0
    assert not result[w[:, 3] >= 0.68, 0].any()
    assert not s.response(p, x, y, n, w, slot, 38.0)[:, 0].any()
    assert not s.response(p, x, y, n, w, slot, 180.0)[:, 0].any()


def test_any_other_face_is_ineligible_even_at_close_range():
    p, x, y, n, w = samples(39)
    w[:] = 0
    observed = s.response(p, x, y, n, w, np.arange(39), 2.0)[:, 0]
    assert np.flatnonzero(observed).tolist() == [1, 12]


def test_ray_endpoints_and_differentials_on_flat_display_surface():
    tri = np.array([[[5.0, -1.0, -1.0], [5.0, 1.0, -1.0], [5.0, 0.0, 1.0]]])
    batches = list(view.fragments(tri, np.zeros(3), np.eye(3), 510.0))
    assert len(batches) == 1
    _, _, point, dx, dy, b = batches[0]
    assert len(point) > 500
    np.testing.assert_allclose(b @ tri[0], point)
    assert np.allclose(dx, [0.0, 5 / 510.0, 0.0])
    assert np.allclose(dy, [0.0, 0.0, -5 / 510.0])
    assert not list(view.fragments(-tri, np.zeros(3), np.eye(3), 510.0))


def test_parallel_camera_rejects_occluded_or_degenerate_faces():
    tri = np.array([[[5.0, -1.0, -1.0], [5.0, 1.0, -1.0], [5.0, 0.0, 1.0]]])
    assert not list(view.fragments(tri * 16, np.zeros(3), np.eye(3), 510.0))
    tri[0, 1] = tri[0, 2]
    assert not list(view.fragments(tri, np.zeros(3), np.eye(3), 510.0))
