"""Cover endpoints and quantifiable single-pixel deficits at joins."""

import numpy as np
import pytest

from integrations import sky_wire_check as audit


def test_winding_and_clipping_match_geos():
    q = np.array(
        [
            [[-1, 0.1], [2, 0.7], [2, 0.9], [-1, 0.3]],
            [[0.5, -1], [2, 0.5], [0.5, 2], [-1, 0.5]],
            [[0, 0], [1, 0], [1, 0.01], [0, 0.01]],
            [[-2, 0.4], [3, 0.4], [3, 0.41], [-2, 0.41]],
            [[-2, 0.4], [-1, 0.3], [-1, 0.7], [-2, 0.8]],
            [[0.3, -3], [0.4, -3], [0.4, 2], [0.3, 2]],
        ]
    )
    exact = audit.reference(q, np.arange(len(q)))
    np.testing.assert_allclose(exact, [0.2, 1, 0.01, 0.01, 0, 0.1])
    for order in [q, q[:, ::-1]]:
        np.testing.assert_allclose(audit.integral(order), exact, atol=1e-6)


def test_join_shares_real_area_but_reveals_alpha_compositing_deficit():
    q = np.array(
        [[[0, 0], [0.5, 0], [0.5, 1], [0, 1]], [[0.5, 0], [1, 0], [1, 1], [0.5, 1]]]
    )
    result, area = audit.evaluate(q, np.array([0, 0]))
    assert area == pytest.approx(1)
    np.testing.assert_allclose(result[2], [0.25, -0.25, 0, 0.25])


def test_offscreen_or_partial_pixel_support():
    q = np.array([[[-5, -1], [-1, -1], [-1, 1], [-5, 1]]])
    assert audit.pixels(q, 4, 3) is None
    p, inv = audit.pixels(q + np.array([1.75, 0]), 4, 3)
    assert inv.tolist() == [0]
    assert audit.reference(p, inv)[0] == pytest.approx(0.75)


def test_visible_change_requires_positive_coverage_not_just_a_bounding_box():
    # The image starts at the top. Cable pixel coordinates start at the bottom.
    q = np.array([[[0, 0], [2, 1.7], [2, 1.8], [0, 0.1]]])
    a = np.zeros((2, 2, 3), np.uint8)
    b = a.copy()
    b[1, 0, 2] = 7
    assert audit.first_outside(a, b, q) == (1, 0, 7)
    b[0, 0, 2] = 1
    assert audit.first_outside(a, b, q) == (2, 1, 7)
    assert audit.first_outside(a, b, q[:0]) == (2, 2, 7)
    with pytest.raises(ValueError, match="Mismatched"):
        audit.first_outside(a, b[:, 1:], q)


def test_original_vertical_profile_projects_to_true_pixel_thickness():
    camera = np.array([0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 1, 0.5], float)
    records = np.array([[0, 20, 1, 0.974, 1, 20, 1, 0.974]])
    q = audit.project(records, camera, 1000, 500)
    assert q[0, 0, 1] - q[0, 3, 1] == pytest.approx(0.65)
    records[0, 1] = 8.5
    with pytest.raises(ValueError, match="depth"):
        audit.project(records, camera, 1000, 500)
