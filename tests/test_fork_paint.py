"""White-to-road transfer succeeds only inside reviewed unbroken strips."""

import json
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest

from touge import paint_ir, survey, visual_grid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import fork_paint as fork
finally:
    sys.path.pop(0)


def stripe():
    # Curved edge with a rise and crossfall. Every face initially has a mate.
    u, j = np.indices((11, 4)).reshape(2, -1)
    v = np.array([0, 1, 1.15, 1.6])[j] + 0.04 * np.sin(u)
    points = np.column_stack((u, 900 + 0.03 * u - 0.02 * v, -v)).astype("<f4")
    uv = np.column_stack((u, v))
    full = visual_grid._faces(11, 4)
    mask = np.min(full % 4, axis=1) == 1
    gap = {
        "side": "left",
        "u_m": [1.3, 8.7],
        "v_m": [0.9, 1.3],
        "visible_cells": 120,
        "faint_cells": 0,
    }
    return points, uv, full[~mask], full[mask], gap


@pytest.mark.parametrize("side", ["left", "right"])
def test_only_whole_transverse_cells_change_material_without_moving_corners(side):
    points, uv, road, white, gap = stripe()
    if side == "right":
        uv[:, 1] *= -1
        gap.update(side=side, v_m=[-1.3, -0.9])
    original = points.copy(), road.copy(), white.copy()
    ids, review = fork.select(uv, white, gap)
    assert review["triangles"] == 12
    assert review["area_m2"] == pytest.approx(0.9)
    assert review["cap_u_m"] == [2, 8]
    new_road, new_white = fork.partition(road, white, ids)
    np.testing.assert_array_equal(new_road[: len(road)], road)
    np.testing.assert_array_equal(new_road[len(road) :], white[ids])
    np.testing.assert_array_equal(new_white, np.delete(white, ids, axis=0))
    for after, before in zip([points, road, white], original, strict=True):
        assert after.tobytes() == before.tobytes()
    assert paint_ir.verify_edges(
        np.vstack([road, white]), (11, 4)
    ) == paint_ir.verify_edges(np.vstack([new_road, new_white]), (11, 4))
    with pytest.raises(ValueError, match="seam"):
        paint_ir.verify_edges(np.vstack([new_road[:-1], new_white]), (11, 4))


@pytest.mark.parametrize(
    "issue",
    [
        "wrong_side",
        "no_returns",
        "marking",
        "partial",
        "narrow",
        "dash",
        "branch",
        "too_long",
    ],
)
def test_reject_unsupported_caps_and_discontinuous_styles(issue):
    _, uv, _, white, gap = stripe()
    if issue == "wrong_side":
        gap.update(side="right")
    if issue == "no_returns":
        gap.update(visible_cells=0)
    if issue == "marking":
        gap.update(faint_cells=1)
    if issue == "partial":
        gap.update(v_m=[1.0, 1.1])
    if issue == "narrow":
        gap.update(u_m=[1.2, 2.2])
    if issue == "too_long":
        gap.update(u_m=[1.0, 16.0])
    if issue == "dash":
        white = white[(white // 4).min(1) != 4]
    if issue == "branch":
        white = np.vstack([white, [17, 21, 16]])
    with pytest.raises(ValueError, match="stripe|Fork|fork|paint"):
        fork.select(uv, white, gap)


@pytest.mark.parametrize("ids", [[1, 1], [-1, 0], [20], [3, 2], [1.5], []])
def test_cannot_duplicate_reorder_or_remove_unlisted_triangles(ids):
    _, _, a, b, _ = stripe()
    with pytest.raises(ValueError, match="indices"):
        fork.partition(a, b, ids)


def metadata():
    return {
        "stage": "skyline",
        "layer": "touge_gutter",
        "stage_sha256": "a" * 64,
        "surface_sha256": "b" * 64,
        "sha256": "c" * 64,
        "collision_changed": False,
        "triangles": 12,
        "input_paint": 20,
        "area_m2": 0.9,
        "warning": fork.WARNING,
    }


def source(name="gutterGround"):
    return f"""const string layer = "touge_vista";
        string ApronHash(string file);
        var glb = new Glb({name});
        AddTri(target, Add(a0), Add(b0), Add(c0));
        var edgeStrips = edges?.Cut();
        int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");"""


@pytest.mark.parametrize(
    "layer,glb", [("touge_gutter", "gutterGround"), ("touge_apron", "apronGround")]
)
def test_transfer_is_private_hash_bound_and_after_edge_cut(tmp_path, layer, glb):
    private = tmp_path / "touge-vista-src/tools/acr-ref/Visuals.cs"
    private.parent.mkdir(parents=True)
    info = {**metadata(), "layer": layer}
    private.write_text(source(glb), encoding="utf8")
    fork.patch(private, info)
    result = private.read_text(encoding="utf8")
    assert (
        result.index("forkPaint.Observe(")
        < result.index("edges?.Cut(")
        < result.index("forkPaint.Transfer(")
        < result.index("int terrainMat")
    )
    assert all(x * 64 in result for x in "abc")
    assert private.with_name(fork.HELPER.name).read_bytes() == fork.HELPER.read_bytes()
    outside = tmp_path / "Visuals.cs"
    outside.write_text(source(glb), encoding="utf8")
    with pytest.raises(ValueError, match="private"):
        fork.patch(outside, info)
    for bad in (
        result,
        source(glb) * 2,
        source(glb).replace("edges?.Cut", "other"),
        source("collision"),
    ):
        with pytest.raises(ValueError, match="fork"):
            fork.adapt(bad, info)


def test_reviewed_skyline_has_only_two_kojiri_windows():
    reg = fork.apron.ROOT / "routes/skyline.fork-paint.toml"
    data = tomllib.loads(reg.read_text(encoding="utf8"))
    assert data["station_m"] == 4973
    assert [(g["side"], g["u_m"], g["triangles"]) for g in data["gap"]] == [
        ("left", [-4, 4], 25),
        ("right", [-4.2, 5.4], 40),
    ]
    assert len(survey.route(reg.parent / data["guide"]).coords) > 2
    assert fork.project.sha(reg.parent / data["guide"]) == data["guide_sha256"]


def test_missing_and_stale_evidence_never_silently_default(tmp_path, monkeypatch):
    (tmp_path / "stage.json").write_text('{"id":"unreviewed"}', encoding="utf8")
    with pytest.raises(ValueError, match="Missing reviewed"):
        fork.prepare(tmp_path, tmp_path)
    monkeypatch.setattr(fork, "_compute", lambda *args: metadata())
    (tmp_path / "render").mkdir()
    info = fork.prepare(tmp_path, tmp_path)
    assert fork.check(tmp_path) == info
    (tmp_path / "render/touge_fork_paint.json").write_text(
        json.dumps({**metadata(), "triangles": 4}), encoding="utf8"
    )
    with pytest.raises(ValueError, match="Stale"):
        fork.check(tmp_path)


def test_transfer_accounting_is_separate_from_baked_physics(tmp_path, monkeypatch):
    info = metadata()
    monkeypatch.setattr(fork, "check", lambda _: info)
    stage = {"surfaces": [{"code": "RoadLine", "triangles": 400}]}
    (tmp_path / "stage.json").write_text(json.dumps(stage), encoding="utf8")
    transfer = {
        "sha256": info["sha256"],
        "triangles": 12,
        "input_road": 100,
        "output_road": 112,
        "input_paint": 20,
        "output_paint": 8,
        "checked_corners": 60,
        "planar_fallbacks": 1,
        "collision_changed": False,
    }
    visual = {
        "road": "804 vertices, 112 triangles (codes TSD+, RoadLine)",
        "sections": ["terrain:lining_paint"],
        "materials": ["MI_lining_paint"],
        "touge_gutter_surface_sha256": info["surface_sha256"],
        "touge_fork_paint": transfer,
    }
    report = {
        "stage": "skyline",
        "baked": {"dr2_triangles_per_material": {"RoadLine": 400}},
        "cell": {"visuals": visual},
    }
    assert fork.verify(tmp_path, report)["triangles"] == 12
    for change in (
        {"sha256": "x" * 64},
        {"output_paint": 9},
        {"output_road": 110},
        {"collision_changed": True},
        {"checked_corners": 59},
    ):
        visual["touge_fork_paint"] = {**transfer, **change}
        with pytest.raises(ValueError, match="inconsistent"):
            fork.verify(tmp_path, report)
    visual["touge_fork_paint"] = transfer
    report["baked"]["dr2_triangles_per_material"]["RoadLine"] -= 12
    with pytest.raises(ValueError, match="inconsistent"):
        fork.verify(tmp_path, report)
