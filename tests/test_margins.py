import numpy as np
import pytest

from touge import gutters, scenery, survey, width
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


def test_channel_lines_keep_observed_side_and_do_not_cross_missing_rows(tmp_path):
    model, p, cls, power, lines = _survey()
    margin = detect(model, p, cls, power, lines)
    model["xy"] += [43000, -82500]
    p[:, :2] += [43000, -82500]
    np.savez(tmp_path / "road.npz", **model)
    np.savez(tmp_path / "cloud.npz", p=p, cls=cls)
    rows = [
        {
            "s": float(s),
            "drain": [None, float(d) if np.isfinite(d) and s != 15 else None],
        }
        for s, d in zip(model["arc"], margin["drain"][:, 1])
    ]
    data = {"frame": width.frame_id(model), "project": tmp_path.name, "rows": rows}
    target = tmp_path / "demo/width.json"
    survey.write_json(target, data)
    fs, _ = scenery.detect(tmp_path)
    channels = [f for f in fs if f["properties"]["category"] == "drainage_channel"]
    assert len(channels) == 2
    for f in channels:
        props = f["properties"]
        assert props["side"] == "left"
        assert 0.08 < props["median_dip_m"] < 0.14
        assert props["holdout_dips"] > 0
        assert props["samples"][0][0] > 15 or props["samples"][-1][0] < 15
        assert scenery.resolve(f, {})["geometry"]["type"] == "LineString"
        moved = scenery.resolve(f, {"geometry": f["geometry"]})
        assert "samples" not in moved["properties"]
    survey.write_json(target, {**data, "frame": "old"})
    with pytest.raises(ValueError, match="does not match"):
        list(gutters.detect(tmp_path, p, cls, "test"))


def test_gutter_recheck_ignores_flat_or_held_out_only_surface():
    model, p, cls, _, lines = _survey(relief=False)
    offsets = np.full_like(lines, 3.45)
    assert not list(gutters.measure(model, p, cls, offsets))
    p[holdout(p) & (abs(p[:, 1] - 3.45) < 0.14), 2] -= 0.12
    assert not list(gutters.measure(model, p, cls, offsets))


def test_gutter_rejects_a_lateral_jump_and_an_isolated_pair():
    seq = [(i, 1, [i / 2, i / 2, 3 + (i > 4), 0], 0.07, None) for i in range(7)]
    [(side, line)] = gutters.runs(seq)
    assert side == 1 and len(line) == 5
