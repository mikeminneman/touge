"""Visual-only flank transfer, with no private files or builder required."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import drainage_lining
    from integrations import flank_builder as fb
finally:
    sys.path.pop(0)


def fixture():
    v = np.array(
        [[x, 900 + 0.03 * x - 0.02 * z, z] for x in range(5) for z in range(3)],
        dtype="<f4",
    )
    faces = np.array(
        [
            t
            for i in [0, 1, 3, 4, 6, 7, 9, 10]
            for t in [[i, i + 1, i + 4], [i, i + 4, i + 3]]
        ],
        dtype="<u4",
    )
    out, f, ids, _ = drainage_lining.partition(
        v, faces, [sh.box(0.22, 0.18, 2.6, 0.35), sh.box(0.3, 1.25, 3.1, 1.39)]
    )
    old = np.flatnonzero((f[: len(faces)] != faces).any(1))
    patch = {
        "replace": old,
        "replacement_faces": f[old],
        "append_points": out[len(v) :],
        "append_faces": f[len(faces) :],
        "flank_ids": np.array(ids),
    }
    return v, faces, patch


def test_one_deterministic_vertex_basis_per_edge_and_exact_reconstruction():
    v, faces, patch = fixture()
    blob = fb.encode(v, faces, patch)
    magic, n, m, p, c, k = fb.HEADER.unpack_from(blob)
    assert magic == b"TFL1" and c == p + 2 * m and k == len(patch["flank_ids"])
    assert blob == fb.encode(v, faces, patch)
    got = fb.decode(blob, v, faces)
    for key, array in patch.items():
        np.testing.assert_array_equal(got[key], array)
    xy = np.frombuffer(
        blob, dtype="<f4", count=3 * (n + m), offset=fb.HEADER.size + 4 * n
    ).reshape(-1, 3)
    basis = np.frombuffer(
        blob, dtype="<u4", count=3 * m, offset=len(blob) - 24 * m
    ).reshape(-1, 3)
    weights = np.frombuffer(
        blob, dtype="<f4", count=3 * m, offset=len(blob) - 12 * m
    ).reshape(-1, 3)
    assert (
        np.all(weights >= 0)
        and np.any(weights[:, 2] == 0)
        and np.any(weights[:, 2] > 0)
    )
    assert np.all(basis < n)
    np.testing.assert_allclose(weights.sum(1), 1)
    np.testing.assert_allclose(
        (weights.astype(float)[:, :, None] * xy[basis]).sum(1),
        xy[n:],
        atol=0.0001,
        rtol=0,
    )
    with pytest.raises(ValueError, match="Wrong flank"):
        fb.decode(blob, v, faces[::-1])
    with pytest.raises(ValueError, match="Wrong flank"):
        fb.decode(blob, v + 1, faces)
    with pytest.raises(ValueError, match="Bad flank"):
        fb.decode(blob[:-1], v, faces)
    with pytest.raises(ValueError, match="interpolation"):
        fb.decode(blob[:-1] + bytes([blob[-1] ^ 1]), v, faces)


def test_read_surface_retains_transferred_white_faces_and_checks_identity(monkeypatch):
    v, f, patch = fixture()
    out = np.vstack([v, patch["append_points"]])
    road = np.vstack([f, patch["append_faces"]])
    road[patch["replace"]] = patch["replacement_faces"]
    white = np.array([[0, 1, 3], [1, 2, 4], [3, 5, 4]], dtype="<u4")
    info = {"faces": [1]}
    arrays = v, f, white, out, road, patch["flank_ids"]
    monkeypatch.setattr(fb, "_load", lambda _: ({}, info, arrays))
    dark, rem = fb.fork_paint.partition(f, white, [1])
    points, asphalt, flank = fb.read_surface(None, v, dark, rem)
    np.testing.assert_array_equal(points[rem], v[rem])
    np.testing.assert_array_equal(asphalt[-1], white[1])
    np.testing.assert_array_equal(flank, road[patch["flank_ids"]])
    assert len(asphalt) + len(flank) == len(road) + 1
    with pytest.raises(ValueError, match="post-transfer"):
        fb.read_surface(None, v, f, white)
    with pytest.raises(ValueError, match="post-transfer"):
        fb.read_surface(None, v, dark[::-1], rem)


def scenario():
    prior = {
        "layer_name": fb.center_dashes.LAYER,
        "sha256": "2" * 64,
        "input_paint": 13,
        "triangles": 3,
    }
    info = {
        "stage": "skyline",
        "trial": "core",
        "layer": fb.gutter_builder.LAYER,
        "guide_m": [220, 340],
        "placement": {"theta_deg": 66},
        "confidence": "estimated",
        "warning": "retain all flags",
        "samples": 241,
        "flagged_samples": 200,
        "input_road": 203,
        "reference_triangles": 1300,
        "source_triangles": 6,
        "strip_records": 9,
        "added_vertices": 8,
        "added_triangles": 16,
        "max_plane_error_m": 0.00003,
        "area_m2": 4.1,
        "flank_triangles": 10,
        "minimum_placed_area_mm2": 0.21,
        "minimum_up_component": 0.96,
        "previous": prior["layer_name"],
        "previous_sha256": prior["sha256"],
        "collision_changed": False,
        **dict.fromkeys(
            [
                "sha256",
                "stage_sha256",
                "surface_sha256",
                "binary_sha256",
                "texture_sha256",
            ],
            "b" * 64,
        ),
    }
    result = {
        "input_road": 203,
        "output_road": 209,
        "sha256": info["sha256"],
        "collision_changed": False,
        "matched_parents": 6,
        "placed_triangles": 22,
        "triangles": 10,
        "strip_records": 9,
        "added_road_records": 9,
        "retired_road_records": 1,
        "minimum_placed_area_mm2": 0.21,
        "minimum_up_component": 0.96,
        "checked_after_wrap": True,
        "corners_sha256": "b" * 64,
    }
    previous = {
        "sha256": prior["sha256"],
        "input_paint": 13,
        "output_paint": 10,
        "triangles": 3,
        "input_road": 200,
        "output_road": 203,
        "collision_changed": False,
    }
    visual = {
        "road": "9 vertices, 209 triangles",
        "sections": ["road", fb.SECTION],
        "materials": ["road", "MI_" + fb.LAYER],
        "triangles_total": 1316,
        fb.LAYER: result,
        fb.center_dashes.LAYER: previous,
        fb.gutter_builder.LAYER + "_surface_sha256": "b" * 64,
    }
    meta = {"surfaces": [{"code": "TSD+", "triangles": 600}]}
    report = {
        "stage": "skyline",
        "placement": {"theta_deg": 66},
        "cell": {"visuals": visual},
        "baked": {"dr2_triangles_per_material": {"TSD+": 600}},
    }
    return info, prior, meta, report


@pytest.mark.parametrize(
    "field,bad",
    [
        ("checked_after_wrap", False),
        ("input_road", 200),
        ("output_road", 207),
        ("matched_parents", 5),
        ("triangles", 9),
        ("placed_triangles", 25),
        ("strip_records", 10),
        ("added_road_records", 17),
        ("retired_road_records", -1),
        ("minimum_placed_area_mm2", 0),
        ("minimum_up_component", 0.23),
        ("sha256", "1" * 64),
        ("corners_sha256", ""),
        ("collision_changed", True),
    ],
)
def test_report_rejects_wrong_geometry_or_winding(field, bad):
    args = scenario()
    assert fb._verify(*args)["output_road"] == 209
    args[-1]["cell"]["visuals"][fb.LAYER][field] = bad
    with pytest.raises(ValueError, match="placed flank"):
        fb._verify(*args)


@pytest.mark.parametrize(
    "change",
    ["prior", "stage", "placement", "baked", "slots", "mic", "total", "ground"],
)
def test_report_requires_matching_dry_build_and_a_single_new_section(change):
    args = scenario()
    report = args[-1]
    visual = report["cell"]["visuals"]
    if change == "prior":
        visual[fb.center_dashes.LAYER]["output_road"] -= 1
    if change == "stage":
        report["stage"] = "other"
    if change == "placement":
        report["placement"]["theta_deg"] = 60
    if change == "baked":
        report["baked"]["dr2_triangles_per_material"]["TSD+"] += 1
    if change == "slots":
        visual["sections"].append(fb.SECTION)
    if change == "mic":
        visual["materials"][1] = "MI_lining_paint"
    if change == "total":
        visual["triangles_total"] += 1
    if change == "ground":
        visual[fb.gutter_builder.LAYER + "_surface_sha256"] = "a" * 64
    with pytest.raises(ValueError):
        fb._verify(*args)


def test_paint_verifiers_accept_only_one_reconciled_later_material():
    info, _, _, report = scenario()
    visual = report["cell"]["visuals"]
    assert fb.fork_paint.final_road(visual, info["input_road"])
    assert not fb.fork_paint.final_road(visual, info["input_road"] + 1)
    for bad in (
        {"output_road": 2},
        {"triangles": 11},
        {"placed_triangles": 24},
        {"checked_after_wrap": False},
        {"collision_changed": True},
    ):
        tampered = {**visual, fb.LAYER: {**visual[fb.LAYER], **bad}}
        assert not fb.fork_paint.final_road(tampered, info["input_road"])
    del visual[fb.LAYER]
    assert not fb.fork_paint.final_road(visual, info["input_road"])


def test_verification_checks_the_exact_control_and_trial(tmp_path, monkeypatch):
    info, prior, metadata, report = scenario()
    (tmp_path / "stage.json").write_text(json.dumps(metadata))
    ref = tmp_path / "control.json"
    ref.write_text('{"stage":"skyline"}')
    info["report_sha256"] = fb.project.sha(ref)
    monkeypatch.setattr(fb, "_load", lambda stage: (info, prior, None))
    assert fb.verify(tmp_path, report, reference=ref, trial="core")["trial"] == "core"
    with pytest.raises(ValueError, match="control or trial"):
        fb.verify(tmp_path, report, reference=ref, trial="extended")
    ref.write_text('{"stage":"other"}')
    with pytest.raises(ValueError, match="control or trial"):
        fb.verify(tmp_path, report, reference=ref, trial="core")


def template():
    return f'''const string layer = "touge_vista";
        string ApronHash(string path)
        var glb = new Glb(gutterGround);
        RoadUv.Apply(ir, pl, cfg, road);
        var edgeStrips = edges?.Cut(...);
        r["{fb.center_dashes.LAYER}"] = forkPaint.Transfer(...);
        int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");
        var mats = new List<int> {{ 0, terrainMat, roadMat, postsMat, Mat("materials", "gates") }};
        if (UvWrap.Apply(...)) ...
        r["sections"] = sectionNames;'''


def test_patch_guard_respects_private_tree_and_transfer_order(tmp_path):
    info = scenario()[0]
    path = tmp_path / "touge-vista-src/tools/acr-ref/Visuals.cs"
    path.parent.mkdir(parents=True)
    source = template()
    path.write_text(source)
    with pytest.raises(ValueError, match="private"):
        fb.patch(path.parent, info)
    fb.patch(path, info)
    updated = path.read_text()
    assert (
        updated.index("forkPaint.Transfer")
        < updated.index("new TougeFlank")
        < updated.index("UvWrap.Apply")
        < updated.index("flank.Finish")
    )
    assert updated.count('dr2.Mic("touge_flank"') == 1
    assert path.with_name("TougeFlank.cs").read_bytes() == fb.HELPER.read_bytes()
    with pytest.raises(ValueError, match="reordered"):
        fb.patch(path, info)
    bad = (
        source.replace("var edgeStrips = edges?.Cut(...);", "")
        + "var edgeStrips = edges?.Cut(...);"
    )
    with pytest.raises(ValueError, match="reordered"):
        fb.adapt(bad, info)
    with pytest.raises(ValueError, match="metadata"):
        fb.adapt(source, {**info, "binary_sha256": "XYZ"})


def test_muted_ochre_texture_is_original_repeatable_and_opaque():
    tile = fb.texture()
    assert tile.dtype == np.uint8 and tile.shape == (128, 128, 3)
    np.testing.assert_array_equal(tile, fb.texture())
    r, g, b = tile.mean(axis=(0, 1))
    assert 160 < r < 183 and 120 < g < 140 and 60 < b < 72


def test_private_reference_can_point_to_a_report_or_relative_job_paths(tmp_path):
    job = tmp_path / "paths.json"
    file = tmp_path / "report.json"
    stage = tmp_path / "stage"
    stage.mkdir()
    job.write_text(json.dumps({"report": file.name, "prepared": stage.name}))
    file.write_text(json.dumps({"stage": "skyline"}))
    assert fb._reference(job) == (file.resolve(), stage.resolve())
    assert fb._reference(file) == (file.resolve(), None)


def test_planted_control_allows_stage_binding_only_and_preserves_ordered_masks(
    tmp_path,
):
    info, prior, metadata, report = scenario()
    stage = tmp_path / "ir/Stage"
    render = stage / "render"
    render.mkdir(parents=True)
    dry = tmp_path / "dry"
    dry.mkdir()
    (dry / "stage.json").write_text("{}")
    (dry / "collision.glb").write_bytes(b"collision")
    original = fb.project.sha(dry / "stage.json")
    for name in ["touge_surface.glb", fb.apron.SURFACE]:
        (render / name).write_bytes(name.encode())
    plan = {
        "project": "skyline",
        "frame": "registered",
        "inputs": {
            "collision.glb": fb.project.sha(dry / "collision.glb"),
            "stage.json": original,
        },
        "surface_sha256": fb.project.sha(render / "touge_surface.glb"),
        "apron_sha256": fb.project.sha(render / fb.apron.SURFACE),
        "gutter_sha256": info["surface_sha256"],
    }
    snapshot = {"plan": plan, "plan_sha256": fb.visual_native.digest(plan)}
    (tmp_path / "plant-plan.json").write_text(json.dumps(snapshot))
    metadata["validation"] = {"native_cover": {"plan_sha256": snapshot["plan_sha256"]}}
    (stage / "stage.json").write_text(json.dumps(metadata))
    current = fb.project.sha(stage / "stage.json")
    info.update(
        frame=plan["frame"],
        stage_sha256=current,
        collision_sha256=plan["inputs"]["collision.glb"],
    )

    def registers(digest):
        fork = json.dumps({"stage_sha256": digest, "faces": [7]}).encode()
        dash = json.dumps(
            {
                "stage_sha256": digest,
                "fork_sha256": hashlib.sha256(fork).hexdigest(),
                "faces": [1, 4, 7],
            }
        ).encode()
        return fork, dash

    f, d = registers(current)
    (render / (fb.fork_paint.LAYER + ".json")).write_bytes(f)
    file = render / (fb.center_dashes.LAYER + ".json")
    file.write_bytes(d)
    prior.update(**json.loads(d), sha256=fb.project.sha(file))
    expected = hashlib.sha256(registers(original)[1]).hexdigest()
    visual = report["cell"]["visuals"]
    del visual[fb.LAYER]
    visual["sections"] = ["road"]
    visual["road"] = "203 triangles"
    visual["touge_grove_stage_sha256"] = original
    visual[fb.center_dashes.LAYER]["sha256"] = expected
    for reference in [dry, None]:
        assert fb._control(stage, reference, report, info, prior) == (
            original,
            expected,
        )
    assert prior["sha256"] != expected and prior["sha256"] == fb.project.sha(file)
    file.write_bytes(d.replace(b"[1, 4, 7]", b"[1, 5, 7]"))
    with pytest.raises(ValueError, match="transfer"):
        fb._control(stage, dry, report, info, prior)
    file.write_bytes(d)
    (render / fb.apron.SURFACE).write_bytes(b"other pavement")
    with pytest.raises(ValueError, match="Planting"):
        fb._control(stage, dry, report, info, prior)
    metadata["validation"].clear()
    (stage / "stage.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="unplanted"):
        fb._control(stage, dry, report, info, prior)


def test_combined_flank_count_includes_only_new_registered_approach_faces(tmp_path):
    args = scenario()
    info, _, _, report = args
    visual = report["cell"]["visuals"]
    render = tmp_path / "render"
    render.mkdir()
    path = render / "touge_approach_paint.json"
    surface = render / "touge_approach_surface.glb"
    surface.write_bytes(b"subdivision")
    (render / "touge_surface.json").write_text('{"paint_triangles":13}')
    info["collision_sha256"] = "a" * 64
    cuts = {
        "input_sha256": info["surface_sha256"],
        "stage_sha256": info["stage_sha256"],
        "collision_sha256": info["collision_sha256"],
        "surface_sha256": fb.project.sha(surface),
        "apron_sha256": "d" * 64,
        "gutter_sha256": "e" * 64,
        "input_apron": 6,
        "output_apron": 14,
        "added_triangles": 12,
        "added_vertices": 6,
        "triangles": 4,
        "collision_changed": False,
    }
    path.write_text(json.dumps(cuts))
    row = {
        **cuts,
        "sha256": fb.project.sha(path),
        "input_paint": 10,
        "output_paint": 14,
    }
    visual["sections"].append("terrain:lining_paint")
    visual["materials"].append("MI_lining_paint")
    visual["native_ground"] = {
        "sections": [{"name": "terrain:lining_paint", "triangles": 14}]
    }
    visual["touge_apron_triangles"] = 6
    visual["touge_apron_sha256"] = cuts["apron_sha256"]
    visual["touge_gutter_sha256"] = cuts["gutter_sha256"]
    visual["touge_approach_paint"] = row
    with pytest.raises(ValueError, match="inconsistent placed flank"):
        fb._verify(*args, stage=tmp_path)
    visual["triangles_total"] += 12
    assert fb._verify(*args, stage=tmp_path)["triangles"] == 10
    info["reference_approach"] = fb._approach_signature(row)
    with pytest.raises(ValueError, match="inconsistent placed flank"):
        fb._verify(*args, stage=tmp_path)
    info["reference_triangles"] += 12
    assert fb._verify(*args, stage=tmp_path)["triangles"] == 10
    surface.write_bytes(b"replaced")
    with pytest.raises(ValueError, match="Inconsistent approach cuts"):
        fb._verify(*args, stage=tmp_path)
