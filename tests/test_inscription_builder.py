"""Registration, ordering and accounting tests for the existing-white sparse pass."""

import json
import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from integrations import fork_paint, vermilion, white_finish
from integrations import inscription_builder as ink
from integrations import vermilion_control as control
from scripts import compare_stages


def _uv(n, v):
    return f"box: {n} triangles on the plan plane, 0 on X, 0 on Y; {v} -> {v} vertices, repeat 2 m"


@pytest.fixture
def pair():
    old = {
        "road": "95 vertices, 100 triangles (codes TSD+, RoadLine)",
        "terrain": "100 vertices, 100 triangles in 2 sections",
        "triangles_total": 300,
        "export_bytes": "12 -> 2200",
        "uv_wrap": {"sections": 4, "vertices": 195, "vertices_copied": 3},
        "sections": ["road", "terrain", white_finish.SECTION],
        "materials": ["Road", "Ground", white_finish.SLOT],
        "native_ground": {
            "sections": [
                {
                    "name": white_finish.SECTION,
                    "class": "lining_paint",
                    "look": "chalk",
                    "triangles": 9,
                    "uv": _uv(9, 11),
                    "tile_m": 2,
                    "relief": True,
                }
            ],
            "relief": {"maps": {"chalk": {"orm": "orm", "normal": "normal"}}},
        },
        "touge_approach_paint": {"output_paint": 9},
        "touge_gutter_surface_sha256": "c" * 64,
    }
    trial = deepcopy(old)
    info = {
        "stage": "ridge",
        "placement": {"cx": 0},
        "layer": "touge_gutter",
        "sha256": "a" * 64,
        "binary_sha256": "b" * 64,
        "surface_sha256": "c" * 64,
        "stage_sha256": "d" * 64,
        "added_vertices": 4,
        "source_triangles": 2,
        "added_triangles": 8,
        "triangles": 5,
        "strip_records": 6,
        "input_road": 100,
        "output_road": 103,
        "collision_changed": False,
        "open_interior_edges": 0,
        "minimum_placed_area_mm2": 0.13,
        "minimum_up_component": 0.9,
    }
    trial[ink.LAYER] = {
        **info,
        "matched_parents": 2,
        "placed_triangles": 10,
        "corners_sha256": "e" * 64,
        "road_corners_sha256": "f" * 64,
        "wrapped_strip_records": 7,
        "wrapped_road_records": 99,
        "added_road_records": 4,
        "retired_road_records": 0,
        "checked_after_wrap": True,
        "input_paint": 9,
        "output_paint": 14,
    }
    trial["native_ground"]["sections"][0].update(triangles=14, uv=_uv(14, 17))
    trial.update(
        road="99 vertices, 103 triangles (codes TSD+, RoadLine)",
        terrain="107 vertices, 105 triangles in 2 sections",
        triangles_total=308,
        export_bytes="12 -> 3020",
    )
    trial["uv_wrap"]["vertices"] = 206
    return old, trial, info


def test_letters_use_the_native_slot_without_new_material_or_texture(pair):
    old, trial, info = pair
    ink.verify_info(
        info, {"stage": "ridge", "placement": {"cx": 0}, "cell": {"visuals": trial}}
    )
    assert fork_paint.final_road(trial, 100)
    control._balance(trial, old, None, info)
    assert trial == old


@pytest.mark.parametrize(
    "fault",
    [
        "wrong prior",
        "extra white",
        "projection",
        "extra slot",
        "road input",
        "missing letter",
        "moved slot",
        "changed UVs",
        "reused record",
        "collision",
    ],
)
def test_reject_other_changes(pair, fault):
    old, trial, info = pair
    row = trial[ink.LAYER]
    match fault:
        case "wrong prior":
            trial["touge_approach_paint"]["output_paint"] = 8
        case "extra white":
            row["output_paint"] += 1
        case "projection":
            trial["native_ground"]["sections"][0]["uv"] = _uv(14, 18)
        case "extra slot":
            trial["terrain"] = "107 vertices, 105 triangles in 3 sections"
        case "road input":
            row["input_road"] += 1
        case "missing letter":
            trial["terrain"] = "107 vertices, 104 triangles in 2 sections"
        case "moved slot":
            trial["materials"][-1] = "MI_new"
        case "changed UVs":
            trial["uv_wrap"]["vertices"] += 1
        case "reused record":
            row["wrapped_strip_records"] -= 1
        case "collision":
            row["collision_changed"] = True
    with pytest.raises(ValueError):
        control._balance(trial, old, None, info)


def test_insert_before_panels_and_keep_final_boundaries(pair):
    old, trial, info = pair
    red = {**info, "input_road": 103, "output_road": 106, "texture_sha256": "a" * 64}
    trial[ink.LAYER]["wrapped_road_records"] = 103
    trial[vermilion.LAYER] = {**trial[ink.LAYER], **red}
    trial["sections"].append(control.SECTION)
    trial["materials"].append(control.MATERIAL)
    trial.update(
        road="103 vertices, 106 triangles (codes TSD+, RoadLine)",
        terrain="114 vertices, 110 triangles in 3 sections",
        triangles_total=316,
    )
    trial["uv_wrap"].update(sections=5, vertices=217)
    assert fork_paint.final_road(trial, 100)
    wrong = deepcopy(trial)
    wrong[vermilion.LAYER]["input_road"] = 100
    with pytest.raises(ValueError):
        control._balance(wrong, old, red, info)
    control._balance(trial, old, red, info)
    assert trial == old


def test_adapter_reuses_white_before_native_projection(pair):
    info = pair[2]
    source = """
    const string layer = "touge_vista";
    string ApronHash(
    RoadUv.Apply(ir, pl, cfg, road);
    var edgeStrips = edges?.Cut(
    forkPaint.Transfer(
    r["touge_approach_paint"] = new JsonObject
    var flankFile = Path.Combine(ir.Dir, "render", "touge_flank.bin");
    var flank = new TougeFlank(linings["RoadLine"].Section, 100);
    if (UvWrap.Apply(
    r["sections"] = sectionNames;
    """
    code = ink.adapt(source, info)
    assert (
        code.index('r["touge_approach_paint"]')
        < code.index("new TougeInscription(")
        < code.index("new TougeFlank(")
    )
    assert 'linings["RoadLine"].Section, 103);' in code
    assert "TextureFromFile" not in code and "bakeSections.Add" not in code
    assert code.index("ink.Finish(") > code.index("UvWrap.Apply(")
    with pytest.raises(ValueError):
        ink.adapt(code, info)
    with pytest.raises(ValueError):
        ink.adapt(source.replace(", 100);", ", 98);"), info)


def test_multipart_footprint_preserves_component_coverage():
    xz = np.array(
        [
            [0, 0],
            [0, 10],
            [10, 0],
            [10, 10],
            [2, 2],
            [3, 2],
            [2, 3],
            [5, 5],
            [6, 5],
            [5, 6],
            [8, 1],
            [9, 1],
            [9, 2],
        ]
    )
    v = np.column_stack([xz[:, 0], np.zeros(len(xz)), xz[:, 1]])
    faces = np.array([[4, 5, 6], [7, 8, 9]])
    parts = sh.polygons(xz[faces])

    def analyze(masks):
        return vermilion._coverage(
            v, faces, np.array([[10, 11, 12]]), np.arange(2), faces, (2, 2), masks
        )

    assert analyze([sh.MultiPolygon(parts)]) == analyze(list(parts))
    with pytest.raises(ValueError):
        analyze([parts[0]])


def test_different_control_rejected_before_prepare(tmp_path):
    a = tmp_path / "base"
    b = tmp_path / "other"
    a.write_text("{}")
    b.write_text("{}")
    with pytest.raises(ValueError, match="one untreated"):
        control._pair(a, b)


def test_comparison_for_letters_alone_is_a_geometry_change(tmp_path):
    before = tmp_path / "base"
    after = tmp_path / "trial"
    before.write_text("{}")
    after.write_text(
        json.dumps(
            {"inscription": True, "inscription_reference_sha256": control.sha(before)}
        )
    )
    data = {
        "registration": {"stage_ir": ["a", "a"]},
        "unexpected_for_material_only": ["builder_geometry", "inscription_geometry"],
        "recipe": {"inscription": [None, True]},
        "metrics": {
            "merged_triangles": [300, 308],
            "inscription_faces": [None, 5],
            "inscription_added": [None, 8],
            "textures": [3, 3],
            "material_slots": [11, 11],
            "unique_materials": [9, 9],
        },
        "material_changes": {"uv_and_color": [1, 2], "terrain_sections": [1, 2]},
        "texture_changes": {},
    }
    compare_stages.check_cuts(data, before, after, red=False, ink=True)
    data["metrics"]["textures"][1] += 1
    with pytest.raises(ValueError):
        compare_stages.check_cuts(data, before, after, red=False, ink=True)
