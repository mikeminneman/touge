"""Paired wall and chord pins and the independent final-stage checks."""

import copy
from pathlib import Path

import pytest


@pytest.fixture
def cc(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import chord_control

    return chord_control


def _dry(cc):
    key = "touge_side_block"
    stage = {
        "objects": {
            "templates": {
                key: {"acr_strip": {"line": [[0, 0, 0], [1, 1, 1]]}},
                "roof": {"decor": True},
            },
            "instances": [
                {"template": key, "id": key},
                {"template": "roof", "id": "house", "transform": [0, 8, 12]},
            ],
            "instances_total": 2,
            "instances_in_corridor": 2,
            "scenery": {"trees": 1},
            "render": {"prototypes": 1},
        },
        "gates": [[0, 1, 2]],
        "validation": {"roadside": {"posts": 123}},
        "sources": {"attribution": ["control"]},
    }
    check = {
        "review": "old-review",
        "strips": cc.wall._strip_digest(stage),
        "materials": {"ground": "display"},
        "posts": cc._digest(["marker"]),
        "collision": "collision",
    }
    side = stage["validation"]["roadside"]
    side["coping"] = check
    cc._check_walls(stage, "old-review", ["marker"], check["materials"], "collision")
    proof = {
        "review": "new-review",
        "strips": cc.wall._strip_digest(stage),
        "control_review": check["review"],
        "control_strips": check["strips"],
        "fixed": cc._fixed(stage, 2, set()),
        "count": 2,
        "materials": copy.deepcopy(check["materials"]),
        "posts": check["posts"],
        "collision": "collision",
        "utility": None,
    }
    side["chords"] = {**proof, "digest": cc._digest(proof)}
    return (
        stage,
        side["chords"],
        "new-review",
        ["marker"],
        {"ground": "display"},
        "collision",
    )


@pytest.mark.parametrize(
    "case",
    [
        "gate",
        "review",
        "house",
        "wall",
        "marker",
        "collision",
        "ground",
        "receipt",
        "original",
        "selection",
        "duplicate",
        "utility",
        "extra",
    ],
)
def test_both_ends_of_cable_edit_are_pinned(cc, case):
    args = list(_dry(cc))
    cc._validate(*args)
    stage, receipt, *_ = args
    obj = stage["objects"]
    if case == "gate":
        stage["gates"][0][0] = 0.002
    if case == "review":
        args[2] = "old-review"
    if case == "house":
        obj["instances"][1]["transform"][1] += 0.01
    if case == "wall":
        obj["templates"]["touge_side_block"]["acr_strip"]["line"][0][1] = 0.01
    if case == "marker":
        args[3] = ["moved"]
    if case == "collision":
        args[-1] = "new"
    if case == "ground":
        args[4]["ground"] = "new"
    if case == "receipt":
        receipt["count"] -= 1
    if case == "original":
        stage["validation"]["roadside"]["coping"]["review"] = "new-review"
    if case == "selection":
        receipt["control_strips"] = "moved"
        receipt["digest"] = cc._digest(
            {k: v for k, v in receipt.items() if k != "digest"}
        )
    if case == "duplicate":
        obj["instances"].append(obj["instances"][0])
    if case == "utility":
        stage["validation"]["utility"] = {"enabled": True}
    if case == "extra":
        obj["instances"].append({"id": "extra", "template": "roof"})
    with pytest.raises(ValueError):
        cc._validate(*args)


@pytest.mark.parametrize("case", ["solid", "pose", "extra", "unregistered"])
def test_later_registered_native_layers_keep_the_same_control(cc, case):
    args = _dry(cc)
    stage = args[0]
    obj = stage["objects"]
    key = cc.visual_native.PALETTE[1][0]
    obj["templates"][key] = {"decor": True, "bodies": [{"shapes": []}]}
    obj["instances"].append({"id": "verge_0", "template": key, "transform": [1, 2, 3]})
    obj["instances_in_corridor"] += 1
    obj["instances_total"] += 1
    stage["validation"]["native_cover"] = {
        "instances": 1,
        "instances_sha256": cc._digest(obj["instances"][-1:]),
    }
    cc._validate(*args)
    if case == "pose":
        obj["instances"][-1]["transform"][0] += 0.5
    if case == "solid":
        obj["templates"][key]["bodies"][0]["shapes"].append("solid")
    if case == "extra":
        obj["templates"]["rogue"] = {}
    if case == "unregistered":
        del stage["validation"]["native_cover"]
    with pytest.raises(ValueError):
        cc._validate(*args)


def test_before_coping_pin_includes_review_and_all_strips(cc):
    stage, *_ = _dry(cc)
    with pytest.raises(ValueError, match="pre-chord"):
        cc._check_walls(stage, "wrong", ["marker"], {"ground": "display"}, "collision")


def test_bad_gutter_marker_fails_before_surface_use(cc, monkeypatch, tmp_path):
    folder = tmp_path
    markers = folder / "markers.json"
    for k in ("collision.glb", "stage.json", "surface", markers.name):
        (folder / k).write_bytes(b"dry")
    monkeypatch.setattr(cc.rails, "_display", lambda *args: folder / "surface")
    monkeypatch.setattr(cc, "_read", lambda *args: {"marker_sha256": "invalid"})
    with pytest.raises(ValueError, match="Stale chord display"):
        cc._display(folder, {"id": "test"}, markers)


@pytest.mark.parametrize("change", ["pole", "old-furniture", "unplanned"])
def test_planned_utility_objects_match_the_reserved_geometry(cc, change):
    stage, receipt, *_ = _dry(cc)
    obj = stage["objects"]
    name = "touge_utility_0001"
    obj["templates"]["touge_side_block"]["acr_strip"]["texture"] = (
        "render/touge_side_blocks.dds"
    )
    obj["templates"][name] = {
        "decor": True,
        "bodies": [],
        "acr_strip": {"line": [1, 2]},
    }
    obj["instances"].append({"id": name, "template": name, "transform": [0, 1, 2]})
    receipt["utility"] = {
        "source": "pinned",
        "geometry": cc._digest(cc.utility_spans._selection(obj)),
    }
    stage["validation"]["utility"] = {
        "source_sha256": "pinned",
        "collision": False,
        "enabled": True,
        "furniture_sha256": cc._digest(cc.utility_spans._selection(obj, utility=False)),
    }
    assert cc._postfit(stage, 2, receipt["utility"]) == {name}
    if change == "pole":
        obj["instances"][-1]["transform"][0] = 0.001
    if change == "old-furniture":
        obj["templates"]["touge_side_block"]["acr_strip"]["line"][0][1] = 0.001
    if change == "unplanned":
        receipt["utility"] = None
    with pytest.raises(ValueError, match="utility"):
        cc._postfit(stage, 2, receipt["utility"])


def test_planned_fence_layout_precedes_utility_and_planting(cc):
    from integrations import path_fence as fence

    stage, *_ = _dry(cc)
    stage["objects"]["templates"]["touge_side_block"]["acr_strip"]["texture"] = (
        "render/touge_side_blocks.dds"
    )
    stage.update(
        id="skyline",
        coordinates={
            "origin": {"easting": 43590.0, "northing": -85215.0, "crs": "EPSG:6676"}
        },
    )
    meta = stage["validation"]
    meta["roadside"]["scenery_sha256"] = "registered"
    obj = stage["objects"]
    dry = cc._fixed(stage, 2, set())
    cfg, stamp = fence._review(stage)
    mode = "survey"
    runs = fence._runs(cfg, mode)
    obstacles, proof = cc._fence(stage, mode)
    assert obstacles and all(g.is_valid for g in obstacles)
    selected, cost = fence.generate(fence._local(runs, stage["coordinates"]["origin"]))
    meta["path_fence"] = {
        "enabled": True,
        "collision": False,
        "source_sha256": stamp,
        "scenery_sha256": "registered",
        **fence._summary(cfg, mode, runs),
        "support": fence._expected(cfg, True),
        "furniture_sha256": cc.utility_spans._digest(fence._furniture(obj)),
        "strip_sha256": cc.utility_spans._digest(selected),
        "triangles": cost,
        "strips": len(selected),
    }
    stage["sources"]["attribution"].append(cfg["credit"])
    for k, (tpl, i) in selected.items():
        obj["templates"][k] = tpl
        obj["instances"].append(i)
    for key in ("instances_total", "instances_in_corridor"):
        obj[key] += len(selected)
    extra = cc._postfit(stage, 2, None, proof)
    assert extra == selected.keys()
    assert dry == cc._fixed(stage, 2, extra)
    for changed in [
        None,
        {**proof, "mode": "measured"},
        {**proof, "geometry": "stale"},
    ]:
        with pytest.raises(ValueError, match="path fence"):
            cc._postfit(stage, 2, None, changed)
