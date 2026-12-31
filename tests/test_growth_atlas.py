"""Private atlas grid and count contract, exercised on synthetic intervals."""

import copy

import numpy as np
import pytest

from integrations import growth_atlas as atlas


def inputs():
    # Midpoints: -4, 6, 16, 26, 36, 46, 56, 66, 76, 86, 96, 106.
    x = np.arange(120) + 0.5
    axis = np.column_stack((x, np.ones(120), x - 9))
    baseline = []
    for start in range(0, 120, 10):
        for side in ("left", "right"):
            for low, high in zip(atlas.OFFSETS[:-1], atlas.OFFSETS[1:], strict=True):
                baseline.append(
                    dict(
                        from_guide_m=start,
                        to_guide_m=start + 10,
                        start_timed_m_approx=max(start, 0.5) - 9,
                        side=side,
                        offset_min_m=low,
                        offset_max_m=high,
                        samples=20 * (high - low),
                        reference_seen=10,
                        reference_seen_no_low=6,
                        reference_seen_no_mask=9,
                        reference_seen_no_measured_low=7,
                        reference_seen_exposed=4,
                        **dict.fromkeys(atlas.COMMON, 5),
                    )
                )
    cases = [baseline, copy.deepcopy(baseline), copy.deepcopy(baseline)]
    for i, series in enumerate(cases):
        for r in series:
            for key in atlas.COUNTS:
                r[key] -= i
    return cases, axis


def test_midpoint_omits_runoff_keeps_order_and_explicit_custom_masks():
    cases, axis = inputs()
    rows = atlas.aggregate(cases, axis, 100)
    assert len(rows) == 20
    assert rows[0] == [
        0,
        0,
        0,
        100,
        50,
        30,
        25,
        20,
        45,
        40,
        35,
        20,
        15,
        10,
        *([25] * 8),
    ]
    assert rows[-1][:5] == [1, 1, 4, 1600, 50]
    assert sum(row[3] for row in rows) == 100 * 2 * 64
    assert len(atlas.FIELDS) == len(rows[0]) == 22


@pytest.mark.parametrize(
    "field", ["samples", "reference_seen", "signal_mid", "held_sight"]
)
def test_context_must_match_even_if_outside_the_timed_stage(field):
    cases, axis = inputs()
    cases[2][0][field] += 1
    with pytest.raises(ValueError, match="denominator"):
        atlas.aggregate(cases, axis, 100)


def test_swapped_sides_and_missing_intervals_fail():
    cases, axis = inputs()
    cases[0][2]["side"] = "right"
    with pytest.raises(ValueError, match="registration"):
        atlas.aggregate(cases, axis, 100)
    cases, axis = inputs()
    with pytest.raises(ValueError, match="Missing atlas"):
        atlas.aggregate([series[:-10] for series in cases], axis, 100)


def test_visibility_can_be_unknown_and_flags_are_not_additive():
    cases, _ = inputs()
    rows = [series[0] for series in cases]
    for r in rows:
        r["reference_seen"] = 0
        for key in atlas.COUNTS:
            r[key] = 0
    values = atlas.measure(rows)
    assert values[:11] == [20] + [0] * 10
    assert sum(values[11:]) > 20
    rows[2]["reference_seen_no_mask"] = 1
    with pytest.raises(ValueError, match="nested candidate gaps"):
        atlas.measure(rows)


def test_mixed_source_hash_aborts_before_reading_comparisons(monkeypatch, tmp_path):
    monkeypatch.setattr(atlas.src, "WEB", tmp_path)
    (tmp_path / "timing.json").write_text("{}")
    with pytest.raises(ValueError, match="Changed drive input"):
        atlas.atlas()
