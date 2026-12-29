"""Standalone stage-to-viewer checks for procedural ground cover."""

import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def preview(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import cover_preview

    return cover_preview


def _stamp(stage):
    items = [i for i in stage["objects"]["instances"] if i["id"].startswith("verge_")]
    raw = json.dumps(items, sort_keys=True, separators=(",", ":"))
    stage["validation"]["native_cover"]["instances_sha256"] = hashlib.sha256(
        raw.encode()
    ).hexdigest()


@pytest.fixture
def stage(preview):
    objects = {
        "instances": [{"id": "stand_1", "template": "tree"}],
        "templates": {"tree": {"decor": True}},
        "scenery": {"ground_cover": 3, "ground_cover_colliders": 0},
    }
    plan = {"instances": 3, "templates": {}, "lod0_triangles": 97 + 54 + 27}
    keys = (
        "acrmg_decor_grasstall_01",
        "acrmg_decor_willow_01",
        "acrmg_decor_highgrass_01",
    )
    for i, key in enumerate(keys):
        mesh, _ = preview.check.REFERENCES[key]
        plan["templates"][key] = 1
        objects["templates"][key] = {
            "decor": True,
            "bodies": [
                {"sub_entity": key, "renderable": key, "static": True, "shapes": []}
            ],
            "acr_render": {
                "mesh": mesh,
                "material": None,
                "lod": 0,
                "transform": {
                    "position": [0, 0, 0],
                    "rotation": [0, 0, 0, 1],
                    "matrix": None,
                    "scale": None,
                },
            },
        }
        objects["instances"].append(
            {
                "id": "verge_"
                + ("ffffffffffffffff", "0000000000000000", "abcdef0182552244")[i],
                "template": key,
                "kind": "basic",
                "tag": None,
                "transform": {
                    "position": [i - 2, 902.98 + i, 4 - i],
                    "rotation": [0, 0.707107, 0, 0.707107],
                    "scale": [(0.55, 1, 1.6)[i]] * 3,
                    "matrix": None,
                },
            }
        )
    stage = {"objects": objects, "validation": {"native_cover": plan}}
    _stamp(stage)
    return stage


def test_local_enu_with_catalog_half_axes_and_already_sunk_roots(preview, stage):
    before = deepcopy(stage)
    points = preview.cover_points(stage, 900)
    expected = [
        [-2, -4, 2.98, 0.36 * 0.55, 0.31 * 0.55, 0, 0xFFFFFF],
        [-1, -3, 3.98, 0.46, 0.50, 1, 0],
        [0, -2, 4.98, 1.10 * 1.6, 1.40 * 1.6, 2, 0x552244],
    ]
    assert len(points) == len(expected)
    for row, reference in zip(points, expected, strict=True):
        assert row == pytest.approx(reference)
        assert type(row[-1]) is int and 0 <= row[-1] < 2**24
    assert stage == before
    assert points == preview.cover_points(stage, 900)
    stage["objects"]["instances"].reverse()
    with pytest.raises(ValueError, match="placements"):
        preview.cover_points(stage, 900)
    _stamp(stage)
    assert preview.cover_points(stage, 900) == points[::-1]


def test_absence_is_distinct_from_lost_registration(preview, stage):
    assert preview.cover_points({}, 900) == []
    bare = {
        "templates": {"tree": {}},
        "instances": [{"template": "tree", "id": "stand_1"}],
    }
    assert preview.cover_points({"objects": bare}, 900) == []
    del stage["validation"]["native_cover"]
    with pytest.raises(ValueError):
        preview.cover_points(stage, 900)
    bare["instances"][0]["id"] = "verge_0000000000000000"
    with pytest.raises(ValueError):
        preview.cover_points({"objects": bare}, 900)


def test_tall_disabled_permits_only_the_two_low_templates(preview, stage):
    plan = stage["validation"]["native_cover"]
    plan["tall"] = False
    with pytest.raises(ValueError, match="kind"):
        preview.cover_points(stage, 900)
    objects = stage["objects"]
    key = objects["instances"].pop()["template"]
    del objects["templates"][key], plan["templates"][key]
    objects["scenery"]["ground_cover"] = plan["instances"] = 2
    plan["lod0_triangles"] -= 27
    _stamp(stage)
    assert [row[5] for row in preview.cover_points(stage, 900)] == [0, 1]


@pytest.mark.parametrize("z0", [None, True, float("nan"), float("inf")])
def test_invalid_survey_elevation(preview, stage, z0):
    with pytest.raises(ValueError):
        preview.cover_points(stage, z0)


@pytest.mark.parametrize(
    "change",
    [
        "digest",
        "position",
        "count",
        "class",
        "budget",
        "bodies",
        "mesh",
        "pivot",
        "colliders",
        "slug",
        "duplicate",
        "orphan",
        "missing",
    ],
)
def test_changed_registration_and_templates_fail_closed(preview, stage, change):
    obj = stage["objects"]
    item = obj["instances"][1]
    key = item["template"]
    tpl = obj["templates"][key]
    plan = stage["validation"]["native_cover"]
    if change == "digest":
        plan["instances_sha256"] = "0" * 64
    elif change == "position":
        item["transform"]["position"][0] += 0.001
    elif change == "count":
        plan["instances"] -= 1
    elif change == "class":
        plan["templates"][key] = True
    elif change == "budget":
        plan["lod0_triangles"] += 1
    elif change == "bodies":
        tpl["bodies"][0]["shapes"].append({"shape": "box"})
    elif change == "mesh":
        tpl["acr_render"]["mesh"] += "2"
    elif change == "pivot":
        tpl["acr_render"]["transform"]["position"][1] += 0.01
    elif change == "colliders":
        obj["scenery"]["ground_cover_colliders"] = 1
    elif change == "slug":
        item["id"] = "verge_xyz"
        _stamp(stage)
    elif change == "duplicate":
        item["id"] = obj["instances"][2]["id"]
        _stamp(stage)
    elif change == "orphan":
        item["template"] = "tree"
    elif change == "missing":
        del obj["templates"][key]
    with pytest.raises(ValueError):
        preview.cover_points(stage, 900)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("scale", [1, 1, 1.01]),
        ("scale", [0.54] * 3),
        ("scale", [True] * 3),
        ("position", [1, 2]),
        ("position", [1, False, 3]),
        ("position", [1, 2, float("inf")]),
        ("rotation", [0, 0, 1, 0]),
        ("rotation", [0, 0, 0, 2]),
        ("matrix", [1] * 16),
    ],
)
def test_rehashing_invalid_transform_does_not_enable_it(preview, stage, field, value):
    stage["objects"]["instances"][1]["transform"][field] = value
    _stamp(stage)
    with pytest.raises(ValueError):
        preview.cover_points(stage, 900)
