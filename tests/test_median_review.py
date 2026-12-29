"""The optional median must replace the same scenery in the package and both audits."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from touge.project import sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import median_review as mr
    from integrations import plaza
    from integrations import skyline_preview as viewer
    from scripts import check_delineators as markers
finally:
    sys.path.pop(0)


def fixture():
    # Eleven complete kerb boxes and a pair of end markers.
    tx = {}
    items = {}
    omit = []
    obj = {}
    old = {}
    removed = {}

    def add(key, stem, seg, source="Touge visual plaza proposal"):
        tx[key] = {
            "source": source,
            "decor": True,
            "bodies": [{"shapes": []}],
            "acr_strip": {
                "texture": f"render/{stem}.dds",
                "line": [[i, 0, 0] for i in range(seg + 1)],
                "height_m": 0.5,
                "repeat_m": 1.0,
            },
        }
        items[key] = {
            "id": key,
            "template": key,
            "transform": {
                "rotation": [0, 0, 0, 1],
                "scale": [1, 1, 1],
                "position": [len(items) * 10, 0, 0],
                "matrix": None,
            },
        }

    for role, num in [("kerb", 11), ("hazard", 1), ("reflector", 1)]:
        name = "touge_plaza_" + role
        for j in range(num * 2):
            key = f"{name}_{j}"
            add(key, name, 4 if j % 2 else 1)
            omit.append(key)
        add(name, name, 1)
        old[role] = 20 * num + 4
        removed[name] = 20 * num
        target = 4 + int(role == "kerb")
        file = f"render/{name}.dds"
        obj["strip:" + file] = f"{target} triangles, {file} through a MIC"
    add("touge_lake", "touge_lake", 1, "Touge lake surface")
    obj["strip:render/touge_lake.dds"] = (
        "4 triangles, render/touge_lake.dds through a MIC"
    )
    obj["templates"] = dict.fromkeys(tx, "strip")
    obj["strips"] = f"{len(tx)} strips"
    meta = {
        "plazas": {
            "enabled": True,
            "collision": False,
            "gates": 0,
            "side_clearance_m": 0.3,
            "strips": len(items) - 1,
            "triangles": old,
        },
        "horizon": {"water_strips": 1},
    }
    stage = {
        "id": "skyline",
        "validation": meta,
        "objects": {"templates": tx, "instances": list(items.values())},
    }
    row = {
        "surface_sha256": "a" * 64,
        "collision_changed": False,
        "added_triangles": 2,
        "input_ground": 200,
        "output_ground": 200,
        "input_apron": 100,
        "output_apron": 101,
        "concrete_triangles": 1,
        "paving_triangles": 1,
    }
    visual = {
        "objects": obj,
        mr.LAYER: row,
        "touge_approach_paint": {
            "surface_sha256": "b" * 64,
            "output_apron": 100,
            "collision_changed": False,
        },
        "touge_island_finish": {
            "binary_sha256": "c" * 64,
            "surface_sha256": "b" * 64,
            "ground": 200,
            "collision_changed": False,
        },
    }
    data = {
        **row,
        "omitted_templates": omit,
        "removed": removed,
        "concrete_faces": [0],
        "paving_faces": [1],
    }
    mesh = (
        np.array([[1.0, 0, 0], [0, 0, 0], [0, 1, 0]]),
        np.array([[0, 1, 2]]),
        np.zeros((3, 2)),
    )
    return stage, visual, data, mesh


def test_replaced_faces_are_seen_in_the_viewer_and_marker_clearance():
    stage, visual, data, mesh = fixture()
    obj = stage["objects"]
    report = {"stage": stage["id"], "cell": {"visuals": visual}}
    plaza.verify_plazas(stage, report, median=data)
    with pytest.raises(ValueError, match="Unregistered plaza"):
        plaza.verify_plazas(stage, report)
    streams = {
        name: (v, f)
        for name, v, f, _ in viewer.strips(
            obj,
            {r["id"]: r for r in obj["instances"]},
            stage["validation"],
            0,
            visual,
            median=(data, mesh),
        )
    }
    assert {key: len(f) for key, (_, f) in streams.items()} == {
        mr.KERB: 5,
        "touge_lake": 4,
        "touge_plaza_hazard": 4,
        "touge_plaza_reflector": 4,
    }
    v, f = streams[mr.KERB]
    assert np.array_equal(v[f[-1]], mesh[0])
    tri, labels, records = markers._furniture(
        stage, visual["objects"], {}, lambda p: p * 100, median=(data, mesh[0][None])
    )
    assert len(tri) == 9 and np.array_equal(tri[-1], mesh[0])
    assert not {records[i]["template"] for i in labels}.intersection(
        data["omitted_templates"]
    )
    assert records[labels[-1]]["template"] == mr.LAYER
    low = np.array([[0.12, 0.11, -0.05]])
    high = np.array([[0.24, 0.19, 0.03]])
    _, hits = markers._nearest(tri, low, high)
    assert set(hits) == {(0, 8)}


@pytest.mark.parametrize(
    "case", ["duplicate", "physical", "unknown", "count", "wrong_source"]
)
def test_only_declared_decor_can_be_replaced(case):
    stage, _, data, _ = fixture()
    templates = stage["objects"]["templates"]
    ids = data["omitted_templates"]
    if case == "duplicate":
        ids[0] = ids[1]
    if case == "physical":
        templates[ids[0]]["bodies"][0]["shapes"] = [{}]
    if case == "unknown":
        ids[0] = "touge_side_post"
    if case == "count":
        data["removed"][mr.KERB] -= 4
    if case == "wrong_source":
        templates[ids[0]]["source"] = "other"
    with pytest.raises(ValueError):
        mr.changes(templates, data)


def test_median_is_pinned_to_the_actual_control_and_final_surface(tmp_path):
    _, visual, data, _ = fixture()
    assert mr.registration(tmp_path, {}, {}) is None
    (tmp_path / "render").mkdir()
    for key in ["stage.json", "collision.glb", mr.SURFACE]:
        (tmp_path / key).write_bytes(key.encode())
    data.update(
        enabled=True,
        stage="skyline",
        surface_sha256=sha(tmp_path / mr.SURFACE),
        stage_sha256=sha(tmp_path / "stage.json"),
        collision_sha256=sha(tmp_path / "collision.glb"),
        credit="Survey",
        warning="Estimated",
    )
    file = tmp_path / mr.REGISTER
    file.write_text(json.dumps(data))
    row = visual[mr.LAYER]
    row.update(sha256=sha(file), surface_sha256=data["surface_sha256"])
    paths = {
        "turn_paint": True,
        "island_finish": True,
        "tapered_median": True,
        "tapered_median_sha256": sha(file),
    }
    result = mr.registration(tmp_path, visual, paths)
    assert mr.summary(result)["net_triangles"] == 2 - 260
    assert mr.signature({}) is None
    signature = mr.signature(visual)
    assert signature != mr.signature(
        {**visual, "touge_marker_finish": {"sha256": "d" * 64}}
    )
    for key in paths:
        with pytest.raises(ValueError):
            mr.registration(
                tmp_path, visual, {k: v for k, v in paths.items() if k != key}
            )
    for key in mr.COUNTS:
        row[key] += 1
        with pytest.raises(ValueError):
            mr.registration(tmp_path, visual, paths)
        row[key] -= 1
    (tmp_path / mr.SURFACE).write_bytes(b"altered")
    with pytest.raises(ValueError, match="Wrong median"):
        mr.registration(tmp_path, visual, paths)


def test_bad_median_cli_order_is_rejected(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from integrations import render_builder

    monkeypatch.setattr(
        sys, "argv", ["render_builder.py", str(tmp_path), "--tapered-median"]
    )
    with pytest.raises(SystemExit):
        render_builder.main()
    assert "--tapered-median requires" in capsys.readouterr().err
