import json

import numpy as np
import pytest

from integrations import civil_dashes as gaps


def test_registered_hakone_intersections():
    assert gaps.extra_gaps() == [
        (3068.4, 3073.2),
        (3078.8, 3083.2),
        (3089.2, 3093.8),
    ]
    for field in ("frame", "source_frame", "ortho"):
        review = json.loads(gaps.REGISTER.read_bytes())
        review[field] = "different"
        with pytest.raises(ValueError, match="register"):
            gaps._checked(review)
    for field in ("flags", "start", "held"):
        review = json.loads(gaps.REGISTER.read_bytes())
        row = review["windows"][1]
        if field == "flags":
            row["flagged_samples"] = 0
        elif field == "start":
            row["limits_m"][0] -= 0.2
        else:
            row["evidence"]["gap"]["held"] = 1.3
        with pytest.raises(ValueError, match="register"):
            gaps._checked(review)


def test_missed_dash_never_implies_a_group():
    marks = [[x, x + 4.6, x, x + 4.4] for x in (50, 60, 70, 80)]
    assert gaps._groups(marks) == [marks]
    assert gaps._groups(marks[:2] + marks[3:]) == []
    assert gaps._groups(marks[2:] + [[95, 100, 95, 100]]) == []


def test_candidates_need_both_endpoints_neighbours_ground_and_held_returns():
    s = np.arange(100) * 0.2
    profile = {
        "lo": 0,
        "photo": np.where((s >= 8) & (s < 13), 5, 40),
        "ratio": np.where((s >= 8.2) & (s < 13), 1, 2),
        "observed": np.ones(100, bool),
        "held_s": s,
        "held_ratio": np.where((s >= 8.2) & (s < 13), 1, 2),
    }
    assert list(gaps._candidates(profile)) == [[8.0, 13.0, 8.2, 13.0]]
    for change in (
        {"ratio": np.roll(profile["ratio"], 4)},
        {"held_ratio": np.ones(100)},
        {"observed": s != 8},
        {"photo": np.where(s < 8, 6, profile["photo"])},
        {"ratio": np.where(s > 8.2, 1, profile["ratio"])},
    ):
        assert list(gaps._candidates({**profile, **change})) == []
