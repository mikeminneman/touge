"""Offline marker/strip checks with synthetic placements and no game files."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import check_delineators as audit
finally:
    sys.path.pop(0)


def test_triangle_distance_and_clipping():
    triangles = np.array(
        [
            [
                [-2, 0.5, 0.5],
                [2, 0.5, 0.5],
                [-2, 0.5, 1.7],
            ],  # crossing, no triangle corners inside
            [[2.02, 0, 0], [0, 2.02, 0], [0, 2.02, 1]],  # overlapping bounds but clear
            [[-1, -1, 1.2], [4, -1, 1.2], [-1, 4, 1.2]],  # overhead
            [[0, 0, 0], [0.1, 0, 0], [0, 0.1, 0]],  # coplanar
            [[0.1, 0.1, 0.1], [0.9, 0.1, 0.1], [0.1, 0.9, 0.1]],  # contained
            [[1, 1, 1], [2, 1, 1], [1, 2, 1]],  # one point touches
            [[-1, -1, 1.00001], [4, -1, 1.00001], [-1, 4, 1.00001]],
        ],
        float,
    )
    shape = (len(triangles), 3)
    want = [0, 0.02 / np.sqrt(2), 0.2, 0, 0, 0, 0.00001]
    np.testing.assert_allclose(
        audit._distance(triangles, np.zeros(shape), np.ones(shape)), want, atol=1.0e-10
    )
    np.testing.assert_allclose(
        audit._distance(triangles[:, ::-1], np.zeros(shape), np.ones(shape)),
        want,
        atol=1.0e-10,
    )


def test_nearest_includes_long_spans_and_all_contacts():
    # The close centroid is not the closest triangle. Two distinct longer
    # spans cross the first marker. The other marker clears both by 0.5 m.
    triangles = np.array(
        [
            [[1.1, 0, 0], [1.2, 0, 0], [1.1, 1, 0]],
            [[-1, 0.5, 0.5], [900, 0.5, 0.5], [-1, 0.5, 0.8]],
            [[-1, 0.3, 0.6], [800, 0.3, 0.6], [-1, 0.3, 0.7]],
        ]
    )
    nearest, hits = audit._nearest(
        triangles,
        np.array([[0.0, 0, 0], [4.0, 1, 0]]),
        np.array([[1.0, 1, 1], [5.0, 2, 1]]),
    )
    assert hits == [(0, 1), (0, 2)]
    assert nearest == [(0.0, 1), (0.5, 1)]


def test_apron_exclusions_and_buried_part_of_post():
    stage = {
        "centreline": [[0, 1, 0], [50, 1, 0]],
        "gates": [
            {"distance": x, "left": [x, 1, -3], "right": [x, 1, 3]} for x in (0, 50)
        ],
    }
    posts = [
        {
            "gate": 1,
            "side": side,
            "edge": stage["gates"][1][side],
            "offset_m": 0.14,
            "position": [50, 1, z],
        }
        for side, z in (("left", -3.14), ("right", 3.14))
    ]
    plan = {"apron_gates": {"0": "fork"}, "width_m": 0.15, "posts": posts, "count": 2}
    visuals = {
        "edge_posts": 2,
        "touge_post_width_m": 0.15,
        "edge_posts_first": ["5000,-314,100", "5000,314,100"],
    }

    def place(points):
        return np.array(points, "f4")[:, [0, 2, 1]] * 100

    low, high = audit._boxes(stage, plan, visuals, place)
    np.testing.assert_allclose(low[:, 2], 0.7)
    np.testing.assert_allclose(high[:, 2], 2.2)
    plan["apron_gates"] = {"1": "wrong"}
    with pytest.raises(ValueError, match="anchor"):
        audit._boxes(stage, plan, visuals, place)


def _write(path, obj):
    data = json.dumps(obj).encode()
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def _change(path, fn):
    content = json.loads(path.read_bytes())
    fn(content)
    return _write(path, content)


def _build(tmp_path, *, across=False):
    """Two markers after a 90 degree stage rotation and a local strip yaw."""
    uid = "lp/roadside/scan/guardrail/left/inferred/112"
    prefix = "touge_side_" + hashlib.sha256(uid.encode()).hexdigest()[:15]
    name = prefix + "_0"
    texture = "render/touge_side_cable.dds"
    # Local +Z rotates onto IR +X. The strip therefore runs alongside the road.
    yaw = np.sqrt(0.5)
    strip = {"texture": texture, "line": [[0, 0, -1], [0, 0, 1]], "height_m": 0.035}
    transform = {
        "position": [9, 12.6, -3.14 if across else -3.24],
        "rotation": [0, yaw, 0, yaw],
        "matrix": None,
        "scale": [1, 1, 1],
    }
    gate = {"distance": 0.0, "left": [9, 12, -3], "right": [9, 12, 3]}
    stage = {
        "id": "hillReverse",
        "gates": [gate],
        "centreline": [[9, 12, 0]],
        "objects": {
            "templates": {name: {"acr_strip": strip}, "native": {"acr_render": {}}},
            "instances": [
                {"id": "rail", "template": name, "transform": transform},
                {"id": "tree", "template": "native"},
            ],
        },
        "validation": {"roadside": {"strips": 1, "statuses": {"placed": 1}}},
    }
    digest = _write(tmp_path / "stage.json", stage)
    _write(
        tmp_path / "roadside-review.json",
        [{"id": uid, "prefix": prefix, "status": "placed", "strips": 1}],
    )
    plan = {
        "stage_sha256": digest,
        "width_m": 0.15,
        "count": 2,
        "apron_gates": {},
        "posts": [
            {
                "gate": 0,
                "side": side,
                "edge": gate[side],
                "offset_m": 0.14,
                "position": [9, 12, z],
            }
            for side, z in (("left", -3.14), ("right", 3.14))
        ],
    }
    marker_hash = _write(tmp_path / "markers.json", plan)
    (tmp_path / "render").mkdir()
    gutter_digest = _write(
        tmp_path / "render" / "touge_gutter.json",
        {"stage_sha256": digest, "marker_sha256": marker_hash},
    )
    render = {
        "edge_posts": 2,
        "touge_post_width_m": 0.15,
        "edge_posts_first": ["-14,-300,1100", "614,-300,1100"],
        "touge_gutter_sha256": gutter_digest,
        "objects": {
            "strips": "1 drawn, 2 m",
            "templates": {name: "strip"},
            "strip:" + texture: "4 triangles, test",
        },
    }
    report = {
        "stage": "hillReverse",
        "checks": {"failures": 0},
        "placement": {
            "theta_deg": 90,
            "cx": 8,
            "cz": -1,
            "tx": 2,
            "tz": -2,
            "dy": -1,
            "ground_offset_m": 0,
        },
        "cell": {"visuals": render},
    }
    _write(tmp_path / "report.json", report)
    path = tmp_path / "paths.json"
    _write(
        path,
        {
            "upstream": audit.BUILDER,
            "slim_markers": True,
            "prepared": ".",
            "markers": "markers.json",
            "report": "report.json",
            "gutters": True,
        },
    )
    return path


def test_placed_distances_and_read_only_cli(tmp_path, capsys):
    manifest = _build(tmp_path)

    def snapshot():
        return {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}

    before = snapshot()
    assert audit.main([str(manifest), "--details"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert snapshot() == before
    assert result["stage"] == "hillReverse" and result["markers"] == 2
    assert result["inferred_rail_sources"] == result["roadside_sources"] == 1
    assert result["unique_strip_triangles"] == 2
    assert result["contacts"] == []
    left, right = result["nearest_by_marker"]
    assert left == result["closest"]
    assert left["side"] == "left" and left["gate"] == 0
    assert left["gap_m"] == pytest.approx(0.025, abs=1.0e-6)
    assert right["gap_m"] == pytest.approx(6.305, abs=1.0e-6)


def test_detect_real_crossing_and_group_both_triangles(tmp_path, capsys):
    manifest = _build(tmp_path, across=True)
    assert audit.main([str(manifest)]) == 1
    result = json.loads(capsys.readouterr().out)
    assert "nearest_by_marker" not in result
    assert result["touching_markers"] == 1
    assert result["contact_triangle_pairs"] == 2
    assert result["contacts"] == [result["closest"]]
    assert result["closest"]["gap_m"] == 0
    assert result["closest"]["source"].endswith("/inferred/112")


@pytest.mark.parametrize(
    ("file", "change", "match"),
    [
        ("stage", lambda s: s.update(id="another"), "Wrong stage"),
        ("markers", lambda s: s.update(stage_sha256="stale"), "stale marker"),
        ("markers", lambda s: s["posts"][1].update(position=[0, 0, 0]), "gutter"),
        ("report", lambda s: s["placement"].update(tx=3), "placement"),
        ("report", lambda s: s["placement"].update(ground_offset_m=5), "placement"),
        (
            "report",
            lambda s: s["cell"]["visuals"].update(touge_grove_stage_sha256="wrong"),
            "Wrong stage",
        ),
        ("report", lambda s: s["cell"]["visuals"].update(edge_posts=3), "markers"),
        (
            "report",
            lambda s: s["cell"]["visuals"]["objects"].update(strips="2 drawn"),
            "strip instances",
        ),
        (
            "report",
            lambda s: s["cell"]["visuals"]["objects"].update(
                {"strip:render/touge_side_cable.dds": "8 triangles"}
            ),
            "triangle counts",
        ),
        ("report", lambda s: s["checks"].update(failures=1), "failed report"),
        ("roadside-review", lambda s: s[0].update(id="wrong"), "roadside ID"),
        ("paths", lambda s: s.update(upstream="unknown"), "pinned builder"),
    ],
)
def test_refuse_stale_inputs(tmp_path, file, change, match):
    manifest = _build(tmp_path)
    _change(tmp_path / (file + ".json"), change)
    with pytest.raises(ValueError, match=match):
        audit.check(manifest)


def test_pairs_and_individual_setbacks_checked_without_gutters(tmp_path):
    path = _build(tmp_path)
    _change(path, lambda s: s.update(gutters=False))
    _change(
        tmp_path / "report.json",
        lambda s: s["cell"]["visuals"].pop("touge_gutter_sha256"),
    )
    assert audit.check(path)["touching_markers"] == 0
    _change(tmp_path / "markers.json", lambda s: s["posts"][1].update(offset_m=0.165))
    with pytest.raises(ValueError, match="setback"):
        audit.check(path)


def test_unsupported_extrusion_and_no_partial_report(tmp_path, capsys):
    path = _build(tmp_path)
    modified = _change(
        tmp_path / "stage.json",
        lambda s: s["objects"]["instances"][0]["transform"].update(scale=[2, 1, 1]),
    )
    plan = _change(tmp_path / "markers.json", lambda s: s.update(stage_sha256=modified))
    gutter = _change(
        tmp_path / "render" / "touge_gutter.json",
        lambda s: s.update(stage_sha256=modified, marker_sha256=plan),
    )
    _change(
        tmp_path / "report.json",
        lambda s: s["cell"]["visuals"].update(touge_gutter_sha256=gutter),
    )
    with pytest.raises(SystemExit) as exc:
        audit.main([str(path)])
    assert exc.value.code == 2
    output = capsys.readouterr()
    assert output.out == "" and "unsupported strip" in output.err


def test_audit_replaces_the_old_faces_and_keeps_source_checks(tmp_path):
    _build(tmp_path, across=True)
    stage, _ = audit._load(tmp_path / "stage.json")
    report, _ = audit._load(tmp_path / "report.json")
    place = audit._placement(report["placement"])
    objects = report["cell"]["visuals"]["objects"]
    mapping = audit._roadside(tmp_path, stage)
    tris, _, _ = audit._furniture(stage, objects, mapping, place)
    assert len(tris) == 2
    texture = "render/touge_side_cable.dds"
    actual = np.array([[[20, 10, 0], [20, 11, 0], [20, 10, 1]]], float)
    replacement = (texture, 4, actual)
    with pytest.raises(ValueError, match="Mismatched strip"):
        audit._furniture(stage, objects, mapping, place, island=replacement)
    objects["strip:" + texture] = "2 triangles, test"
    with pytest.raises(ValueError, match="Incompatible turf"):
        audit._furniture(stage, objects, mapping, place, island=(texture, 6, actual))
    faces, labels, records = audit._furniture(
        stage, objects, mapping, place, island=replacement
    )
    np.testing.assert_array_equal(faces, actual)
    assert labels.tolist() == [1]
    assert len(records) == 2
    assert records[1]["instance"] == "welded:touge_island_finish"
    assert records[0]["instance"] == "rail"


def test_stale_or_partial_island_finish_is_rejected(tmp_path):
    _build(tmp_path)
    assert audit._island(tmp_path, {}, {}, None) is None
    for paths, vis in [
        ({"island_finish_sha256": "0" * 64}, {}),
        ({"island_finish": True}, {}),
        ({}, {"touge_island_finish": {}}),
        (
            {"island_finish": 1, "island_finish_sha256": "0" * 64},
            {"touge_island_finish": {}},
        ),
    ]:
        with pytest.raises(ValueError, match="Island finish selection"):
            audit._island(tmp_path, paths, vis, None)
    (tmp_path / "render" / "touge_island_finish.bin").touch()
    with pytest.raises(ValueError, match="Island finish selection"):
        audit._island(tmp_path, {}, {}, None)
