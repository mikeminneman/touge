"""Synthetic packed triangles and conservative local event placement checks."""

import math
import struct

import numpy as np
import pytest

from integrations import event_ground as event
from integrations import neighbour_mesh_check as packed


def tile(a, b, c, d, z=900):
    q = np.array([[a, c, z], [b, c, z], [b, d, z], [a, d, z]], dtype=float)
    return q[[[0, 1, 2], [0, 2, 3]]]


def study(**overrides):
    data = {
        "surface": tile(-10, 10, -10, 10),
        "physical": tile(-10, 10, -10, 10),
        "path": np.array([[t, t, 0, t, 2, t, -2] for t in (-8, 0, 8)], dtype=float),
        "finish": 1000,
        "bounds": np.array([[-18, -18], [18, 18]]),
        "limits": np.array([-7.0, 7.0]),
        "clock": np.array([[100.0, -8.0], [116.0, 8.0]]),
        "road": tile(-10, 10, -2, 2),
    }
    data.update(overrides)
    return event.Ground(data)


@pytest.mark.parametrize(
    ("radius", "height", "clear"), [(0.6, 0.1, False), (0.1, 0.6, True)]
)
def test_cover_radius_controls_horizontal_clearance(monkeypatch, radius, height, clear):
    monkeypatch.setattr(event, "_sward", lambda: np.empty((0, 5)))
    preview = {
        "origin": [20, 30, 900],
        "trees": [[8, 4, 2, 9, 1.5]],
        "cover": [[4, 5, -0.05, radius, height, 1, 1234]],
    }
    rows = event._plants(preview)
    np.testing.assert_array_equal(rows["trees"], [[8, 4, 902, 1.5, 9]])
    np.testing.assert_array_equal(rows["brush"], [[4, 5, 899.95, radius, height]])
    result = study(**rows).query([3, 5], [1, 0], 1, 1)
    assert result["ok"] is clear
    assert ("brush" in result["reasons"]) is not clear
    assert result["nearby_plants"]["brush"]["radius_m"] == radius
    assert result["nearby_plants"]["brush"]["height_m"] == height


def test_plant_envelopes_distinguish_empty_and_invalid_inputs():
    preview = {"origin": [0, 0, 900], "trees": [], "cover": []}
    for layer in ("trees", "cover"):
        assert event.envelopes(preview, layer).shape == (0, 5)
    for row in ([0, 0, 0, 2, 1], [0, 0, 0, -1, 2, 1, 0], [0, 0, 0, 1, np.nan, 1, 0]):
        with pytest.raises(ValueError, match="cover"):
            event.envelopes(dict(preview, cover=[row]), "cover")


def test_packed_readback_recovers_ground_and_absolute_z():
    src = np.array(
        [
            [1, 3, 0.3, 0, 0, 1, 0.2, 0.3],
            [1, 4, 0.3, 0, 0, 1, 0.2, 0.3],
            [2, 4, 0.3, 0, 0, 1, 0.2, 0.3],
        ]
    )
    faces = np.array([[0, 1, 2]], dtype="<u4")
    buf = packed._section(packed._project(src, 900), faces)
    points, indices = event._section(buf)
    np.testing.assert_array_equal(indices, faces)
    np.testing.assert_allclose(points, src[:, :3] + [0, 0, 900], atol=0.0005, rtol=0)
    with pytest.raises(ValueError, match="flags"):
        event._section(bytes([0]) + buf[1:])
    bad = bytearray(buf)
    struct.pack_into("<I", bad, len(buf) - 54, 3)
    with pytest.raises(ValueError, match="vertex"):
        event._section(bad)


@pytest.mark.parametrize(("side", "sign"), [("left", 1), ("right", -1)])
def test_pose_and_exact_flat_support(side, sign):
    g = study()
    xy, fwd, centre = g.pose(3, side, 3.0)
    np.testing.assert_array_equal(centre, [3, 0])
    np.testing.assert_array_equal(xy, [3, 5 * sign])
    np.testing.assert_array_equal(fwd, [1, 0])
    direction = fwd * 2
    result = g.query(xy, direction, 1, 1)
    np.testing.assert_array_equal(direction, [2, 0])
    assert result["ok"] and result["side"] == side
    assert result["edge_offset_m"] == 3
    assert result["timed_m"] == 3 and result["guide_m"] == 111
    assert result["ground_m"] == result["physical_m"] == 900
    assert result["max_mismatch_m"] == 0
    assert result["gaps_m"]["road"] == 2.5


def test_interior_support_hole_with_all_corners_and_centre_on_ground():
    surface = np.vstack(
        [
            tile(-10, 2.7, -10, 10),
            tile(2.8, 10, -10, 10),
            tile(2.7, 2.8, -10, 5.2),
            tile(2.7, 2.8, 5.3, 10),
        ]
    )
    result = study(surface=surface).query([3, 5], [1, 0], 1, 1)
    assert result["ground_m"] == 900
    assert result["ground"]["uncovered_m2"] == pytest.approx(0.01)
    assert "ground gap" in result["reasons"]


def test_lost_and_double_coverage_fail_independently():
    result = study(
        surface=np.repeat(tile(-10, 10, -10, 10), 2, axis=0),
        physical=tile(-10, 3, -10, 10),
    ).query([3, 5], [1, 0], 1, 1)
    assert "ground overlap" in result["reasons"]
    assert "physical gap" in result["reasons"]


def test_surface_difference_extreme_at_diagonal_intersection():
    # These meshes agree at all four vertices. Only the shared plan overlay
    # reveals the full 4 cm discrepancy between the two opposite diagonals.
    q = np.array([[2, 4, 900], [4, 4, 900.04], [4, 6, 900], [2, 6, 900.04]])
    result = study(
        surface=q[[[0, 1, 2], [0, 2, 3]]], physical=q[[[0, 1, 3], [1, 2, 3]]]
    ).query([3.2, 5.2], [1, 0], 1, 1)
    assert result["max_mismatch_m"] == pytest.approx(0.04)
    assert abs(result["ground_m"] - result["physical_m"]) < 0.033
    assert "physics mismatch" in result["reasons"]


def test_bank_and_decline_are_unsmoothed():
    ground = tile(-10, 10, -10, 10)
    ground[:, :, 2] += 0.5 * ground[:, :, 1]
    result = study(surface=ground, physical=ground).query([3, 5], [1, 0], 1, 1)
    assert result["ground"]["slope_deg"] == pytest.approx(math.degrees(math.atan(0.5)))
    assert result["ground"]["max_error_m"] < 1e-9
    assert result["ground_m"] == 902.5
    assert "slope" in result["reasons"] and "steep facet" in result["reasons"]


def test_vertical_rail_and_grass_footprints_check_edges():
    cable = np.array([[[2.0, 5.45, 900], [4, 5.45, 900], [4, 5.45, 901]]])
    sward = np.array([[3.9, 5.0, 899.96, 0.5, 0.8]])
    result = study(cable=cable, sward=sward).query([3, 5], [1, 0], 1, 1)
    assert set(result["reasons"]) == {"cable", "sward"}
    assert result["nearby_plants"]["sward"]["height_m"] == 0.8
    assert result["gaps_m"]["cable"] == 0


def test_reserve_gate_and_road_margin():
    g = study()
    assert "gates" in g.query([0, 4], [1, 0], 0.6, 0.6)["reasons"]
    assert "road" in g.query([6, 2.55], [1, 0], 0.6, 0.6)["reasons"]


@pytest.mark.parametrize(
    ("xy", "direction", "length"),
    [
        ([0, 0], [0, 0], 1),
        ([14, 0], [1, 0], 1),
        ([0, 0], [1, 0], -1),
        ([0, 0], [math.nan, 0], 1),
    ],
)
def test_reject_invalid_and_outside(xy, direction, length):
    with pytest.raises(ValueError):
        study().query(xy, direction, length, 1)


def test_reference_yaw_keeps_off_centre_vehicle_pivot():
    r = study().reference("van", [3, 5], math.pi / 2, pad=0.05)
    assert r["xy_m"] == pytest.approx([3 - 0.034, 5 - 0.0805])
    assert r["size_m"] == pytest.approx([6.181, 2.68, 2.701])


def test_cached_register_is_required_and_wrong_cache_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(event, "ROOT", tmp_path)
    (tmp_path / "register.json").write_text('{"start":"fake"}')
    (tmp_path / "start.npz").write_bytes(b"different")
    with pytest.raises(ValueError, match="cache"):
        event.load("start")
    with pytest.raises(ValueError, match="Unknown"):
        event.load("unknown")
