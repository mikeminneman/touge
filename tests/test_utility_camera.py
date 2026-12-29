"""Synthetic opt-in replay and utility checks. No game or external survey required."""

import copy
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import chord_control, skyline_preview
    from integrations import utility_camera as uc
    from integrations import utility_spans as us
finally:
    sys.path.pop(0)


def trial():
    # Deliberately different metres along IR gates, 3D line and replay spline.
    centers = [[0, 100, k * 100] for k in range(6)]
    gates = [
        {"distance": k * 98, "left": [4, 100, k * 100], "right": [-4, 100, k * 100]}
        for k in range(6)
    ]
    st = {
        "id": "trial",
        "centreline": centers,
        "gates": gates,
        "timing": [{"gate": 1}],
        "validation": {"utility": {"roots": [[30, 100, 245]]}},
    }
    cams = [
        {
            "from_m": k * 100.05,
            "at_m": k * 100 + 40,
            "side": "left",
            "location": [750, k * 10000 + 4000, 10200],
        }
        for k in range(5)
    ]
    report = {
        "stage": "trial",
        "placement": {"tx": 0, "tz": 0, "cx": 0, "cz": 0, "theta_deg": 0, "dy": 0},
        "cell": {
            "dr2_centre_length_m": 500,
            "replay_cameras": {"count": len(cams), "from_ir": False, "cameras": cams},
        },
    }
    eyes = uc.drive_clearance.replay_cameras(report)
    cfg = {
        "camera": 2,
        "right_m": 7.4,
        "height_m": 2.5,
        "handover_m": [170.0, 290.0],
        "terminal": {"radius_m": 0.21},
        "baseline": {"name": "hazard", "windows": []},
        "route_sha256": us._digest([centers, gates]),
        "camera_sha256": us._digest(
            {
                "rows": [(v["from_m"], v["at_m"], v["side"]) for v in cams],
                "eyes": eyes.tolist(),
            }
        ),
    }
    return st, report, cfg


def planned():
    stage, report, cfg = trial()
    plan = uc.plan(stage, report, cfg)
    replay = report["cell"]["replay_cameras"]
    info = {"original_starts": [v["from_m"] for v in replay["cameras"]]}
    replay["from_ir"] = True
    for k, cam in enumerate(replay["cameras"]):
        if k in (2, 3):
            cam["from_m"] = cfg["handover_m"][k - 2] + 0.09
        if k == 2:
            cam["location"] = [-740, 24000, 10250]
            cam["side"] = "right"
    return stage, report, plan, info, cfg


def test_replay_roundtrip_converts_gate_metres_not_spline():
    stage, report, cfg = trial()
    untouched = copy.deepcopy((stage, report))
    plan = uc.plan(stage, report, cfg)
    assert (stage, report) == untouched
    assert plan == uc.plan(stage, report, cfg)
    assert plan["schema"] == "replay_cameras/1"
    rows = plan["cameras"]
    assert [v["from_m"] for v in rows] == pytest.approx([0, 98, 166.6, 284.2, 392])
    assert rows[2]["at_m"] == pytest.approx(235.2)
    assert rows[2]["position"] == pytest.approx([-7.4, 102.5, 240])
    assert rows[3]["position"] == pytest.approx([7.5, 102, 340])
    eyes, starts = uc.verify_poses(*planned())
    assert np.allclose(eyes, [v["position"] for v in rows])
    assert np.allclose(starts, [0, 100, 170, 290, 400])


@pytest.mark.parametrize(
    "case", ["author", "route", "length", "site", "timing", "gates"]
)
def test_control_rejects_retargeted_or_authored_camera(case):
    stage, report, cfg = trial()
    replay = report["cell"]["replay_cameras"]
    if case == "author":
        replay["from_ir"] = True
    if case == "route":
        stage["centreline"][1][0] += 0.1
    if case == "length":
        report["cell"]["dr2_centre_length_m"] += 1
    if case == "site":
        replay["cameras"][4]["location"][1] += 1
    if case == "timing":
        cfg["handover_m"] = [130, 290]
    if case == "gates":
        stage["gates"][1]["distance"] = 0
    with pytest.raises(ValueError):
        uc.plan(stage, report, cfg)


@pytest.mark.parametrize(
    "field,value,index",
    [
        ("side", "left", 2),
        ("from_m", 290.51, 3),
        ("from_m", 400.25, 4),
        ("at_m", 140.01, 1),
        ("location", [-740.2, 24000, 10250], 2),
        ("location", [750, 4000, 10201], 0),
    ],
)
def test_readback_rejects_camera_drift(field, value, index):
    args = planned()
    args[1]["cell"]["replay_cameras"]["cameras"][index][field] = value
    with pytest.raises(ValueError):
        uc.verify_poses(*args)


@pytest.mark.parametrize("where", ["source", "target", "source/variants/southbound"])
def test_refuse_existing_user_replay_before_any_stage_writes(tmp_path, where):
    existing = tmp_path / where / uc.CAMERAS
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"user edit")
    with pytest.raises(ValueError, match="existing user"):
        uc.install(
            tmp_path / "source", tmp_path / "target", tmp_path, tmp_path / "absent"
        )
    assert existing.read_bytes() == b"user edit"


def test_shaft_fit_is_independent_of_road_and_rejects_narrow_radius():
    cfg = {
        "last_drawn_pole": 0,
        "flights": [140, 141],
        "pole": [{"foot": [0, 0, 100], "cap_m": 111}],
        "terminal": {
            "foot": [0.08, 0.08, 100],
            "fit_hits": [9, 9],
            "hits": [11, 11],
            "radius_m": 0.205,
        },
    }
    rows = []
    for flight in cfg["flights"]:
        rows.extend(
            [
                [0, 0, 100, 2, flight],
                [0.08, 0.08, 101, 1, flight],
                [0.08, 0.08, 111, 1, flight],
            ]
        )
        for k, t in enumerate(np.linspace(0, 2 * np.pi, 9, endpoint=False)):
            rows.append(
                [
                    0.08 + 0.203 * np.cos(t),
                    0.08 + 0.203 * np.sin(t),
                    101.5 + k * 0.45,
                    1,
                    flight,
                ]
            )
        rows.extend([[0.08, 0.08, 100 + z, 1, flight] for z in range(6, 11)])
    cfg["terminal"]["hits"] = [
        sum(
            np.linalg.norm(v[:2] - np.asarray([0.08, 0.08])) < 0.29
            and v[3] == 1
            and v[4] == f
            for v in rows
        )
        for f in cfg["flights"]
    ]
    sample = np.asarray(rows)
    assert uc.fit_shaft(cfg, sample)["radius_m"] == pytest.approx(0.203)
    cfg["terminal"]["radius_m"] = 0.17
    with pytest.raises(ValueError, match="shaft fit"):
        uc.fit_shaft(cfg, sample)
    with pytest.raises(ValueError, match="flight"):
        uc.fit_shaft(cfg, sample[np.arange(len(sample)) != 4])


def test_ray_intersection_is_two_sided_and_bounded_to_eye_and_target():
    xyz = np.asarray([[[-1, -1, 2], [1, -1, 2], [0, 2, 2]]], float)
    pts = np.asarray([[0, 0, 4], [0, 0, 1], [0, 0, -4], [8, 0, 4]] * 40, float)
    for mesh in (xyz, xyz[:, ::-1]):
        assert (
            uc._blocked(np.zeros(3), pts, uc._tree(mesh), mesh).tolist()
            == [True, False, False, False] * 40
        )


def test_sweep_checks_early_late_and_offset_lines_even_if_one_anchor_is_clear():
    args = planned()
    eyes, starts = uc.verify_poses(*args)
    stage, cfg = args[0], args[-1]
    empty = np.empty((0, 3, 3))
    result = uc.sweep(stage, eyes, starts, cfg, lambda box: (empty, empty))
    assert result["rays"] >= 4500 and not result["existing_obstructions"]
    # Between camera 2 and the left track near 280 m, away from the 240 m anchor.
    barrier = np.array([[[-3, 100, 259], [-3, 104, 259], [-3, 101, 262]]])
    with pytest.raises(ValueError, match="Blocked replay window 2"):
        uc.sweep(stage, eyes, starts, cfg, lambda box: (barrier, empty))
    with pytest.raises(ValueError, match="Unexpected baseline"):
        uc.sweep(stage, eyes, starts, cfg, lambda box: (empty, barrier))
    stage["validation"]["utility"]["roots"] = [[-3, 100, 260]]
    with pytest.raises(ValueError, match="Pole in replay window"):
        uc.sweep(stage, eyes, starts, cfg, lambda box: (empty, empty))


def test_preexisting_post_is_reported_and_cannot_cover_a_new_occlusion():
    args = planned()
    eyes, starts = uc.verify_poses(*args)
    stage, cfg = args[0], args[-1]
    empty = np.empty((0, 3, 3))
    post = np.array([[[3, 100, 360], [3, 104, 360], [3, 101, 361]]])
    cfg["baseline"]["windows"] = [[3, x, 350, 400] for x in uc.OFFSETS]
    result = uc.sweep(stage, eyes, starts, cfg, lambda box: (empty, post))
    assert result["existing_obstructions"][0]["template"] == "hazard"
    with pytest.raises(ValueError, match="Blocked replay window 3"):
        uc.sweep(stage, eyes, starts, cfg, lambda box: (post, post))


def test_camera_manifest_must_match_stage_and_not_publish_control_path():
    item = {
        "enabled": True,
        "collision": False,
        "strip_sha256": "a" * 64,
        "roots": [[0, 0, 0]] * 5,
        "drawn_wires": 10,
        "triangles": {"cable": 728, "cap": 256},
        "camera": {"plan_sha256": "b" * 64, "control_sha256": "c" * 64},
    }
    run = {
        "utility_spans": True,
        "utility_sha256": "a" * 64,
        "utility_camera_sha256": "b" * 64,
        "utility_camera_control_sha256": "c" * 64,
        "utility_camera_control": "private",
    }
    skyline_preview.review_utility(run, {"utility": item})
    assert skyline_preview.utility_summary(item) == {
        "sha256": "a" * 64,
        "poles": 5,
        "wires": 10,
        "triangles": 984,
        "camera_sha256": "b" * 64,
    }
    for field in ("utility_camera_sha256", "utility_camera_control_sha256"):
        with pytest.raises(ValueError, match="camera plan"):
            skyline_preview.review_utility({**run, field: "0" * 64}, {"utility": item})


def test_chord_forecast_reserves_terminal_envelope_and_requires_its_profile(
    monkeypatch, tmp_path
):
    routes = tmp_path / "routes"
    routes.mkdir()
    (routes / "trial.utility.toml").write_text("last_drawn_pole=3", encoding="utf8")
    monkeypatch.setattr(us, "ROOT", tmp_path)
    monkeypatch.setattr(
        uc,
        "_profile",
        lambda name: (
            {"last_drawn_pole": 4, "terminal": {"radius_m": 0.21}},
            "profile",
        ),
    )
    monkeypatch.setattr(
        us, "register", lambda cfg, *args: (cfg["last_drawn_pole"] + 1, [], {})
    )
    monkeypatch.setattr(us, "approved", lambda cfg: cfg)
    monkeypatch.setattr(us, "parts", lambda *args: ())
    monkeypatch.setattr(
        us, "generate", lambda cfg, roots, lines: ({"roots": roots}, {})
    )
    monkeypatch.setattr(
        chord_control.visual_chords,
        "utility_exclusions",
        lambda roots, parts, radius: (roots, radius),
    )
    st = {"coordinates": {"origin": {"easting": 0, "northing": 0}}}
    old, default = chord_control._utilities(st, tmp_path / "trial")
    new, expected = chord_control._utilities(st, tmp_path / "trial", camera=True)
    assert old == (4, 0.17) and new == (5, 0.21)
    assert default["geometry"] != expected["geometry"]
    assert expected["camera_profile"] == "profile" and "camera_profile" not in default
    with pytest.raises(ValueError, match="requires utility"):
        chord_control.apply(None, None, None, utility_camera=True)
