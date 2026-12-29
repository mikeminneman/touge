"""Synthetic road geometry and private patch guards, without package builds."""

import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import marker_builder as markers
finally:
    sys.path.pop(0)


def fixture():
    gates = []
    grid = []
    for x in [0, 10, 49.99, 51, 100, 102]:
        left, right = [x, 20, -3], [x, 20, 3]
        gates.append({"distance": x, "left": left, "right": right})
        grid.append([right, left])
    return {
        "centreline": [[g["distance"], 20, 0] for g in gates],
        "gates": gates,
    }, np.array(grid, float)


def flat(xz):
    return np.full(len(xz), 20.08)


def test_openings_remove_only_the_reviewed_gate_pairs():
    stage, grid = fixture()
    stage["coordinates"] = {
        "origin": {"crs": "EPSG:6676", "easting": 10, "northing": 20}
    }
    area = {"id": "split", "bounds": sh.box(59, 16, 62, 18)}
    reserved = markers.apron_gates(stage, [area])
    assert reserved == {3: "split"}
    posts = markers.plan(stage, grid, [], flat, reserved)
    assert [p["gate"] for p in posts] == [0, 0, 5, 5]
    with pytest.raises(ValueError, match="Ambiguous marker apron"):
        markers.apron_gates(stage, [area, area])
    with pytest.raises(ValueError, match="Ambiguous apron marker"):
        markers.adapt("", posts, "a" * 64, [posts[0]["edge"]])


def test_markers_follow_paired_gates_and_local_terrain_without_moving_collision():
    stage, grid = fixture()
    original = grid.copy()
    posts = markers.plan(stage, grid, [], flat)
    assert [p["gate"] for p in posts] == [0, 0, 3, 3, 5, 5]
    assert [p["side"] for p in posts] == ["left", "right"] * 3
    assert all(p["offset_m"] > markers.RADIUS for p in posts)
    assert all(p["position"][1] == 20.08 for p in posts)
    assert np.array_equal(original, grid)


def test_clearance_checks_both_mesh_and_widening_gate_chord():
    stage, grid = fixture()
    # The chord into gate 3 widens quickly. On the exit a separate piece of
    # measured asphalt flares beyond the straight gate-to-gate approximation.
    stage["gates"][2]["left"][2] = -3.38
    grid[5, 0, 2] += 0.28
    posts = markers.plan(stage, grid, [], flat)
    assert posts[2]["offset_m"] > 0.20
    assert posts[-1]["offset_m"] > 0.28 + markers.RADIUS
    assert markers.corridor_clearance(stage, np.array([[51, -3.14]]))[0] < 0
    xz = np.array([p["position"] for p in posts])[:, [0, 2]]
    assert np.all(markers.corridor_clearance(stage, xz) > 0)


def test_avoid_projected_gutters_and_placed_plaza_strips():
    stage, grid = fixture()
    stage["coordinates"] = {
        "origin": {"crs": "EPSG:6676", "easting": 10, "northing": 20}
    }
    stage["objects"] = {
        "templates": {
            "kerb": {
                "acr_strip": {
                    "texture": "render/touge_plaza_kerb.dds",
                    "height_m": 0.3,
                    "line": [[-1, 0, 0], [1, 0, 0]],
                }
            }
        },
        "instances": [
            {
                "template": "kerb",
                "transform": {
                    "scale": [1] * 3,
                    "matrix": None,
                    "rotation": [0, 0, 0, 1],
                    "position": [51, 20, 3.2],
                },
            }
        ],
    }
    channel = {
        "properties": {
            "category": "drainage_channel",
            "samples": [[49, 59, 23.2, 20], [53, 63, 23.2, 20]],
        }
    }
    features = {"features": [channel]}
    posts = markers.plan(stage, grid, markers.obstacles(stage, features), flat)
    assert posts[2]["offset_m"] > 0.35 + markers.RADIUS
    assert posts[3]["offset_m"] > 0.20 + markers.RADIUS
    assert posts[0]["offset_m"] == posts[-1]["offset_m"] == 0.14


def test_no_silent_omissions_or_floating_bases():
    stage, grid = fixture()
    with pytest.raises(ValueError, match="gate 3 left"):
        markers.plan(stage, grid, [sh.box(50, -4, 52, -3)], flat)
    with pytest.raises(ValueError, match="footprint"):
        markers.plan(stage, grid, [], lambda xz: np.where(xz[:, 0] < 0, np.nan, 20))


def test_unknown_upstream_refused_before_creating_work(tmp_path):
    src = tmp_path / "builder/tools/acr-ref/Visuals.cs"
    src.parent.mkdir(parents=True)
    src.write_text("different", encoding="utf-8")
    with pytest.raises(ValueError, match="Unknown Visuals.cs"):
        markers.prepare(tmp_path / "builder", tmp_path / "work", None, None)
    assert src.read_text(encoding="utf-8") == "different"
    assert not (tmp_path / "work").exists()


def test_marker_adapter_rejects_missing_hooks_and_repeated_anchors():
    posts = markers.plan(*fixture(), [], flat)
    with pytest.raises(ValueError, match="marker hook"):
        markers.adapt("unrecognized", posts, "a" * 64)
    with pytest.raises(ValueError, match="Ambiguous"):
        markers.adapt("", posts * 2, "a" * 64)
    with pytest.raises(ValueError, match="stage digest"):
        markers.adapt("", posts, "Z" * 64)


def test_pinned_adapter_preserves_vista_and_tightens_marker_checks():
    upstream = ROOT / ".work/acr/ACRMapGenerator/builder/tools/acr-ref/Visuals.cs"
    if not upstream.exists():
        pytest.skip("Optional local ACRMapGenerator sources absent")
    vista = markers.horizon_builder.adapt(upstream.read_text(encoding="utf-8"))
    out = markers.adapt(vista, markers.plan(*fixture(), [], flat), "a" * 64)
    assert "touge_vista" in out
    assert out.count("pl.ToUe(TougeMarkers[") == 2
    assert "w = 15.0" in out and "isPosts ? 0" in out
    assert "count != TougeMarkers.Count" in out and "worst < 1" in out
    assert "Touge marker inside road corridor" in out
    assert out.count("CheckTougeMarkers(ir, opt.EdgePosts") == 2
    stage, grid = fixture()
    reserved = {3: "split"}
    plan = markers.plan(stage, grid, [], flat, reserved)
    omitted = [p for i, _, p in markers.gate_points(stage) if i in reserved]
    reduced = markers.adapt(vista, plan, "a" * 64, omitted)
    assert reduced.count("if (TougeOpenings.Contains(") == 2
    assert "count != TougeMarkers.Count" in reduced
