"""Synthetic display surfaces, cable strips and measured breaks."""

import hashlib
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import project, rail_links, survey


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "integrations")
    )
    import rail_occlusion

    return rail_occlusion


def test_triangle_sampling_preserves_a_shared_edge_and_rejects_a_crack(audit):
    v = np.array([[0, 1, 0], [0, 2, 1], [1, 2, 0], [1, 3, 1]], float)
    faces = np.array([[0, 1, 2], [1, 3, 2]])
    np.testing.assert_allclose(
        audit._floor([[0.5, 0.5], [0.8, 0.3]], v, faces), [2, 2.1]
    )
    with pytest.raises(ValueError, match="terrain"):
        audit._floor([[2, 1]], v, faces)
    with pytest.raises(ValueError, match="conflicting"):
        audit._floor(
            [[0.5, 0.5]],
            np.vstack((v, v + [0, 0.03, 0])),
            np.array([[0, 1, 2], [5, 7, 6]]),
        )


def test_high_low_strand_intervals_and_partial_post(audit):
    top = np.array([[[0, 0.3, 1], [2, 0.3, 1]], [[0, 0.6, 1], [2, 0.6, 1]]])
    xz, hi, lo, ds = audit._samples(top, top - [0, 0.02, 0], 0.25)
    assert len(xz) == 8
    result = audit._exposure(
        hi, lo, np.array([0, 0.29, 0.4, 0.7, 0.7, 0.4, 0.1, 0]), ds, [0, 2], [101, 103]
    )
    assert result["all_hidden_m"] == 0.5 and result["fully_clear_m"] == 0.75
    low, high = result["bands_low_to_high"]
    assert low["partly_buried_m"] == 0.25
    assert low["buried_m"] == 1
    assert high["buried_intervals"] == [
        {"start_m": 101.75, "end_m": 102.25, "length_m": 0.5}
    ]
    assert audit._burial(1, -0.2, 0.75)["visible_m"] == 0.25
    assert audit._burial(1, -0.2, 2)["buried_m"] == 1.2
    assert audit._burial(1, 0.2, 0)["buried_m"] == 0


def test_mismatched_stage_or_scenery_rejected(audit, tmp_path):
    stage = {
        "id": tmp_path.name,
        "coordinates": {"origin": {"crs": "EPSG:6676"}},
        "validation": {"roadside": {"scenery_sha256": "different"}},
    }
    survey.write_json(tmp_path / "scenery.geojson", {"features": []})
    with pytest.raises(ValueError, match="scenery"):
        audit._registered(tmp_path, stage)
    stage["id"] = "second-project"
    with pytest.raises(ValueError, match="stage"):
        audit._registered(tmp_path, stage)


def test_mismatched_compact_surface_or_apron_rejected(audit, tmp_path):
    render = tmp_path / "render"
    render.mkdir()
    visual = render / "touge_surface.glb"
    visual.write_bytes(b"geometry")
    info = {
        "collision_sha256": "physics",
        "visual_sha256": project.sha(visual),
        "open_interior_edges": 0,
        "max_shared_gap_m": 0,
    }
    survey.write_json(visual.with_suffix(".json"), info)
    assert audit._display(tmp_path, "physics", "stage") == visual
    with pytest.raises(ValueError, match="compact"):
        audit._display(tmp_path, "wrong", "stage")
    survey.write_json(render / "touge_apron.json", {"stage": "other"})
    with pytest.raises(ValueError, match="apron"):
        audit._display(tmp_path, "physics", "stage")


@pytest.fixture
def gutter_scene(tmp_path):
    stage = tmp_path / "stage.json"
    survey.write_json(stage, {"id": "stage", "direction": "forwards"})
    render = tmp_path / "render"
    render.mkdir()
    compact = render / "touge_surface.glb"
    apron = render / "touge_apron_surface.glb"
    gutter = render / "touge_gutter_surface.glb"
    texture = render / "touge_gutter.dds"
    for path in (compact, apron, gutter, texture):
        path.write_bytes(path.name.encode())
    survey.write_json(
        compact.with_suffix(".json"),
        {
            "collision_sha256": "physics",
            "visual_sha256": project.sha(compact),
            "open_interior_edges": 0,
            "max_shared_gap_m": 0,
        },
    )
    survey.write_json(
        render / "touge_apron.json",
        {
            "stage": "stage",
            "stage_sha256": project.sha(stage),
            "surface_sha256": project.sha(compact),
            "collision_sha256": "physics",
            "refined_sha256": project.sha(apron),
        },
    )
    survey.write_json(
        render / "touge_gutter.json",
        {
            "stage": "stage",
            "input_sha256": project.sha(apron),
            "surface_sha256": project.sha(gutter),
            "texture_sha256": project.sha(texture),
            "warning": "Unknown cover",
        },
    )
    return tmp_path


def test_refined_surface_includes_gutter_and_shoulder(audit, gutter_scene, monkeypatch):
    render = gutter_scene / "render"
    display = audit._display(gutter_scene, "physics", "stage")
    assert display == render / "touge_gutter_surface.glb"
    v = np.array([[0, 1, 0], [0, 2, 1], [1, 2, 0], [1, 4, 1]], float)
    f = np.array([[0, 1, 2], [1, 3, 2]])

    def registered(path):
        assert path == gutter_scene
        return v, f, np.array([0]), np.array([1])

    monkeypatch.setattr(audit.gutter_builder, "read_surface", registered)
    vertices, faces, layer = audit._display_mesh(display)
    assert layer == {
        "section": "terrain:lining_touge_gutter",
        "triangles": 1,
        "warning": "Unknown cover",
        "register_sha256": project.sha(render / "touge_gutter.json"),
    }
    np.testing.assert_allclose(
        audit._floor([[0.25, 0.25], [0.5, 0.5], [0.75, 0.75]], vertices, faces),
        [1.5, 2.0, 3.0],
    )

    def invalid(_):
        raise ValueError("Invalid gutter or apron mask")

    monkeypatch.setattr(audit.gutter_builder, "read_surface", invalid)
    with pytest.raises(ValueError, match="mask"):
        audit._display_mesh(display)


@pytest.mark.parametrize("case", ["texture", "surface", "input", "missing", "orphan"])
def test_incomplete_gutter_never_falls_back_to_apron_or_compact(
    audit, gutter_scene, case
):
    render = gutter_scene / "render"
    register = render / "touge_gutter.json"
    if case == "orphan":
        (render / "touge_apron.json").unlink()
        (render / "touge_apron_surface.glb").unlink()
    elif case == "missing":
        register.unlink()
    else:
        data = audit._read(register)
        data[case + "_sha256"] = "different"
        survey.write_json(register, data)
    with pytest.raises(ValueError, match="gutter"):
        audit._display(gutter_scene, "physics", "stage")


def test_strip_identity_material_and_duplicate_instances(audit):
    import roadside

    uid = "sample"
    prefix = "touge_side_" + hashlib.sha256(uid.encode()).hexdigest()[:15]
    asset = "roadside/guardrail"
    obj = {"templates": {}, "instances": []}
    parts = roadside._rail(
        np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 0.0]]), 0.7, False, [0, 0]
    )
    for i, part in enumerate(parts):
        name = f"{prefix}_{i}"
        t, inst = roadside._strip(name, *part)
        obj["templates"][name] = t
        obj["instances"].append(inst)
    stage = {
        "objects": obj,
        "validation": {
            "roadside": {"strips": 6, "posts": 2, "statuses": {"placed": 1}}
        },
    }
    f = {uid: {"properties": {"category": "guardrail", "asset": asset}}}
    rows = [
        {
            "id": uid,
            "prefix": prefix,
            "status": "placed",
            "category": "guardrail",
            "asset": asset,
            "strips": 6,
            "posts": 2,
            "segments": [{}],
        }
    ]
    rails, posts, _ = audit._decode(stage, rows, f)
    assert len(rails) == 1 and len(posts) == 2
    obj["instances"].append(inst)
    with pytest.raises(ValueError, match="duplicate"):
        audit._decode(stage, rows, f)
    obj["instances"].pop()
    obj["templates"][prefix + "_0"]["acr_strip"]["texture"] = (
        "render/touge_side_beam.dds"
    )
    with pytest.raises(ValueError, match="material"):
        audit._decode(stage, rows, f)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("supported", None),
        ("bank", "raised_bank_or_height_mismatch"),
        ("sparse", "sparse_returns"),
        ("clutter", "inconsistent_band"),
        ("no_ground", "missing_ground"),
    ],
)
def test_direct_returns_require_distributed_low_ground_and_upper_band(
    audit, case, reason
):
    rows = []
    for i, s in enumerate(np.arange(0.1, 2, 0.2)):
        if case != "sparse" or i == 0:
            rows.append([s, 0, 0.67, 1, 0])
        if case == "clutter":
            rows.append([s, 0.3, 0.67, 1, 0])
        if case != "no_ground":
            rows.append([s, 0, 0, 2, 0])
        rows.append([s, 0.4, 0.7 if case == "bank" else 0, 2, 0])
    points = np.asarray(rows)
    info, issues = rail_links._gate(points, points[:, 1], points[:, 2] - 0.7, 0, 2)
    if reason is None:
        assert not issues and info["upper_hits"] == 10
    else:
        assert reason in issues


def test_breaks_never_bypass_rejected_footprints_or_material_changes(audit):
    r = {
        "side": "right",
        "source_project": "a",
        "offset_max_m": 0,
        "override": False,
        "endpoint_post_max_m": 0,
        "low_ends_m": [0.2, 0.2],
    }
    a = {
        **r,
        "id": "a",
        "start_m": 0,
        "end_m": 4,
        "ends": [[0, 0.7, 2], [4, 0.7, 2]],
        "asset": "roadside/guardrail",
    }
    b = {
        **r,
        "id": "b",
        "start_m": 6,
        "end_m": 9,
        "ends": [[6, 0.7, 2], [9, 0.7, 2]],
        "asset": "roadside/w_beam",
    }
    features = {
        "excluded": {"properties": {"side": "right", "start_m": 4.2, "end_m": 5.8}}
    }
    items = list(audit._breaks([a, b], features, sh.box(-1, -3, 11, 0), {}, 0.05))
    rail_links.measure_breaks(None, None, None, None, items, [])
    rec = items[0][0]
    assert rec["assessment"] == "hold"
    assert set(rec["issues"]) == {
        "material_mismatch",
        "existing_or_withheld_trace",
        "unmeasured",
    }
