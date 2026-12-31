"""Section A register, fallback survey, root spacing, orientation and camera guards."""

import numpy as np
import pytest
import shapely as sh

from integrations import sector_a_check as check
from integrations import sector_a_evidence as evidence
from integrations import sector_a_fit as fit
from integrations import sector_a_review as review
from integrations import sector_a_survey as a
from integrations import sector_a_views as views


def test_every_shoulder_once_in_complete_timed_order():
    rows = review.rows()
    assert len(rows) == 88
    assert (rows[0]["m"], rows[0]["side"]) == (0, "L")
    assert (rows[-1]["m"], rows[-1]["side"]) == (2150, "R")
    notes = review.NOTES.splitlines()
    notes[1] = notes[0]
    with pytest.raises(ValueError, match="Incomplete"):
        review.rows("\n".join(notes))


def test_right_camera_cannot_be_used_on_the_left():
    data = {
        "m": 0,
        "side": "L",
        "file": "0-L.jpg",
        "yaw": 31,
        "pitch": -7,
        "lateral": -1.45,
        "height": 1.4,
        "fov": 94,
    }
    with pytest.raises(ValueError, match="Wrong shoulder"):
        review.verify_pose(data, None)


def test_overlap_is_only_for_viewing_and_distance():
    t = np.array([-0.01, 0, 49.999, 50, 2199.99, 2200, 2210])
    left = np.array([True, True, False, True, False, True, False])
    counts = np.array([a.owner(t, left, m, s) for m, s in a.BINS]).sum(0)
    assert counts.tolist() == [0, 1, 1, 1, 1, 0, 0]
    with pytest.raises(ValueError, match="Outside"):
        a.owner(t, left, 2200, "L")


def test_unknown_habitat_hollow_wall_parking_and_guide_hold_stay_excluded():
    n = 13
    d = {
        k: np.full(n, 3.0)
        for k in (
            "low",
            "canopy",
            "any",
            "tree",
            "shrub",
            "hard_m",
            "pavement_m",
            "distance",
        )
    }
    d.update(
        timed=np.linspace(100, 2010, n),
        guide=np.full(n, 810.0),
        left=np.ones(n, bool),
        habitat=np.full(n, "bamboo", dtype="U8"),
        terrain=np.tile([12.0, 0.0, 0.0, 1.0], (n, 1)),
        screen=np.tile([0.0, 0.0, 12.0, 1.0], (n, 1)),
        parking=np.zeros(n, bool),
    )
    d["timed"][1] = 55
    d["guide"][2] = 1192
    d["screen"][3, 2] = 12.01
    d["screen"][4, -1] = 5
    d["parking"][5] = True
    d["habitat"][6] = "unknown"
    d["timed"][7] = 2200
    d["low"][8] = -0.01
    d["canopy"][9] = -0.1
    d["hard_m"][10] = 0
    d["pavement_m"][11] = 1.5
    d["terrain"][12, 1] = 1.2
    assert np.flatnonzero(evidence.openings(d)).tolist() == [0]


def test_valid_raw_recovery_does_not_replace_an_earlier_conflict():
    n = 11
    cache = np.zeros(n, dtype=[("owner", "u2")])
    d = {
        "terrain": np.tile([3.0, 0.5, 0.0, 1.0], (n, 1)),
        "residual": np.full(n, np.nan),
    }
    u = {
        "rgb": np.tile([88, 93, 48], (n, 5, 1)),
        "cache": cache,
        "multi": np.ones(n, bool),
        "strong": np.ones(n, bool),
        "plane": np.tile([0.1, 18, 4, 0.6, 0.5, 0, 3.04, 0.03, 5, 17], (n, 1)),
    }
    u["cache"]["owner"][1:3] = 1
    d["residual"][2] = 0.18
    u["plane"][3, 4] = -0.5
    u["plane"][4, 2] = 2
    u["plane"][5, 6] = 2.75
    u["plane"][6, 7] = 0.16
    u["plane"][7, 8:] = 0
    u["multi"][8] = False
    u["rgb"][9, :3] = 120
    u["strong"][10] = False
    short, tall = fit.signals(d, u)
    assert np.flatnonzero(short).tolist() == [0, 10]
    assert np.flatnonzero(tall).tolist() == [0]


def test_previous_large_optional_crown_can_control_over_nearer_short_patch():
    prior = np.array(
        [[0.82, 0, 0.21, 26, 0, 1], [1.2, 0, 1.67, 25, 1, 2], [3, 0, 1.8, 12, 2, 0]]
    )
    xy = np.array([[0.0, 0.0]])
    all_layers = fit.previous_cap(xy, prior)
    active = fit.previous_cap(xy, prior[prior[:, 5] != 2])
    assert all_layers[0] < 0.3 < active[0]


def test_prior_and_proposed_duplicates_fail():
    p = np.array([[1.0, 0.0], [1.0, 0.0]])
    prior = np.array([[0.2, 2, 0.5, 24, 1, 1], [5, 5, 1, 12, 2, 0]])
    with pytest.raises(ValueError, match="crowded"):
        check.root_distances(p, np.full(2, 0.5), prior)
    with pytest.raises(ValueError, match="V9"):
        check.root_distances(np.array([[0.2, 2], [7.0, 0]]), np.full(2, 0.5), prior)


def test_world_variation_has_no_reseed_when_window_or_order_changes():
    xy = np.array([[-1.0, -2.0], [1.0, 2.0], [0.0, -2.0], [11.2, 12.3]])
    for a1, b in zip(fit.texture(xy), fit.texture(xy[[3, 0]]), strict=True):
        assert np.array_equal(a1[[3, 0]], b)


def test_cannot_stack_low_and_tall_alternatives_at_one_root():
    d = {"xy": np.array([[1.0, 2.0], [1.2, 2.0], [3.0, 2.0]])}
    rows = np.zeros(4, fit.lawn.ROW)
    rows["site"] = [0, 0, 1, 2]
    rows["role"] = ["Coppice", "mow", "mow", "mow"]
    rows["high"] = [1.8, 0.16, 0.16, 0.16]
    rows["radius"] = [0.6, 0.2, 0.2, 0.2]
    keep = fit.reduce_rows(d, rows)
    assert keep["site"].tolist() == [0, 2] and keep["role"][0] == "Coppice"


def test_swept_road_keeps_the_chord_inside_a_bend_clear():
    edges = np.array(
        [
            [[0.0, 1.0], [0.0, -1.0]],
            [[4.0, 5.0], [6.0, 4.0]],
            [[10.0, 1.0], [10.0, -1.0]],
        ]
    )
    swept = views.hulls(edges, 2)
    assert len(swept) == 1
    assert sh.contains_xy(swept[0], 5.0, 0.0)
    margin = views.gap(
        sh.STRtree(swept), sh.points([[5.0, 0.0], [5.0, 8.0]]), np.array([0.35, 0.35])
    )
    assert margin[0] < 0 and margin[1] > 1.0
    with pytest.raises(ValueError, match="Missing road"):
        views.hulls(edges, 3)


def test_packed_transform_preserves_south_absolute_height_and_nonuniform_axes():
    raw = [
        "sector-a-1_2",
        "touge_mat_skirt",
        3.34,
        996.65,
        -50.03,
        0.5,
        0.5,
        -0.5,
        0.5,
        0.45,
        0.25,
        0.16,
        0.8,
        0.15,
        "grass",
        "mow",
    ]
    packed = check.quantized(raw)
    assert packed[:2] == raw[:2] and packed[14:] == raw[14:]
    np.testing.assert_allclose(raw[2:14], packed[2:14], rtol=0, atol=0.0003)
    raw[14] = "tree"
    with pytest.raises(ValueError, match="Invalid plant"):
        check.quantized(raw)
