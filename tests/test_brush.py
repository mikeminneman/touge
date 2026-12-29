"""Negative controls for the isolated Build 43 vegetation study."""

from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def brush(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import brush

    return brush


def test_palette_excludes_civil_areas_and_distinguishes_communities(brush):
    places = np.array(
        [
            brush.SCRUB,
            brush.BAMBOO,
            brush.vc.GRASS[0],
            brush.vc.WOOD[0],
            "市街地",
            "ゴルフ場・芝地",
            "牧草地",
            "unknown",
        ]
    )
    kind, mode = brush.palette(places, np.full(8, 8), np.full(8, 0.30))
    assert mode[:4].tolist() == ["scrub", "bamboo", "grass", "wood"]
    assert kind.tolist() == [1, 2, 2, 1, -1, -1, -1, -1]
    assert (
        brush.palette(places, np.ones(8), np.full(8, 0.30))[0][:4].tolist() == [0] * 4
    )


def test_native_footprints_across_section_and_budget_edges(brush):
    xy = np.array([[0.0, 0.0], [0.2, 0.0], [7.0, 0.0]])
    result = brush.choose(
        xy,
        np.ones(3),
        np.ones(3, int),
        np.array([7899.0, 7901.0, 7903.0]),
        np.array([0.7, 0.1, 0.3]),
        "full",
    )
    assert result.tolist() == [1, 2]
    for mode, (limit, cost) in brush.BUDGETS.items():
        for kind in [0, 2]:
            k = np.full(200, kind)
            keep = brush.choose(
                np.c_[np.arange(200), np.zeros(200)],
                np.full(200, 0.3),
                k,
                np.arange(200) * 0.49,
                np.arange(200),
                mode,
            )
            assert len(keep) == min(limit, cost // brush.COST[kind])


def test_preserves_hollow_aprons_cuts_and_adjacent_crowns(brush):
    guide = np.array([290, 1195, 1195, 770, 12955, 6655, 5000, 3700])
    windows = [[705, 769, "N"], [12920, 12960, "S"], [4880, 5100, "K"]]
    keep = brush.guard(
        guide,
        guide - 250,
        np.ones(len(guide)),
        np.array([1, 1, 0, 1, 0, 1, 0, 0], bool),
        windows,
    )
    assert keep.tolist() == [False, False, True, False, False, False, False, True]
    xy = np.array([[0.0, 0.0], [4, 0], [5.5, 0]])
    valid = brush.clear_old(
        xy,
        np.full(3, 0.6),
        np.array([[0.8, 0, 0, 1.1]]),
        np.array([[4.0, 0.0, 0.0, 6.0, 3.0]]),
    )
    assert valid.tolist() == [False, False, True]


def test_raised_shelf_below_root_rays_do_not_hit_leaves(brush):
    eye = np.array([[0.0, 0.0, 1.32]])
    target = np.array([1000.0, 0.0, 101.32])
    # Above foliage, through leaves, far below a high shelf, grazing the
    # padded edge, behind the camera and outside the sightline.
    xy = np.array(
        [[100.0, 0.0], [100, 0], [100, 0], [100, 1.2], [-10.0, 0.0], [100, 1.5]]
    )
    lower = np.array([0, 10, 20, 10, 1, 10])
    keep = brush.summit_clear(eye, target, xy, lower, lower + 2, np.ones(len(xy)))
    assert keep.tolist() == [True, False, True, False, True, True]
    hidden = np.vstack((eye, [0, 0, 11.32]))
    assert not brush.summit_clear(
        hidden, target, xy, lower, lower + 2, np.ones(len(xy))
    )[2]


@pytest.mark.parametrize("axis", [0, 1, 2, 3])
def test_rejects_shifted_class_or_survey_control(brush, axis):
    p = np.arange(96, dtype=float).reshape(32, 3)
    cls = np.full(len(p), 2)
    controls = (p[::16].copy(), cls[::16].copy())
    assert brush.survey.confirm_crop(p, cls, controls, 0) == 2
    if axis == 3:
        cls[16] = 1
    else:
        p[16, axis] += 0.01
    with pytest.raises(ValueError, match="Different crop"):
        brush.survey.confirm_crop(p, cls, controls, 0)


def test_station_transects_and_trial_are_repeatable(brush):
    guide = np.arange(100.0)
    grid = np.zeros((100, 2, 3))
    grid[:, :, 0] = guide[:, None]
    grid[:, :, 1] = [-3, 3]
    first = brush.survey.layout(guide, grid, 0, 99, 1)
    second = brush.survey.layout(guide, grid, 0, 99, 1)
    for a, b in zip(first, second, strict=True):
        np.testing.assert_array_equal(a, b)
    xy, side, depth, n = first
    assert n == 25 * 12
    np.testing.assert_allclose(xy[:, 1], side * (3 + depth), atol=0.00006)


def test_wrong_parent_and_moved_ground_rejected(brush):
    row = [0.0, 0.0, 1.0, 0.46, 0.36, 0, 91, 0.0, 0]
    data = {
        "sites": [row],
        "site_id": brush.native.SITE_ID,
        "tall": True,
        "origin": [1, 2, 3],
        "axes": "ENU",
        "frame": "f",
        "project": "skyline",
    }
    doc = {"plan": data, "plan_sha256": brush.native.digest(data)}
    stage = {
        "validation": {
            "native_cover": {"instances": 1, "plan_sha256": doc["plan_sha256"]}
        }
    }
    index = {**data, "cover": [row[:7]]}
    assert brush.registered_parent(doc, stage, index) == data
    moved = deepcopy(index)
    moved["cover"][0][1] += 0.01
    with pytest.raises(ValueError, match="Wrong baseline"):
        brush.registered_parent(doc, stage, moved)
    data["origin"][2] += 0.10
    with pytest.raises(ValueError, match="Wrong baseline"):
        brush.registered_parent(doc, stage, index)


def test_no_legacy_gutter_fallback(brush, monkeypatch):
    from integrations import gutter_extension

    monkeypatch.setattr(gutter_extension, "registration", lambda prepared: None)
    with pytest.raises(ValueError, match="Stale extended gutter"):
        brush.final_ground(None, None, {}, None, None, None)


def test_unwired_grass_respects_openings_and_clearances(brush):
    rows = np.array(
        [
            [11500, 0, 0.32, 0.15, 1.4, 7],
            [4150, 0, 0.32, 0.15, 1.4, 7],
            [11500, 1, 0.32, 0.15, 1.4, 7],
            [11500, 0, 0.41, 0.15, 1.4, 7],
            [11500, 0, 0.32, 0.55, 1.4, 7],
            [11500, 0, 0.32, 0.15, 1.1, 7],
            [11500, 0, 0.32, 0.15, 1.4, 3],
        ]
    )
    assert brush.short_fringe(*rows.T).tolist() == [True] + 6 * [False]


def test_summit_screen_agrees_with_ray_samples(brush):
    rng = np.random.default_rng(933)
    eyes = np.c_[np.zeros(20), rng.uniform(-8, 8, (20, 2))]
    target = np.array([3000.0, 500.0, 330.0])
    xy = rng.uniform((0, -15), (140, 35), (650, 2))
    radius = rng.uniform(0.25, 1.5, len(xy))
    bottom = rng.uniform(-10, 25, len(xy))
    top = bottom + 2
    keep = brush.summit_clear(eyes, target, xy, bottom, top, radius)
    assert keep.any() and not keep.all()
    for eye in eyes:
        ray = target - eye
        distance = np.linalg.norm(ray[:2])
        ray[2] -= distance**2 / (2 * 6371000)
        along = (xy - eye[:2]) @ (ray[:2] / distance)
        nearest = eye + np.clip(along / distance, 0, 1)[:, None] * ray
        direct = (
            (np.linalg.norm(xy - nearest[:, :2], axis=1) < radius + 0.25)
            & (nearest[:, 2] > bottom - 0.25)
            & (nearest[:, 2] < top + 0.25)
        )
        assert not (direct & keep).any()
