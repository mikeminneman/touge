"""Receipt checks for an independent white-to-asphalt transfer."""

import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from integrations import south_dashes, white_finish
from integrations import vermilion_control as control
from scripts import compare_stages


def _uv(n, v):
    return f"box: {n} triangles on the plan plane, 0 on X, 0 on Y; {v} -> {v} vertices, repeat 2 m"


@pytest.fixture
def pair(monkeypatch):
    # The generator owns individual ordered corners. Isolate the report
    # reconciliation, including white vertices duplicated by native wrapping.
    old = {
        "sections": ["road", white_finish.SECTION],
        "materials": ["Tarmac", white_finish.SLOT],
        "native_ground": {
            "sections": [
                {
                    "name": white_finish.SECTION,
                    "class": "lining_paint",
                    "look": "white",
                    "tile_m": 2,
                    "relief": True,
                    "triangles": 40,
                    "uv": _uv(40, 42),
                }
            ],
            "relief": {"maps": {"white": {"normal": "normal", "orm": "orm"}}},
        },
        "touge_approach_paint": {"output_paint": 40},
        "road": "100 vertices, 120 triangles (codes TSD+, RoadLine)",
        "terrain": "60 vertices, 78 triangles in 2 sections",
        "triangles_total": 308,
        "uv_wrap": {"sections": 3, "vertices": 160, "vertices_copied": 0},
        "export_bytes": "20 -> 12500",
    }
    trial = deepcopy(old)
    info = {
        "sha256": "b" * 64,
        "input_road": 120,
        "output_road": 128,
        "input_paint": 40,
        "output_paint": 32,
        "triangles": 8,
        "removed_paint_records": 6,
        "added_vertices": 0,
        "added_triangles": 0,
        "open_interior_edges": 0,
        "collision_changed": False,
    }
    trial[south_dashes.LAYER] = {
        **info,
        "wrapped_removed_paint_records": 7,
        "wrapped_road_records": 103,
        "checked_after_wrap": True,
    }
    trial["native_ground"]["sections"][0].update(triangles=32, uv=_uv(32, 36))
    trial["uv_wrap"]["vertices"] = 156
    trial.update(
        road="103 vertices, 128 triangles (codes TSD+, RoadLine)",
        terrain="53 vertices, 70 triangles in 2 sections",
        export_bytes="20 -> 12100",
    )
    monkeypatch.setattr(
        south_dashes, "transition", lambda v, n: v[south_dashes.LAYER]["output_road"]
    )

    def paint(visual, prior):
        row = visual[south_dashes.LAYER]
        if row["input_paint"] != prior:
            raise ValueError("stale white input")
        return row["output_paint"]

    monkeypatch.setattr(south_dashes, "paint", paint)
    return old, trial, info


def test_transfer_preserves_every_face_and_native_white_attributes(pair):
    old, trial, info = pair
    control._balance(trial, old, None, dash=info)
    assert trial == old


@pytest.mark.parametrize(
    "fault",
    [
        "extra face",
        "lost corner",
        "wrong native",
        "prior",
        "source",
        "shift",
        "export",
        "paint",
        "wrapped",
        "physics",
    ],
)
def test_reject_unexplained_deltas(pair, fault):
    old, trial, info = pair
    row = trial[south_dashes.LAYER]
    match fault:
        case "extra face":
            trial["triangles_total"] += 1
        case "lost corner":
            row["wrapped_removed_paint_records"] -= 1
        case "wrong native":
            trial["native_ground"]["sections"][0]["uv"] = _uv(32, 35)
        case "prior":
            trial["touge_approach_paint"]["output_paint"] += 1
        case "source":
            info["sha256"] = "a" * 64
        case "shift":
            info["added_vertices"] += 1
        case "export":
            trial["export_bytes"] = "20 -> 80"
        case "paint":
            row["output_paint"] += 1
        case "wrapped":
            row["wrapped_road_records"] += 1
        case "physics":
            row["collision_changed"] = True
    with pytest.raises(ValueError):
        control._balance(trial, old, None, dash=info)


def test_intermediate_reference_cannot_diverge(tmp_path):
    original = tmp_path / "first"
    other = tmp_path / "second"
    original.write_text("{}")
    other.write_text("{}")
    with pytest.raises(ValueError, match="one untreated"):
        control._pair(original, other, original)


def test_comparison_rejects_added_faces_even_if_totals_balance(tmp_path):
    before = tmp_path / "first"
    trial = tmp_path / "second"
    before.write_text("{}")
    trial.write_text(
        json.dumps(
            {"south_dashes": True, "south_dashes_reference_sha256": control.sha(before)}
        )
    )
    data = {
        "registration": {"stage_ir": ["same", "same"]},
        "unexpected_for_material_only": ["builder_geometry", "south_dashes_geometry"],
        "recipe": {"south_dashes": [None, True]},
        "metrics": {
            "merged_triangles": [308, 308],
            "south_dashes_faces": [None, 8],
            "south_dashes_added": [None, 0],
            "textures": [3, 3],
            "material_slots": [11, 11],
            "unique_materials": [9, 9],
        },
        "material_changes": {"uv_and_color": [1, 2], "terrain_sections": [1, 2]},
        "texture_changes": {},
    }
    compare_stages.check_cuts(data, before, trial, red=False, ink=False, south=True)
    data["metrics"]["south_dashes_added"][1] = 1
    data["metrics"]["merged_triangles"][1] += 1
    with pytest.raises(ValueError):
        compare_stages.check_cuts(data, before, trial, red=False, ink=False, south=True)
