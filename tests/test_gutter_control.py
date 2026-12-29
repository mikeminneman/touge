"""Portable tests for the optional terminal gutter comparison and display."""

from copy import deepcopy

import pytest

from integrations import flank_builder, vermilion
from integrations import gutter_extension as extra
from scripts import compare_stages, skyline_history


def archive():
    row = {
        "mode": "both",
        "sha256": "1" * 64,
        "surface_sha256": "2" * 64,
        "input_sha256": "3" * 64,
        "settings_sha256": "4" * 64,
        "collision_sha256": "5" * 64,
        "collision_changed": False,
        "input_gutter": 305,
        "output_gutter": 389,
        "extra_gutter": 84,
        "added_triangles": 160,
        "input_ground": 500,
        "output_ground": 576,
    }
    run = {
        "gutter_extension": row["mode"],
        "gutter_extension_sha256": row["sha256"],
        "tapered_median": True,
    }
    data = {
        "gutter_extension": row,
        "tapered_median": {"surface_sha256": row["input_sha256"], "output_ground": 500},
        "hashes": {
            "render/" + extra.MANIFEST: row["sha256"],
            "render/" + extra.SURFACE: row["surface_sha256"],
        },
        "meshes": [
            {"name": "ground", "indices": row["output_ground"] * 3},
            {"name": "touge_gutter", "indices": row["output_gutter"] * 3},
        ],
    }
    return run, data


def test_extended_history_requires_last_partition_and_no_duplicate_slot():
    run, data = archive()
    assert skyline_history._gutter_extension(run, data) == "both"
    assert skyline_history._gutter_extension({}, {}) is None
    earlier = deepcopy(data)
    earlier["meshes"][1]["indices"] = 3 * 305
    alias = deepcopy(data)
    alias["meshes"].append(alias["meshes"][0])
    double = deepcopy(data)
    double["meshes"][0]["indices"] += 3
    for recipe, index in [
        (run, earlier),
        (run, alias),
        (run, double),
        (run, {**data, "hashes": {}}),
        (run, {**data, "tapered_median": {}}),
        (run, {}),
        ({}, data),
        ({**run, "gutter_extension": "section"}, data),
        ({**run, "tapered_median": False}, data),
    ]:
        with pytest.raises(ValueError, match="Archived terminal"):
            skyline_history._gutter_extension(recipe, index)


def test_recipe_uses_declared_mode_and_verified_taper():
    run, _ = archive()

    def recipe(selected, active=True):
        return compare_stages._recipe(
            selected, {"options": {}}, {"horizon": {}}, {"tapered_median": active}
        )

    assert recipe(run)["gutter_extension"] == "both"
    assert "gutter_extension" not in recipe({})
    for fields in [
        {"gutter_extension": "both"},
        {**run, "gutter_extension": "more"},
        {"gutter_extension_sha256": run["gutter_extension_sha256"]},
    ]:
        with pytest.raises(ValueError, match="Unknown gutter"):
            recipe(fields)
    with pytest.raises(ValueError, match="Unknown gutter"):
        recipe(run, False)


def test_matching_signature_accepts_vegetation_binding_only():
    _, data = archive()
    dry = data["gutter_extension"]
    planted = {**dry, "stage_sha256": "9" * 64, "sha256": "f" * 64}
    assert extra.signature(planted) == extra.signature(dry)
    for key, value in [
        ("input_sha256", "6" * 64),
        ("surface_sha256", "7" * 64),
        ("settings_sha256", "8" * 64),
        ("collision_sha256", "9" * 64),
        ("mode", "section"),
        ("output_gutter", 305),
        ("input_ground", 501),
    ]:
        assert extra.signature({**planted, key: value}) != extra.signature(dry)


def test_flank_does_not_normalize_missing_or_mismatched_gutter_controls(
    monkeypatch, tmp_path
):
    _, data = archive()
    prior = data["gutter_extension"]
    reference = {"reference_gutter_extension": extra.signature(prior)}
    monkeypatch.setattr(extra, "registration", lambda *_: {**prior, "mode": "section"})
    for info, visual in [
        (reference, {}),
        ({}, {extra.LAYER: {}}),
        (reference, {extra.LAYER: {}}),
    ]:
        with pytest.raises(ValueError, match="Terminal surface differs"):
            flank_builder._verify(
                info, {}, {}, {"cell": {"visuals": visual}}, stage=tmp_path
            )


def test_extra_mesh_cannot_be_used_by_sparse_paint_without_both_ground_pins():
    panel = {
        "layer": "touge_gutter",
        "sha256": "a" * 64,
        "surface_sha256": "b" * 64,
        "binary_sha256": "c" * 64,
        "texture_sha256": "d" * 64,
        "stage_sha256": "e" * 64,
        "collision_changed": False,
        "input_road": 20,
        "output_road": 21,
        "triangles": 1,
        "added_triangles": 2,
    }
    code = """
        ApronHash(taperGround)
        ApronHash(extraGround)
        var glb = new Glb(extraGround);
        RoadUv.Apply(ir, pl, cfg, road);
        var edgeStrips = edges?.Cut(
        int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");
        var mats = new List<int> { 0, terrainMat, roadMat, postsMat, Mat("materials", "gates") };
        if (UvWrap.Apply(
        r["touge_gutter_extension"]!["checked_after_wrap"] = true;
        r["sections"] = sectionNames;
    """
    assert "new TougeVermilion(" in vermilion.adapt(code, panel)
    for token in (
        "ApronHash(taperGround)",
        "ApronHash(extraGround)",
        "checked_after_wrap",
        "new Glb(extraGround)",
    ):
        with pytest.raises(ValueError, match="terminal gutter carrier"):
            vermilion.adapt(code.replace(token, "stale"), panel)
    with pytest.raises(ValueError, match="ambiguous"):
        vermilion.adapt(code + "var glb = new Glb(taperGround);", panel)


def test_comparator_requires_real_ground_and_verge_deltas():
    def log(t, n, e, total):
        return {
            "terrain": f"227 vertices, {t} triangles in 5 sections",
            "native_ground": {"sections": [{"triangles": n}]},
            "road_edges": {"strips": [{"triangles": e, "name": "grass"}]},
            "triangles_total": total,
            "road": "matching",
            "materials": ["same"],
            "sections": ["one"],
            "service_park_pad": {"surface": "same"},
            "touge_gutter_sha256": "1" * 64,
            "touge_gutter_triangles": 305,
            "touge_approach_paint": {"count": 1825},
            "touge_tapered_median": {"same": True},
        }

    a = log(1000, 500, 80, 1200)
    b = log(1104, 520, 82, 1306)
    compare_stages._gutter_delta(a, b, 160, 84)
    for changed in [
        log(1104, 520, 82, 1307),
        log(1104, 519, 82, 1306),
        log(1104, 520, 81, 1306),
        log(1104, 520, 2820, 4044),
        {**b, "road": "different"},
        {**b, "touge_gutter_triangles": 389},
    ]:
        with pytest.raises(ValueError, match="unaccounted"):
            compare_stages._gutter_delta(a, changed, 160, 84)
