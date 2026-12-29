"""Local synthetic checks. No game, external survey, or original driving data."""

import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import tapered_median as tm
finally:
    sys.path.pop(0)


def strip(source, z=0):
    return [[x, y, z, 2, 200, source] for x in (-0.2, 0.2) for y in (-0.2, 0.2)]


def test_same_xy_support_requires_two_distinct_flights_without_a_conflict():
    query = np.array(
        [[[0, 0, 0.04], [0.02, 0, 0.05], [0.03, 0.02, 0.06], [0.02, 0.1, 0.03]]]
    )
    observed = np.array(strip(1) + strip(2, 0.01) + strip(3, 0.21))
    rim = sh.box(1, 1, 2, 2)
    passes, veto = tm._strip_support(query, observed, rim)
    assert passes["1"][0] and passes["2"][0] and not passes["3"][0]
    assert veto[0]
    passes, veto = tm._strip_support(query, observed[:8], rim)
    assert sum(v[0] for v in passes.values()) == 2 and not veto[0]
    # A third LP point in the same flight does not provide independent support.
    passes, _ = tm._strip_support(query, np.array(strip(1) * 2), rim)
    assert list(passes) == ["1"]
    # A single unsupported position blocks the entire candidate.
    query[0, 2, 1] = 0.21
    passes, _ = tm._strip_support(query, observed, rim)
    assert not any(v[0] for v in passes.values())


def test_no_projection_across_lip_and_no_non_ground_or_remote_support():
    p = np.array([[[0.0, 0.0, 0.0]] * 4])
    cloud = np.array(strip(1) + strip(2), float)
    near = sh.box(-0.01, -0.01, 0.01, 0.01)
    flags, _ = tm._strip_support(p, cloud, near)
    assert not any(item[0] for item in flags.values())
    cloud[:4, :2] *= 8
    cloud[4:, 3] = 1
    flags, _ = tm._strip_support(p, cloud, sh.box(2, 3, 4, 5))
    assert list(flags) == ["1"] and not flags["1"][0]


def test_every_exception_needs_full_height_and_surface_support():
    status = np.array(
        ["steep"] * 6 + ["raised", "ortho_reject", "supported", "supported"]
    )
    mobile = np.array([0, 0, 1, 0, 0, 2, 1, 0, 0, 2])
    low = np.ones(10, bool)
    low[3] = False
    rest = np.ones(10, bool)
    rest[4] = False
    count = np.array([2, 1, 0, 3, 3, 3, 3, 3, 0, 0])
    assert tm._labels(status, mobile, low, rest, count).tolist() == [
        "strip_grade",
        "hold",
        "mobile_grade",
        "hold",
        "hold",
        "disagree",
        "hold",
        "hold",
        "survey",
        "disagree",
    ]


def test_fixed_faces_are_held_and_every_new_face_is_on_the_same_plane():
    v = np.array(
        [[0.0, 1.0, 0.0], [0.0, 1.0, 2.0], [2.0, 2.0, 0.0], [2.0, 2.0, 2.0]],
        dtype="<f4",
    )
    f = np.array([[0, 1, 2], [1, 3, 2]], dtype="<u4")
    cut = sh.box(0.35, 0.36, 1.45, 1.51)
    original = v.copy()
    with pytest.raises(ValueError, match="Overlapping"):
        tm._partition(v, f, cut, np.array([1]))
    p, faces, ids, stats = tm._partition(v, f, cut, np.array([], int))
    assert np.array_equal(v, original) and np.array_equal(p[: len(v)], v)
    assert np.allclose(p[:, 1], 1 + 0.5 * p[:, 0])
    assert len(faces) - len(f) == 2 * (len(p) - len(v)) == stats["added_triangles"]
    shapes = sh.polygons(p[faces][:, :, ::2])
    assert sh.coverage_is_valid(shapes)
    assert sh.coverage_union_all(shapes[ids]).symmetric_difference(cut).area < 0.001


def test_earlier_declines_stay_protected_and_detached_asphalt_is_held():
    ap = {
        "branch_review": {"groups": {"held": {"faces": [7]}}},
        "slip_review": {"sections": [{"groups": {"declined": {"faces": [11]}}}]},
    }
    assert tm._lock(ap, [1], [4], [5], [9]).tolist() == [1, 4, 5, 7, 9, 11]
    points = np.array([[0, 0], [1, 0], [0, 1], [1, 1], [2, 1], [3, 1], [2, 2]])
    faces = np.array([[0, 1, 2], [2, 1, 3], [4, 5, 6]])
    result = tm._connected(
        faces,
        np.array([1, 2]),
        np.array([0]),
        points,
        sh.box(10, 10, 12, 12),
        np.array(["survey", "strip_grade"], dtype="U16"),
    )
    assert result.tolist() == ["survey", "detached"]


def test_reviewed_boundary_rejects_a_centimetre_registration_error():
    cfg = tomllib.loads(
        (ROOT / "routes/skyline.tapered-median.toml").read_text(encoding="utf8")
    )
    origin = np.array([43577.40028516, -85217.02234223])
    offset = (origin - [43072.8238889594, -82134.17447920142]) * [1, -1]
    basis = np.array([[0.32467008, 0.94582683], [0.94582683, -0.32467008]])
    _, shape = tm._layout(cfg, offset, basis)
    assert 7.8 < shape.area < 8.0
    with pytest.raises(ValueError, match="Displaced"):
        tm._layout(cfg, offset + [0.01, 0], basis)


def adapter():
    info = {
        **{
            k: str(i) * 64
            for i, k in enumerate(
                [
                    "sha256",
                    "surface_sha256",
                    "input_sha256",
                    "approach_sha256",
                    "island_sha256",
                    "stage_sha256",
                ],
                1,
            )
        },
        "input_ground": 1200,
        "output_ground": 1208,
        "approach_start": 1990,
        "input_faces": 2000,
        "input_apron": 500,
        "output_apron": 506,
        "added_triangles": 24,
        "concrete_triangles": 10,
        "paving_triangles": 6,
        "approach_added": 10,
        "collision_changed": False,
        "removed": tm.REMOVED,
        "strip_ranges": {k: [4, n + 12] for k, n in tm.REMOVED.items()},
    }
    text = "\n".join(
        [
            f'ApronHash(approachGround) != "{info["input_sha256"]}"',
            f'ApronHash(approachFile) != "{info["approach_sha256"]}"',
            f'ApronHash(islandFile) != "{info["island_sha256"]}"',
            "var glb = new Glb(approachGround);",
            "if (islandMap != null) Array.Fill(islandMap, -1);",
            "target.Uv.Add(new Vector2(u.X / 400, u.Y / 400));",
            "bool pave = apronFaces.Remove(t / 3) || t / 3 >= 1990;",
            "else target = pave ? apron : originalTarget;",
            "int islandRemaining = terrain.Idx.Count / 3;",
            "if (islandRemaining != 1200)",
            "new[] { terrain, road, apron, gutter, approach, islandSetback }",
            "if (apronFaces.Count != 0 || apron.Idx.Count / 3 != 500)",
            'r["touge_apron_triangles"] = apron.Idx.Count / 3 + approach.Idx.Count / 3 - 10;',
            '["output_apron"] = apron.Idx.Count / 3,',
            'AddStripSections(ir, objSecs, sections, mats, sectionNames, dr2, MatPath, Mat("object_materials", "concrete"), objRep);',
            '["ground"] = islandRemaining,',
        ]
    )
    return text, info


def test_verified_adapter_uses_one_kerb_section_and_keeps_previous_ledgers():
    text, info = adapter()
    result = tm.adapt(text, info)
    assert result.count("TrimMedian(") == 4
    assert result.count("AddStripSections(") == 1
    assert "t / 3 < 2000" in result
    assert '["ground"] = 1200,' in result
    assert '["output_ground"] = islandRemaining' in result
    assert "if (islandRemaining != 1208)" in result
    assert '["output_apron"] = apron.Idx.Count / 3 - 6' in result
    for broken in [result, text.replace("islandMap", "otherMap"), text + text]:
        with pytest.raises(ValueError):
            tm.adapt(broken, info)


@pytest.mark.parametrize(
    "key,value",
    [
        ("output_ground", 1207),
        ("output_apron", 509),
        ("input_sha256", "bad"),
        ("collision_changed", True),
        ("added_triangles", -1),
    ],
)
def test_refuse_shifted_or_unsafe_controls(key, value):
    text, info = adapter()
    with pytest.raises(ValueError):
        tm.adapt(text, {**info, key: value})


def test_only_disposable_sources_are_eligible(tmp_path):
    path = tmp_path / "Visuals.cs"
    text, info = adapter()
    path.write_text(text)
    with pytest.raises(ValueError, match="private"):
        tm.patch(path, info)
    assert path.read_text() == text
