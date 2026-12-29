"""In-plane visual flanks on a sloped road with an existing white centre."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import flank_paint as flank
finally:
    sys.path.pop(0)


PLACEMENT = {"theta_deg": 31, "cx": 2, "cz": 3, "tx": -5150, "tz": 1040, "dy": -475}


def guide():
    s = np.arange(0.0, 6.1, 0.5)
    fit = {
        "s": s,
        "xy": np.column_stack([100 + s, 200 + s * 0]),
        "flags": s % 1 > 0,
        "single_lane": [[8, 11]],
    }
    config = {"offsets_m": [-0.275, 0.275], "width_m": 0.13}
    trial = {"guide_m": [0.5, 5.5]}
    corners = []
    for x in [0.275, -0.275]:
        corners.extend(
            [
                [0.5, x + 0.065],
                [5.5, x + 0.065],
                [5.5, x - 0.065],
                [0.5, x - 0.065],
                [0.5, x + 0.065],
            ]
        )
    trial["mask_sha256"] = flank._digest(np.rint(np.array(corners) * 1e6).astype("<i8"))
    return fit, np.array([100, 200]), config, trial


def surface():
    p = np.array(
        [
            [x, 904 + x * 0.03 + z * 0.05, z]
            for x in range(7)
            for z in [1.0, 0.1, -0.1, -1.0]
        ],
        dtype="<f4",
    )
    f = np.array(
        [
            face
            for x in range(6)
            for k in range(3)
            for i in [x * 4 + k]
            for face in [[i, i + 4, i + 5], [i, i + 5, i + 1]]
        ],
        dtype="<u4",
    )
    white = np.arange(len(f)) % 6 // 2 == 1
    return p, f[~white], f[white], (7, 4)


def test_sparse_split_preserves_original_vertices_seams_white_and_height():
    p, f, white, shape = surface()
    before = [a.copy() for a in (p, f, white)]
    fit, ref, config, trial = guide()
    expected, masks, stats = flank.footprints(fit, ref, config, trial)
    assert stats["samples"] == 11 and stats["flagged_samples"] == 6
    assert stats["route_flags_sha256"] == flank._digest(fit["flags"])
    parents = f[sh.intersects(sh.union_all(masks), sh.polygons(p[f][:, :, [0, 2]]))]
    trial.update(
        source_triangles=len(parents), positions_sha256=flank._digest(p[parents])
    )
    patch, report = flank.split(p, f, white, shape, expected, masks, trial, PLACEMENT)
    for old, current in zip(before, (p, f, white), strict=True):
        np.testing.assert_array_equal(current, old)
    out = np.vstack([p, patch["append_points"]])
    after = np.vstack([f, patch["append_faces"]])
    after[patch["replace"]] = patch["replacement_faces"]
    np.testing.assert_array_equal(out[white], p[white])
    np.testing.assert_allclose(
        out[:, 1], 904 + out[:, 0] * 0.03 + out[:, 2] * 0.05, atol=0.0001, rtol=0
    )
    assert report["area_m2"] == pytest.approx(1.3, abs=0.00001)
    assert report["output_paired_edges"] == flank.paint_ir.verify_edges(
        np.vstack([after, white]), shape
    )
    assert report["minimum_placed_area_mm2"] > 0
    assert report["minimum_up_component"] > 0.99
    for side in report["bands_right_left"]:
        assert side["clearance_m"] == pytest.approx(0.11)
    with pytest.raises(ValueError, match="flank|Flank"):
        flank.coverage(out, after, patch["flank_ids"][1:], white, masks, expected)
    with pytest.raises(ValueError, match="approached white"):
        flank.coverage(
            out, after, patch["flank_ids"], after[patch["flank_ids"]], masks, expected
        )
    with pytest.raises(ValueError, match="Unregistered"):
        flank.split(
            p,
            f,
            white,
            shape,
            expected,
            masks,
            {**trial, "positions_sha256": "x"},
            PLACEMENT,
        )
    with pytest.raises(ValueError, match="seam"):
        flank.split(p, f, white[:-1], shape, expected, masks, trial, PLACEMENT)


@pytest.mark.parametrize(
    "change", ["shift", "missing", "narrow", "wrong_width", "bad_station"]
)
def test_mask_is_registered_on_full_guide(change):
    fit, ref, config, trial = guide()
    if change == "shift":
        fit["xy"][5, 1] += 0.01
    if change == "missing":
        fit["s"][5] += 0.02
    if change == "narrow":
        fit["single_lane"] = [[5.5, 8]]
    if change == "wrong_width":
        config["width_m"] += 0.001
    if change == "bad_station":
        trial["guide_m"] = [1.0, 5.5]
    with pytest.raises(ValueError, match="station|changed"):
        flank.footprints(fit, ref, config, trial)


def test_cm_conversion_can_invert_an_otherwise_valid_tarmac_triangle():
    p = np.array(
        [
            [-179.01046752929688, 0, 203.33172607421875],
            [-179.6020050048828, 0, 204.3352813720703],
            [-179.60060119628906, 0, 204.3330841064453],
        ],
        dtype="<f4",
    )
    placement = {
        "theta_deg": 66,
        "dy": -479,
        "cx": 1739.4946551744506,
        "cz": 4228.4396321924505,
        "tx": -645.4858907754333,
        "tz": -111.61082682156677,
    }
    assert np.cross(p[1] - p[0], p[2] - p[0])[1] > 0
    with pytest.raises(ValueError, match="Inverted"):
        flank.check_placement(p, np.array([[0, 1, 2]]), placement)
    p[2] = p[1]
    with pytest.raises(ValueError, match="Collapsed"):
        flank.check_placement(p, np.array([[0, 1, 2]]), placement)


def test_height_lookup_rejects_tiny_determinants_and_steep_surfaces():
    pos = dict.fromkeys(PLACEMENT, 0.0)
    tri = np.array([[0, 1, 2]])
    tiny = np.array([[0, 0, 0], [0.000001, 0, 0], [0, 0, -0.000001]])
    with pytest.raises(ValueError, match="flat"):
        flank.check_placement(tiny, tri, pos)
    steep = np.array([[0, 0, 0], [0.5, 2, 0], [0, 0, -0.5]])
    with pytest.raises(ValueError, match="steep"):
        flank.check_placement(steep, tri, pos)
    pos["world"] = {"min_x": -1, "max_x": 1, "min_z": -0.2, "max_z": 1}
    with pytest.raises(ValueError, match="placement bounds"):
        flank.check_placement(steep, tri, pos)


def test_replay_detects_a_stale_report_and_rehashed_mask(monkeypatch, tmp_path):
    args = (
        tmp_path / "ir",
        tmp_path / "fit",
        tmp_path / "study",
        "core",
        tmp_path / "report",
    )
    sample = np.array([3, 5], dtype="<u4")
    monkeypatch.setattr(
        flank, "compute", lambda *_: ({"flank_ids": sample}, {"flags": 7})
    )
    for bad in args[:2]:
        with pytest.raises(ValueError, match="separate"):
            flank.run(*args[:2], bad / "render", *args[3:])
    original = flank.run(*args)
    assert flank.run(*args, check=True) == original
    file = args[2] / "touge_flank_paint_core.npz"
    np.savez_compressed(file, flank_ids=sample + 1)
    with pytest.raises(ValueError, match="Stale"):
        flank.run(*args, check=True)
    original["patch_sha256"] = flank.project.sha(file)
    file.with_suffix(".json").write_text(json.dumps(original))
    with pytest.raises(ValueError, match="replay"):
        flank.run(*args, check=True)
