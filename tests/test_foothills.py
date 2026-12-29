"""Visual relief registration tests. All heights and imagery are synthetic."""

import numpy as np
import pytest
import shapely as sh

from touge import foothills, horizon


def plane(xy):
    return 735.0 + xy[:, 0] / 8 + xy[:, 1] / 16


def grid(span, step):
    x, y = np.mgrid[-span : span + step : step, -span : span + step : step]
    xy = np.column_stack((x.ravel(), y.ravel()))
    return np.column_stack((xy, plane(xy)))


def test_outliers_and_missing_wedges_are_not_evidence():
    p = grid(10, 0.5)
    p[len(p) // 2, 2] += 2.6
    q = np.array([[0, 0], [1.5, 1.7], [10, 4], [50, 0]])
    z = foothills.fit(p, q)
    np.testing.assert_allclose(z[:2], plane(q[:2]), atol=0.012)
    assert np.isnan(z[2:]).all()
    p[2, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        foothills.fit(p, q)


def test_long_route_ends_share_the_same_lattice():
    shell = sh.box(-18, -5021, 18, 5021)
    rim = sh.get_coordinates(sh.segmentize(shell, 4).exterior)[:-1]
    old = np.r_[rim, [[24, -5024]]]
    points = foothills.lattice(rim, shell, np.zeros(2), old)
    assert len(np.unique(points, axis=0)) == len(points)
    assert not np.any(sh.contains_xy(shell, *points.T))
    assert not np.any(np.all(points == [24, -5024], axis=1))
    for y in (-5056, 5056):
        assert np.any(np.all(points == [0, y], axis=1))
    assert np.all(points % 8 == 0)


def test_survey_residual_keeps_seam_and_unobserved_background():
    rimxy = sh.get_coordinates(sh.segmentize(sh.box(-16, -16, 16, 16), 4))[:-1]
    rim = np.column_stack((rimxy, plane(rimxy)))
    band = foothills.Survey(grid(77, 0.5), ["test"])
    xy = np.r_[rimxy, [[32, 0], [64, 0], [86, 0], [152, 0], [275, 0]]]
    heights = plane(xy) + 14
    report = band.apply(xy, heights, rim)
    assert report["pinned_vertices"] == 2
    np.testing.assert_array_equal(heights[: len(rim)], rim[:, 2])
    np.testing.assert_allclose(heights[-5:-3], plane(xy[-5:-3]), atol=1e-4)
    assert 0 < heights[-3] - plane(xy[-3:])[0] < 14
    np.testing.assert_array_equal(heights[-2:], plane(xy[-2:]) + 14)
    with pytest.raises(ValueError, match="No ground support"):
        foothills.Survey(grid(10, 1.0), []).apply(xy, heights, rim)


def test_report_rejects_holes_and_no_reserved_returns():
    v = np.array([[0, 0, 8], [200, 0, 8], [0, 200, 8], [200, 200, 8]])
    f = np.array([[0, 1, 2], [1, 3, 2]])
    rim = v[:1]
    near = np.array([[10, 2, 7], [90, 5, 10]])
    stats = foothills.check_surface(v, f, rim, near)
    assert stats[0]["returns"] == 2 and stats[0]["abs_error_m_p50_p95_max"][0] == 1.5
    assert stats[1]["returns"] == 0 and stats[1]["abs_error_m_p50_p95_max"] is None
    with pytest.raises(ValueError, match="Uncovered"):
        foothills.check_surface(v, f, rim, np.array([[-25, 0, 8]]))
    with pytest.raises(ValueError, match="Missing reserved"):
        foothills.check_surface(v, f, rim, np.array([[120, 0, 8]]))


def test_narrow_colour_grade_keeps_registration_and_distant_pixels():
    vertices = np.array([[-96, -96, 3], [96, -96, 3], [-96, 96, 3], [96, 96, 3]])
    faces = np.array([[0, 1, 2], [1, 3, 2]])
    rim = grid(10, 2.0)
    args = {
        "size": 128,
        "origin": np.array([3, 2]),
        "sampler": lambda x: np.full((len(x), 3), 55, dtype="u1"),
    }
    a, old = horizon.colour_layer(vertices, faces, rim, None, **args)
    b, new = horizon.colour_layer(vertices, faces, rim, None, narrow_edge=True, **args)
    np.testing.assert_array_equal(a, b)
    np.testing.assert_array_equal(new[0], old[0])
    assert new[58:70, 58:70, 1].mean() < old[58:70, 58:70, 1].mean() * 0.8
    assert np.all(new[64, 99:, :] == 55)
