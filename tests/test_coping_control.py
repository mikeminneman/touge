"""Coping is eligible only for an exact replay of unedited survey walls."""

import json
from copy import deepcopy

import numpy as np
import pytest

from integrations import coping_control as control
from touge.project import sha


def test_unique_archive(tmp_path):
    with pytest.raises(ValueError, match="unique"):
        control._archive(tmp_path, "a")
    for n in (1, 2):
        path = tmp_path / f"b{n}"
        path.mkdir()
        (path / "index.json").write_text(json.dumps({"hashes": {"report": "a"}}))
        if n == 1:
            assert control._archive(tmp_path, "a")[0] == path
    with pytest.raises(ValueError, match="unique"):
        control._archive(tmp_path, "a")


@pytest.mark.parametrize(
    "change",
    [
        {"preview": False},
        {"override": True},
        {"conflicts": ["height"]},
        {"method": "guess"},
        {"heights_m": None},
        {"category": "guardrail"},
        {"skip": True},
    ],
)
def test_keep_unsupported_runs(change):
    rec = {"category": "retaining_wall", "status": "placed"}
    p = {
        "category": "retaining_wall",
        "preview": True,
        "heights_m": [1.0, 1.0, 1.0],
        "method": "steep_ground_profile",
    }
    assert control._eligible(rec, p)
    assert not control._eligible(rec, p | change)
    assert not control._eligible(rec | {"status": "review_only"}, p)


def source_parts():
    points = np.array(
        [[0.0, 1.0, 0.0], [1.0, 1.0, 0.0], [2.0, 1.0, 0.0], [3.0, 1.0, 0.0]]
    )
    delta = np.array([0.0, -0.5, 0.0])
    parts = [
        ("curb", points, delta, 1.0),
        ("cap", points[:2], delta, 1.0),
        ("cap", points[1:], delta, 1.0),
    ]
    objects = {"templates": {}}
    instances = {}
    for i, part in enumerate(parts):
        key = f"wall_{i}"
        objects["templates"][key], instances[key] = control.roadside._strip(key, *part)
    return objects, instances, parts


def test_recut_same_budget():
    objects, poses, parts = source_parts()
    curb = objects["templates"]["wall_0"]
    points = parts[0][1]
    modified = [
        parts[0],
        ("cap", points[:3], *parts[1][2:]),
        ("cap", points[2:], *parts[2][2:]),
    ]
    control._replace(objects, poses, "wall", parts, modified)
    assert curb == objects["templates"]["wall_0"]
    with pytest.raises(ValueError, match="source strip"):
        control._replace(objects, poses, "wall", parts, modified)


@pytest.mark.parametrize(
    "change,fail",
    [
        ("curb", "kerb"),
        ("strip", "strip count"),
        ("size", "triangle counts"),
        ("stale", "source strip"),
    ],
)
def test_reject_strip_changes(change, fail):
    objects, poses, parts = source_parts()
    edited = deepcopy(parts)
    if change == "curb":
        edited[0][1][1, 1] += 0.1
    elif change == "strip":
        edited.pop()
    elif change == "size":
        edited[-1] = edited[1]
    else:
        poses["wall_0"]["transform"]["position"][0] += 0.01
    with pytest.raises(ValueError, match=fail):
        control._replace(objects, poses, "wall", parts, edited)


@pytest.mark.parametrize(
    "key", ["stage_sha256", "width_m", "apron_gates", "count", "posts"]
)
def test_marker_fresh_search(tmp_path, monkeypatch, key):
    stage = tmp_path / "stage.json"
    stage.write_text("{}")
    file = tmp_path / "markers.json"
    posts = [{"position": [1.0, 2.0, 3.0], "gate": 15, "side": "left"}]
    monkeypatch.setattr(control.marker_builder, "exclusions", lambda s: {10: "a"})
    monkeypatch.setattr(control.marker_builder, "survey_plan", lambda *a: posts)
    record = {
        "stage_sha256": sha(stage),
        "width_m": control.marker_builder.WIDTH,
        "apron_gates": {"10": "a"},
        "count": 1,
        "posts": posts,
    }
    file.write_text(json.dumps(record))
    assert control._marker_plan(tmp_path, file, None) == posts
    changed = deepcopy(record)
    if key == "posts":
        changed["posts"][0]["position"][0] += 0.001
    else:
        changed[key] = None
    file.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="marker"):
        control._marker_plan(tmp_path, file, None)


@pytest.mark.parametrize("change", ["masks", "strip", "collision", "markers", "review"])
def test_recheck_final_geometry(tmp_path, monkeypatch, change):
    stage = {"objects": {"templates": {}, "instances": []}}
    for name in ("collision.glb", "roadside-review.json"):
        (tmp_path / name).write_bytes(b"registered")
    pins = {
        "review": sha(tmp_path / "roadside-review.json"),
        "collision": sha(tmp_path / "collision.glb"),
        "strips": control._strip_digest(stage),
        "posts": control._digest([1]),
        "materials": {"gutters": "a", "paving": "b"},
        "walls": {"wall_a": "continuous"},
    }
    stage["validation"] = {"roadside": {"coping": pins}}
    file = tmp_path / "stage.json"
    file.write_text(json.dumps(stage))
    monkeypatch.setattr(control, "_marker_plan", lambda *a: [1])
    monkeypatch.setattr(
        control, "_materials", lambda *a: ([], [], {"gutters": "a", "paving": "b"})
    )
    assert control.verify(tmp_path, None, None) == {"continuous": 1}
    if change == "masks":
        pins["materials"]["gutters"] = "changed"
    elif change == "strip":
        stage["objects"]["templates"][control.roadside.PREFIX + "1"] = {}
    elif change == "markers":
        monkeypatch.setattr(control, "_marker_plan", lambda *a: [2])
    else:
        pins[change] = "lost"
    file.write_text(json.dumps(stage))
    with pytest.raises(ValueError, match="Coping changed"):
        control.verify(tmp_path, None, None)
