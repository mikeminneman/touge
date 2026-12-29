"""Reject an apparent centre gap unless both source channels corroborate it."""

import hashlib
import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest

from touge import visual_grid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import center_dashes as dash
    from integrations import dash_evidence
finally:
    sys.path.pop(0)


LIMITS = [7, 11.6, 7.2, 11.8]


def observations():
    s = np.arange(100) * 0.2
    photo = np.where((s >= 7) & (s < 11.6), 6.0, 44.0)
    ratio = np.where((s >= 7.2) & (s < 11.8), 1.01, 1.8)
    return {
        "lo": 0,
        "photo": photo,
        "ratio": ratio,
        "observed": np.ones(len(s), bool),
        "held_s": s,
        "held_ratio": ratio.copy(),
    }


def geometry():
    along = np.arange(37) * 0.5
    s = np.repeat(along, 5)
    d = np.tile([-0.8, -0.1, 0, 0.1, 0.8], len(along))
    points = np.column_stack([s, d + 0.01 * np.sin(s)])
    v = np.column_stack(
        [points[:, 0], 900 + 0.02 * s - 0.03 * d, -points[:, 1]]
    ).astype("<f4")
    faces = visual_grid._faces(len(along), 5)
    white = np.isin((faces % 5).min(1), [1, 2])
    return [points, faces[white], points.reshape(-1, 5, 2), s, d, along, LIMITS], (
        v,
        faces[~white],
        faces[white],
    )


def fixture():
    inputs, arrays = geometry()
    ids, row = dash.select(*inputs)
    row.update(
        evidence=dash_evidence.measure(observations(), LIMITS),
        limits_m=LIMITS,
        flagged_samples=3,
        faces=ids.tolist(),
    )
    v, _, p = arrays
    gap = {
        "limits_m": LIMITS,
        "triangles": len(ids),
        "positions_sha256": hashlib.sha256(v[p[ids]].tobytes()).hexdigest(),
    }
    return [row], {"gap": [gap]}, arrays, (37, 5)


def test_overlapping_bounds_snap_inward_to_shared_complete_caps():
    rows, config, arrays, shape = fixture()
    assert rows[0]["caps_m"] == [7.5, 11.5]
    np.testing.assert_allclose(rows[0]["widths_m"], [0.2, 0.2])
    result = dash._mask(rows, config, arrays, shape, None)
    assert result["open_interior_edges"] == 0 and result["paired_edges"] > 0
    assert result["dash_length_m"] == 4 and result["dash_area_m2"] == pytest.approx(0.8)
    assert result["triangles"] == result["dash_triangles"] == 32
    both = dash._mask(rows, config, arrays, shape, {"faces": [0, 1]})
    assert both["triangles"] == 34 and both["dash_triangles"] == 32
    with pytest.raises(ValueError, match="duplicate"):
        dash._mask(rows, config, arrays, shape, {"faces": [result["faces"][0]]})


@pytest.mark.parametrize(
    "bad",
    ["missing", "dark", "weak", "lit", "LP", "held", "held_count", "end", "phase"],
)
def test_absence_alone_is_not_evidence_for_suppression(bad):
    x = observations()
    limits = LIMITS.copy()
    if bad == "missing":
        x["observed"][45] = False
    if bad == "dark":
        x["photo"][12:34] = 5
    if bad == "weak":
        x["ratio"][60:80] = 1.15
    if bad == "lit":
        x["photo"][41] = 24
    if bad == "LP":
        x["ratio"][41] = 1.4
    if bad == "held":
        x["held_ratio"][35:61] = 1.8
    if bad == "held_count":
        x["held_s"][35:60] = 1.0
    if bad == "end":
        limits[3] += 1
    if bad == "phase":
        limits[2] += 0.08
    with pytest.raises(ValueError, match="dash|ground"):
        dash_evidence.measure(x, limits)


@pytest.mark.parametrize(
    "issue", ["hole", "one_side", "wrong_direction", "missing_row"]
)
def test_gap_cannot_be_cut_on_a_partial_stripe(issue):
    inputs, _ = geometry()
    s = inputs[3]
    if issue == "hole":
        inputs[1] = np.delete(
            inputs[1], np.flatnonzero(s[inputs[1]].min(1) == 9)[0], axis=0
        )
    if issue == "one_side":
        inputs[4][inputs[4] < 0] -= 0.2
    if issue == "wrong_direction":
        inputs[2] = inputs[2][:, ::-1]
    if issue == "missing_row":
        inputs[5][18] = 80
    with pytest.raises(ValueError, match="dash|centre"):
        dash.select(*inputs)


@pytest.mark.parametrize(
    "issue", ["stale", "warning", "evidence", "clip", "order", "split"]
)
def test_stale_or_overlapping_transfers_fail_before_bake(issue):
    rows, cfg, arrays, shape = fixture()
    if issue == "stale":
        cfg["gap"][0]["positions_sha256"] = "0" * 64
    if issue == "warning":
        rows[0]["flagged_samples"] = -1
    if issue == "evidence":
        rows[0]["evidence"]["before"]["held"] = 1
    if issue == "clip":
        rows[0]["caps_m"][0] = 6.9
    if issue == "order":
        rows[0]["faces"].reverse()
    if issue == "split":
        rows[0]["widths_m"][1] = 0.09
    with pytest.raises(ValueError, match="ash"):
        dash._mask(rows, cfg, arrays, shape, None)


def test_combined_transfer_uses_only_one_helper_and_its_own_register(tmp_path):
    private = tmp_path / "touge-vista-src/tools/acr-ref/Visuals.cs"
    private.parent.mkdir(parents=True)
    private.write_text(
        """const string layer = "touge_vista";
        string ApronHash(string file);
        var glb = new Glb(gutterGround);
        AddTri(target, Add(a0), Add(b0), Add(c0));
        var edgeStrips = edges?.Cut();
        int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");""",
        encoding="utf8",
    )
    dash.patch(
        private,
        {
            "sha256": "a" * 64,
            "stage_sha256": "b" * 64,
            "surface_sha256": "c" * 64,
            "layer": "touge_gutter",
            "collision_changed": False,
            "triangles": 34,
        },
    )
    source = private.read_text(encoding="utf8")
    assert source.count("forkPaint.Transfer(") == 1
    assert source.count("touge_center_dashes") == 2
    assert "touge_fork_paint" not in source


def test_only_approved_contiguous_sequence_is_registered():
    cfg = tomllib.loads(
        (dash.apron.ROOT / "routes/skyline.center-dashes.toml").read_text(
            encoding="utf8"
        )
    )
    limits = np.array([g["limits_m"] for g in cfg["gap"]])
    assert limits.shape == (22, 4) and limits.min() >= 8229.6 and limits.max() <= 8445
    assert np.all(abs(np.diff(limits[:, 0]) - 10) <= 1)
    assert sum(g["triangles"] for g in cfg["gap"]) == 632


def test_report_binds_both_material_changes_to_one_mask(tmp_path, monkeypatch):
    info = {
        "sha256": "d" * 64,
        "stage": "skyline",
        "input_paint": 100,
        "triangles": 34,
        "layer": "touge_gutter",
        "surface_sha256": "a" * 64,
        "dash_triangles": 32,
        "fork_triangles": 2,
        "dash_area_m2": 0.8,
        "dash_length_m": 4,
        "warning": dash.WARNING,
    }
    monkeypatch.setattr(dash, "check", lambda path, mode: (info, None))
    (tmp_path / "stage.json").write_text(
        json.dumps({"surfaces": [{"code": "RoadLine", "triangles": 400}]}),
        encoding="utf8",
    )
    transfer = {
        "input_road": 200,
        "output_road": 234,
        "input_paint": 100,
        "output_paint": 66,
        "sha256": info["sha256"],
        "triangles": 34,
        "checked_corners": 300,
        "collision_changed": False,
        "planar_fallbacks": 1,
    }
    visual = {
        "road": "234 triangles",
        "sections": ["terrain:lining_paint"],
        "materials": ["MI_lining_paint"],
        "touge_gutter_surface_sha256": info["surface_sha256"],
        dash.LAYER: transfer,
    }
    report = {
        "cell": {"visuals": visual},
        "stage": "skyline",
        "baked": {"dr2_triangles_per_material": {"RoadLine": 400}},
    }
    assert dash.verify(tmp_path, report, include_fork=True)["fork_triangles"] == 2
    for bad in [
        {"sha256": "x"},
        {"checked_corners": 100},
        {"collision_changed": True},
        {"output_road": 232},
    ]:
        visual[dash.LAYER] = {**transfer, **bad}
        with pytest.raises(ValueError, match="inconsistent"):
            dash.verify(tmp_path, report, include_fork=True)


def test_ortho_cache_is_independent_of_builder_working_directory(tmp_path, monkeypatch):
    survey_dir = tmp_path / "data" / "processed" / "skyline"
    builder = tmp_path / "private" / "builder"
    builder.mkdir(parents=True)
    monkeypatch.chdir(builder)
    expected = tmp_path / "data/raw/2019/LP/Ortho/08/MF/91/08MF9100.zip"
    assert dash_evidence.ortho_path(survey_dir, "08MF9100") == expected
    with pytest.raises(ValueError, match="sheet"):
        dash_evidence.ortho_path(survey_dir, "../f.zip")
