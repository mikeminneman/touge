"""Visibility and compatibility controls with no local survey or runtime dependency."""

import numpy as np
import pytest

from integrations import growth_hills as h
from integrations import growth_hills_close as close
from integrations import growth_hills_data as g
from integrations import growth_hills_extra as extra
from integrations import growth_hills_field as f
from integrations import growth_hills_focus as focus
from integrations import growth_hills_route as route
from integrations import growth_hills_verify as verify
from integrations import growth_hills_views as views


def test_outer_modules_keep_registered_limits_available():
    assert callable(g.surface) and callable(g.preview_mesh)
    assert len(g.MOE) == 64


def test_existing_output_and_other_directories_are_never_destinations(
    tmp_path, monkeypatch
):
    folder = tmp_path / "home"
    folder.mkdir()
    pinned = folder / "balanced.jsonl"
    pinned.write_bytes(b"unchanged")
    monkeypatch.setattr(g, "ROOT", folder)
    for dest in (folder, folder / ".." / "also"):
        for make in (
            h.generate,
            extra.generate,
            route.run,
            route.compact,
            close.generate,
        ):
            with pytest.raises(ValueError):
                make(dest)
    assert pinned.read_bytes() == b"unchanged"
    assert not (tmp_path / "also").exists()


def test_combined_contact_rejects_wrong_origin_sweep_layer_and_duplicate():
    key = "acrmg_decor_blackpine03"
    assets = {key: {"origin_m": [0, 4, 0], "extent_m": [2, 4, 2]}}
    coords = np.array([46000.5, -88000.5]) - g.ORIGIN[:2]
    radius, _, height = f.sizes(assets[key])
    row = [
        "hill-46000-88001",
        key,
        *[coords[0], 820.0, -coords[1]],
        0.0,
        0.0,
        0.0,
        1.0,
        1.0,
        1.0,
        1.0,
        radius + 0.055,
        height + 0.03,
        "tree",
        "stand",
    ]
    parsed = verify.parse([row], assets)
    assert np.allclose(parsed[0], [coords])
    for k, v in (
        (2, row[2] + 0.2),
        (4, -row[4]),
        (12, row[12] - 0.001),
        (13, row[13] - 0.001),
        (8, 1.1),
        (11, 1.1),
        (14, "shrub"),
        (0, "hill-46000-88000"),
    ):
        alt = row.copy()
        alt[k] = v
        with pytest.raises(ValueError):
            verify.parse([alt], assets)
    with pytest.raises(ValueError):
        verify.parse([row, row], assets)


def test_moving_probe_can_veto_water_even_when_centre_is_clear():
    d = {
        "xy": np.array([[10.0, 0.0], [10.0, 1.0]]),
        "z": np.zeros(2),
        "sink": np.zeros(2),
        "above": np.ones(2),
    }
    p = np.zeros((3, 11))
    p[:, 0] = [0, 1, 1]
    p[2, 2] = 16
    p[2, 7] = -1
    screen = np.array([[50.0, 50.0, 0.0, 2.0, 1.0]])
    assert focus.projected(d, p, screen)[:, 0].tolist() == [0]
    screen[0, :2] = [5.0, 0.0]
    assert not len(focus.projected(d, p, screen))


def test_cluster_threshold_preserves_trunk_clearance():
    a = np.array([1.0, 5.0, 1.0, 1.0])
    b = np.array([1.0, 5.0, 1.0, 1.0])
    tree = np.array([True, True, False, False])
    other = np.array([True, True, True, False])
    r = close.competition(a, b, tree, other)
    assert np.allclose(r, [2.65, 4.15, 1.48, 0.96])
    assert np.array_equal(r, close.competition(b, a, other, tree))


def test_unseen_slope_is_excluded_even_beside_visible_stem():
    rows = [[None, None, i, 0.0, 0.0] for i in range(5)]
    counts = np.zeros((5, 7))
    counts[0, 1] = 1
    counts[1, 0] = 1
    counts[3, :4] = [3, 0, 0, 6]
    counts[4, :4] = [3, 0, 0, 10]
    assert route.pruned(rows, counts).tolist() == [True, True, False, True, True]


def test_distant_crown_needs_screen_value_and_clear_water():
    observations = np.array(
        [
            [3, 0, 0, 8, 0, 1, 2],
            [3, 0, 0, 8, 1, 1, 2],
            [2, 0, 0, 8, 0, 1, 2],
            [0, 1, 0, 6, 0, 0, 0],
            [0, 1, 0, 5.9, 0, 1, 1],
            [8, 0, 0, 8, 0, 0, 9],
        ]
    )
    assert route.fringe(observations).tolist() == [
        True,
        False,
        False,
        True,
        False,
        False,
    ]


def test_all_guide_eyes_including_the_last_clipped_segment_and_replay():
    p = np.array([[0.0, 10.0, 0.0, 2.0], [1.0, 11.0, 0.0, 0.0], [2.0, 11.0, 18.0, 4.0]])
    cameras = np.full((93, 3), 50.0)
    l, u = views.eyes(p, cameras, step=3)
    assert np.all(u[0] >= [13.6, 20.6, 6.46])
    assert np.all(l[0] <= [7.4, -2.6, 0.18])
    assert np.all(l[1:] < 50.0) and np.all(u[1:] > 50.0)
    with pytest.raises(ValueError):
        views.eyes(p, cameras[:-1])


def test_water_tangent_on_expanded_radius_and_no_infinite_ray():
    path = np.array([[[0.0, 0.0, 1.0], [10.0, 0.0, 1.0]]])
    centres = np.array([[5.0, 1.25], [11.3, 0.0]])
    hits, _ = views.cylinders(
        path, centres, np.zeros(2), np.full(2, 2.0), np.full(2, 1.25)
    )
    assert hits.tolist() == [True, False]


def test_changed_ray_cache_fails(tmp_path):
    (tmp_path / "rays.bin").write_bytes(bytes(30649 * 6 * 8))
    with pytest.raises(ValueError):
        views.water(tmp_path)
