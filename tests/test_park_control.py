"""Synthetic service-pad geometry and adverse report checks."""

import sys
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import park_control as pc
    from scripts import stage_recipe
finally:
    sys.path.pop(0)


def test_pad_rotates_about_the_target():
    box = np.array([-40, 60, -14, 24])
    anchor = np.array([20.0, 4.0])
    center, origin, pad = pc.placement([10.0, 20.0], (box, anchor), [100, 0, 90])
    assert center == pytest.approx([110, 20])
    assert origin == pytest.approx([114, 0])
    assert pad.bounds == pytest.approx([90, -40, 128, 60])
    assert pad.area == pytest.approx(3800)
    with pytest.raises(ValueError, match="outside pad"):
        pc.placement([10.0, 20.0], (box, np.array([60.0, 90.0])), [100, 0, 90])


def surface():
    xy = (
        np.array(np.meshgrid(np.arange(-80, 81, 10), np.arange(-80, 81, 10)))
        .reshape(2, -1)
        .T
    )
    v = np.c_[xy[:, 0], 50 + xy[:, 0] * 0.1, xy[:, 1]]
    n = 17
    first = np.asarray([i * n + j for i in range(n - 1) for j in range(n - 1)])
    faces = (first[:, None, None] + np.array([[0, 1, n + 1], [0, n, n + 1]])).reshape(
        -1, 3
    )
    return v, faces


def test_grade_uses_upper_median_and_ties_outside_complete_transition():
    v, faces = surface()
    pl = {"tx": 0, "tz": 0, "dy": 0, "cx": 0, "cz": 0, "theta_deg": 0}
    pad = sh.box(-20, -20, 20, 20)
    mesh = pc._mesh(v, faces, pl, pad)
    samples = np.array([[-19, -18], [19, -10], [10, 4], [-10, 0]], float)
    stats, hull = pc._terrain(mesh, pad, samples)
    assert stats["level_m"] == pytest.approx(51)
    assert stats["fill_m"] > stats["cut_m"] > 0
    assert hull.covers(pad)
    # A hole within the blend invalidates the entire proposal.
    gap = faces[~np.any(faces == 12 + 8 * 17, axis=1)]
    with pytest.raises(ValueError, match="terrain support"):
        pc._terrain(pc._mesh(v, gap, pl, pad), pad, samples)
    with pytest.raises(ValueError, match="terrain support"):
        pc._terrain(mesh, sh.box(-20, -20, 41, 20), samples)


def test_distinct_reviewed_ground_controls_still_require_exact_geometry(monkeypatch):
    v = np.array([[0.0, 0, 0], [1.0, 0, 0], [0, 0, 1]])
    f = np.array([[0, 1, 2]])
    v2 = v.copy()
    v2[2, 0] += 1
    monkeypatch.setattr(pc, "SURFACES", (pc._digest(v, f), pc._digest(v2, f)))
    for vertices in (v, v2):
        pc._display(vertices, f)
        with pytest.raises(ValueError, match="display surface"):
            pc._display(vertices, f[:, ::-1])
        with pytest.raises(ValueError, match="display surface"):
            pc._display(vertices + [0, 0.001, 0], f)


def test_camera_and_road_sightlines_include_affected_faces():
    track = np.array([[0, 0, 0], [500, 500, 0]], float)
    eyes = np.tile([30.0, 2.0], (93, 1))
    hull = sh.box(-90, -20, -25, 20)
    assert pc.sightlines(track, eyes, hull) == pytest.approx(55)
    with pytest.raises(ValueError, match="launch"):
        pc.sightlines(track, eyes, sh.box(100, 10, 200, 15))
    with pytest.raises(ValueError, match="layout"):
        pc.sightlines(track, eyes[:-1], hull)
    eyes[7] = [-25, 15]
    with pytest.raises(ValueError, match="near a replay"):
        pc.sightlines(track, eyes, hull)
    eyes[7] = [30, 2]
    eyes[1] = [-150, 0]
    with pytest.raises(ValueError, match="approach replay"):
        pc.sightlines(track, eyes, hull)


def test_object_and_marker_exclusions_include_the_affected_face_hull():
    hull = sh.box(0, 0, 10, 10)
    pos = {"matrix": None, "position": [18.0, 0.0, 5.0]}
    obj = {
        "instances": [{"template": "plant", "transform": pos}],
        "templates": {"plant": {}},
    }
    pl = {"tx": 0, "tz": 0, "dy": 0, "cx": 0, "cz": 0, "theta_deg": 0}
    plan = {"width_m": 0.15, "count": 1, "posts": [{"position": [18, 0, 5]}]}
    assert pc.inventory({"objects": obj}, plan, pl, hull) == 8
    pos["position"] = [10.9, 0, 5]
    with pytest.raises(ValueError, match="object origin"):
        pc.inventory({"objects": obj}, plan, pl, hull)
    pos["position"] = [18, 0, 5]
    plan["posts"][0]["position"] = [5, 0, 5]
    with pytest.raises(ValueError, match="marker"):
        pc.inventory({"objects": obj}, plan, pl, hull)


def fixture():
    ids = [
        "ServiceParkTargetPoint",
        "BC_RefuelZoneTargetPoint_C",
        "BC_MusicTargetPoint_C",
    ]
    template = (np.array([-20, 80, -30, 30]), np.array([2, 3]), -10, 10, -11)
    token = "d" * 64
    check = {
        "origin": [0, 0],
        "target": [2, 3],
        "samples": 7,
        "physics": {"level_m": 67, "moved": 123, "cut_m": 2, "fill_m": 3},
    }
    park = {
        "level": "/Game/Levels/" + pc.TRIAL,
        pc.TAG: token,
        "host_park_hidden": {"actors": 3},
        "streaming_export": "LevelStreamingAlwaysLoaded",
        "target_points": [f"{k}: test -> (2, 3, 68) yaw 10" for k in ids],
        "placement": {
            "yaw_deg": 0,
            "from_first_gate_m": 430,
            "blend_m": 40,
            "clearance_from_road_m": 50,
            "pad_z_m": 67,
            "ground_over_pad_m": "(7 samples)",
            "target_point_m": "2, 3, 68",
            "translation_m": "0, 0, 78",
        },
    }
    obj = {
        "service_park": "0 instances left out on the pad, 0 moved with the ground",
        "by_reference": {"service_park_pad": [0, 0, 0, 67, *template[0]]},
    }
    report = {
        "stage": "skyline",
        "service_park": park,
        "cell": {
            "visuals": {"objects": obj, "service_park_pad": {"terrain": "graded"}}
        },
        "baked": {
            "dr2_cropped": 0,
            "dr2_triangles": 4746359,
            "service_park_pad": "123 vertices moved to the pad (cut up to 2 m, fill up to 3 m)",
        },
    }
    return report, template, pc.POSE, check, token


@pytest.mark.parametrize(
    "case",
    [
        "wrong_level",
        "hash",
        "refuel",
        "actor",
        "translation",
        "holes",
        "angles",
        "pose",
        "object",
        "address",
        "collision",
        "cut",
        "height",
        "changed_pad",
    ],
)
def test_placed_park_closes_every_gate(case):
    args = fixture()
    pc.confirm(*args)
    report = args[0]
    park = report["service_park"]
    place = park["placement"]
    obj = report["cell"]["visuals"]["objects"]
    if case == "wrong_level":
        park["level"] = "/Game/Levels/" + pc.STOCK
    if case == "hash":
        park.pop(pc.TAG)
    if case == "refuel":
        park["target_points"].pop(1)
    if case == "actor":
        park["target_points"][0] = "ServiceParkTargetPoint: origin -> (4, 3, 68) yaw 10"
    if case == "translation":
        place["translation_m"] = "1, 0, 78"
    if case == "holes":
        place["ground_over_pad_m"] = "(6 samples)"
    if case == "angles":
        place["yaw_deg"] = 15
    if case == "pose":
        place["from_first_gate_m"] = 90
    if case == "object":
        obj["service_park"] = "1 instance lost"
    if case == "address":
        park["target_points"][1] = (
            "BC_RefuelZoneTargetPoint_C: origin -> (200, 1, 0) yaw 0"
        )
    if case == "collision":
        report["baked"]["dr2_cropped"] = 1
    if case == "cut":
        report["baked"]["service_park_pad"] = (
            "123 vertices moved to the pad (cut up to 5 m, fill up to 3 m)"
        )
    if case == "height":
        place["pad_z_m"] = 66.8
    if case == "changed_pad":
        obj["by_reference"]["service_park_pad"][5] = 100
    with pytest.raises(ValueError):
        pc.confirm(*args)


def test_unsupported_selector_or_blueprint_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="survey"):
        pc.templates("unknown")
    with pytest.raises(ValueError, match="selector"):
        pc.adapt("unknown", None, None, "0" * 64)
    with pytest.raises(ValueError, match="Private builder"):
        pc.patch(tmp_path / "AcrRef.csproj", None, None, None)
    pc.review(None, {}, {"service_park": {}})
    bad = {"physics": {"cut_m": 12, "fill_m": 30, "moved": 50}}
    with pytest.raises(ValueError, match="reduce"):
        pc._limits(bad, bad)


def test_optional_selector_keeps_original_rejection_path():
    src = ROOT / ".work/acr/ACRMapGenerator/builder/tools/acr-ref/ServicePark.cs"
    if not src.is_file():
        pytest.skip("Optional local service selector absent")
    _, template, _, result, token = fixture()
    result["first_gate"] = [-60.0, 20.0]
    before = src.read_text("utf8")
    code = pc.adapt(before, result, template, token)
    assert "if (r != 430 || fi != 13 || yi != 0) continue;" in code
    assert "pts.All(q => probe.Dist(q.X, q.Y) >= need)" in code
    assert token in code and "if (best is not" in code
    with pytest.raises(ValueError, match="selector"):
        pc.adapt(code, result, template, token)


def test_recipe_needs_original_review_and_private_plan_slot():
    rows = [
        {"name": "before", "mode": "review"},
        {"name": "after", "mode": "review", "park_control": "before"},
    ]
    opts = {"aprons": True, "compact_surface": True, "gutters": True}
    assert stage_recipe._steps(rows, opts, None)[1][1] == ["before"]
    flags = {}
    stage_recipe._controls("skyline", rows[-1], flags)
    assert flags == {"ParkControl": "<before.park-plan.json>"}
    rows[0]["mode"] = "package"
    with pytest.raises(ValueError, match="stock placement"):
        stage_recipe._steps(rows, opts, None)
