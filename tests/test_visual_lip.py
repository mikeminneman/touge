"""Local evidence, motion and negative controls for a descending crown."""

import copy
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def lip(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import visual_lip

    return visual_lip


def test_stress_radius_on_tilted_ground(lip):
    v = np.array([[x, 0.0 + y, 101 + 0.4 * x] for x in (-4, 4) for y in (-4, 4)])
    f = np.array([[0, 1, 2], [1, 2, 3]])
    good = (v, f)
    root = np.array([0, 0, 101])
    actual = lip._contact(good, good, root, 2, 8)
    assert actual["buried_m"] == pytest.approx(0.028)
    with pytest.raises(ValueError, match="unsupported"):
        lip._contact(good, (v + [0, 0, 0.2], f), root, 2, 8)
    steep = v.copy()
    steep[:, 2] += 0.35 * v[:, 0]
    with pytest.raises(ValueError, match="unsupported"):
        lip._contact((steep, f), (steep, f), root, 2, 8)


def test_second_flight_and_neighbourhood_cap(lip, monkeypatch):
    en = np.array([8.5, 8.5])
    ground = np.array(
        [
            [8.5 + i * 0.2, 8.5 + j * 0.2, 100.0, 2.0, i + 4]
            for i in (-1, 0, 1)
            for j in (-1, 0, 1)
        ]
    )
    high = np.array(
        [
            [8.4 + x, 8.4, 100 + h, 1.0, f]
            for f, h in enumerate((6, 9, 18))
            for x in (0, 0.1, 0.2)
        ]
    )
    heights = np.full((17, 17), 8.1)
    heights[8, 8] = 19
    grid = (
        np.zeros(2),
        None,
        np.ones_like(heights),
        heights,
        np.ones_like(heights, dtype=bool),
    )
    monkeypatch.setattr(lip.scenery, "canopy_grid", lambda *_: grid)
    data = np.vstack([ground, high])
    assert lip._probe(data, en, 100)["height_m"] == pytest.approx(8.1)
    heights[:] = 22
    assert lip._probe(data, en, 100)["height_m"] == pytest.approx(9.0)
    high[:, 4] = 1
    with pytest.raises(ValueError, match="single flight"):
        lip._probe(np.vstack([ground, high]), en, 100)
    ground[:, 4] = 1
    with pytest.raises(ValueError, match="Unconfirmed"):
        lip._soil(ground)


def test_resize_can_only_shrink_the_original_envelope(lip):
    row = {"scale": 1.0, "envelope_m": 3.6}
    lip._resize(row, 8.47)
    assert row["scale"] == 0.83039
    assert 10.2 * row["scale"] <= 8.47
    last = row.copy()
    lip._resize(row, 11.0)
    assert row == last
    row["envelope_m"] = 2
    with pytest.raises(ValueError, match="enlarged"):
        lip._resize(row, 9)


def test_join_keeps_earlier_stems_and_rejects_wrong_parent(lip):
    prior = {"position": [0, 0, 0]}
    stem = {"position": [12, 0, 0], "min_peak_distance_m": 16.0}
    stand = {
        "template": lip.native.STAND_TEMPLATE,
        "stems": [prior, {"position": [24, 0, 0]}],
        "fringe": {
            "parent_sha256": "base",
            "report_sha256": "dry",
            "files": {},
            "added": 1,
            "config_sha256": "one",
        },
    }
    p = {"stand": stand, "sites": [[1, 2, 3]]}
    trial = copy.deepcopy(p)
    trial["stand"]["stems"][-1] = stem
    trial["stand"]["fringe"]["config_sha256"] = "two"
    tested = lip._pair(p, trial, "two")
    assert tested["min_peak_distance_m"] == 12 and stem["min_peak_distance_m"] == 16
    with pytest.raises(ValueError, match="same checked parent"):
        lip._pair(p, trial, "one")
    stem["position"][0] = 18
    with pytest.raises(ValueError, match="too close"):
        lip._pair(p, trial, "two")
    trial["sites"][0][1] = 3
    with pytest.raises(ValueError, match="same checked parent"):
        lip._pair(p, trial, "two")


@pytest.mark.parametrize(
    "case", ["one_pixel", "motion", "incomplete", "blind", "missing_seed", "margin"]
)
def test_aperture_rejects_false_summary(lip, case):
    cfg = {"protect": [5, 6], "reference": 5, "through": 7}
    views = [
        {"guide": d, "role": role, "pixels": 100, "padded": 0, "losses": [0] * 4}
        for d, role in [
            (5, "reference"),
            (6, "band"),
            (6, "right"),
            (6, "high"),
            (7, "motion"),
        ]
    ]
    gate = {
        "type": "touge/lake-opening/1",
        "pass": True,
        "review": False,
        "margin": 0.25,
        "views": views,
    }
    views[-1]["losses"][3] = 5
    lip._check_gate(gate, cfg)
    if case == "one_pixel":
        views[1]["padded"] = 1
    if case == "motion":
        views[-1]["losses"][3] = 6
    if case == "incomplete":
        del views[2]
    if case == "blind":
        views[3]["pixels"] = 0
    if case == "missing_seed":
        views[1]["losses"] = []
    if case == "margin":
        gate["margin"] = 0.24
    with pytest.raises(ValueError):
        lip._check_gate(gate, cfg)
