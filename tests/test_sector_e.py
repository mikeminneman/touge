"""Hermetic checks for the optional sector, with no survey or game data."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def e(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import sector_e

    return sector_e


def test_each_shoulder_once(e):
    from integrations.sector_e_notes import NOTES, review

    rows = review()
    assert [(r["m"], r["side"]) for r in rows] == [
        (m, s) for m in range(9050, 11300, 50) for s in "LR"
    ]
    assert len({r["note"] for r in rows}) == 90
    for bad in (
        NOTES.replace("9050", "9000"),
        NOTES.replace("open 1", "open 4"),
        NOTES + "extra",
    ):
        with pytest.raises(ValueError):
            review(bad)


def test_no_unowned_e_or_double_ownership(e):
    assert e.ownership(np.array([9049.99, 9050, 11299.99, 11300, np.nan])).tolist() == [
        False,
        True,
        True,
        False,
        False,
    ]


def test_camera_rejects_side_and_population_changes(e):
    view = {"guide": 9300, "plants": 10, "strata": [1, 2, 3]}
    pair = {
        "guide": 9300,
        "m": 9050,
        "side": "L",
        "file": "9050-L.jpg",
        "yaw": -31,
        "pitch": -7,
        "height": 1.4,
        "lateral": -1.45,
        "fov": 94,
        "views": [view, view.copy()],
    }
    e.review.inspect(pair, 9050, "L")
    for altered in (
        dict(pair, yaw=31),
        dict(pair, file="9100-L.jpg"),
        dict(pair, views=[view, dict(view, plants=9)]),
    ):
        with pytest.raises(ValueError):
            e.review.inspect(altered, 9050, "L")


def test_pin_failure_is_not_ignored(e, tmp_path):
    file = tmp_path / "wrong"
    file.write_bytes(b"bad")
    with pytest.raises(ValueError):
        e.review.check(file, "0" * 64)


def test_evidence_requires_more_than_a_clear_pixel(e):
    obs = {
        "reason": np.array([0, 0, 0, 0, 1, 0, 0, 0, 0]),
        "signals": np.array([4, 8, 16, 12, 4, 4, 4, 4, 4]),
        "protection": np.array([0, 0, 0, 1, 0, 0, 0, 0, 0]),
    }
    trial = np.array([5] * 5 + [4, 5, 5, 5])
    main = {"flags": np.array([0, 1024, 0, 0, 0, 0, 2, 0, 0])}
    opt = {"flags": np.array([0, 1024, 0, 0, 0, 0, 0, 512, 0])}
    eyes = {"seen": np.array([1] * 8 + [0])}
    accept = e.select_samples(obs, trial, main, opt, eyes)
    assert np.flatnonzero(accept).tolist() == [0, 1]


def test_all_five_old_populations_and_distance_guards(e):
    a = np.zeros(5, dtype=e.guard.DTYPE)
    a["xyz"][:, 0] = np.arange(5) * 10
    a["model"] = [7, 8, 23, 25, 28]
    offsets = np.array(list(e.MINIMUM.values()))
    xy = a["xyz"][:, :2].astype(float)
    xy[:, 1] = offsets
    d = e.old_distances(xy, a)
    assert np.allclose(np.diag(d), offsets)
    assert not e.free(d).any()
    xy[:, 1] += 0.005
    assert e.free(e.old_distances(xy, a)).all()


def corridor_axis():
    a = np.zeros((150, 10))
    a[:, 2] = np.arange(len(a), dtype=float) + 9100
    a[:, 3] = a[:, 6] = a[:, 8] = np.arange(len(a))
    a[:, 7] = 3
    a[:, 9] = -3
    return a


def test_road_hull_and_raised_shelf(e):
    a = corridor_axis()
    xy = np.array([[15.0, 0.0], [15.0, 3.2], [15.0, -3.6], [15.0, 0.0]])
    r = np.full(4, 0.25)
    heights = np.array([[0.0, 0.5], [0.9, 1.7], [0.0, 0.9], [2.2, 3.1]])
    assert e.corridor(a, xy, r).tolist() == [True, True, False, True]
    assert e.corridor(a, xy, r, heights).tolist() == [True, True, False, False]


def test_road_hull_reserves_inside_bend(e):
    a = corridor_axis()
    a[:, 4] = 8 * np.sin(a[:, 3] * np.pi / 45)
    a[:, 7] += a[:, 4]
    a[:, 9] += a[:, 4]
    p = np.array([[22.0, 0.0], [22.0, -15.0]])
    assert e.corridor(a, p, np.full(2, 0.16)).tolist() == [True, False]


def test_bend_markers_extend_to_55m_both_sides(e):
    path = np.zeros((160, 6))
    path[:, 0] = path[:, 1] = path[:, 4] = np.arange(160)
    rays = e.expanded_targets(path, [40])
    assert rays.shape == (9 * 3 * 2 * 91, 2, 3)
    step = rays[:, 1, 0] - rays[:, 0, 0]
    assert (step.min(), step.max()) == (10, 55)
    assert set(rays[:, 1, 1]) == {-1.45, 0, 1.45}


def test_soft_mow_and_outer_boundary(e):
    d = {k: np.full(6, 5.0) for k in ("hard_m", "soft_m", "pavement_m", "distance")}
    d.update(guide=np.full(6, 9320), timed=np.full(6, 9070), left=np.ones(6, bool))
    d["hard_m"][0] = 0.2
    d["soft_m"][[1, 2]] = 0.0
    d["distance"][3] = 29.8
    d["timed"][4] = 11300
    r = np.zeros(6, dtype=e.field.fit.ROW)
    r["radius"] = 0.38
    r["site"] = np.arange(6)
    r["high"] = 0.30
    r["high"][2] = 0.17
    assert e.clearance(d, r).tolist() == [False, False, True, False, False, True]


def test_stage_ir_round_trip_and_tilt(e):
    from scipy.spatial.transform import Rotation

    from integrations.sector_e_raster import extract

    d = {"xy": np.array([[1100.0, -6300.0]])}
    r = np.zeros(1, dtype=e.field.fit.ROW)
    r["role"] = "Leaf"
    r["pivot"] = 12.0
    r["quat"] = Rotation.from_euler("xyz", [0.1, -0.5, 0.7]).as_quat()
    r["width"] = 0.50
    r["scale"] = 0.75
    r["radius"] = 0.6
    r["high"] = 12.8
    data, packed = e.encode(d, r)
    assert data[0][0].startswith("sector-e-")
    assert data[0][1] == "touge_mat_leaf"
    assert packed["model"].tolist() == [27]
    assert np.allclose(packed["xyz"], [[1100, -6300, 12]])
    assert np.allclose(extract(data)[0, :4], [11, 1100, -6300, e.ORIGIN[2] + 12])
    with pytest.raises(ValueError):
        e.encode(d, np.repeat(r, 2))


def test_packed_contact_rejects_float_rock_and_growth_outside_bounds(e):
    a = np.zeros(4, dtype=e.guard.DTYPE)
    a["q"][:, 3] = 32767
    a["xyz"][:, 0] = [0, 1, 2, 3]
    a["xyz"][1, 2] = 0.05
    a["scale"] = 1
    a["radius"] = 0.75
    a["height"] = 0.7
    a["height"][3] = 0.2
    rows = np.zeros(4, dtype=e.field.fit.ROW)
    rows["role"] = "Leaf"
    rows["radius"] = 0.75
    rows["high"] = 0.7
    rows["low"] = -0.10

    def sample(xy, full):
        assert full
        v = np.zeros((len(xy), 4))
        v[:, 3] = np.where(xy[:, 0] == 2, 4, 1)
        return v

    mesh = np.array([[0.0, 0.0, -0.04], [0.0, 0.3, 0.35]])
    ok, *_ = e.contact(sample, {"Leaf": mesh}, rows, a)
    assert ok.tolist() == [True, False, False, False]


def test_mask_requires_opaque_texel_inside_triangle_above_ground(e):
    positions = np.array([[[[0.0, 0.0, 0.1], [1.0, 0.0, 0.1], [0.0, 1.0, 0.1]]]])
    uv = positions[0, :, :, :2]
    p = np.array([[0.1, 0.2, 0.0], [0.1, 0.2, 0.099], [0.6, 0.6, 0.0], [0.2, 0.2, 0.0]])
    atlas = np.zeros((1024, 1024), np.uint8)
    atlas[204, 102] = 26
    atlas[204, 204] = 25
    assert e.masks.hit(np.repeat(positions, len(p), axis=0), uv, p, atlas).tolist() == [
        True,
        False,
        False,
        False,
    ]


def test_raster_proof_rejects_loss(e):
    from integrations.sector_e_raster import summarize

    raw = [
        {
            "station": n,
            "extra_main": 7,
            "extra_both": 4,
            "road": 101,
            "road_hits": 0,
            "triangles": 3,
            "roots": 1,
        }
        for n in (0, 2)
    ]
    assert summarize(raw)["between"]["frames"] == 1
    raw[1]["road_hits"] = 1
    with pytest.raises(ValueError):
        summarize(raw)


def test_neighbour_check_inspects_farther_large_envelopes(e):
    from integrations.sector_e_audit import neighbour

    xy = np.array([[0.0, 0.0, 0.2]])
    other = np.array([[2.0, 0.0, 0.2], [3.0, 0.0, 2.0]])
    result = neighbour(xy, other)
    assert result["min_root_distance_m"] == 2
    assert result["min_edge_gap_m"] == pytest.approx(0.8)
    other[1, 2] = 2.85
    with pytest.raises(ValueError):
        neighbour(xy, other)


def test_width_warning_uses_road_arc_and_guide_before_timing(e):
    from integrations.sector_e_audit import warnings

    runs = [{"start": 10.0, "end": 15.0, "reason": "Survey review"}]
    arc = np.array([0.0, 100.0])
    guide = np.array([20.0, 220.0])
    link = np.array([[20.0, 9050.0], [220.0, 9150.0]])
    times = np.array([9055.0, 9060.0, 9064.0, 9066.0])
    report = warnings(runs, arc, guide, link, times)
    assert report["centres_in_warning"] == 2
    assert report["runs"][0]["guide"] == [40, 50]
    assert report["runs"][0]["timed"] == [9060, 9065]
    with pytest.raises(ValueError):
        warnings(runs, arc, guide, link[::-1], times)


def test_live_packet_can_reorder_but_not_drop_or_duplicate(e):
    from integrations.sector_e_audit import check_packet
    from scripts.growth_view import encode_patch

    a = [
        "sector-e-0",
        "touge_mat_leaf",
        1.0,
        877.0,
        3.0,
        0.0,
        0.0,
        0.0,
        1.0,
        1.0,
        1.0,
        1.0,
        0.6,
        0.5,
        "grass",
        "sector-e",
    ]
    b = ["sector-e-1", *a[1:]]
    aa, bb = map(encode_patch, [a, b])
    check_packet([a, b], bb + aa)
    for bad in (bb, aa + aa, bb + aa[:-1]):
        with pytest.raises(ValueError):
            check_packet([a, b], bad)
