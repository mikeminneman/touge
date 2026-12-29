"""The display layer may only subdivide registered apron faces."""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import aprons, project

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import approach_paint as paint
finally:
    sys.path.pop(0)


def sample():
    # One sloping, paved square beside a gutter and a patch of unpaved terrain.
    points = np.array(
        [[x, 30 + x * 0.13 + z * 0.08, z] for z in (0, 1) for x in (0, 1, 2)], "<f4"
    )
    faces = np.array([[0, 3, 4], [0, 4, 1], [1, 4, 5], [1, 5, 2]], "<u4")
    paved, gutter = np.array([0, 1]), np.array([2])
    xyz = points[faces[paved]]
    digest = paint.apron_review._hash(xyz[np.lexsort(xyz.reshape(-1, 9).T[::-1])])
    # The rectangle crosses the diagonal twice, creating six additional vertices.
    mask = sh.box(0.2, 0.28, 0.87, 0.69)
    cfg = {
        "parts": 1,
        "holes": 0,
        "parents": 2,
        "parents_sha256": digest,
        "clearance_m": 0.05,
        "added_triangles": 12,
        "paint_faces": 4,
    }
    return points, faces, paved, gutter, [mask], cfg


def boundary(faces):
    edges = Counter(zip(faces.ravel(), np.roll(faces, -1, axis=1).ravel(), strict=True))
    assert max(edges.values()) == 1
    return {(a, b) for a, b in edges if (b, a) not in edges}


def test_partition_has_shared_seams_no_overlay_and_no_gutter_changes():
    v, f, p, g, m, cfg = sample()
    (out, faces, asphalt, gutter, white), info = paint._partition(v, f, p, g, m, cfg)
    assert np.array_equal(out[: len(v)], v)
    assert np.array_equal(faces[2 : len(f)], f[2:])
    assert np.array_equal(gutter, g)
    assert len(faces) == len(f) + 2 * (len(out) - len(v))
    assert boundary(f) == boundary(faces)
    assert sorted(np.r_[asphalt, gutter, white, 3]) == list(range(len(faces)))
    assert info["area_m2"] == pytest.approx(m[0].area)
    assert info["max_plane_error_m"] < 0.00001
    # A different ordering of source face IDs preserves the registration.
    swapped, _ = paint._partition(v, f, p[::-1], g, m, cfg)
    assert boundary(swapped[1]) == boundary(f)


def test_reject_drift_clipping_and_wrong_source_membership():
    v, f, p, g, m, cfg = sample()
    for outline in [sh.box(0.8, 0.2, 1.2, 0.4), sh.box(0.2, 0.01, 0.4, 0.3)]:
        with pytest.raises(ValueError, match="supported apron"):
            paint._partition(v, f, p, g, [outline], cfg)
    with pytest.raises(ValueError, match="Gutter"):
        paint._partition(v, f, p, np.array([0]), m, cfg)
    with pytest.raises(ValueError, match="Overlapping"):
        paint._partition(v, f, p, g, m + m, cfg)
    with pytest.raises(ValueError, match="break or void"):
        paint._partition(v, f, p, g, m, {**cfg, "holes": 1})
    with pytest.raises(ValueError, match="Unexpected approach"):
        paint._partition(v, f, p, g, m, {**cfg, "paint_faces": 5})
    v[0, 1] += 0.03
    with pytest.raises(ValueError, match="parent faces"):
        paint._partition(v, f, p, g, m, cfg)


def test_preserve_worn_arrow_parts_and_photo_uncertainty():
    routes = paint.apron.ROOT / "routes"
    cfg = aprons.read(routes / "skyline.approach-paint.toml")
    assert cfg["aprons_sha256"] == project.sha(routes / "skyline.aprons.toml")
    assert cfg["branch_lf_sha256"] == paint._lf_hash(routes / "skyline.branch.toml")
    marks = cfg["mark"]
    shapes = paint._outlines(cfg, routes / "skyline.aprons.toml", np.zeros(2))
    paint._shape_check(sh.union_all(shapes), cfg)
    assert len(shapes) == 15
    assert [m["id"] for m in marks if m["confidence"] == "provisional"] == [
        "hatch-06",
        "hatch-07",
    ]
    with pytest.raises(ValueError, match="confidence"):
        paint._evidence({**marks[5], "confidence": "medium"})
    with pytest.raises(ValueError, match="Uncorroborated"):
        paint._evidence({**marks[0], "flights_bright": [marks[0]["lp_bright"], 0]})
    arrow = next(m for m in marks if m["kind"] == "arrow")
    with pytest.raises(ValueError, match="mobile"):
        paint._evidence({**arrow, "mobile_cells": [500, 2]})


def test_crop_recount_checks_class_position_and_threshold(tmp_path):
    folder = tmp_path / "junctions"
    folder.mkdir()
    np.savez(
        folder / "cloud.npz",
        p=[[5, 4, 20], [6, 5, 20], [6, 5, 21], [8, 2, 20]],
        cls=[2, 2, 1, 2],
        intensity=[1300, 1301, 1800, 2000],
    )
    origin = np.array([4, 6])
    marks = [{"id": "mark", "lp_ground": 2, "lp_bright": 1}]
    masks = [sh.box(0.5, 0.5, 2.5, 2.5)]
    paint._lp_check(tmp_path, origin, marks, masks)
    with pytest.raises(ValueError, match="LP evidence"):
        paint._lp_check(tmp_path, origin + [0, 1], marks, masks)


def test_reject_changed_photo_or_precursor_register(tmp_path, monkeypatch):
    routes = paint.apron.ROOT / "routes"
    cfg = aprons.read(routes / "skyline.approach-paint.toml")
    branch = aprons.read(routes / "skyline.branch.toml")
    monkeypatch.setattr(
        paint.branch_apron,
        "_registered",
        lambda *_: (branch, project.sha(routes / "skyline.branch.toml"), np.zeros(2)),
    )
    render = tmp_path / "render"
    render.mkdir()
    path = render / "touge_apron.json"
    saved = {
        "settings_sha256": cfg["aprons_sha256"],
        "branch_review": {
            "settings_sha256": project.sha(routes / "skyline.branch.toml")
        },
        "ground_sha256": cfg["cloud_sha256"],
        "tiles": cfg["ortho"],
    }
    stage = {"id": "skyline"}
    path.write_text(json.dumps(saved))
    assert len(paint._registered(tmp_path, stage, None)[2]) == 15
    for replacement in (
        {"tiles": {"08MF8048": "old"}},
        {"branch_review": {"settings_sha256": "other"}},
        {"ground_sha256": "wrong"},
    ):
        path.write_text(json.dumps({**saved, **replacement}))
        with pytest.raises(ValueError, match="registration"):
            paint._registered(tmp_path, stage, None)


def test_replay_rejects_edited_bytes_and_self_reported_hash(tmp_path, monkeypatch):
    render = tmp_path / "render"
    render.mkdir()
    metadata = render / (paint.LAYER + ".json")
    surface = render / paint.SURFACE

    def write(_before, after, *_arrays):
        after.write_bytes(b"source and approved cuts")

    write(None, surface)

    def record():
        metadata.write_text(json.dumps({"surface_sha256": project.sha(surface)}))

    record()
    monkeypatch.setattr(paint.apron, "write_surface", write)
    monkeypatch.setattr(paint, "_plan", lambda _: ((), {}))
    assert paint.read_surface(tmp_path) == ()
    surface.write_bytes(b"altered road")
    with pytest.raises(ValueError, match="altered"):
        paint.read_surface(tmp_path)
    record()
    with pytest.raises(ValueError, match="altered"):
        paint.read_surface(tmp_path)


def record():
    return {
        "sha256": "a" * 64,
        "surface_sha256": "b" * 64,
        "gutter_sha256": "c" * 64,
        "input_sha256": "d" * 64,
        "stage_sha256": "e" * 64,
        "apron_sha256": "f" * 64,
        "collision_changed": False,
        "input_faces": 4,
        "input_apron": 2,
        "output_apron": 10,
        "triangles": 4,
        "added_triangles": 12,
    }


def test_account_for_previous_road_transfer_and_final_material():
    info = record()
    white = "terrain:lining_paint"
    native = {"name": white, "triangles": 99}
    row = dict(info, input_paint=95, output_paint=99)
    visual = {
        "sections": [white],
        "materials": ["MI_lining_paint"],
        "native_ground": {"sections": [native]},
        "touge_center_dashes": {
            "input_paint": 100,
            "output_paint": 95,
            "triangles": 5,
            "collision_changed": False,
        },
        "touge_apron_triangles": 2,
        "touge_apron_sha256": info["apron_sha256"],
        "touge_gutter_sha256": info["gutter_sha256"],
        "touge_gutter_surface_sha256": info["input_sha256"],
        paint.LAYER: row,
    }
    assert paint._balance(info, visual, 100) == row
    with pytest.raises(ValueError, match="transfer"):
        paint._balance(info, visual, 101)
    for target, k, val in [
        (row, "output_apron", 11),
        (row, "input_paint", 94),
        (native, "triangles", 95),
        (row, "collision_changed", True),
        (visual, "materials", ["MI_test"]),
    ]:
        saved = target[k]
        target[k] = val
        with pytest.raises(ValueError, match="material"):
            paint._balance(info, visual, 100)
        target[k] = saved


def test_adapter_applies_once_after_road_edits_only_on_private_copy(tmp_path):
    info = record()
    source = f'''
        const string layer = "touge_vista";
        var glb = new Glb(gutterGround);
        if (gutterMap != null) Array.Fill(gutterMap, -1);
        bool pave = apronFaces.Remove(t / 3);
        else target = pave ? apron : originalTarget;
        new[] {{ terrain, road, apron, gutter }}
        forkPaint.Transfer();
        int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");
        if (apronFaces.Count != 0 || apron.Idx.Count / 3 != 2)
        r["touge_apron_triangles"] = apron.Idx.Count / 3;
        r["touge_gutter_sha256"] = "{info["gutter_sha256"]}";
        r["touge_gutter_surface_sha256"] = "{info["input_sha256"]}";
    '''
    path = tmp_path / "Visuals.cs"
    path.write_text(source)
    with pytest.raises(ValueError, match="private"):
        paint.patch(path, info)
    patched = paint.adapt(source, info)
    assert (
        patched.index("forkPaint.Transfer")
        < patched.index('linings["RoadLine"]')
        < patched.index("int terrainMat")
    )
    assert "new Glb(approachGround)" in patched
    combined = (
        source.replace(
            "int terrainMat",
            'var flankFile = Path.Combine(ir.Dir, "render", "touge_flank.bin"); new TougeFlank(); int terrainMat',
        )
        + "flank.Finish();"
    )
    both = paint.adapt(combined, info)
    assert (
        both.index("forkPaint.Transfer")
        < both.index("approachWhite.Idx.AddRange")
        < both.index("new TougeFlank(")
    )
    with pytest.raises(ValueError, match="snapshot order"):
        paint.adapt(combined.replace("flank.Finish();", ""), info)
    for wrong in (
        source + "forkPaint.Transfer();",
        patched,
        source + "bool pave = apronFaces.Remove(t / 3);",
    ):
        with pytest.raises(ValueError):
            paint.adapt(wrong, info)
    for wrong in ({"sha256": "bad"}, {"added_triangles": "12"}, {"input_apron": 3}):
        with pytest.raises(ValueError, match="metadata"):
            paint.adapt(source, {**info, **wrong})


def test_link_handles_windows_checkout_without_loosening_data_guard(tmp_path):
    f = tmp_path / "route.toml"
    f.write_bytes(b"width = 1.0\n")
    exact = project.sha(f)
    f.write_bytes(b"width = 1.0\r\n")
    assert paint._lf_hash(f) == exact != project.sha(f)
    f.write_bytes(b"width = 1.1\r\n")
    assert paint._lf_hash(f) != exact
