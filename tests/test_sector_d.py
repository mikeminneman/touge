from pathlib import Path

import numpy as np
import pytest

from integrations import sector_d as d
from integrations import sector_d_check as check
from integrations import sector_d_levels as levels
from integrations import sector_d_review as review
from touge import ground_art


def test_completed_visual_review_and_unique_ownership():
    notes = Path("docs/SECTOR_D.md").read_text(encoding="utf-8")
    entries = review.observations(notes)
    assert len(entries) == 90 and {r["side"] for r in entries} == {"L", "R"}
    assert entries[0]["m"] == 6800 and entries[-1]["m"] == 9000
    timed = np.array([6799.999, 6800, 9049.999, 9050])
    assert review.interval(timed).tolist() == [False, True, True, False]
    with pytest.raises(ValueError):
        review.observations(notes.replace("| 6800 | L |", "| 6800 | R |"))
    with pytest.raises(ValueError):
        review.observations(notes.replace("| 9000 | R |", "| 9050 | R |"))


def test_streaming_class_one_only_and_layout_guard(tmp_path):
    cloud = tmp_path / "source.npz"
    p = np.arange(18, dtype=float).reshape(-1, 3)
    labels = np.array([2, 1, 255, 1, 1, 2], np.uint8)
    np.savez_compressed(cloud, p=p, cls=labels)
    assert np.array_equal(np.vstack(list(levels.points(cloud, 2))), p[labels == 1])
    np.savez_compressed(cloud, p=p, cls=labels[:-1])
    with pytest.raises(ValueError, match="layout"):
        list(levels.points(cloud, 2))


def census():
    xy = np.array([[31.1, -0.25], [32.9, -0.25]])
    grid = ground_art.Grid.along(xy)
    ids = grid.index(xy)
    field = ground_art.empty_field(grid.size)
    field["height"][ids] = 1000
    field["ok"][ids] = True
    field["owner"][ids] = [1, 2]
    field["low"][ids] = [3, 0]
    field["middle"][ids] = [0, 4]
    field["upper"][ids] = [3, 7]
    return (
        grid,
        ids,
        field,
        np.array(
            [
                [31.01, -0.25, 1000.2],
                [31.34, -0.25, 1000.4],
                [31.62, -0.25, 1000.6],
                [32.01, -0.25, 1001.0],
                [32.34, -0.25, 1001.3],
                [32.85, -0.25, 1001.5],
                [32.97, -0.25, 1003.5],
                [32.97, -0.25, 1006.5],
                [32.51, -0.25, 1006.1],
            ]
        ),
    )


def test_overlapping_sheets_cannot_double_count_or_inflate_the_lower_band():
    grid, ids, field, p = census()
    rise = levels.measure(grid, field, ids, lambda _: [p[:4], p[4:]])
    assert np.allclose(rise, [[0.2, 0, 0], [0, 1.3, 1.0]])
    assert np.array_equal(rise, levels.measure(grid, field, ids, lambda _: [p[::-1]]))
    field["middle"][ids[1]] -= 1
    with pytest.raises(ValueError, match="Plant-band"):
        levels.measure(grid, field, ids, lambda _: [p])


def test_survey_support_requires_three_distinct_quarters_and_holds_at_precision_limit():
    grid, ids, field, p = census()
    p[:3, 0] = 31.1
    assert levels.measure(grid, field, ids, lambda _: [p])[0, 0] == 0
    p[1, 0] = 31.4
    p[2, 0] = 31.7
    p[2, 2] = 1000.150001
    assert levels.measure(grid, field, ids, lambda _: [p])[0, 0] == 0


def test_stable_position_and_exclusion_of_unreviewed_cells():
    z = np.zeros((2, 2, 64), dtype=np.uint8)
    a = {
        "trial": z + 5,
        "ev": {"signals": z.copy(), "reason": z.copy()},
        "pair": {"top": z.copy(), "brush": z.copy()},
        "view": {"seen": z + 1},
        "xy": np.zeros((*z.shape, 2)),
    }
    a["ev"]["signals"][:, :, 4] = 8
    first = d.seeds(a)
    assert first.shape == (4, 2)
    a["trial"][0] = 0
    assert np.array_equal(d.seeds(a), first)
    a["pair"]["brush"][1] = 1
    assert len(d.seeds(a)) == 0


def test_all_envelopes_have_positive_clearance_including_large_distant_crowns():
    old = np.array([[0, 0, 850, 0.2, 0.3], [2, 0, 850, 2.0, 2.3]])
    free = d.available(np.array([[0.0, 0], [0.322, 0], [0.8, 0]]), old)
    assert free[0] < 0 and free[1] < 0
    assert np.isclose(free[2], 0.398)
    with pytest.raises(ValueError, match="Old canopy"):
        check.separations(np.array([[0.8, 0], [4, 0]]), np.array([0.4, 0.1]), old)


def test_vertical_limit_and_road_margin_are_separate_guards():
    rows = np.zeros(3, dtype=d.field.fit.ROW)
    rows["site"] = np.arange(3)
    rows["radius"] = 0.38
    rows["high"] = [0.8, 0.6, 0.45]
    data = {
        "terrain": np.zeros((3, 4)),
        "elevated": np.array([1.0, 0.55, 0.55]),
        "space": np.ones(3),
        "pavement_m": np.array([1.8, 3.0, 3.0]),
    }
    assert d.edge_clearance(rows, data).tolist() == [False, False, True]


def test_packed_frames_are_read_independently_and_contact_is_per_vertex():
    model = {"touge_mat_leaf": np.array([[0.2, 0.1, -0.02], [0.4, 0, 0.6]])}
    row = [
        "sector-d-100000_-300000",
        "touge_mat_leaf",
        1.0,
        float(d.ORIGIN[2]),
        3.0,
        0.0,
        0.0,
        0.0,
        1.0,
        1.0,
        1.0,
        1.0,
        0.415,
        0.615,
        "grass",
        "sector-d",
    ]
    names, frame, _, _ = check.parse([row], model)
    assert np.array_equal(frame[0, :2], [1.0, -3.0])

    def flat(xy):
        assert np.allclose(xy, [[1.2, -3.1]])
        return np.zeros(len(xy))

    assert np.allclose(check.feet(flat, names, frame, model), 0.02)
    with pytest.raises(ValueError, match="Floating"):
        check.feet(lambda xy: flat(xy) - 0.025, names, frame, model)
    row[12] = 0.4
    with pytest.raises(ValueError, match="Envelope"):
        check.parse([row], model)


def test_seam_guard_across_candidate_files():
    p = np.array([[1.0, -3.0]])
    other = ["id", "template", 1.0, 880.0, 3.5, *([1] * 7), 0.55]
    with pytest.raises(ValueError, match="Boundary spacing"):
        check.crossing(p, np.array([0.47]), [other])
    other[4] = 4.0
    assert check.crossing(p, np.array([0.47]), [other])["nearest_m"] == 1.0
