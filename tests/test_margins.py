import numpy as np
import pytest

from touge.margins import detect
from touge.road import holdout


def _survey(*, relief=True, vegetation=False):
    """Asymmetric road with banking, a widening curb, a drain and a rail."""
    s = np.arange(0.0, 30.5, 0.5)
    road = {
        "arc": s,
        "xy": np.column_stack([s, np.zeros_like(s)]),
        "z": 900 - 0.08 * s,
        "bank": np.full_like(s, 0.05),
        "crown": np.full_like(s, -0.003),
    }
    lines = np.tile([3.05, 2.85], (len(s), 1))
    x, y = np.mgrid[0.03:30:0.12, -5.95:6:0.12].reshape(2, -1)

    def z(x, y):
        return 900 - 0.08 * x + 0.05 * y - 0.003 * y**2

    elevation = z(x, y) + 0.009 * np.sin(x * 37 + y * 19)
    if relief:
        elevation[y < -(3.85 + 0.15 * np.sin(x / 4))] += 0.15
        elevation[y >= 3.80] += 0.12
        elevation[abs(y - 3.45) < 0.14] -= 0.105
    # A highly reflective stripe in the flat shoulder should not count as a curb.
    power = np.where(abs(y + 3.35) < 0.12, 2800, 800)
    p = np.column_stack([x, y, elevation])
    cls = np.full(len(x), 2)
    if relief or vegetation:
        u = np.arange(0.03, 30, 0.12)
        v = -4.30 + 0.03 * np.sin(u)
        h = z(u, v) + 0.8
        extra = np.column_stack([u, v, h])
        if vegetation:
            extra = np.vstack([extra, extra + [0.02, 0, 1]])
        p = np.vstack([p, extra])
        cls = np.r_[cls, np.full(len(extra), 1)]
        power = np.r_[power, np.full(len(extra), 600)]
    return road, p, cls, power, lines


def test_breaks_are_outside_the_stripes_and_follow_a_widening_curb():
    road, p, cls, power, lines = _survey()
    m = detect(road, p, cls, power, lines)
    core = slice(6, -6)
    width = 3.85 + 0.15 * np.sin(road["arc"][core] / 4)
    np.testing.assert_allclose(m["pavement"][core, 0], width, atol=0.11)
    # The raised rim at 3.80 m is on the far side of the gutter.
    np.testing.assert_allclose(m["pavement"][core, 1], 3.31, atol=0.11)
    np.testing.assert_allclose(m["drain"][core, 1], 3.45, atol=0.11)
    np.testing.assert_allclose(m["barrier"][core, 0], 4.30, atol=0.06)
    assert np.isnan(m["drain"][:, 0]).all()
    assert np.isnan(m["barrier"][:, 1]).all()
    assert np.all((m["support"][core] > 0) & (m["support"][core] <= 1))


@pytest.mark.parametrize("vegetation", [False, True])
def test_no_break_from_intensity_alone_or_vertical_clutter(vegetation):
    m = detect(*_survey(relief=False, vegetation=vegetation))
    for key in ("pavement", "drain", "barrier"):
        assert np.isnan(m[key]).all()
    assert not m["support"].any()


def test_unknown_line_and_gap_do_not_extend_onto_distant_bank():
    road, p, cls, power, lines = _survey()
    lines[:, 1] = np.nan
    keep = abs(p[:, 1] + 3.4) > 0.25
    m = detect(road, p[keep], cls[keep], power[keep], lines)
    assert np.isnan(m["pavement"]).all()
    assert np.isnan(m["drain"]).all()
    assert np.isnan(m["barrier"][:, 1]).all()
    assert not m["support"].any()


def test_withheld_points_cannot_move_an_edge():
    road, p, cls, power, lines = _survey()
    before = detect(road, p, cls, power, lines)
    mask = holdout(p)
    assert mask.any()
    p[mask, 2] += 0.80
    power[mask] *= 4
    after = detect(road, p, cls, power, lines)
    for key in before:
        np.testing.assert_array_equal(after[key], before[key])


def test_a_single_dense_scan_line_cannot_determine_a_margin():
    road, p, cls, power, lines = _survey()
    mask = abs(p[:, 0] - 15) < 0.1
    many = np.repeat(np.flatnonzero(mask), 30)
    m = detect(road, p[many], cls[many], power[many], lines)
    for key in ("pavement", "drain", "barrier"):
        assert np.isnan(m[key]).all()


def test_reject_signed_offsets_and_mismatched_data():
    road, p, cls, power, lines = _survey()
    with pytest.raises(ValueError, match="positive"):
        detect(road, p, cls, power, -lines)
    with pytest.raises(ValueError, match="Every return"):
        detect(road, p, cls, power[:-1], lines)
