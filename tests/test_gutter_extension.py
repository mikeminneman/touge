"""Portable tests for survey registration, terminal material balance and refusal paths."""

import hashlib
import json

import numpy as np
import pytest

from integrations import gutter_extension as ext
from integrations import gutter_source as source


def profile(offset=0.35, label=12, depth=0.095):
    x = np.tile(np.arange(-0.30, 1.41, 0.01), 4)
    p = np.zeros((len(x), 6))
    p[:, 0] = np.repeat([0.4, 0.8, 1.6, 2.5], len(x) // 4)
    p[:, 1] = x
    p[:, 2] = -depth * np.maximum(0, 1 - abs(x - offset) / 0.24)
    p[:, 3] = 2
    p[:, 4] = 100
    return p, np.full(len(x), label)


def test_gutter_search_never_uses_held():
    p, _ = profile()
    fit = source._offset(p)
    assert abs(fit - 0.35) < 0.06
    false, _ = profile(0.70, depth=0.2)
    false[:, 5] = 1
    assert source._offset(false) is None
    assert source._offset(np.vstack([p, false])) == fit
    p[p[:, 1] > 0.35, 2] = -0.12
    assert source._offset(p) is None


def test_two_strips_must_repeat_every_bin():
    p, a = profile(0)
    q, b = profile(0, 13)
    run = {"strips": [12, 13], "bins": [0, 1]}
    knots = [0, 1.5, 3]
    ids = np.r_[a, b]
    result = source._support(run, np.vstack([p, q]), ids, knots)
    assert len(result) == 2
    with pytest.raises(ValueError, match="strips"):
        source._support(run, np.vstack([p, q]), np.r_[a, a], knots)
    q[q[:, 0] > 1.5, 2] = 0
    with pytest.raises(ValueError, match="flightline"):
        source._support(run, np.vstack([p, q]), ids, knots)


def test_replay_refuses_moved_source():
    row = {
        "record": {"outline_ir_xz": [[0, 0], [2, 0], [2, 1], [0, 1]]},
        "centre_xz": [[0.1, 0.5], [1.9, 0.5]],
        "floor_z": [2, 3],
    }
    run = {"review_sha256": source.fingerprint(row)}
    assert source.restore([row], [run])[0][0].area == 2
    row["floor_z"][0] += 0.001
    with pytest.raises(ValueError, match="Unregistered extra gutter"):
        source.restore([row], [run])


def test_terrain_registration_survives_only_face_renumbering():
    points = np.array(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 1.0], [0.0, 0.0, 1.0]]
    )
    faces = points[np.array([[0, 2, 1], [0, 3, 2]])]
    assert ext._pin(faces) == ext._pin(faces[::-1])
    assert ext._pin(faces) != ext._pin(faces[:, ::-1])
    changed = faces.copy()
    changed[0, 1, 1] += 0.0001
    assert ext._pin(faces) != ext._pin(changed)
    assert ext._pin(faces[:1]) != ext._pin(faces[1:])


def test_unknown_mode_cannot_expand_selection():
    stage = {
        "id": "skyline",
        "direction": "forwards",
        "coordinates": {"origin": {"crs": "EPSG:6676"}},
    }
    cfg, _, runs = source.settings(stage, "section")
    assert len(runs) == 1 and runs[0]["section"] == "minami"
    full = source.settings(stage, "both")[2]
    assert full[0] == runs[0] and full[1]["section"] == "junctions"
    assert (
        cfg["controls"]["both"]["extra_gutter"]
        > cfg["controls"]["section"]["extra_gutter"]
    )
    with pytest.raises(ValueError, match="stage, direction"):
        source.settings(stage, "all")
    with pytest.raises(ValueError, match="stage, direction"):
        source.settings({**stage, "direction": "reverse"}, "both")


def test_held_contacts_including_actual_xy():
    p = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 1.0], [0.0, 0.0, 1.0]])
    f = np.array([[0, 2, 1], [0, 3, 2]])
    q = np.stack(
        [np.linspace(0.1, 0.9, 8), np.full(8, 0.55), np.full(8, -0.08)], axis=1
    )
    record = {"held_xzy": q}
    assert ext._held(record, p, f, p, f)["collision_median_abs_m"] == pytest.approx(
        0.08
    )
    for bad in [[0.5, 0.5, -0.16], [1.001, 0.25, -0.07]]:
        q[0] = bad
        with pytest.raises(ValueError, match="Held gutter"):
            ext._held(record, p, f, p, f)
    q[:, 2] = -0.101
    q[0, 0] = 0.2
    with pytest.raises(ValueError, match="Held gutter"):
        ext._held(record, p, f, p, f)
    with pytest.raises(ValueError, match="held gutter points"):
        ext._held({"held_xzy": q[:7]}, p, f, p, f)


def test_plan_pins_including_canopy():
    marker = json.dumps(
        {
            "count": 1,
            "posts": [{}],
            "stage_sha256": "c" * 64,
            "width_m": ext.marker_builder.WIDTH,
        }
    )
    old = {
        "stage_sha256": "c" * 64,
        "marker_sha256": hashlib.sha256(marker.encode()).hexdigest(),
    }
    stage = {"validation": {"native_cover": {"instances": 1, "plan_sha256": "x"}}}
    with pytest.raises(ValueError, match="Changed extension posts"):
        ext._obstacles(stage, None, old, {}, marker + " ", None)
    with pytest.raises(ValueError, match="planting"):
        ext._obstacles(stage, None, old, {}, marker, None)
    with pytest.raises(ValueError, match="vegetation"):
        ext._obstacles(stage, None, old, {}, marker, {"plan": {}, "plan_sha256": "x"})


def test_checked_crown_distance_and_axis_match_the_planted_root():
    stem = {"position": [1, 2, 7], "radius_m": 1, "envelope_m": 2.8}
    trees = [{"id": "stand_review", "transform": {"position": [1, 506, -2]}}]
    cover = {
        "instances_sha256": source.fingerprint(trees),
        "instances": 1,
        "source_sha256": "c" * 64,
    }
    stage = {"validation": {"native_canopy": cover}, "objects": {"instances": trees}}
    plan = {"stand": {"source_sha256": cover["source_sha256"], "stems": [stem]}}
    assert ext._canopy(stage, plan)[0].contains(ext.sh.Point(3.6, -2))
    with pytest.raises(ValueError, match="canopy"):
        ext._canopy(stage, {})
    trees[0]["transform"]["position"][-1] = 2
    with pytest.raises(ValueError, match="canopy"):
        ext._canopy(stage, plan)
    cover["instances_sha256"] = source.fingerprint(trees)
    with pytest.raises(ValueError, match="canopy envelope"):
        ext._canopy(stage, plan)


def test_gutter_overlay_allows_shared_borders_but_no_crossing_ground():
    pts = np.array(
        [
            [0.0, 0.0],
            [0.0, 1.0],
            [1.0, 1.0],
            [1.0, 0.0],
            [2.0, 1.0],
            [-3.0, 0.6],
            [4.0, 0.8],
            [4.0, 0.3],
        ]
    )
    faces = np.array([[0, 1, 2], [2, 3, 0], [3, 2, 4], [5, 6, 7]])
    lining = np.array([0, 1])
    assert ext._overlap(pts, faces[:3], lining) == 0
    with pytest.raises(ValueError, match="overlaps"):
        ext._overlap(pts, faces, lining)
    # Keep the shared vertices and fold the adjacent face back over the lining.
    pts[4, 0] = 0.9999
    with pytest.raises(ValueError, match="overlaps"):
        ext._overlap(pts, faces[:3], lining)


def info():
    stamps = {
        k: "a" * 64
        for k in (
            "stage_sha256",
            "sha256",
            "median_sha256",
            "gutter_sha256",
            "surface_sha256",
            "collision_sha256",
            "settings_sha256",
            "input_sha256",
        )
    }
    return dict(
        **stamps,
        schema=1,
        mode="section",
        input_ground=40,
        output_ground=42,
        input_gutter=3,
        output_gutter=5,
        extra_gutter=2,
        added_triangles=4,
        added_vertices=2,
        faces=[5, 6],
        affected=[3, 4, 5, 6],
        open_interior_edges=0,
        max_shared_gap_m=0,
        warning=ext.WARNING,
        credit="survey",
        collision_changed=False,
    )


def report(i):
    return {
        ext.LAYER: {**i, "checked_after_wrap": True},
        ext.taper.LAYER: {
            "sha256": i["median_sha256"],
            "surface_sha256": i["input_sha256"],
            "output_ground": i["input_ground"],
        },
        "sections": [ext.gutter_builder.SECTION],
        "materials": ["MI_touge_gutter"],
        "touge_gutter_sha256": i["gutter_sha256"],
        "touge_gutter_triangles": i["input_gutter"],
    }


def test_original_receipts_and_material_are_required():
    i = info()
    ext._report(i, report(i))
    for field, value in [
        ("output_ground", 43),
        ("output_gutter", 6),
        ("faces", [5, 5]),
        ("mode", "other"),
        ("added_triangles", True),
        ("collision_changed", True),
    ]:
        with pytest.raises(ValueError):
            ext._counts({**i, field: value})
    for key, value in [
        (ext.LAYER, {**i, "checked_after_wrap": False}),
        ("materials", ["MI_touge_apron"]),
        ("touge_gutter_triangles", 5),
        ("sections", [ext.gutter_builder.SECTION] * 2),
    ]:
        with pytest.raises(ValueError):
            ext._report(i, {**report(i), key: value})


def test_partial_stage_cannot_omit_terminal_count(tmp_path):
    assert ext.registration(tmp_path, {}) is None
    with pytest.raises(ValueError, match="Incomplete"):
        ext.registration(tmp_path, report(info()))
    render = tmp_path / "render"
    render.mkdir()
    (render / ext.SURFACE).touch()
    with pytest.raises(ValueError, match="Incomplete"):
        ext.registration(tmp_path, {})


def test_only_registered_terrain_routes_to_the_original_slot(tmp_path):
    # Minimal declarations from the prior Touge adapters, no upstream files required.
    h = "a" * 64
    text = f'''
    ApronHash(taperFile) != "{h}"
    ApronHash(taperGround) != "{h}"
    var glb = new Glb(taperGround);
    if (gutterMap != null && gutterFaces.Remove(t / 3))
    if (islandRemaining != 40)
    if (gutterFaces.Count != 0 || gutter.Idx.Count / 3 != 3)
    r["touge_gutter_sha256"] = "{h}";
    r["touge_gutter_triangles"] = gutter.Idx.Count / 3;
    ["output_ground"] = islandRemaining,
    if (UvWrap.Apply(...)
    r["sections"] = sectionNames;
    '''
    item = info()
    new = ext.adapt(text, item)
    assert new.count("new Glb(extraGround)") == 1
    assert "pave || originalTarget != terrain || gutterFaces.Contains" in new
    assert "extraFaces.Count != 0" in new and "gutter.Idx.Count / 3 != 5" in new
    assert "if (islandRemaining != 42)" in new
    assert "opt.GroundLod || gutter.Collision" in new
    assert new.index("gutterCorners.SequenceEqual") > new.index("if (UvWrap.Apply(")
    for source_text in [
        new,
        text + text,
        text.replace("gutterMap", "bad"),
        text.replace("if (UvWrap.Apply(", "bad"),
        text.replace("taperFile", "bad"),
    ]:
        with pytest.raises(ValueError):
            ext.adapt(source_text, item)
    file = tmp_path / "Visuals.cs"
    file.write_text(text, encoding="utf8")
    with pytest.raises(ValueError, match="disposable"):
        ext.patch(file, item)
    assert file.read_text(encoding="utf8") == text


def test_flight_archive_is_relative_to_project_not_private_builder(
    tmp_path, monkeypatch
):
    root = tmp_path / "project"
    raw = root / "data/raw/2019/LP/Ground/08/MF/91/08MF9184.zip"
    raw.parent.mkdir(parents=True)
    raw.write_bytes(b"stale")
    elsewhere = tmp_path / "builder"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    monkeypatch.setattr(source, "ROOT", root)
    with pytest.raises(ValueError, match="Changed local LP archive"):
        source._flight(
            {"tile": "08MF9184", "archive_sha256": "0" * 64}, np.empty((0, 6))
        )
