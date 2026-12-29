"""Private stand wiring tests with synthetic snapshots and additive receipts."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
import shapely as sh

from touge.project import sha


@pytest.fixture
def ctrl(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import minami_control

    return minami_control


@pytest.fixture
def paired(ctrl, tmp_path, monkeypatch):
    stage_dir = tmp_path / "stage"
    (stage_dir / "render").mkdir(parents=True)
    parent = tmp_path / "parent.json"
    parent.write_bytes(b"exact parent")
    companion = tmp_path / "companion.json"
    surfaces = {}
    for key, name in ctrl.minami_plan.SURFACES.items():
        path = stage_dir / name
        path.write_bytes(key.encode())
        surfaces[key] = sha(path)
    plan = {
        "parent_file_sha256": sha(parent),
        "parent_sha256": "a" * 64,
        "inputs": {"stage.json": "d" * 64},
        "surfaces": surfaces,
        "instances": [{"guard": [i, 7, -1, 8, 3]} for i in range(16)],
    }
    doc = {"plan": plan, "plan_sha256": ctrl.visual_native.digest(plan)}
    companion.write_text(json.dumps(doc))
    run = {
        "id": "TougeSkylinePilot",
        "flank_trial": "extended",
        "flank_sha256": "f" * 64,
        "gutter_extension": "both",
        "plant_plan": parent.name,
        "plant_sha256": sha(parent),
        "minami_stand": companion.name,
        "minami_sha256": sha(companion),
    }
    meta = {
        "native_canopy": {"instances": 24},
        "trees": {"statuses": {"placed": 2}},
        ctrl.GROUP: {
            "preview": [[float(k), 7.0, 0.4, 8.0, 1.5] for k in range(16)],
            "registration": doc,
            "instances_sha256": "c" * 64,
            "lod0_triangles": 46316,
            "plan_sha256": doc["plan_sha256"],
            "parent_sha256": plan["parent_sha256"],
        },
    }
    stage = {"id": "skyline", "validation": meta}
    (stage_dir / "stage.json").write_text(json.dumps(stage))
    visual = {
        "touge_grove_stage_sha256": sha(stage_dir / "stage.json"),
        "touge_flank": {"sha256": run["flank_sha256"]},
    }
    report = {"cell": {"visuals": visual}}

    # Artist module tests validate the stand and its real survey gates.
    monkeypatch.setattr(ctrl.minami_receipt, "verify_group", lambda a, b: 16)
    monkeypatch.setattr(ctrl.minami_native, "verify_group", lambda a: 16)
    monkeypatch.setattr(ctrl.minami_plan, "read_plan", lambda d: d["plan"])

    def actual_parent(s, p, path):
        assert s == stage and p == plan and path == parent

    def actual_files(folder, files):
        assert folder == stage_dir and files == plan["inputs"]

    monkeypatch.setattr(ctrl.minami_native, "_parent", actual_parent)
    monkeypatch.setattr(ctrl.minami_native, "_files", actual_files)
    return tmp_path, run, stage_dir, stage, report


def test_stand_registration_excludes_private_fields(ctrl, paired):
    base, run, _, stage, report = paired
    result = ctrl.manifest(*paired)
    row = result["group"]
    assert row["count"] == 16 and row["trees"] == 42 and row["lod0_triangles"] == 46316
    assert ctrl.summary(stage, report) == row
    assert result["companion_sha256"] == run["minami_sha256"]
    serialized = json.dumps(result)
    assert all(
        word not in serialized
        for word in (str(base), "guard", "companion.json", "position", "registration")
    )
    disks = ctrl.envelopes(stage)
    assert len(disks) == 16 and disks[0].covers(sh.Point(0, -7))
    assert disks[0].exterior.distance(sh.Point(0, -7)) >= 3 - 1e-9
    assert not disks[0].covers(sh.Point(0, 7))


@pytest.mark.parametrize(
    "fault",
    [
        "parent",
        "companion",
        "alternate",
        "display",
        "stage",
        "flank",
        "missing path",
        "missing digest",
        "partial gutter",
        "core",
        "project",
        "unknown",
        "network",
    ],
)
def test_reject_unpaired_stand(ctrl, paired, fault):
    base, run, folder, _, report = paired
    if fault == "parent":
        (base / run["plant_plan"]).write_bytes(b"another parent")
    if fault == "companion":
        (base / run["minami_stand"]).write_bytes(b"changed")
    if fault == "alternate":
        path = base / run["minami_stand"]
        data = json.loads(path.read_bytes())
        data["plan"]["instances"].reverse()
        data["plan_sha256"] = ctrl.visual_native.digest(data["plan"])
        path.write_text(json.dumps(data))
        run["minami_sha256"] = sha(path)
    if fault == "display":
        (folder / ctrl.visual_native.TAPERED).write_bytes(b"changed")
    if fault == "stage":
        (folder / "stage.json").write_bytes(b"other")
    if fault == "flank":
        report["cell"]["visuals"]["touge_flank"]["sha256"] = "d" * 64
    if fault == "missing path":
        del run["minami_stand"]
    if fault == "missing digest":
        del run["minami_sha256"]
    if fault == "partial gutter":
        run["gutter_extension"] = "section"
    if fault == "core":
        run["flank_trial"] = "core"
    if fault == "project":
        run["id"] = "Other"
    if fault == "unknown":
        run["minami_extra"] = True
    if fault == "network":
        run["minami_stand"] = "//remote/companion"
    with pytest.raises(ValueError):
        ctrl.manifest(*paired)


def test_archive_requires_last_sixteen_in_order(ctrl, paired):
    _, run, _, stage, _ = paired
    cost = {"minami": ctrl.manifest(*paired)}
    record = cost["minami"]["group"]
    data = {
        "build": {"minami_trees": 16, "trees": 42, "ground_cover": 1417, "infill": 24},
        "trees": [None] * 26 + stage["validation"][ctrl.GROUP]["preview"],
        "minami": deepcopy(record),
    }
    assert ctrl.archive(data, cost, run) == 16
    for k in ("minami_trees", "trees", "ground_cover", "infill"):
        altered = deepcopy(data)
        altered["build"][k] += 1
        with pytest.raises(ValueError):
            ctrl.archive(altered, cost, run)
    with pytest.raises(ValueError):
        ctrl.archive(data, {}, run)
    with pytest.raises(ValueError):
        ctrl.archive(data, cost, {**run, "minami_sha256": "1" * 64})
    with pytest.raises(ValueError):
        ctrl.archive(data, cost, {**run, "plant_sha256": "1" * 64})
    with pytest.raises(ValueError):
        ctrl.archive({**data, "trees": data["trees"][::-1]}, cost, run)
    data["minami"]["plan_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        ctrl.archive(data, cost, run)


def test_untreated_and_orphan_controls(ctrl, tmp_path):
    stage = {"id": "skyline", "validation": {"trees": {"statuses": {}}}}
    run = {"gutter_extension": "both"}
    assert ctrl.archive({}, {}, run) == 0
    assert ctrl.manifest(tmp_path, run, tmp_path, stage, {}) is None
    assert ctrl.envelopes(stage) == []
    with pytest.raises(ValueError):
        ctrl.selected({**run, "minami_sha256": "1" * 64}, False)
    from integrations import trees

    with pytest.raises(ValueError):
        trees.verify_trees(
            stage, {"stage": "skyline", "baked": {"objects": {"minami_stale": 1}}}
        )
    with pytest.raises(ValueError):
        ctrl.summary({**stage, "objects": {"scenery": {"minami_trees": 16}}}, {})


def test_postfit_removes_only_registered_tail(ctrl, monkeypatch):
    from integrations import chord_control as cc

    original = {"decor": True, "bodies": [{"shapes": []}]}
    obj = {
        "templates": {"original": original},
        "instances": [{"template": "original", "id": "old"}],
        "instances_total": 1,
        "instances_in_corridor": 1,
        "scenery": {"trees": 1},
        "render": {"file": "objects.glb"},
    }
    stage = {
        "validation": {"roadside": {}},
        "sources": {"attribution": []},
        "objects": obj,
    }
    fixed = cc._fixed(stage, 1, set())
    keys = ctrl.minami_native.COUNTS
    stage["validation"][ctrl.GROUP] = {"templates": keys}
    obj["scenery"]["minami_trees"] = 16
    for k, n in keys.items():
        obj["templates"][k] = deepcopy(original)
        obj["instances"].extend({"id": k + str(i), "template": k} for i in range(n))
    obj["instances_total"] += 16
    obj["instances_in_corridor"] += 16
    monkeypatch.setattr(ctrl.minami_native, "verify_group", lambda s: 16)
    allowed = cc._postfit(stage, 1, None)
    assert allowed == set(keys) and cc._fixed(stage, 1, allowed) == fixed
    obj["instances"][0]["id"] = "moved"
    assert cc._fixed(stage, 1, allowed) != fixed
    obj["instances"][0]["template"] = next(iter(keys))
    with pytest.raises(ValueError):
        cc._postfit(stage, 1, None)
    obj["instances"][0]["template"] = "original"
    obj["instances"].append({"id": "orphan", "template": "original"})
    with pytest.raises(ValueError):
        cc._postfit(stage, 1, None)
    obj["instances"].pop()
    obj["templates"][next(iter(keys))]["bodies"][0]["shapes"] = ["collision"]
    with pytest.raises(ValueError):
        cc._postfit(stage, 1, None)


@pytest.mark.parametrize("layer", ["white", "vermilion"])
def test_paint_reference_requires_identical_companion_bytes(
    ctrl, paired, layer, monkeypatch
):
    from integrations import vermilion_control as red
    from integrations import white_finish as white

    base, run, prepared, _, report = paired
    ref = base / "reference"
    ref.mkdir()
    for k in ("plant_plan", "minami_stand"):
        (ref / run[k]).write_bytes((base / run[k]).read_bytes())
    file = ref / "paths.json"
    file.write_text(json.dumps(run))
    digest = "a" * 64
    module = white if layer == "white" else red
    monkeypatch.setattr(module, "review", lambda *a: {"sha256": digest})
    if layer == "white":
        monkeypatch.setattr(module, "verify", lambda *a: True)
    else:
        monkeypatch.setattr(module.inscription_builder, "review", lambda *a: None)
        monkeypatch.setattr(module.south_dashes, "review", lambda *a: None)
        monkeypatch.setattr(module, "_pair", lambda *a: (file, run))
        monkeypatch.setattr(module, "_matched", lambda *a: None)
    name = "white_finish" if layer == "white" else layer
    options = {
        **run,
        name: True,
        name + "_sha256": digest,
        layer + "_reference": str(file),
        layer + "_reference_sha256": sha(file),
    }
    path = base / "paths.json"
    assert module.manifest(path, options, prepared, report)
    (ref / run["minami_stand"]).write_bytes(b"different")
    with pytest.raises(ValueError):
        module.manifest(path, options, prepared, report)
