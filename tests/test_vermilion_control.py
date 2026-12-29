"""Independent balance and control tests for the optional road panels."""

import json
import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from integrations import fork_paint, skyline_preview
from integrations import vermilion_control as panels
from scripts import compare_stages


@pytest.fixture
def ledger(monkeypatch):
    # The generator checks individual vertices. Here isolate what the callers
    # must still check once its own transfer has been verified.
    old = {
        "sections": ["road", "terrain", "terrain:lining_touge_flank"],
        "materials": ["Road", "Ground", "MI_touge_flank"],
        "triangles_total": 300,
        "road": "100 vertices, 125 triangles (codes TSD+, RoadLine)",
        "terrain": "199 vertices, 119 triangles in 2 sections",
        "export_bytes": "1 -> 2000",
        "uv_wrap": {
            "sections": 3,
            "vertices": 299,
            "vertices_copied": 4,
            "repeats": 16,
        },
        "touge_flank": {
            "input_road": 100,
            "output_road": 125,
            "triangles": 15,
            "collision_changed": False,
            "checked_after_wrap": True,
            "matched_parents": 4,
            "placed_triangles": 44,
            "corners_sha256": "a" * 64,
        },
    }
    info = {
        "sha256": "b" * 64,
        "texture_sha256": "c" * 64,
        "surface_sha256": "d" * 64,
        "binary_sha256": "e" * 64,
        "collision_changed": False,
        "input_road": 100,
        "output_road": 104,
        "triangles": 12,
        "added_triangles": 16,
        "added_vertices": 8,
        "source_triangles": 6,
        "strip_records": 16,
        "open_interior_edges": 0,
    }
    new = deepcopy(old)
    new[panels.LAYER] = {
        **info,
        "matched_parents": 6,
        "placed_triangles": 22,
        "wrapped_strip_records": 17,
        "strip_records": 16,
        "wrapped_road_records": 108,
        "checked_after_wrap": True,
    }
    new["terrain"] = "216 vertices, 131 triangles in 3 sections"
    new["road"] = "108 vertices, 129 triangles (codes TSD+, RoadLine)"
    new["uv_wrap"].update(vertices=324, sections=4)
    new["sections"].append(panels.SECTION)
    new["materials"].append(panels.MATERIAL)
    new["triangles_total"] += 16
    new["export_bytes"] = "1 -> 4750"
    new["touge_flank"].update(input_road=104, output_road=129, corners_sha256="f" * 64)

    def transition(visual, incoming):
        step = visual[panels.LAYER]
        if incoming != step["input_road"]:
            raise ValueError("Incorrect incoming count")
        return step["output_road"]

    monkeypatch.setattr(panels.vermilion, "transition", transition)
    return old, new, info


def test_dashes_then_red_then_ochre(ledger):
    old, new, info = ledger
    assert fork_paint.final_road(old, 100)
    assert fork_paint.final_road(new, 100)
    panels._balance(new, old, info)
    assert old == new


def test_dry_road_without_ochre(ledger):
    old, new, info = ledger
    for row, faces in ((old, 100), (new, 104)):
        del row["touge_flank"]
        row["sections"].pop(2)
        row["materials"].pop(2)
        row["road"] = (
            row["road"]
            .replace("125 triangles", f"{faces} triangles")
            .replace("129 triangles", f"{faces} triangles")
        )
    assert fork_paint.final_road(new, 100)
    panels._balance(new, old, info)
    assert new == old


@pytest.mark.parametrize(
    "change",
    [
        "wrong order",
        "bad export",
        "shifted strip",
        "slot",
        "duplicate slot",
        "UV count",
        "strip vertices",
        "road faces",
        "road vertices",
        "total",
        "material terrain",
        "open edge",
        "moved physics",
        "duplicated parent",
        "material",
        "changed source",
    ],
)
def test_registered_cut_cannot_hide_other_changes(ledger, change):
    old, new, info = ledger
    step = new[panels.LAYER]
    match change:
        case "bad export":
            new["export_bytes"] = "2 -> 4750"
        case "shifted strip":
            step["strip_records"] = 15
        case "wrong order":
            new["touge_flank"]["input_road"] = 100
        case "slot":
            new["sections"][-1] = "ground"
        case "duplicate slot":
            new["sections"].append(panels.SECTION)
        case "UV count":
            new["uv_wrap"]["vertices"] -= 1
        case "strip vertices":
            step["wrapped_strip_records"] += 1
        case "road faces":
            new["road"] = old["road"]
        case "road vertices":
            step["wrapped_road_records"] -= 1
        case "total":
            new["triangles_total"] -= 1
        case "material terrain":
            new["terrain"] = old["terrain"]
        case "open edge":
            info["open_interior_edges"] = 1
        case "moved physics":
            step["collision_changed"] = True
        case "duplicated parent":
            step["matched_parents"] += 1
        case "material":
            new["materials"][-1] = "MI_other"
        case "changed source":
            info["surface_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        panels._balance(new, old, info)


def test_expected_cut_is_still_a_geometry_change(tmp_path):
    old = tmp_path / "base.json"
    old.write_text("{}")
    trial = tmp_path / "trial.json"
    trial.write_text(
        json.dumps({"vermilion": True, "vermilion_reference_sha256": panels.sha(old)})
    )
    data = {
        "material_only_compatible": False,
        "unexpected_for_material_only": ["builder_geometry", "vermilion_geometry"],
        "recipe": {"vermilion": [None, True]},
        "metrics": {
            "textures": [2, 3],
            "material_slots": [5, 6],
            "unique_materials": [4, 5],
            "merged_triangles": [100, 116],
            "texture_payload_bytes": [300, 380],
            "vermilion_faces": [None, 12],
            "vermilion_added": [None, 16],
        },
        "registration": {"stage_ir": ["x", "x"]},
        "texture_changes": {"vermilion": [None, {"payload_bytes": 80}]},
        "material_changes": {"slots": ["a", "b"], "uv_and_color": ["old", "new"]},
    }
    compare_stages.check_vermilion(data, old, trial)
    for key in ("collision", "objects", "timing", "source_mesh"):
        altered = deepcopy(data)
        altered["unexpected_for_material_only"].append(key)
        with pytest.raises(ValueError):
            compare_stages.check_vermilion(altered, old, trial)
    data["metrics"]["merged_triangles"][1] += 1
    with pytest.raises(ValueError):
        compare_stages.check_vermilion(data, old, trial)


def test_control_is_independent_and_requires_matching_gutters(tmp_path):
    path = tmp_path / "paths.json"
    for value in (
        {"white_finish": True},
        {"vermilion": True},
        {"gutters": False},
        {"compact": False},
    ):
        path.write_text(json.dumps({"gutters": True, "compact": True, **value}))
        with pytest.raises(ValueError, match="untreated"):
            panels._control(path)


def test_visible_panels_require_all_the_original_road_partitions(tmp_path):
    name = "render/touge_surface.json"
    file = tmp_path / name
    file.parent.mkdir()
    file.write_text(json.dumps({"road": {"retained_rows": 2}}))
    hashes = {name: panels.sha(file)}
    pavement, white, red, ochre = np.array(
        [[[0, 2, 4]], [[2, 3, 4]], [[3, 1, 4]], [[1, 0, 4]]], dtype=np.uint32
    )

    def check(*layers):
        return skyline_preview._panel_edges(tmp_path, hashes, 2, *layers)

    assert check(pavement, white, red, ochre) == 4
    assert check(np.vstack([pavement, ochre]), white, red, None) == 4
    for layers in (
        (pavement, white, red),
        (pavement, white, red, ochre, red),
        (pavement, white, red[:, ::-1], ochre),
    ):
        with pytest.raises(ValueError, match="seam"):
            check(*layers)
    file.write_text("{}")
    with pytest.raises(ValueError, match="register"):
        check(pavement, white, red, ochre)


def test_matching_road_cannot_hide_placement_snapshot_or_report_changes(
    tmp_path, ledger, monkeypatch
):
    old, new, info = ledger
    src = tmp_path / "src"
    stage = tmp_path / "trial"
    ref = tmp_path / "paths.json"
    log = tmp_path / "report.json"
    ref.write_text("{}")
    log.write_text("{}")
    for folder in (src, stage):
        (folder / "render").mkdir(parents=True)
        for key in ("collision.glb", "stage.json", "render/touge_surface.glb"):
            (folder / key).write_text(key)
    for key in panels.FILES:
        (stage / key).write_text("registered")

    def digest(doc, *, painted):
        assert not painted
        return panels.white_finish._digest(doc)

    monkeypatch.setattr(panels.white_finish, "_report", digest)
    original = {
        "placement": {"angle": 5},
        "cell": {"visuals": old},
        "pace": ["start", "finish"],
    }
    control = ref, {}, src, log, original
    current = {**deepcopy(original), "cell": {"visuals": new}}
    info["placement"] = original["placement"]
    info["control"] = {
        "reference_sha256": panels.sha(ref),
        "report_sha256": panels.sha(log),
        "inputs_sha256": panels.white_finish._digest(panels.white_finish._inputs(src)),
        "proof_sha256": digest(original, painted=False),
    }
    panels._matched(stage, current, control, info)
    with pytest.raises(ValueError, match="placement"):
        panels._matched(stage, {**current, "placement": {"angle": 6}}, control, info)
    with pytest.raises(ValueError, match="outside"):
        panels._matched(stage, {**current, "pace": ["finish"]}, control, info)
    (stage / "collision.glb").write_text("altered")
    with pytest.raises(ValueError, match="prepared"):
        panels._matched(stage, current, control, info)
    log.write_text("changed report")
    with pytest.raises(ValueError, match="Reference"):
        panels._matched(stage, current, control, info)
