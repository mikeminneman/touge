"""Private study registration, protected roots and envelope limits."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def grove(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import brush_grove

    return brush_grove


def test_openings_holds_and_incumbents_survive(grove):
    rows = [[x, 0, 5, 1, 2, 2, 42, "bamboo"] for x in (0, 1, 2, 3, 4, 5, 6, 6.1, 7)]
    rows[1][5] = 0
    rows[4][7] = "grass"
    rows[7][3] = 1.2
    stations = [11199, 11201, 11202, 11203, 11204, 11205, 11206, 11207, 11401]
    assert grove.select(rows, stations, {(2, 0)}, [[3.2, 0]]) == [5, 7]


def test_ground_sink_and_gradient(grove):
    row = [1, 2, 4.73, 1.2, 1.55, 1, 33, "bamboo"]
    ground = np.array([5.0, 5.04, 4.96, 4.98, 5.02])
    assert grove.seat(row, ground) == [1, 2, 4.98, 1.2, 1.3, 2, 33, "bamboo", 0.2, -0.1]
    for change in (0.01, np.nan):
        with pytest.raises(ValueError, match="surface"):
            grove.seat(row, ground + change)


def test_satellite_clearance_and_stem_seating(grove):
    parent = [0, 0, 4.73, 1.5, 1.6]
    xy = np.array([0.85, 0])
    floor = np.full(5, 5.0)
    row = grove.offset_fit(parent, xy, floor, 42)
    assert row[3] == pytest.approx(0.64)
    terrain = (np.array([[-4, -4, 5], [4, -4, 5], [0, 5, 5]]), np.array([[0, 1, 2]]))
    grove.verify([row], [parent], terrain)
    for i, value in ((0, 0.9), (2, 4.72), (2, 6.3), (2, 5.01)):
        moved = row.copy()
        moved[i] = value
        with pytest.raises(ValueError, match="cylinder|foot"):
            grove.verify([moved], [parent], terrain)
    for dz in (-0.3, 1.3, np.nan):
        assert grove.offset_fit(parent, xy, floor + dz, 42) is None
    assert grove.offset_fit(parent, xy + 1, floor, 42) is None
    floor[2] -= 0.25
    assert grove.offset_fit(parent, xy, floor, 42) is None


def test_wrong_stage_cannot_create_grove(grove, tmp_path):
    file = tmp_path / "stage.json"
    file.write_text("{}")
    with pytest.raises(ValueError, match="reviewed"):
        grove.build(file)
