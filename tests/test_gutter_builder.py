"""The opt-in gutter material must leave the registered pavement and physics alone."""

import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations import gutter_builder as builder
    from integrations import gutter_evidence as evidence
finally:
    sys.path.pop(0)


def channel():
    s = np.arange(7) * 0.5
    origin = np.array([125.0, 250.0])
    bend = np.array([0, 0, 0.035, 0.05, 0.035, 0, 0])
    frame = {
        "s": s,
        "xy": origin + np.c_[s, bend],
        "out": np.tile([0, 1], (7, 1)),
        "edge": np.full(7, -0.5),
        "stripe": np.full(7, -0.7),
        "distance": np.full(7, 3.8),
        "flagged": s < 2,
        "sign": 1,
    }
    profile = np.array(
        [
            [station, x, -0.08 if abs(x) < 0.15 else 0, 2, 50, held]
            for station in (0.75, 2.25)
            for x in np.arange(-6, 7) * 0.1
            for held in [0] * 6 + [1] * 4
        ]
    )
    run = {
        "id": "channel",
        "section": "section",
        "bins": [0, 1],
        "half_depth_m": [-0.15, 0.15],
        "extent_m": [0, 3],
    }
    return run, frame, np.c_[s, frame["xy"], np.full(len(s), -0.08)], profile, origin


def test_local_dips_across_both_subsets_hold_bends_and_disclose_unknowns():
    area, centres, z, row = evidence.measure(*channel())
    np.testing.assert_allclose(centres[3], [1.5, -0.05])
    np.testing.assert_allclose(sh.get_coordinates(area)[3], [1.5, 0.08])
    np.testing.assert_allclose(z, -0.08)
    assert area.area == pytest.approx(3 * 0.26)
    assert row["trace_edge_review_samples"] == 4
    assert row["cover"] == "unknown" and row["material"] == "procedural"
    assert row["width_m"] == pytest.approx(0.26)
    assert row["held_dip_m"] == row["training_dip_m"] == 0.08


@pytest.mark.parametrize(
    "issue", ["held", "mixed", "paint", "gap", "width", "shift", "missing", "lateral"]
)
def test_only_complete_continuous_registered_runs_can_render(issue):
    run, frame, floor, profile, origin = channel()
    if issue == "held":
        profile[profile[:, 5] == 1, 2] = 0
    if issue == "mixed":
        profile = np.vstack([profile, [[0.75, 0, 0, 1, 60, 0]] * 2])
    if issue == "paint":
        frame["stripe"][3] = -0.51
    if issue == "gap":
        frame["s"][3] += 0.2
    if issue == "width":
        run["half_depth_m"][0] -= 0.01
    if issue == "shift":
        run["extent_m"][0] += 0.02
    if issue == "missing":
        run["bins"] = [0, 2]
    if issue == "lateral":
        frame["distance"][3] += 0.19
    with pytest.raises(ValueError, match="gutter|Gutter"):
        evidence.measure(run, frame, floor, profile, origin)


def terrain():
    v = np.array([[0, 0, 0], [2, 0, 0], [2, 0, 2], [0, 0, 2]], dtype="<f4")
    f = np.array([[0, 2, 1], [0, 3, 2]], dtype="<u4")
    return v, f


def site():
    area = sh.box(0.25, 0.85, 1.75, 1.15)
    centres = np.array([[0.25, 1], [1, 1], [1.75, 1]])
    return (
        (area, centres, np.full(3, -0.08), {}),
        [sh.box(0, 0, 2, 0.7)],
        sh.STRtree([]),
    )


def test_subdivision_keeps_surface_pairs_and_preserves_external_perimeter():
    v, f = terrain()
    row, rims, blocks = site()
    original = v.copy(), f.copy()
    points, faces, ids, stats = builder.partition(v, f, [], [row], rims, blocks, (v, f))
    np.testing.assert_array_equal(v, original[0])
    np.testing.assert_array_equal(f, original[1])
    np.testing.assert_array_equal(points[: len(v)], v)
    assert stats["added_triangles"] == 2 * (len(points) - len(v))
    assert row[3]["visual_minus_collision_m"] == [0, 0]
    assert row[3]["median_abs_floor_error_m"] == pytest.approx(0.08)
    assert row[3]["pavement_clearance_m"] == pytest.approx(0.15)
    polys = sh.polygons(points[faces][:, :, [0, 2]])
    material = sh.coverage_union_all(polys[ids])
    assert material.symmetric_difference(row[0]).area < 1e-6
    assert material.intersection(sh.coverage_union_all(np.delete(polys, ids))).area == 0
    pairs = set(zip(faces.ravel(), np.roll(faces, -1, axis=1).ravel(), strict=True))
    assert len(pairs) == 3 * len(faces)
    assert {(a, b) for a, b in pairs if (b, a) not in pairs} == {
        (0, 3),
        (3, 2),
        (2, 1),
        (1, 0),
    }


@pytest.mark.parametrize(
    "issue,match",
    [
        ("pavement", "pavement"),
        ("post", "roadside"),
        ("apron", "apron"),
        ("median", "floor"),
        ("extreme", "floor"),
        ("duplicate", "overlapping"),
    ],
)
def test_mask_rejects_rim_fixture_paving_and_floor_conflicts(issue, match):
    v, f = terrain()
    row, rims, blocks = site()
    if issue == "pavement":
        rims.append(sh.box(1, 0, 1.1, 0.815))
    if issue == "post":
        blocks = sh.STRtree([sh.Point(1, 1.17)])
    if issue == "median":
        row[2][:2] = -0.11
    if issue == "extreme":
        row[2][1] = -0.151
    with pytest.raises(ValueError, match=match):
        builder.partition(
            v,
            f,
            [0] if issue == "apron" else [],
            [row, row] if issue == "duplicate" else [row],
            rims,
            blocks,
            (v, f),
        )


def test_terrain_comparison_tests_interior_collision_peak_and_rejects_missing_or_duplicated_faces():
    v, f = terrain()
    (area, *_), _, _ = site()
    cv = np.vstack([v, [1.25, 1.02 / 100, 1.05]])
    cf = np.array([[0, 4, 1], [1, 4, 2], [2, 4, 3], [3, 4, 0]])
    bounds = evidence.discrepancy(area, v, f, cv, cf)
    assert bounds[0] == pytest.approx(-0.0102)
    cv[4, 1] = 0.026
    with pytest.raises(ValueError, match="25 mm"):
        evidence.discrepancy(area, v, f, cv, cf)
    for wrong in (f[:1], f[[0, 0]]):
        with pytest.raises(ValueError, match="leaves the ground"):
            evidence.discrepancy(area, v, f, v, wrong)


def test_register_rejects_missing_evidence_and_treats_cover_as_unknown():
    register = builder.apron.ROOT / "routes/skyline.gutters.toml"
    runs = tomllib.loads(register.read_text(encoding="utf8"))["run"]
    assert len(runs) == 6 and sum(len(run["bins"]) for run in runs) == 16
    _, _, _, example = evidence.measure(*channel())
    traces = []
    for run in runs:
        traces.append(
            {
                **example,
                **run,
                "triangles": 1,
                "area_m2": 1,
                "start_m": run["extent_m"][0],
                "end_m": run["extent_m"][1],
                "width_m": np.diff(run["half_depth_m"])[0] - 0.04,
                "median_abs_floor_error_m": 0.09,
                "max_abs_floor_error_m": 0.14,
                "visual_minus_collision_m": [-0.02, 0.02],
                "pavement_clearance_m": 0.2,
            }
        )
    info = {
        "traces": traces,
        "triangles": 6,
        "area_m2": 6,
        "warning": "unknown",
        "faces": list(range(6)),
    }
    builder.check_traces(info, register)
    for invalid in ({"warning": ""}, {"traces": traces[1:]}):
        with pytest.raises(ValueError, match="Incomplete"):
            builder.check_traces({**info, **invalid}, register)
    for invalid in (
        {"cover": "grate"},
        {"held_dip_m": 0.03},
        {"max_abs_floor_error_m": 0.16},
    ):
        with pytest.raises(ValueError, match="reviewed"):
            builder.check_traces(
                {**info, "traces": [{**traces[0], **invalid}, *traces[1:]]}, register
            )


SOURCE = """
const string layer = "touge_vista";
var glb = new Glb(apronGround);
if (apronMap != null) Array.Fill(apronMap, -1);
target = pave ? apron : originalTarget;
new[] { terrain, road, apron }
r["touge_apron_triangles"] = apron.Idx.Count / 3;
"""


def metadata():
    return {
        "collision_changed": False,
        "sha256": "a" * 64,
        "surface_sha256": "b" * 64,
        "input_sha256": "c" * 64,
        "texture_sha256": "d" * 64,
        "apron_sha256": "e" * 64,
        "triangles": 2,
        "faces": [2, 3],
        "stage": "skyline",
        "area_m2": 1,
        "warning": "trough only",
        "added_triangles": 4,
    }


def test_adapter_is_private_opt_in_hash_bound_and_requires_single_hook(tmp_path):
    src = tmp_path / "touge-vista-src/tools/acr-ref/Visuals.cs"
    src.parent.mkdir(parents=True)
    src.write_text(SOURCE, encoding="utf8")
    other = tmp_path / "Visuals.cs"
    other.write_text(SOURCE, encoding="utf8")
    with pytest.raises(ValueError, match="private"):
        builder.patch(other, metadata())
    builder.patch(src, metadata())
    adapted = src.read_text(encoding="utf8")
    assert "terrain, road, apron, gutter" in adapted
    assert "gutterFaces.Remove(t / 3)" in adapted
    assert all(digit * 64 in adapted for digit in "abcde")
    for invalid in [SOURCE * 2, adapted, SOURCE.replace("apronMap", "other")]:
        with pytest.raises(ValueError, match="hook"):
            builder.adapt(invalid, metadata())
    with pytest.raises(ValueError, match="metadata"):
        builder.adapt(SOURCE, {**metadata(), "collision_changed": True})


def test_verify_reports_one_bound_visual_material(monkeypatch):
    info = metadata()
    monkeypatch.setattr(builder, "check", lambda path: info)
    visuals = {
        "sections": ["road", builder.SECTION],
        "materials": ["asphalt", "MI_touge_gutter"],
        "touge_gutter_sha256": info["sha256"],
        "touge_gutter_surface_sha256": info["surface_sha256"],
        "touge_gutter_triangles": 2,
    }

    def verify(**edits):
        report = {"stage": "skyline", "cell": {"visuals": {**visuals, **edits}}}
        return builder.verify(None, report)

    assert verify()["triangles"] == 2
    for invalid in (
        {"sections": [builder.SECTION] * 2},
        {"materials": ["road", "grass"]},
        {"touge_gutter_sha256": "0" * 64},
        {"touge_gutter_triangles": 1},
    ):
        with pytest.raises(ValueError, match="stale gutter material"):
            verify(**invalid)


def test_prepare_requires_registered_source_before_accessing_private_builder(tmp_path):
    (tmp_path / "stage.json").write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="Missing gutter"):
        builder.prepare(tmp_path, tmp_path / "unknown")
