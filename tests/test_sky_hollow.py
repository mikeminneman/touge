"""Synthetic Nagao sightline and fitted envelope failure cases."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture(scope="module")
def lab():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
        from integrations import sky_hollow_beams as beams
        from integrations import sky_hollow_review as review

        yield beams, review


def test_interior_lateral_offsets_and_higher_targets(lab):
    beams, _ = lab
    centres = np.array([[0.0, 0.0, 1.0], [3.0, 1.0, 1.25], [4.0, 3.0, 1.5]])
    targets = np.array([[7.0, -1.0, -1.0], [8.0, 1.0, -2.0]])
    eye = beams.eye_hull(centres)
    eq = beams.planes(eye, targets)
    # Neither the intermediate centre nor lateral angle is a hull sample.
    for f in [0.07, 0.25, 0.5, 0.92]:
        q = centres[0] * (1 - f) + centres[1] * f
        for theta in np.arange(16) * np.pi / 8 + np.pi / 16:
            p = q + [1.80 * np.cos(theta), 1.80 * np.sin(theta), 0.4]
            for t in targets:
                line = (1 - f) * p + f * t
                top = line[2] + 0.5
                assert (
                    beams.separated(
                        eq, line[None, :2], np.array([top]), np.array([0.1])
                    )[0]
                    < 0
                )


def test_beam_must_miss_full_envelope_in_both_directions(lab):
    beams, _ = lab
    c = np.array([[-1.0, 0.0, 1.0], [0.0, 0.0, 1.0], [1.0, 0.0, 1.0]])
    t = np.array([[8.0, 0.0, 0.4]])
    xy = np.array([[4.0, 0.0], [4.0, 0.0], [4.0, 5.0], [4.0, 1.25]])
    top = np.array([0.01, 0.95, 1.5, 1.5])
    radius = np.array([0.12, 0.12, 0.12, 0.22])
    for centres in [c, c[::-1]]:
        margin, _, stats = beams.sweep(
            centres, t, np.array([True]), xy, top, radius, step=1
        )
        assert (margin > 0).tolist() == [True, False, True, False]
        assert stats["eye_segments"] == 2
    with pytest.raises(ValueError):
        beams.sweep(c, t, np.array([False]), xy, top, radius * 0)


def test_both_clearance_pads_are_inclusive(lab):
    beams, _ = lab
    xy = np.zeros((2, 2))
    r = np.array([0.1, 0.05])
    assert beams.separated(np.array([[1.0, 0.0, 0.0, 0.35]]), xy, np.zeros(2), r)[0] < 0
    eq = np.array([[0.0, 0.0, -1.0, 1.0]])
    m = beams.separated(eq, xy, np.array([0.75, 0.74]), r)
    assert m[0] < 0 < m[1]
    with pytest.raises(ValueError):
        beams.separated(-eq, xy, np.array([1.0, 1.0]), r)


def test_terrain_step_under_tips_and_missing_support(lab):
    _, review = lab
    # Two triangles share one edge. The tip extends beyond it onto falling ground.
    tri = np.array(
        [[[0, 0, 0], [2, 0, 0], [0, 2, 0]], [[2, 0, 0], [0, 2, 0], [2, 2, -1.0]]], float
    )
    pos = np.array([[0.5, 0.5], [0.97, 0.97], [1.97, 1.97]])
    r = np.full(len(pos), 0.25)
    grade = np.zeros((len(pos), 3))
    z = review.ground_excess(tri, pos, r, grade)
    assert z[0] == 0 and 0.14 < z[1] < 0.17 and np.isinf(z[2])
    repeated = review.ground_excess(np.vstack([tri, tri[:1]]), pos, r, grade)
    assert np.isinf(repeated[:2]).all()


def test_ambiguous_colour_and_station_do_not_qualify(lab, monkeypatch):
    _, review = lab
    allow = np.ones(5, bool)
    monkeypatch.setattr(review.h.verge, "evidence", lambda *_: (allow, allow, allow))
    raw = {
        "timed": np.array([10.0, 21.0, 10.0, 10.0, 10.0]),
        "rgb": np.full((5, 3), [72, 100, 54]),
        "near": np.array([6.0, 6.0, 6.0, 4.049, 6.0]),
        "parking": np.array([False] * 4 + [True]),
        "sight": np.full(5, -0.3),
    }
    raw["rgb"][2] = [81, 80, 82]
    assert review.h.selected(raw).tolist() == [True, False, False, False, False]


def test_unsigned_or_too_tall_patch_fails(lab):
    from integrations import sky_hollow_check as checker

    _, review = lab
    item = [
        "hollow-000000",
        "touge_mat_skirt",
        0,
        910,
        -4,
        0,
        0,
        0,
        1,
        0.3,
        0.45,
        0.3,
        0.22,
        0.13,
        "grass",
        "mow",
    ]
    note = {
        "id": item[0],
        "digest": review.digest(review.dump(item)),
        "bound_top_m": 0.13,
        "reach_above_floor_m": 0.11,
        "old_plan_margin_m": -0.3,
        "ordinary_guard": False,
        "status": "separate preview only",
        "station_clearance_m": 6.06,
        "low_clearance_m": 4.06,
        "slack_m": {"event": 0.1},
        "approach_sweep_margin_m": [0.001, 0.010],
        "rays": dict.fromkeys(
            ["raised", "historical", "water", "summit", "toll"], True
        ),
        "aerial_green_votes": 1,
        "ground_support": [2] * 10,
        "vegetation_support": [4] * 6,
        "contacts_per_pass": 65,
        "contact_m": [[0.01, 0.03], [0.01, 0.03]],
    }
    checker.row(item, note)
    for key, bad in [
        ("digest", ""),
        ("station_clearance_m", 6.05),
        ("reach_above_floor_m", 0.14001),
        ("low_clearance_m", 4.05),
        ("approach_sweep_margin_m", [0, 0.1]),
        ("rays", {}),
        ("ordinary_guard", True),
        ("contacts_per_pass", 64),
        ("aerial_green_votes", 0),
    ]:
        with pytest.raises(ValueError):
            checker.row(item, {**note, key: bad})
