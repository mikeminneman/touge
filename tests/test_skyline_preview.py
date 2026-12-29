"""Local stage viewer contracts with synthetic geometry and no game installation."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from touge import acr, paint_ir, terrain, terrain_ir, visual_grid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import skyline_preview as view
finally:
    sys.path.pop(0)


def test_publishing_requires_complete_checks_and_uncropped_physics():
    report = {
        "stage": "skyline",
        "checks": {"done": True, "failures": 0},
        "baked": {"dr2_cropped": 0},
        "cell": {"visuals": {"triangles_total": 3_000_001}},
    }
    view.review_checks(report, reference=True)
    with pytest.raises(ValueError, match="budget"):
        view.review_checks(report, reference=False)
    report["cell"]["visuals"]["triangles_total"] = 3_000_000
    view.review_checks(report, reference=False)
    for bad in (
        {"stage": "../escape"},
        {"baked": {"dr2_cropped": 1}},
        {"checks": {"done": False, "failures": 0}},
        {"checks": {"done": True, "failures": 1}},
    ):
        with pytest.raises(ValueError, match="Unverified"):
            view.review_checks(report | bad, reference=True)


def test_native_cover_review_is_tied_to_the_archived_plan(tmp_path):
    view.review_plants(tmp_path, {}, {})
    payload = {"a": [1, 2], "b": True}
    digest = hashlib.sha256(b'{"a":[1,2],"b":true}').hexdigest()
    path = tmp_path / "plants.json"
    path.write_text(
        json.dumps({"plan": payload, "plan_sha256": digest}), encoding="utf8"
    )
    paths = {"plant_plan": path.name, "plant_sha256": view.preview.sha(path)}
    validation = {"native_cover": {"plan_sha256": digest}}
    view.review_plants(tmp_path, paths, validation)
    for a, b in (({}, validation), (paths, {}), ({"plant_plan": path.name}, {})):
        with pytest.raises(ValueError, match="matching plant"):
            view.review_plants(tmp_path, a, b)
    path.write_text(json.dumps({"plan": {}, "plan_sha256": digest}), encoding="utf8")
    with pytest.raises(ValueError, match="Changed plant"):
        view.review_plants(tmp_path, paths, validation)
    paths["plant_sha256"] = view.preview.sha(path)
    with pytest.raises(ValueError, match="disagree"):
        view.review_plants(tmp_path, paths, validation)


def test_flank_visual_and_local_register_must_agree(tmp_path):
    view.review_flanks(tmp_path, {}, {})
    temp = tmp_path / "render/touge_flank.json"
    temp.parent.mkdir()
    temp.write_text(json.dumps({"trial": "extended"}))
    digest = view.preview.sha(temp)
    paths = {"flank_trial": "extended", "flank_sha256": digest}
    visual = {"touge_flank": {"sha256": digest}}
    view.review_flanks(tmp_path, paths, visual)
    for wrong in [
        {},
        paths | {"flank_trial": "core"},
        paths | {"flank_sha256": "a" * 64},
    ]:
        with pytest.raises(ValueError, match="flank"):
            view.review_flanks(tmp_path, wrong, visual)
    with pytest.raises(ValueError, match="flank"):
        view.review_flanks(tmp_path, paths, {})
    meshes = []
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0]])
    view.save(
        tmp_path,
        tmp_path,
        meshes,
        "touge_flank",
        "paint",
        points,
        np.array([[0, 1, 2]]),
        color="#af8342",
    )
    assert meshes[0]["kind"] == "paint" and meshes[0]["indices"] == 3
    assert meshes[0]["color"] == "#af8342"


def test_visual_paving_replaces_faces_without_reordering_corners():
    faces = np.arange(12).reshape(4, 3)
    rest, side = view.partition_grass(faces, [3, 0])
    np.testing.assert_array_equal(rest, faces[1:3])
    np.testing.assert_array_equal(side, faces[[3, 0]])
    for invalid in ([0, 0], [-1], [4], [], [True], [[2]], [1.0]):
        with pytest.raises(ValueError, match="face IDs"):
            view.partition_grass(faces, invalid)


def display_fixture(folder):
    # Two retained cross sections of a three-row stage and a square apron.
    grid = np.array([[[x, 800, z] for z in [1, -1]] for x in [-1, 0, 1]], dtype="<f4")
    sample = grid[::2]
    edge = terrain.perimeter(sample)
    outer = edge * np.array([2, 1, 2], dtype="<f4")
    ground = np.vstack([edge, outer])
    grass = []
    for i in range(4):
        j = (i + 1) % 4
        grass.extend([[i, i + 4, j + 4], [i, j + 4, j]])
    doc = {
        "meshes": [
            {"primitives": [{"material": i, "attributes": {}} for i in range(3)]}
        ],
        "nodes": [{"mesh": 0}],
        "buffers": [{}],
        "materials": [
            {"name": name} for name in [acr.CODE, terrain_ir.GRASS, paint_ir.PAINT]
        ],
    }
    data = visual_grid._encode(
        doc,
        ground,
        np.asarray(grass, "<u4"),
        sample.reshape(-1, 3),
        np.array([[0, 2, 3]], "<u4"),
        np.array([[0, 3, 1]], "<u4"),
    )
    render = folder / "render"
    render.mkdir()
    file = render / "touge_surface.glb"
    file.write_bytes(data)
    info = {
        "road": {"retained_rows": 2, "source_rows": 3},
        "collision_sha256": "test",
        "visual_sha256": view.preview.sha(file),
        "open_interior_edges": 0,
        "max_shared_gap_m": 0,
        "road_triangles": 1,
        "paint_triangles": 1,
        "terrain_triangles": 8,
    }
    (render / "touge_surface.json").write_text(json.dumps(info), encoding="utf8")
    return grid, outer


def test_reduced_surface_keeps_endpoints_paint_and_the_exact_outer_rim(tmp_path):
    grid, outer = display_fixture(tmp_path)
    hashes = {"collision.glb": "test"}
    coords, asphalt, paint, land, grass, rim = view.visual_surface(
        tmp_path, hashes, grid, outer
    )
    np.testing.assert_array_equal(coords, grid[::2].reshape(-1, 3))
    np.testing.assert_array_equal(rim, outer)
    assert [len(asphalt), len(paint), len(land), len(grass)] == [1, 1, 8, 8]
    with pytest.raises(ValueError, match="rim"):
        view.visual_surface(tmp_path, hashes, grid, outer + [0, 0.03, 0])
    with pytest.raises(ValueError, match="moved"):
        view.visual_surface(tmp_path, hashes, grid + [0, 0.03, 0], outer)
    with pytest.raises(ValueError, match="Stale"):
        view.visual_surface(tmp_path, {"collision.glb": "new"}, grid, outer)
    (tmp_path / "render/touge_surface.glb").write_bytes(b"stale")
    with pytest.raises(ValueError, match="Stale"):
        view.visual_surface(tmp_path, hashes, grid, outer)


def test_slim_marker_plan_preserves_position_and_rejects_the_opposite_setback():
    gate = {"left": [1, 900, -3]}
    stage = {"gates": [gate], "centreline": [[1, 900, 0]]}
    post = {
        "gate": 0,
        "side": "left",
        "edge": gate["left"],
        "offset_m": 0.2,
        "position": [1, 900.1, -3.2],
    }
    plan = {"stage_sha256": "digest", "width_m": 0.15, "count": 1, "posts": [post]}
    report = {"edge_posts": 1, "touge_post_width_m": 0.15}
    xyz, faces = view.marker_geometry(stage, plan, "digest", 890, 90, report)
    np.testing.assert_allclose(xyz.mean(axis=0), [1, 3.2, 10.55])
    np.testing.assert_allclose(np.ptp(xyz, axis=0), [0.15, 0.15, 1.5])
    assert len(faces) == 12
    with pytest.raises(ValueError, match="report"):
        view.marker_geometry(stage, plan, "digest", 890, 0, {**report, "edge_posts": 0})
    with pytest.raises(ValueError, match="Stale marker"):
        view.marker_geometry(stage, plan, "other", 890, 0, report)
    post["position"][2] = -2.8
    with pytest.raises(ValueError, match="verge"):
        view.marker_geometry(stage, plan, "digest", 890, 0, report)


def test_original_strip_layers_only_with_exact_report_counts_and_relative_files(
    tmp_path,
):
    meta = {"horizon": {"water_strips": 1}, "plazas": {"triangles": {"sand": 4}}}
    meta["landmarks"] = {"triangles": {"slate": 4}}
    meta["fixtures"] = {"triangles": {"metal": 4}}
    templates = {}
    instances = {}
    report = {"objects": {}}
    for name, source in (
        ("touge_lake", "Touge lake surface"),
        ("touge_plaza_sand", "Touge visual plaza proposal"),
        ("touge_landmark_slate", "Touge survey roof and inferred facade"),
        ("touge_fixture_metal", "Touge survey fixture proposal"),
    ):
        texture = f"render/{name}.dds"
        templates[name] = {
            "source": source,
            "acr_strip": {
                "texture": texture,
                "line": [[0, 0, 0], [2, 0, 0]],
                "height_m": 0.6,
                "repeat_m": 0.5,
            },
        }
        instances[name] = {
            "template": name,
            "transform": {
                "position": [2, 899, -4],
                "rotation": [0, 0, 0, 1],
                "scale": [1, 1, 1],
            },
        }
        report["objects"]["strip:" + texture] = f"4 triangles, {texture} through a MIC"
    objects = {"templates": templates}

    def layers():
        return list(view.strips(objects, instances, meta, 900, report))

    fixture, lake, building, plaza = layers()
    assert view.MATERIALS[fixture[0]] == "fixture"
    assert (
        building[0] == "touge_landmark_slate" and view.MATERIALS[building[0]] == "plaza"
    )
    assert view.MATERIALS[lake[0]] == "water"
    assert view.MATERIALS[plaza[0]] == "plaza"
    name, xyz, faces, uv = plaza
    np.testing.assert_allclose(xyz[0], [2, 4, -1])
    assert len(faces) == 4
    meshes = []
    (tmp_path / "render").mkdir()
    Image.new("RGB", (8, 8), "wheat").save(tmp_path / "render" / (name + ".dds"))
    view.save(tmp_path, tmp_path, meshes, name, "plaza", xyz, faces, uv)
    entry = meshes[0]
    assert entry["file"] == name + ".bin" and entry["texture"] == name + ".png"
    blob = tmp_path / entry["file"]
    assert entry["sha256"] == view.preview.sha(blob)
    assert blob.stat().st_size == entry["vertices"] * 32 + entry["indices"] * 4
    assert entry["texture_sha256"] == view.preview.sha(tmp_path / entry["texture"])
    report["objects"]["strip:" + texture] = "2 triangles"
    with pytest.raises(ValueError, match="report"):
        layers()
    templates[name]["acr_strip"]["texture"] = "../render/" + name + ".dds"
    with pytest.raises(ValueError, match="non-Touge"):
        layers()
    templates[name]["acr_strip"]["texture"] = texture
    templates[name]["source"] = "unregistered"
    with pytest.raises(ValueError, match="non-Touge"):
        layers()


def test_approach_preview_requires_both_files_and_register(tmp_path):
    render = tmp_path / "render"
    render.mkdir()
    view.review_approach(tmp_path, {}, {})
    meshes = []
    view.save(
        tmp_path,
        tmp_path,
        meshes,
        "touge_approach_paint",
        "paint",
        np.array([[0.0, 0, 0], [1.0, 0, 0], [1.0, 1.0, 0]]),
        np.array([[0, 1, 2]]),
        color="#f6f4de",
    )
    assert meshes[0]["kind"] == "paint" and meshes[0]["indices"] == 3
    register = render / "touge_approach_paint.json"
    surface = render / "touge_approach_surface.glb"
    register.write_bytes(b"{}")
    digest = hashlib.sha256(register.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="selection"):
        view.review_approach(tmp_path, {}, {})
    surface.write_bytes(b"cuts")
    paths = {"approach_paint": True, "approach_sha256": digest}
    visual = {
        "touge_approach_paint": {
            "sha256": digest,
            "surface_sha256": hashlib.sha256(surface.read_bytes()).hexdigest(),
        }
    }
    view.review_approach(tmp_path, paths, visual)
    with pytest.raises(ValueError, match="selection"):
        view.review_approach(tmp_path, {**paths, "approach_paint": False}, visual)
    surface.write_bytes(b"stale")
    with pytest.raises(ValueError, match="Changed"):
        view.review_approach(tmp_path, paths, visual)


def test_utility_manifest_and_metadata_share_the_same_placements():
    selection = {
        "enabled": True,
        "strip_sha256": "3" * 64,
        "collision": False,
        "roots": [[1, 2, 3], [2, 3, 4]],
        "drawn_wires": 1,
        "triangles": {"cap": 64, "cable": 48},
        "private": "local-only",
    }
    choices = {"utility_spans": True, "utility_sha256": selection["strip_sha256"]}
    meta = {"utility": selection}
    view.review_utility({}, {})
    view.review_utility(choices, meta)
    assert view.utility_summary(selection) == {
        "sha256": "3" * 64,
        "poles": 2,
        "wires": 1,
        "triangles": 112,
    }
    for paths, body in [
        ({}, meta),
        (choices, {}),
        ({**choices, "utility_sha256": "a" * 64}, meta),
        ({"utility_sha256": "3" * 64}, meta),
    ]:
        with pytest.raises(ValueError, match="selection"):
            view.review_utility(paths, body)
    with pytest.raises(ValueError, match="inventory"):
        view.utility_summary({**selection, "collision": True})


def test_pooled_utility_preview_counts_preserve_render_sections():
    meta = {
        "horizon": {"water_strips": 1},
        "roadside": {"triangles": {"cap": 4, "cable": 4}},
        "utility": {"triangles": {"cap": 4, "cable": 4}},
    }
    templates = {}
    instances = {}
    report = {"objects": {}}
    for i, role in enumerate(
        ("lake", "side_cap", "side_cable", "side_cap", "side_cable")
    ):
        name = "touge_" + role
        key = name if i < 3 else f"touge_utility_{i}"
        file = f"render/{name}.dds"
        templates[key] = {
            "source": "Touge lake surface" if not i else "Touge visual roadside",
            "acr_strip": {
                "texture": file,
                "line": [[0, 0, 0], [2, 0, 0]],
                "height_m": 0.05,
                "repeat_m": 1.0,
            },
        }
        instances[key] = {
            "template": key,
            "transform": {
                "position": [i, 899, -4],
                "rotation": [0, 0, 0, 1],
                "scale": [1, 1, 1],
            },
        }
        report["objects"]["strip:" + file] = (
            f"{8 if i else 4} triangles, {file} through a MIC"
        )

    def rendered():
        return {
            k: len(f)
            for k, _, f, _ in view.strips(
                {"templates": templates}, instances, meta, 900, report
            )
        }

    assert rendered() == {"touge_lake": 4, "touge_side_cap": 8, "touge_side_cable": 8}
    assert meta["roadside"]["triangles"]["cap"] == 4
    del instances["touge_utility_4"]
    with pytest.raises(ValueError, match="strip triangle"):
        rendered()


def test_path_fence_preview_pins_mode_and_identity():
    info = {
        "mode": "measured",
        "enabled": True,
        "collision": False,
        "strip_sha256": "a" * 64,
        "measured_posts": 14,
        "inferred_posts": 0,
        "triangles": {"cable": 960},
    }
    paths = {"path_fence": "measured", "path_fence_sha256": "a" * 64}
    meta = {"path_fence": info}
    view.review_fence(paths, meta)
    assert view.fence_summary(info)["triangles"] == 960
    for run in [
        {},
        {**paths, "path_fence": "survey"},
        {**paths, "path_fence_sha256": "b" * 64},
    ]:
        with pytest.raises(ValueError, match="path fence"):
            view.review_fence(run, meta)
    with pytest.raises(ValueError, match="path fence"):
        view.fence_summary({**info, "inferred_posts": 1})
