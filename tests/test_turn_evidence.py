"""Synthetic checks for local recollection of the side-road evidence."""

import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import turn_evidence as ev
finally:
    sys.path.pop(0)


def test_later_pass_can_establish_a_lower_minimum(tmp_path):
    points = np.array(
        [
            [0.01, 0.01, 850.06, 0, 0, 0],
            [0.01, 0.01, 850, 65280, 65280, 65280],
            [0.01, 0.01, 850.04, 65280, 0, 65280],
            [0.04, 0.01, 850, 0, 65280, 65280],
            [-0.01, 0.01, 851, 0, 0, 0],
        ]
    )

    def run(batches):
        return ev._cells(batches, tmp_path, low=np.zeros(2), width=2, height=1)

    a, b = run([points[:1], points[1:]])
    c, d = run([points[::-1]])
    np.testing.assert_array_equal(a, c)
    np.testing.assert_array_equal(b, d)
    assert a.tolist() == [[2, 1]]
    assert b.tolist() == [[0.5, 0]]
    assert list(tmp_path.iterdir()) == []


def test_hit_selection_and_individual_flights_are_pinned():
    mark = {
        "id": "middle",
        "mobile_cells": [2, 1],
        "lp_ground": 3,
        "lp_bright": 2,
        "flights_bright": [1, 0, 1],
    }
    outline = sh.Polygon(
        [(0, 0), (1, 0), (1, 1), (0, 1)],
        holes=[[(0.4, 0.4), (0.6, 0.4), (0.6, 0.6), (0.4, 0.6)]],
    )
    hits = np.array(
        [
            [0.1, 0.2, 1310, 143],
            [0.1, 0.2, 1300, 144],
            [0.1, 0.2, 1450, 145],
            [0.5, 0.5, 1930, 145],
        ]
    )
    score = np.array([0.62, 0.63, 0.99])
    args = (outline, np.array([[0.2, 0.2], [0.3, 0.2], [0.5, 0.5]]), score, hits)
    bins = ev._recount(mark, *args)
    assert len(bins) == 101 and sum(bins) == 2
    assert bins[62:64] == [1, 1]
    with pytest.raises(ValueError, match="middle"):
        ev._recount({**mark, "flights_bright": [1, 1, 0]}, *args)
    score[0] = 0.7
    with pytest.raises(ValueError, match="middle"):
        ev._recount(mark, *args)


def test_only_registered_flight_region_is_available():
    with pytest.raises(ValueError, match="tile"):
        list(ev._archives("LP/Ground", {"08MF8058": "a" * 64}))
