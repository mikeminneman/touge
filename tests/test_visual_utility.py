"""Offline checks for painted approaches, replay pins and utility footprints."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import (
        utility_spans,
        visual_footprint,
        visual_native,
        visual_native_check,
    )
finally:
    sys.path.pop(0)


def utility():
    key = utility_spans.PREFIX + "0000"
    t = {"acr_strip": {"line": [[-8, 0, 0], [4, 0, 0]], "height_m": 0.04}}
    instance = {
        "id": key,
        "template": key,
        "transform": {
            "matrix": None,
            "rotation": [0, 0, 0, 1],
            "scale": [1, 1, 1],
            "position": [2, 910, -8],
        },
    }
    obj = {"instances": [instance], "templates": {key: t}}
    info = {
        "enabled": True,
        "strips": 1,
        "strip_sha256": utility_spans._digest(utility_spans._selection(obj)),
        "roots": [[6, 903, -8]],
    }
    return {"validation": {"utility": info}, "objects": obj}


def test_keep_full_projected_lines_and_hollow_pole():
    xy = np.array([[2, 8.1], [2, 8.56], [6.63, 8], [2, -8], [6, 8]], float)
    stage = utility()
    fit, gap = visual_footprint.exclusion(
        stage, Path("unused"), None, {"meshes": []}, xy, np.full(len(xy), 0.2)
    )
    assert fit.tolist() == [False, True, False, True, False]
    assert gap["utility"] == pytest.approx([-0.1, 0.36, 0.26, 15.8, -0.37])
    assert visual_footprint._utility({"validation": {}}, xy, 0.2) is None


@pytest.mark.parametrize("change", ["unknown", "geometry", "count", "copy", "root"])
def test_unregistered_utility_is_not_an_empty_scene(change):
    stage = utility()
    item = stage["objects"]["instances"][0]
    if change == "unknown":
        stage["validation"].clear()
    if change == "geometry":
        item["transform"]["position"][1] += 1
    if change == "count":
        stage["validation"]["utility"]["strips"] = 0
    if change == "copy":
        stage["objects"]["instances"].append(item)
    if change == "root":
        stage["validation"]["utility"]["roots"][0][1] = float("nan")
    with pytest.raises(ValueError):
        visual_footprint._utility(stage, np.ones((1, 2)), np.array([1.0]))


def test_fence_uses_serialized_parts_only_after_registration(monkeypatch):
    from integrations import path_fence

    stage = utility()
    parts = utility_spans._selection(stage["objects"])
    xy = np.array([[2, 8.54], [2, 8.56], [2, -8]])
    mesh = {"meshes": []}
    args = (Path("unused"), None, mesh, xy, np.full(3, 0.20))
    stage = {"validation": {}, "objects": {"templates": {}, "instances": []}}
    k = path_fence.PREFIX + "1"
    stage["objects"]["templates"][k] = {}
    with pytest.raises(ValueError, match="Unused path fence"):
        visual_footprint.exclusion(stage, *args)
    stage["objects"]["instances"].append({"id": k, "template": k})
    with pytest.raises(ValueError, match="Unregistered path fence"):
        visual_footprint.exclusion(stage, *args)
    monkeypatch.setattr(path_fence, "_registered", lambda s: (parts, []))
    keep, gap = visual_footprint.exclusion(stage, *args)
    assert keep.tolist() == [False, True, True]
    assert gap["path_fence"] == pytest.approx([0.34, 0.36, 15.8])


def document(root):
    for k in visual_native.INPUTS:
        file = root / k
        file.parent.mkdir(exist_ok=True)
        file.write_text(k)
    row = [1, 2, 3, 0.42, 0.35, 0, 7325, 0, 0]
    tpl, _ = visual_native.fit(row, False)
    plan = {
        "inputs": {k: visual_native.sha(root / k) for k in visual_native.INPUTS},
        "targets": [[0, 0, 3]],
        "axes": "ENU",
        "sources": ["credit"],
        "templates": {tpl: 1},
        "sites": [row],
        "tall": False,
        "lod0_triangles": 97,
    }
    return plan


def replay(plan, tmp):
    return visual_native._read_plan(
        {"plan": plan, "plan_sha256": visual_native.digest(plan)}, tmp
    )


def test_prepared_camera_file_is_bound_even_if_stage_hash_stays():
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as path:
        tmp = Path(path)
        plan = document(tmp)
        key = visual_native.CAMERAS
        f = tmp / key
        f.parent.mkdir()
        f.write_text("before")
        with pytest.raises(ValueError, match="Different stage"):
            replay(plan, tmp)
        plan["inputs"][key] = visual_native.sha(f)
        replay(plan, tmp)
        f.write_text("after")
        with pytest.raises(ValueError, match="Different stage"):
            replay(plan, tmp)
        f.unlink()
        with pytest.raises(ValueError, match="Different stage"):
            replay(plan, tmp)


def test_approach_bound_at_both_sides_of_paint_generation(tmp_path):
    plan = document(tmp_path)
    f = tmp_path / visual_native.APPROACH
    f.write_text("registered")
    with pytest.raises(ValueError, match="Missing planting approach"):
        replay(plan, tmp_path)
    plan["approach_sha256"] = visual_native.sha(f)
    with pytest.raises(ValueError, match="Stale planting approach"):
        replay(plan, tmp_path)
    plan["gutter_sha256"] = "1" * 64
    replay(plan, tmp_path)
    f.write_text("moved")
    with pytest.raises(ValueError, match="Stale planting approach"):
        replay(plan, tmp_path)
    f.unlink()
    replay(plan, tmp_path)
    visual_native_check._approach({}, {})
    row = {"touge_approach_paint": {"surface_sha256": plan["approach_sha256"]}}
    visual_native_check._approach(plan, row)
    for p, r in (({}, row), (plan, {}), ({**plan, "approach_sha256": "c" * 64}, row)):
        with pytest.raises(ValueError, match="approach"):
            visual_native_check._approach(p, r)
