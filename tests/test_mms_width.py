import numpy as np
import pytest

from touge.mms_width import (
    FORWARD,
    LEFT,
    ORIGIN,
    check_pilot_contrast,
    compare_stripes,
    pavement_cells,
    stripe,
)


def sample(west=-1.5, east=1.5):
    """One 2 m window with 15 cm stripes and dark pavement on either side."""
    along, offset = np.meshgrid(np.arange(0.025, 2, 0.05), np.arange(-2.475, 2.5, 0.05))
    along, offset = along.ravel(), offset.ravel()
    xy = ORIGIN + along[:, None] * FORWARD + offset[:, None] * LEFT
    paint = (np.abs(offset - west) < 0.08) | (np.abs(offset - east) < 0.08)
    return pavement_cells(xy, np.where(paint, 1800, 800))


def test_translation_changes_location_but_not_marking_spacing():
    air, vehicle = sample(), sample(-1.35, 1.65)
    vehicle[:, 2] *= 14
    found = compare_stripes(air, vehicle)
    assert found["paired_windows"] == 1
    assert found["matched_lines"] == 2
    assert found["median_mobile_minus_air_offset_m"] == pytest.approx(0.15, abs=0.03)
    assert found["max_abs_spacing_delta_m"] < 0.03
    assert found["windows"] == 9


def test_widening_survives_comparison():
    found = compare_stripes(sample(), sample(east=1.80))
    assert found["max_abs_spacing_delta_m"] == pytest.approx(0.30, abs=0.03)


def test_dont_treat_holes_or_scan_boundary_as_stripes():
    a = sample()
    incomplete = a[a[:, 1] < 1.59]  # eastern stripe has no pavement beyond it
    found = compare_stripes(a, incomplete)
    assert found["matched_lines"] == 1
    assert found["paired_windows"] == 0
    assert found["max_abs_spacing_delta_m"] is None
    assert stripe(a[a[:, 0] < 1], 0, -1) is None
    a[:, 2] = 900  # no contrast
    assert stripe(a, 0, 1) is None


def test_duplicate_laser_hits_do_not_create_extra_cells():
    with pytest.raises(ValueError, match="No Kojiri"):
        pavement_cells(np.zeros((1, 2)), np.ones(1))
    xy = np.tile(ORIGIN + 0.027 * FORWARD + 0.015 * LEFT, (600, 1))
    cells = pavement_cells(xy, np.full(len(xy), 60000, dtype=np.uint16))
    np.testing.assert_allclose(cells, [[0.027, 0.015, 60000]])


def test_pilot_contrast_localizes_independently_of_mobile_reference():
    air = sample()
    base = check_pilot_contrast(air, compare_stripes(air, air))
    shifted = check_pilot_contrast(air, compare_stripes(air, sample(east=1.8)))
    assert base["window_results"][4]["spacing_m"] == pytest.approx(3.0)
    assert shifted["window_results"][4]["spacing_m"] == pytest.approx(3.0)
    assert shifted["max_abs_spacing_delta_m"] == pytest.approx(0.30, abs=0.03)
    air[:, 2] = 0
    empty = check_pilot_contrast(air, compare_stripes(air, sample()))
    assert empty["matched_lines"] == 0
    assert empty["max_abs_spacing_delta_m"] is None
