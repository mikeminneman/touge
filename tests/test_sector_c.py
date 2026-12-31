"""Small, synthetic fixtures independent of the private Skyline data."""

import json

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from integrations import sector_c as sector
from integrations import sector_c_camera as camera
from integrations import sector_c_check as check
from integrations import sector_c_returns as lidar
from integrations import sector_c_review as review
from integrations import sector_c_sites as sites


def test_complete_sweep_requires_each_side_once():
    ledger = review.parse(review.NOTES)
    assert len(ledger) == 92
    assert sum(r["kind"] == "uncertain" for r in ledger) > 0
    broken = review.NOTES.replace("4500|L|", "4500|R|")
    with pytest.raises(ValueError, match="duplicated"):
        review.parse(broken)
    with pytest.raises(ValueError, match="Incomplete"):
        review.parse(review.NOTES.replace("thin|2|", "thin|4|"))


def test_half_open_stations_own_every_seam_once():
    t = np.array([4499.996, 4500.0, 4500.5, 6799.9, 6800.0, 6800.01])
    masks = [sites.inside(area, t) for area in [(2200, 4500), sites.AREA, (6800, 9050)]]
    assert np.all(np.sum(masks, axis=0) == 1)
    assert masks[1].tolist() == [False, True, True, True, False, False]


def test_collision_uses_stage_enu_and_absolute_las_height_once():
    raw = np.array([[6.0, sites.ORIGIN[2] + 2.5, -9.0]])
    assert np.allclose(sites.collision_positions(raw), [[6.0, 9.0, 2.5]])


def test_multiple_hits_in_one_quarter_square_cannot_meet_minimum():
    h = np.array(
        [0.21, 0.33, 0.34, 0.5, 0.48, 1.0, 1.06, 2.13, 2.9, 3.8, 4.0, 7.0, 44.8, 45.0]
    )
    sub = np.array([0, 0, 0, 1, 2, 4, 5, 6, 7, 8, 9, 9, 10, 11])
    d = lidar.support(np.zeros(len(h), int), h, sub, 2)
    assert d["low"].tolist() == [3, 0]
    assert d["low_m"].tolist() == [0.34, 0.0]
    assert d["understory_m"].tolist() == [1.0, 0.0]
    assert d["middle_m"].tolist() == [2.13, 0.0]
    assert d["upper"].tolist() == [2, 0]
    assert d["upper_m"].tolist() == [0.0, 0.0]


def test_wrong_terrain_or_missing_low_returns_cannot_unlock_companion():
    n = 7
    d = {
        "xy": np.zeros((n, 2)),
        "low": np.full(n, 3),
        "obs": np.full((n, 4), 5),
        "space": np.full(n, 0.82),
        "grade": np.full(n, 0.4),
        "exposed": np.zeros(n, bool),
        "clear": np.ones(n, bool),
        "habitat": np.full(n, "wood"),
        "paved": np.full(n, 4.0),
    }
    v = {
        "soil": np.full(n, 3),
        "upper": np.full(n, 8),
        "low_m": np.full(n, 0.56),
        "bias": np.zeros(n),
        "rms": np.full(n, 0.04),
    }
    v["low_m"][1] = 0
    v["rms"][2] = 0.15
    d["paved"][3] = 16.0
    v["soil"][4] = 2
    v["bias"][5] = -0.10
    selected = sector.understory(d, v, [6])[0]
    assert selected.tolist() == [True, False, False, False, False, False, False]


def test_radius_budget_checks_more_than_nearest_pivot_and_reserves_trunk():
    old = np.array(
        [[0.55, 0, 0.15, 0, 1], [0.65, 0, 0.93, 1, 24], [3.0, 0, 4.4, 2, 13]]
    )
    xy = np.array([[0.0, 0.0], [0.25, 0.0], [3.0, 0.66], [3.0, 1.0]])
    gap, nearest = sites.free_radius(xy, old)
    assert nearest[0] == pytest.approx(0.55)
    assert gap[0] == pytest.approx(2 * 0.65 - 0.93 - 0.025)
    assert gap[1] <= 0 and gap[2] <= 0
    assert gap[3] == pytest.approx(1.3)


def test_close_small_pivots_and_large_overlaps_are_held():
    xy = np.array([[0.0, 0.0], [0.32, 0.0], [1.31, 0.0], [2.0, 0.0]])
    radii = np.array([0.22, 0.22, 0.75, 0.65])
    keep = sector.separate(xy, radii, np.array([1.0, 0.0, 4.0, 2.0]))
    assert keep.tolist() == [True, False, True, False]
    check.new_spacing(xy[keep], radii[keep])
    for rows in [slice(0, 2), slice(2, 4)]:
        with pytest.raises(ValueError, match="Overlapping"):
            check.new_spacing(xy[rows], radii[rows])


def test_boundary_checks_cartesian_distance_even_on_corners(tmp_path):
    def rec(x, r):
        return [
            "a",
            "b",
            x,
            970.0,
            -6.0,
            0.0,
            0.0,
            0.0,
            1.0,
            1.0,
            1.0,
            1.0,
            r,
            0.6,
            "grass",
            "understory",
        ]

    peer = tmp_path / "plants.jsonl"
    peer.write_text(json.dumps(rec(0.99, 1.20)) + "\n")
    assert check.boundary([rec(0.0, 0.68)], peer)["minimum_spare_m"] == pytest.approx(
        0.0375
    )
    with pytest.raises(ValueError, match="Seam"):
        check.boundary([rec(0.1, 0.68)], peer)


def test_rolled_nonuniform_ir_frame_and_binary_packet_agree():
    p = np.zeros(1, dtype=sector.fit.ROW)
    p["type"] = 3
    p["role"] = "understory"
    p["width"] = 0.43
    p["scale"] = 0.74
    p["pivot"] = 15.4
    p["radius"] = 0.79
    p["high"] = 15.87
    p["quat"] = Rotation.from_euler("xyz", [0.2, -0.13, 0.8]).as_quat()
    d = {"xy": np.array([[-5.1, 8.7]])}
    records = sector.pack(p, d)
    frame = sites.src.transforms([r[2:12] for r in records])
    encoded = check.packets(records)
    tip = np.array([[0.85, 0.13, 0.51]])
    cpu = tip @ frame[0, 3:].reshape(3, 3)
    web = sector.MOTION.oriented(encoded, tip)[1][0]
    assert np.allclose(cpu, web, atol=0.00028)
    assert np.allclose(
        frame[0, :3] - [0, 0, sites.ORIGIN[2]], encoded["xyz"][0], atol=1e-5
    )
    assert encoded["model"][0] == 27
    assert records[0][0] == "sector-c--510000_870000"


def test_real_corners_control_rotated_vertical_and_radial_extents():
    foot = np.array([[0.0, 0.0, -0.1], [0.2, 0.7, 1.0]])
    mat = Rotation.from_euler("x", 0.3).as_matrix()[None]
    q = foot @ mat[0].T
    radius, low, high = sector.solve(np.zeros((1, 2)), np.array([2.0]), mat, foot)
    assert radius[0] == pytest.approx(np.linalg.norm(q[:, :2], axis=1).max() + 0.022)
    assert low[0] == pytest.approx(2 + q[:, 2].min() - 0.022)
    assert high[0] == pytest.approx(2 + q[:, 2].max() + 0.022)


def test_unchanged_camera_window_uses_every_original_lookback():
    axis = np.zeros((401, 3))
    axis[:, 2] = np.arange(401) * 0.8
    stations, here = camera.window(axis, [120.0, 200.0])
    assert here[0] == 150 and here[-1] == 249
    assert stations[0] == 25 and stations[-1] == 370
    for index in range(0, len(axis) - 1, 5):
        if np.any((here >= index) & (here < index + 125)):
            assert index in stations


def test_mask_score_keeps_exposure_in_other_views_and_denominator():
    a = np.array([(3, 1, 2), (3, 0, 3), (0, 0, 0)], dtype=camera.evidence.VIEW)
    b = np.array([(3, 1, 2), (3, 2, 1), (0, 0, 0)], dtype=camera.evidence.VIEW)
    result = camera.metrics(a, b)
    assert result["all"] == [2, 1, 0, 2, 2]
    assert result["25-60"] == [2, 2, 1, 2, 1]
    assert result["60-100"] == [0, 0, 0, 0, 0]
    b["seen"][0] = 1
    with pytest.raises(ValueError, match="denominator"):
        camera.metrics(a, b)
    with pytest.raises(ValueError, match="earlier cover"):
        camera.metrics(a, np.array([(3, 0, 2), a[1], a[2]], dtype=a.dtype))


def test_new_probe_retains_population_and_all_layer_road_probes():
    code = camera.instrument()
    for hook in (
        'Stems(Work+"/supplement.bin",true)',
        'Write(Work+"/combined.bin",pairedGround)',
        'Write(Work+"/reference.bin",data)',
        "contacts.Add((current,i))",
    ):
        assert code.count(hook) == 1


def test_changed_section_cannot_become_the_registered_option(tmp_path):
    (tmp_path / "plants.jsonl").write_bytes(b"[]\n")
    with pytest.raises(ValueError, match="fresh review"):
        check.issue(tmp_path, tmp_path / "unreleased")
    assert not (tmp_path / "unreleased").exists()
