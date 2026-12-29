import numpy as np
import pytest

from touge.rail_review import alignment, coverage


def measured_axis():
    mesh = {
        "centerline": np.array([[0, 0], [12, 0], [12, 24]]),
        "station": np.array([0, 10, 30]),
    }
    stage = {
        "id": "pilot",
        "total_distance_m": 36,
        "timing": [{"distance": 6}, {"distance": 30}],
    }
    return alignment(stage, mesh)


def test_timed_axis_counts_only_placed_parts_on_matching_verge():
    row = {
        "category": "guardrail",
        "side": "right",
        "status": "placed",
        "id": "one",
        "start_m": 0,
        "end_m": 10,
    }
    segs = [{"start_m": 9, "end_m": 12}, {"start_m": 20, "end_m": 28}]
    rows = [
        row,
        row | {"id": "two", "segments": segs},
        row | {"side": "left", "end_m": 28},
        row | {"status": "review_only", "end_m": 23},
        row | {"id": "manual", "segments": [{"start_m": None, "end_m": None}]},
    ]
    stats = coverage(rows, measured_axis())
    assert stats["unregistered"] == ["manual"]
    assert stats["gaps"] == [[8.4, 18.0]]
    assert stats["covered"] == 14.4 and stats["percent"] == 60
    assert stats["longest"] == 9.6
    assert coverage([], measured_axis())["longest"] == 24


def test_review_rejects_changed_station_frame_and_reversed_segment():
    with pytest.raises(ValueError, match="midpoint"):
        alignment(
            {"id": "pilot", "total_distance_m": 8},
            {"centerline": np.array([[0, 0], [3, 0]]), "station": np.array([0, 3])},
        )
    row = {
        "category": "guardrail",
        "side": "right",
        "status": "placed",
        "start_m": 15,
        "end_m": 5,
    }
    with pytest.raises(ValueError, match="ordering"):
        coverage([row], measured_axis())
