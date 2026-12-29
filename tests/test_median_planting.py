"""Protect the actual final paving and concrete from inferred ground cover."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from touge.project import sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import island_finish as island
    from integrations import median_review as mr
    from integrations import skyline_preview, tapered_median
    from integrations import stage_preview as preview
    from integrations import verge_banks as banks
    from integrations import visual_native as native
    from integrations import visual_native_check as check
finally:
    sys.path.pop(0)


@pytest.fixture
def layers(tmp_path, monkeypatch):
    """One distinct, separated triangle per role and a pooled kerb strip."""
    index = {"meshes": [], "hashes": {}}
    (tmp_path / "render").mkdir()

    def add(name, content=b"file"):
        path = tmp_path / name
        path.write_bytes(content)
        index["hashes"][name] = sha(path)
        return sha(path)

    for key in (
        "stage.json",
        "collision.glb",
        "render/touge_gutter.json",
        "render/touge_gutter.dds",
        native.GUTTER,
        native.APPROACH,
    ):
        add(key)
    approach = add("render/touge_approach_paint.json")
    index["approach_paint"] = {"sha256": approach, "triangles": 1}
    island_pin = add("render/" + island.MANIFEST)
    data = {
        "sha256": island_pin,
        "binary_sha256": add("render/" + island.TIN),
        "input_grass": 4,
        "grass": 2,
        "setback": 1,
        "exposed_setback_m2": 1.0,
        "max_drop_m": 0.001,
    }
    index["island_finish"] = data
    info = {
        "stage": "skyline",
        "enabled": True,
        "stage_sha256": sha(tmp_path / "stage.json"),
        "collision_sha256": sha(tmp_path / "collision.glb"),
        "approach_sha256": approach,
        "island_sha256": island_pin,
        "surface_sha256": add(mr.SURFACE),
        "collision_changed": False,
        "warning": "visual",
        "credit": "test",
        "input_ground": 3,
        "output_ground": 1,
        "added_triangles": 0,
        "input_apron": 1,
        "output_apron": 2,
        "concrete_faces": [4],
        "paving_faces": [5],
        "concrete_triangles": 1,
        "paving_triangles": 1,
        "omitted_templates": ["demo"],
        "strip_ranges": {mr.KERB: [1, 3]},
        "removed": {mr.KERB: 1},
    }
    info["sha256"] = add(mr.REGISTER, json.dumps(info).encode())
    index["tapered_median"] = mr.summary(info)
    points = np.array(
        [[20 * i + x, 900, z] for i in range(7) for x, z in [(0, 0), (0, 2), (2, 0)]],
        dtype=float,
    )
    faces = np.arange(len(points)).reshape(-1, 3)
    xyz = preview.local(points, 900)
    groups = {
        "touge_apron": [0, 5],
        "touge_approach_paint": [1],
        "touge_gutter": [2],
        "touge_island_setback": [3],
        mr.KERB: [0, 1, 4],
        "ground": [6],
    }

    def save(layer, v, f):
        skyline_preview.save(
            tmp_path, tmp_path, index["meshes"], layer, "lining", v, f, color="#888888"
        )

    for name, ids in groups.items():
        save(name, xyz, faces[ids])
    turf = (points[:3], np.zeros((3, 2)), faces[:1])
    save("touge_island_grass", *island.preview_mesh(turf, 900)[:2])
    record = {
        **data,
        "faces": [3],
        "input_ground": 4,
        "ground": 3,
        "collision_changed": False,
    }
    monkeypatch.setattr(island, "replay", lambda _: (record, turf, points[faces[[3]]]))
    monkeypatch.setattr(
        tapered_median,
        "read_surface",
        lambda _: (
            points,
            faces,
            np.array([0, 5]),
            np.array([2]),
            np.array([1]),
            np.array([4]),
        ),
    )
    terrain = banks.vc.verge_sites._mesh(tmp_path, index, "ground")
    return tmp_path, tmp_path, index, terrain, [0, 0, 900]


def test_final_plant_buffer_covers_both_median_materials(layers):
    x, f, ids = banks._partition(*layers)
    assert sorted(ids) == [0, 1, 3, 4, 5]
    xy = x[f, :2].mean(axis=1)
    found = banks._apron_hits(*layers[:3], xy, np.zeros(len(xy)))
    assert sorted(found) == sorted(ids)


@pytest.mark.parametrize("fault", ["hidden", "summary", "surface", "pooled", "terrain"])
def test_changed_packed_partition_rejected(layers, fault):
    prepared, _, index, terrain, _ = layers
    if fault == "hidden":
        index.pop("tapered_median")
    elif fault == "summary":
        index["tapered_median"]["output_ground"] += 1
    elif fault == "surface":
        (prepared / mr.SURFACE).write_bytes(b"changed")
    elif fault == "pooled":
        # A repacked file can have a current digest and still contain the wrong triangles.
        entry = next(m for m in index["meshes"] if m["name"] == mr.KERB)
        path = prepared / entry["file"]
        raw = bytearray(path.read_bytes())
        raw[-12:] = raw[-24:-12]
        path.write_bytes(raw)
        entry["sha256"] = sha(path)
    else:
        terrain[0][0, 0] += 0.01
    with pytest.raises(ValueError, match="median|partition"):
        banks._partition(*layers)


def test_plan_binds_the_post_paint_ground(tmp_path):
    for key in (*native.INPUTS, native.GUTTER, native.APPROACH, native.TAPERED):
        path = tmp_path / key
        path.parent.mkdir(exist_ok=True)
        path.write_text(key)
    site = [1, 2, 3, 0.42, 0.35, 0, 7325, 0, 0]
    kind, _ = native.fit(site, False)
    plan = {
        "inputs": {k: sha(tmp_path / k) for k in native.INPUTS},
        "axes": "ENU",
        "targets": [[0, 0, 3]],
        "sources": ["test"],
        "tall": False,
        "templates": {kind: 1},
        "sites": [site],
        "lod0_triangles": native.REFERENCES[kind][1],
        "gutter_sha256": sha(tmp_path / native.GUTTER),
        "approach_sha256": sha(tmp_path / native.APPROACH),
    }

    def read():
        return native._read_plan(
            {"plan": plan, "plan_sha256": native.digest(plan)}, tmp_path
        )

    with pytest.raises(ValueError, match="Missing planting median"):
        read()
    plan["tapered_surface_sha256"] = sha(tmp_path / native.TAPERED)
    assert read() == plan
    (tmp_path / native.TAPERED).write_bytes(b"moved")
    with pytest.raises(ValueError, match="Stale planting median"):
        read()
    (tmp_path / native.TAPERED).unlink()
    assert read() == plan
    visuals = {
        "touge_approach_paint": {"surface_sha256": plan["approach_sha256"]},
        "touge_island_finish": {},
    }
    with pytest.raises(ValueError, match="Stale native cover median"):
        check._approach(plan, visuals)
    visuals[mr.LAYER] = {"surface_sha256": plan["tapered_surface_sha256"]}
    check._approach(plan, visuals)
    visuals[mr.LAYER]["surface_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Stale native cover median"):
        check._approach(plan, visuals)
