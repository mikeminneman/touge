"""Landmark transfer, roof-shell and replay checks with no game files."""

import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest
import shapely as sh

from touge import aprons, project
from touge.survey import route

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import landmarks as lm
finally:
    sys.path.pop(0)

CFG = tomllib.loads((ROOT / "routes/skyline.landmarks.toml").read_text(encoding="utf8"))


def straight(s, left):
    return np.column_stack([s, left])


def sample(index=0, **change):
    item = {**CFG["roof"][index], **change}
    return lm.Roof(item, straight, [item["guide_m"], 0])


def test_transfer_matches_absolute_survey_and_bound_guide():
    guide = ROOT / "routes" / (CFG["guide"] + ".geojson")
    assert project.sha(guide) == CFG["guide_sha256"]
    assert project.sha(guide.with_suffix(".lanes.toml")) == CFG["lanes_sha256"]
    at = aprons.frame(route(guide))
    expected = [
        (43162.777, -82543.893, 964.2),
        (43149.597, -82527.341, 961.64),
        (46059.229, -90195.609, 911.34),
        (46088.062, -90225.086, 911.76),
        (46098.955, -90243.780, 912.22),
    ]
    origin = np.array([43072.0, -82134.0])
    for item, xyz in zip(CFG["roof"], expected, strict=True):
        roof = lm.Roof(item, at, origin)
        east, up, south = roof.line([[0.0, 0.0]])[0]
        np.testing.assert_allclose(
            [east + origin[0], origin[1] - south, up], xyz, rtol=0, atol=0.001
        )


@pytest.mark.parametrize("i", range(5))
def test_terraces_tile_the_eaves_and_do_not_bridge_notches(i):
    roof = sample(i)
    panels = list(roof.shell())
    tiles = []
    levels = {}
    for (_, p, d, _), (_, bottom, run, _) in zip(
        panels[:-1:2], panels[1:-1:2], strict=True
    ):
        np.testing.assert_allclose(
            p - bottom, np.tile(0.14 * lm.UP, (2, 1)), atol=1e-10
        )
        np.testing.assert_array_equal(run, d)
        corners = np.vstack([p, p[::-1] + d])
        tiles.append(sh.Polygon(corners[:, [0, 2]]))
        for x, h, z in corners:
            key = (round(x, 6), round(z, 6))
            assert h == pytest.approx(levels.setdefault(key, h), abs=1e-9)
    assert sh.union_all(tiles).symmetric_difference(roof.plan).area < 1e-8
    assert sum(t.area for t in tiles) == pytest.approx(roof.plan.area)
    assert max(levels.values()) == pytest.approx(roof.item["top_z_m"])
    if i == 0:
        assert not roof.plan.covers(sh.Point(-28, -19))
        assert not roof.plan.covers(sh.Point(-35, -11))
        assert min(levels.values()) == pytest.approx(960.9175)


def test_walls_follow_ground_without_moving_roof_or_extending_beyond_it():
    roof = sample()
    ground = np.array([957.89, 958.03, 959.04])
    parts = list(roof.parts(ground))
    num = len(list(roof.shell()))
    material, wall, delta, _ = parts[num]
    assert material == "siding"
    assert (wall + delta)[:, 1].max() <= ground.min() - 0.249
    assert wall[:, 1].min() > ground.max()
    assert max(p[:, 1].max() for _, p, d, _ in parts) == pytest.approx(964.2)
    for _, p, d, _ in parts[num:]:
        assert roof.plan.contains(sh.MultiPoint(np.vstack([p, p + d])[:, [0, 2]]))


@pytest.mark.parametrize("levels", [[958, np.nan], [960, 961], [957.0, 959.3]])
def test_unknown_or_inconsistent_ground_is_rejected(levels):
    with pytest.raises(ValueError, match="ground"):
        list(sample().parts(levels))


@pytest.mark.parametrize(
    "change",
    [
        {"material": "other"},
        {"inliers": 0},
        {"confidence": " "},
        {"slopes": [0.8, 0.3]},
        {"outline": [[-4, -3], [4, -3], [1, 2], [-4, 2]]},
    ],
)
def test_reject_unsupported_dimensions_and_evidence(change):
    with pytest.raises(ValueError, match="roof"):
        sample(**change)


def test_clearance_rejects_crossings_with_clear_corners_and_duplicates():
    roof = sample(1, centre=[0.0, 12.0])
    gates = np.array([[x, 950.0, 0.0] for x in range(-50, 51, 10)])
    road = sh.box(-50, -4, 50, 4)
    assert lm.check_plans([roof], road, gates, []) == pytest.approx(2.875)
    with pytest.raises(ValueError, match="driving envelope"):
        lm.check_plans([roof], sh.box(-1, -50, 1, 50), gates, [])
    with pytest.raises(ValueError, match="duplicate"):
        lm.check_plans([roof, roof], road, gates, [])
    with pytest.raises(ValueError, match="canopy"):
        lm.check_plans([roof], road, gates, [sh.box(-0.1, -20, 0.1, 0)])
    with pytest.raises(ValueError, match="park clearance"):
        lm.check_plans([sample(1, centre=[0.0, 42.0])], road, gates, [])


def test_no_implicit_landmarks_and_only_three_repeatable_textures(tmp_path):
    assert not lm.add_landmarks(tmp_path, tmp_path / "unrelated")["enabled"]
    assert not lm.verify_landmarks({"validation": {}}, {})["enabled"]
    assert set(lm.COLOURS) == {"clay", "slate", "siding"}
    for role in lm.COLOURS:
        t = lm.texture(role)
        assert t.dtype == np.uint8 and t.shape == (128, 128, 3)
        np.testing.assert_array_equal(t, lm.texture(role))


def record():
    key = lm.PREFIX + "N1_0001"
    path = "render/" + lm.PREFIX + "clay.dds"
    summary = {
        "enabled": True,
        "collision": False,
        "walls": "inferred",
        "side_clearance_m": 2.0,
        "strips": 1,
        "triangles": {"clay": 4},
        "buildings": 1,
        "roofs": [{"id": "N1", "eaves_xz": [[1, 6], [5, 6], [5, 9], [1, 9]]}],
    }
    template = {
        "decor": True,
        "bodies": [{"shapes": []}],
        "acr_strip": {
            "texture": path,
            "line": [[0, 0, 0], [4, 0, 0]],
            "height_m": 3,
            "repeat_m": 2,
        },
    }
    transform = {"position": [1, 7, 6], "rotation": [0, 0, 0, 1], "scale": [1, 1, 1]}
    stage = {
        "id": "stage",
        "validation": {"landmarks": summary},
        "centreline": [[0, 0, 0], [10, 0, 0]],
        "objects": {
            "templates": {key: template},
            "instances": [{"id": key, "template": key, "transform": transform}],
        },
    }
    report = {
        "stage": "stage",
        "placement": {"tx": 0, "tz": 0, "theta_deg": 0, "cx": 0, "cz": 0, "dy": 0},
        "cell": {
            "replay_cameras": {
                "count": 1,
                "cameras": [{"location": [900, 1200, 350], "at_m": 9}],
            },
            "visuals": {
                "objects": {
                    "templates": {key: "strip"},
                    "strip:" + path: f"4 triangles, {path} through a MIC",
                }
            },
        },
    }
    return stage, report, key


def test_report_checks_strips_collision_and_replay_sightlines():
    stage, report, key = record()
    assert lm.verify_landmarks(stage, report)["replay_plan_clearance_m"] == 4.0
    camera = report["cell"]["replay_cameras"]["cameras"][0]
    camera.update(location=[300, 1200, 350], at_m=3)
    with pytest.raises(ValueError, match="sightline"):
        lm.verify_landmarks(stage, report)
    stage, report, key = record()
    stage["objects"]["instances"][0]["transform"]["position"][2] += 7
    with pytest.raises(ValueError, match="Moved"):
        lm.verify_landmarks(stage, report)
    stage, report, key = record()
    stage["objects"]["templates"][key]["bodies"][0]["shapes"].append({})
    with pytest.raises(ValueError, match="collider"):
        lm.verify_landmarks(stage, report)
    stage, report, key = record()
    stage["objects"]["instances"] *= 2
    with pytest.raises(ValueError, match="duplicate"):
        lm.verify_landmarks(stage, report)
    stage, report, key = record()
    report["cell"]["visuals"]["objects"] = {"templates": {key: "strip"}}
    with pytest.raises(ValueError, match="untextured"):
        lm.verify_landmarks(stage, report)
