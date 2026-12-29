"""Synthetic road and steep bank. No archives, game or network required."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import shoulder_seams as seams
finally:
    sys.path.pop(0)


def _road():
    stations = np.arange(6, dtype=float)
    rim = np.zeros((6, 2, 3))
    rim[:, 1, 0] = -3
    rim[:, :, 1] = stations[:, None]
    return stations, rim


@pytest.fixture
def bank():
    # Both banks have a full halo beyond all active faces.
    station, rim = _road()
    ground = []
    pavement = []
    for x in range(-3, 3):
        for y in range(5):
            quad = np.array(
                [[x, y, 0], [x + 1, y, 0], [x + 1, y + 1, 0], [x, y + 1, 0]], float
            )
            quad[:, 2] = -4 * np.maximum(quad[:, 0], 0)
            (ground if x >= 0 else pavement).extend(quad[[[0, 1, 2], [0, 2, 3]]])
    band = seams._band(station, rim, [1.24, 2.74], "right", 0.36, 0.64)
    seam = rim[[[1, 2], [2, 3]], 0]
    return np.array(ground), np.array(pavement), band, seam


def test_closed_steep_bank_counts_all_faces(bank):
    result = seams.inspect(*bank)
    assert result["ok"]
    assert result["paired_rim_edges"] == result["rim_edges"] == 2
    assert result["edges_checked"] > 2
    assert result["uncovered_m2"] == result["overlap_m2"] == 0
    assert result["max_slope_deg"] == pytest.approx(np.degrees(np.arctan(4)))
    assert result["steep_ground_faces_up_below_0_3"] == result["ground_faces"] > 0
    assert result["min_ground_triangle_altitude_m"] > 0


def test_placed_axes_and_offset_preserve_pairs(bank):
    placed = [a * [1, -1, 1] + [1032, -857, 117] for a in bank]
    assert seams.inspect(*placed, placed=True)["ok"]
    assert seams.inspect(*placed)["bad_winding_or_vertical"] > 0


def test_removed_face_leaves_uncovered_area(bank):
    ground, *rest = bank
    result = seams.inspect(np.delete(ground, 3, axis=0), *rest)
    assert not result["ok"]
    assert result["uncovered_m2"] > 0
    assert result["unpaired_edges"] == 3
    assert result["paired_rim_edges"] == 1


@pytest.mark.parametrize("rise", [0.03, 1.0e-10])
def test_step_preserves_area_but_breaks_exact_edge_pairing(bank, rise):
    ground, *rest = bank
    ground[3, :, 2] += rise
    result = seams.inspect(ground, *rest)
    assert not result["ok"]
    assert result["uncovered_m2"] == result["overlap_m2"] == 0
    assert result["unpaired_edges"] == 6
    assert result["paired_rim_edges"] == 1
    assert result["bad_winding_or_vertical"] == 0


def test_reverse_winding_is_distinct_from_opening(bank):
    ground, *rest = bank
    ground[3] = ground[3, ::-1]
    result = seams.inspect(ground, *rest)
    assert not result["ok"]
    assert result["bad_winding_or_vertical"] == 1
    assert result["same_direction_edges"] == 3
    assert result["unpaired_edges"] == 0
    assert result["uncovered_m2"] == 0


def test_coincident_duplicate_face_is_not_a_closed_seam(bank):
    ground, *rest = bank
    result = seams.inspect(np.vstack((ground, ground[[3]])), *rest)
    assert not result["ok"]
    assert result["unpaired_edges"] == 3
    assert result["overlap_m2"] == pytest.approx(0.5)


def test_t_joint_on_shared_rim_has_no_plan_hole(bank):
    ground, *rest = bank
    a, b, c = ground[3]
    mid = (a + c) / 2
    split = np.vstack(
        [np.delete(ground, 3, axis=0), np.array([[a, b, mid], [mid, b, c]])]
    )
    result = seams.inspect(split, *rest)
    assert not result["ok"]
    assert result["unpaired_edges"] == 3
    assert result["uncovered_m2"] == result["overlap_m2"] == 0


def test_expected_edges_are_not_recovered_from_existing_geometry(bank):
    ground, pave, band, seam = bank
    # A shifted expected rim must still fail even if all actual edges match.
    result = seams.inspect(ground, pave, band, seam + [0, 0, 0.01])
    assert result["unpaired_edges"] == 0
    assert result["paired_rim_edges"] == 0 and not result["ok"]


def test_side_switch_and_interpolated_interval():
    s, rim = _road()
    right = seams._band(s, rim, [1.1, 3.7], "right", 0.25, 1)
    left = seams._band(s, rim, [1.1, 3.7], "left", 0.25, 1)
    assert np.array_equal(np.unique(right[:, 1]), [1.1, 2, 3, 3.7])
    assert np.array_equal(np.unique(right[:, 0]), [-0.25, 1])
    assert np.array_equal(np.unique(left[:, 0]), [-4, -2.75])


@pytest.mark.parametrize(
    "guide,side,inside,outside",
    [
        ((0, 4), "right", 1, 1),
        ((2, 1), "left", 1, 1),
        ((1, 3), "other", 1, 1),
        ((1, 3), "right", 3, 1),
        ((1, 3), "left", 0.2, 0),
        ((1, float("nan")), "right", 1, 1),
        ((2, 5.1), "right", 1, 1),
    ],
)
def test_invalid_or_unsupported_band(guide, side, inside, outside):
    with pytest.raises(ValueError):
        seams._band(*_road(), guide, side, inside, outside)


def test_compact_registration_uses_both_edges_and_original_order():
    _, full = _road()
    rows = [0, 2, 3, 5]
    display = full[rows]
    assert np.array_equal(seams._match(full, display), rows)
    for bad in (
        display[[0, 2, 1, 3]],
        display[1:],
        display[:-1],
        display[[0, 1, 1, 3]],
    ):
        with pytest.raises(ValueError, match="compact rim"):
            seams._match(full, bad)
    display[1, 1, 2] += 0.001
    with pytest.raises(ValueError, match="compact rim"):
        seams._match(full, display)


def test_clipping_uses_faces_whose_vertices_all_lie_outside():
    v = np.array([[-3, -3, 0], [3, -3, 0], [0, 3, 0], [4, 4, 1], [4, 8, 1], [6, 7, 1]])
    f = np.arange(6).reshape(2, 3)
    assert np.array_equal(seams._crop((v, f), [-1, -1], [1, 1]), v[f[:1]])


def test_manifest_must_have_reviewed_uncropped_placement(tmp_path):
    (tmp_path / "ir").mkdir()
    path = tmp_path / "paths.json"
    path.write_text(
        json.dumps({"prepared": "ir", "report": "proof.json", "compact": True})
    )
    for failures, cropped in [(1, 0), (0, 1)]:
        report = {
            "stage": "synthetic",
            "checks": {"done": True, "failures": failures},
            "baked": {"dr2_cropped": cropped},
        }
        (tmp_path / "proof.json").write_text(json.dumps(report))
        with pytest.raises(ValueError, match="Unverified"):
            seams.review(path, [1, 2], "left")


def test_cli_failure_reports_json_and_nonzero_status(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        ["shoulder_seams", "paths.json", "--guide", "1", "3", "--side", "left"],
    )
    monkeypatch.setattr(seams, "review", lambda *args: {"ok": False})
    assert seams.main() == 1
    assert json.loads(capsys.readouterr().out) == {"ok": False}
