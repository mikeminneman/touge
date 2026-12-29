"""Registration, strip geometry and safety checks without a game or builder."""

import itertools
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest
import shapely as sh
from scipy.spatial import cKDTree

from touge import project
from touge.survey import route

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import fixtures as fx
finally:
    sys.path.pop(0)

CFG = tomllib.loads((ROOT / "routes/skyline.fixtures.toml").read_text(encoding="utf8"))
ITEMS = {item["id"]: item for item in CFG["fixture"]}
GUIDE = ROOT / "routes" / (CFG["guide"] + ".geojson")
LINE = route(GUIDE)
ORIGIN = [43072.0, -82134.0]


def test_measured_inventory_registration_and_credit():
    assert project.sha(GUIDE) == CFG["guide_sha256"]
    assert project.sha(GUIDE.with_suffix(".lanes.toml")) == CFG["lanes_sha256"]
    assert "CC BY 4.0" in CFG["credit"]
    assert set(ITEMS) == {"K4", "K5", "N3", "N5", "N6"}
    b, p = fx.register(ITEMS["K4"], ORIGIN, LINE)
    np.testing.assert_allclose(b[0], [510.49, 850.26, 3087.487], atol=1e-6)
    assert np.linalg.norm(np.diff(p[:, [0, 2]], axis=0)) == pytest.approx(
        0.904, abs=0.002
    )
    assert np.ptp(p[:, 1]) == pytest.approx(1.19)


@pytest.mark.parametrize(
    "change",
    [{"guide_m": 960.0}, {"source": " "}, {"supports": []}, {"confidence": "unknown"}],
)
def test_reject_unregistered_or_unsupported(change):
    with pytest.raises(ValueError, match="survey|registration"):
        fx.register({**ITEMS["K4"], **change}, ORIGIN, LINE)


@pytest.mark.parametrize("key", list(ITEMS))
def test_only_feet_move_when_ground_differs(key):
    item = ITEMS[key]
    b, p = fx.register(item, ORIGIN, LINE)
    ground = b[:, 1].copy()
    shifted = ground - 0.315
    raw = list(fx.parts(item, b, p, ground))
    changed = list(fx.parts(item, b, p, shifted))
    assert len(raw) == len(changed)
    for i in range(len(b)):
        assert changed[i][1][:, 1].min() < shifted[i] - 0.1
    n = 2 if item["kind"] == "mast" else len(b)
    for (_, a, d, _), (_, x, y, _) in zip(raw[n:], changed[n:], strict=True):
        np.testing.assert_array_equal(a, x)
        np.testing.assert_array_equal(d, y)
    for wrong in [ground - 1.0, np.full(len(b), np.nan)]:
        with pytest.raises(ValueError, match="ground"):
            list(fx.parts(item, b, p, wrong))


def test_panel_is_supported_and_rim_bridges_triangle_courses():
    item = ITEMS["K5"]
    b, p = fx.register(item, ORIGIN, LINE)
    shifted = b.copy()
    shifted[:, 0] += 1.0
    with pytest.raises(ValueError, match="supports"):
        list(fx.parts(item, shifted, p, b[:, 1]))
    # Inspect the silhouette projected onto the local sign plane. There
    # must be no holes between the angled border and the inset strips.
    axis = p[1] - p[0]
    axis /= np.linalg.norm(axis)

    def front(x):
        return np.column_stack([(x - p[0]) @ axis, x[:, 1] - p[0, 1]])

    tiles = []
    for _, line, d, _ in fx.plate(item["kind"], item["finish"], p):
        for a, c in itertools.pairwise(line):
            shape = sh.Polygon(front(np.array([a, c, c + d, a + d])))
            if shape.area > 1.0e-8:
                tiles.append(shape)
    expected = sh.Polygon(front(p))
    assert expected.difference(sh.union_all(tiles)).area < 1.0e-8


def test_malformed_arm_and_plate_are_rejected():
    b, p = fx.register(ITEMS["N5"], ORIGIN, LINE)
    p[0, 2] -= 0.4
    with pytest.raises(ValueError, match="mast"):
        list(fx.mast(b[0], p))
    b, p = fx.register(ITEMS["K5"], ORIGIN, LINE)
    p[-1, 0] -= 0.2
    with pytest.raises(ValueError, match="triangular"):
        list(fx.plate("inverted_triangle", "oxide", p))


def clearance(height, blocks=()):
    x = np.linspace(-4, 4, 41)
    grid = np.zeros((len(x), 3, 3))
    grid[:, :, 0] = x[:, None]
    grid[:, :, 1] = 1.0
    grid[:, :, 2] = [-1.6, 0, 1.6]
    road = sh.box(-4, -1.6, 4, 1.6)
    base = fx.tube(np.array([0, 0.9, 4.0]), np.array([0.0, height, 4.0]), 0.1)
    span = fx.tube(np.array([0.0, height, 4.0]), np.array([0.0, height, -4.0]), 0.05)
    gates = cKDTree(grid[:, 1, [0, 2]])
    return fx.clearance([base, span], road, grid, gates, blocks)


def test_overhang_spans_road_and_requires_headroom_and_clear_footprint():
    footprint, margin, head = clearance(9.0)
    assert margin > 2 and head > 7.9
    assert footprint.covers(sh.Point(0, 0))
    with pytest.raises(ValueError, match="driving envelope"):
        clearance(6.5)
    with pytest.raises(ValueError, match="overlaps"):
        clearance(9.0, [sh.box(-0.5, 3.7, 0.5, 4.1)])


def test_only_original_repeatable_materials_when_enabled(tmp_path):
    assert not fx.add_fixtures(tmp_path, tmp_path / "unconfigured")["enabled"]
    assert not fx.verify_fixtures({"validation": {}}, {})["enabled"]
    assert set(fx.COLOURS) == {"indigo", "metal", "oxide"}
    for role in fx.COLOURS:
        a = fx.texture(role)
        assert a.shape == (128, 128, 3) and a.dtype == np.uint8
        np.testing.assert_array_equal(a, fx.texture(role))


def fixture_report():
    key = fx.PREFIX + "K4_0001"
    texture = f"render/{fx.PREFIX}indigo.dds"
    record = {
        "id": "K4",
        "footprint_xz": [[1, 6], [5, 6], [5, 9], [1, 9], [1, 6]],
        "side_clearance_m": 2.5,
        "overhead_m": None,
    }
    summary = {
        "enabled": True,
        "collision": False,
        "emissive": False,
        "strips": 1,
        "triangles": {"indigo": 4},
        "items": [record],
    }
    template = {
        "source": fx.SOURCE,
        "decor": True,
        "bodies": [{"shapes": []}],
        "acr_strip": {
            "texture": texture,
            "line": [[0, 0, 0], [3, 0, 0]],
            "height_m": 1,
            "repeat_m": 1,
        },
    }
    transform = {"position": [1.5, 7, 7], "rotation": [0, 0, 0, 1], "scale": [1, 1, 1]}
    stage = {
        "id": "test",
        "validation": {"fixtures": summary},
        "centreline": [[0, 0, 0], [10, 0, 0]],
        "objects": {
            "templates": {key: template},
            "instances": [{"id": key, "template": key, "transform": transform}],
        },
    }
    summary["strip_sha256"] = fx.strip_digest(stage["objects"])
    report = {
        "stage": "test",
        "placement": {"tx": 0, "tz": 0, "theta_deg": 0, "cx": 0, "cz": 0, "dy": 0},
        "cell": {
            "replay_cameras": {
                "count": 1,
                "cameras": [{"location": [900, 1200, 350], "at_m": 9}],
            },
            "visuals": {
                "objects": {
                    "templates": {key: "strip"},
                    "strip:" + texture: f"4 triangles, {texture} through a MIC",
                }
            },
        },
    }
    return stage, report, key


def test_postbuild_enforces_clearance_collision_and_integrity():
    stage, report, key = fixture_report()
    assert fx.verify_fixtures(stage, report)["replay_plan_clearance_m"] == 4.0
    camera = report["cell"]["replay_cameras"]["cameras"][0]
    camera.update(location=[300, 1200, 350], at_m=3)
    with pytest.raises(ValueError, match="sightline"):
        fx.verify_fixtures(stage, report)
    stage, report, key = fixture_report()
    stage["objects"]["instances"][0]["transform"]["position"][1] -= 5
    with pytest.raises(ValueError, match="Stale"):
        fx.verify_fixtures(stage, report)
    stage, report, key = fixture_report()
    stage["objects"]["templates"][key]["bodies"][0]["shapes"].append({})
    with pytest.raises(ValueError, match="collider"):
        fx.verify_fixtures(stage, report)
    stage, report, key = fixture_report()
    stage["objects"]["instances"] *= 2
    with pytest.raises(ValueError, match="duplicate"):
        fx.verify_fixtures(stage, report)
    stage, report, key = fixture_report()
    report["cell"]["visuals"]["objects"] = {"templates": {key: "strip"}}
    with pytest.raises(ValueError, match="untextured"):
        fx.verify_fixtures(stage, report)
