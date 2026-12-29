"""Registration, physical exclusions and verification of procedural canopy."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import visual_native as native
    from integrations import visual_native_check as check
    from integrations import visual_woods as woods
finally:
    sys.path.pop(0)


def test_peak_exclusions_use_the_selected_snapshot(monkeypatch, tmp_path):
    folder = tmp_path / "assets/road"
    routes = tmp_path / "old-routes"

    def observe(source, edits):
        assert source == folder and edits == routes / "road.overrides.json"
        return [{"id": "original"}]

    monkeypatch.setattr(woods.trees, "_observations", observe)
    monkeypatch.setattr(woods.vc, "_read", lambda _: [{"id": "replacement"}])
    with pytest.raises(ValueError, match="reviewed peaks"):
        woods._peak_exclusions(folder, tmp_path, np.zeros(3), routes)


def test_one_upper_return_and_border_cannot_become_a_supported_crown():
    xy = np.indices((9, 9)).reshape(2, -1).T
    p = np.column_stack([xy + 0.5, np.zeros(len(xy))])
    one = np.vstack([p, p, p, p + [0, 0, 9]])
    classes = np.repeat([2, 2, 2, 1], len(p))
    assert not woods._cells(one, classes)[4].any()
    cluster = np.vstack([p, p + [0, 0, 7], p + [0, 0, 9], p + [0, 0, 6]])
    xy, _, _, _, fraction, height = woods._cells(
        cluster, np.repeat([2, 1, 1, 1], len(p))
    )
    middle = np.flatnonzero((xy == 4.5).all(1))[0]
    assert fraction[middle] > 0.99 and height[middle] == 9
    assert fraction[0] < 0.9


def test_separation_preserves_exclusions_spacing_and_budget():
    x = np.array([[0, 0], [1, 1], [3, 1], [9, 0], [19, 2], [32, 2]])
    good = np.array([True, True, True, True, False, True])
    support = np.ones(len(x))
    h = 7 * support
    gap = np.array([6.5, 11, 9, 20, 25, 12])
    assert woods._select(x, good, support, h, gap, 3).tolist() == [3, 5, 1]
    assert woods._select(x, good, support, h, gap, 1).tolist() == [3]


def test_hollow_apron_elevation_changes_and_displaced_roots_are_excluded():
    xy = np.column_stack(([0, 3, 5, 6, 7, 8, 9], np.zeros(7)))
    z = np.array([-1.0, 0, 0, 0, 0, 0, 0])
    ground = z.copy()
    ground[3] = 0.26
    collision = z.copy()
    collision[4] = 0.16
    collision[5] = np.nan
    reference = np.zeros(7)
    reference[-1] = -2.2
    assert woods._filter_displaced(xy, ground, z, collision, reference).tolist() == [
        False,
        False,
        True,
        False,
        False,
        False,
        False,
    ]


def test_stand_summit_guard_even_between_path_samples():
    path = np.array([[0, 0.0, 0.0, 0.0], [5, 5.0, 0.0, 0.0]])
    xy = np.array([[2.0, 2.0], [5.0, -2.0]])
    assert woods._visible(
        path,
        xy,
        np.ones(2) * 7,
        np.ones(2) * 0.42,
        np.array([[2, 100, 2]]),
        np.zeros(3),
    ).tolist() == [False, True]


@pytest.fixture
def pair():
    key = native.STAND_TEMPLATE
    obj = {
        "templates": {
            key: {
                "acr_render": {"mesh": native.STAND_MESH},
                "decor": True,
                "bodies": [{"shapes": []}],
            }
        },
        "instances": [],
        "scenery": {},
    }
    stage = {
        "validation": {"native_cover": {}},
        "objects": obj,
        "gates": [{"crossing": [0, 900.0, 0]}],
    }
    plan = {
        "origin": [0, 0, 900],
        "stand": {
            "template": key,
            "stats": {"added": 1, "lod0_triangles": 1280},
            "source_sha256": "a" * 64,
            "stems": [
                {
                    "position": [1, 2, 7],
                    "scale": 0.8,
                    "support_fraction": 0.96,
                    "pavement_margin_m": 4,
                    "min_peak_distance_m": 7.1,
                    "radius_m": 2.4,
                    "envelope_m": 3.1,
                }
            ],
        },
    }
    return stage, plan, SimpleNamespace(yaw_quat=lambda radians: [0, 0, 0, 1])


@pytest.mark.parametrize(
    "field,value",
    [
        ("scale", 0.5),
        ("support_fraction", 0.88),
        ("pavement_margin_m", 3),
        ("min_peak_distance_m", 6.2),
        ("envelope_m", 2.6),
    ],
)
def test_reject_unregistered_stand_fit(pair, field, value):
    stage, plan, _ = pair
    plan["stand"]["stems"][0][field] = value
    with pytest.raises(ValueError, match="Unsupported"):
        native._attach_stand(*pair)
    assert not stage["objects"]["instances"]


def test_stand_separate_from_original_peaks_and_low_plant_placements(pair):
    stage, _, _ = pair
    stage["objects"]["instances"].extend(native._attach_stand(*pair))
    item = stage["objects"]["instances"][0]
    assert item["transform"]["position"] == [1, 906.9, -2]
    assert item["id"].startswith("stand_")
    assert check.verify_stand(stage) == 1
    stage["validation"]["native_canopy"]["preview"][0][2] += 0.01
    with pytest.raises(ValueError, match="preview"):
        check.verify_stand(stage)
    item["transform"]["position"][0] -= 0.01
    with pytest.raises(ValueError, match="positions"):
        check.verify_stand(stage)
