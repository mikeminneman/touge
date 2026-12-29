"""Synthetic drive, sensor and camera checks with no builder or game."""

import sys
from pathlib import Path

import numpy as np
import pytest

from touge import acr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import drive_clearance as qa
finally:
    sys.path.pop(0)


def stage_fixture():
    # One half of the paved strip represents paint in this small test.
    grid = np.array(
        [[[x, 20, z] for z in [1.5, 0, -1.5]] for x in [0, 5, 10]], dtype="<f4"
    )
    grass = np.array(
        [[[x, 20, z] for z in [3, 1.5, -1.5, -3]] for x in [-1, 11]], dtype="<f4"
    )
    asphalt = grid.reshape(-1, 3)
    land = grass.reshape(-1, 3)
    road_faces = np.array([[0, 3, 4], [0, 4, 1], [3, 6, 7], [3, 7, 4]])
    verge_faces = np.array([[0, 4, 5], [0, 5, 1], [2, 6, 7], [2, 7, 3]])
    digest = acr._position_digest(asphalt)
    centers = grid[:, 1].tolist()
    stage = {
        "id": "route",
        "centreline": centers,
        "gates": [{"crossing": p} for p in centers],
        "validation": {
            "columns": 3,
            "gate_rows": [0, 1, 2],
            "position_sha256": digest,
            "paint": {"position_sha256": digest},
            "terrain": {"position_sha256": acr._position_digest(land)},
        },
    }
    return stage, [
        (asphalt, road_faces),
        (land, verge_faces),
        (asphalt, road_faces + 1),
    ]


def test_two_metre_verge_probes_do_not_turn_the_driving_line_into_grass():
    stage, surfaces = stage_fixture()
    result = qa.inspect(stage, surfaces)
    assert result["gates"]["shared"] == 3
    assert result["gates"]["edge_distance_m"] == pytest.approx(1.5)
    assert result["spline"]["samples"] == 101 and not result["spline"]["GRS+"]
    assert result["chords"]["max_height_error_m"] == 0
    for side in ["left", "right"]:
        assert result[side]["grass_gates"] == [0, 1]
    # An actual excursion onto the verge must fail despite valid endpoints.
    stage["centreline"][1][2] = 2
    with pytest.raises(ValueError, match="leaves pavement"):
        qa.inspect(stage, surfaces)


def test_terminal_registration_guard_rejects_a_three_centimetre_shift():
    stage, surfaces = stage_fixture()
    stage["centreline"][-1][0] += 0.00008
    assert qa.inspect(stage, surfaces)["terminal_snap_m"] == pytest.approx(0.00008)
    stage["centreline"][-1][0] += 0.03
    with pytest.raises(ValueError, match="End gate"):
        qa.inspect(stage, surfaces)


def test_cameras_reject_a_ride_from_another_height_frame():
    stage, surfaces = stage_fixture()
    stage["coordinates"] = {"origin": {"easting": 100, "northing": 10}}
    ride = {
        "project": "route",
        "origin": [100, 10, 20],
        "single_lane": [[0, 10]],
        "path": [[s, s, 0, 0, 3, 0, 0, s] for s in (0, 5, 10)],
    }
    assert qa.inspect(stage, surfaces, ride)["lane_camera"]["minimum_height_m"] == 1.4
    ride["origin"][2] += 0.03
    with pytest.raises(ValueError, match="Unregistered ride"):
        qa.inspect(stage, surfaces, ride)


def test_placed_single_precision_probes_keep_the_first_equal_height_material():
    _, surfaces = stage_fixture()
    placement = {"theta_deg": 90, "tx": -5000, "tz": 100, "cx": 0, "cz": 0, "dy": -12}
    xy = np.array([[1, 0], [2, -1], [3, 2], [14, 2]], float)
    hits, z, picks = qa.probe(xy, surfaces, placement, len(xy))
    np.testing.assert_array_equal(hits, [qa.ROAD | qa.PAINT, qa.PAINT, qa.GRASS, 0])
    np.testing.assert_array_equal(picks, [qa.ROAD, qa.PAINT, qa.GRASS, 0])
    np.testing.assert_allclose(z, [20, 20, 20, np.nan])
    shifted, faces = surfaces[0]
    with pytest.raises(ValueError, match="different heights"):
        qa.probe(xy, [*surfaces, (shifted + [0, 0.03, 0], faces)])


def test_lane_camera_is_southbound_left_and_centres_through_a_gate():
    ride = {
        "origin": [0, 0, 895],
        "path": [[s, 0, -s, 5, 7, 0, 0, s] for s in range(31)],
        "single_lane": [[15, 16]],
    }
    eye = qa.lane_camera(ride)
    np.testing.assert_allclose(eye[0], [1.45, 901.4, 0])
    np.testing.assert_allclose(eye[15], [0, 901.4, 15])


def test_replay_transform_and_only_finite_sight_segments_hit_the_wall():
    report = {
        "placement": {
            "theta_deg": 90,
            "tx": 100,
            "tz": 30,
            "cx": 11,
            "cz": 4,
            "dy": -10,
        },
        "cell": {
            "replay_cameras": {
                "count": 1,
                "cameras": [{"location": [10000, 2800, 1200]}],
            }
        },
    }
    eyes = qa.replay_cameras(report)
    np.testing.assert_allclose(eyes, [[13, 22, 4]])
    strip = {
        "texture": "render/touge_side_blocks.dds",
        "line": [[-1, 0, 0], [1, 0, 0]],
        "height_m": 2,
        "repeat_m": 1,
    }
    transform = {"rotation": [0, 0, 0, 1], "position": [13, 23, 2], "scale": [1, 1, 1]}
    stage = {
        "objects": {
            "templates": {"m": {"acr_strip": strip}},
            "instances": [{"template": "m", "transform": transform}],
        }
    }
    assert qa.strip_hits(stage, eyes, np.array([[13, 22, 0]])) == {
        0: ["touge_side_blocks"]
    }
    assert qa.strip_hits(stage, eyes, np.array([[13, 22, 3]])) == {}
    assert qa.strip_hits(stage, eyes, np.array([[13, 26, 0]])) == {}
