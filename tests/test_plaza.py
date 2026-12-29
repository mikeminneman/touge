"""Exercise visual plazas with no package or proprietary files."""

import importlib.util
import tomllib
from pathlib import Path

import numpy as np
import pytest

from touge import project

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("plaza", ROOT / "integrations/plaza.py")
plaza = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plaza)


def fixture():
    station = np.linspace(100, 150, 251)
    x = station - 100
    grid = np.zeros((len(x), 5, 3))
    grid[:, :, 0] = x[:, None]
    grid[:, :, 2] = np.linspace(1.5, -1.5, 5)
    grid[:, :, 1] = 850 + 0.06 * x[:, None] - 0.03 * grid[:, :, 2]
    settings = {
        "gate": [{"source": "test", "station": 128, "island": [119, 136], "length": 8}],
        "median": [{"source": "test", "start": 104, "end": 113, "side": "right"}],
    }
    return settings, station, grid


def test_curb_and_booth_orientation_and_roof_clearance():
    settings, station, grid = fixture()
    original = grid.copy()
    parts = list(plaza.geometry(settings, station, grid))
    result = plaza.check_clearance(parts, grid)
    np.testing.assert_array_equal(grid, original)
    assert result["side_clearance_m"] >= 0.29
    assert result["overhead_m"] > 5.5
    panels = [p for role, p, _, _ in parts if role == "glazing"]
    assert panels and all(p[:, 2].min() > 1.5 for p in panels)
    for role in {part[0] for part in parts}:
        sample = plaza.texture(role)
        assert sample.shape == (128, 128, 3) and sample.dtype == np.uint8
        np.testing.assert_array_equal(sample, plaza.texture(role))


@pytest.mark.parametrize("offset", [0, 5.45])
def test_strip_over_road_cannot_cross_or_clip_car(offset):
    _, _, grid = fixture()
    # Corner samples all clear the road in plan. The panel spans across it.
    p = np.array([[10, 850.6 + offset, -3], [10, 850.6 + offset, 3]])
    with pytest.raises(ValueError, match="envelope"):
        plaza.check_clearance([("steel", p, np.array([1, 0, 0]), 1)], grid)


def test_review_configuration_binds_to_exact_guide_and_lane_file():
    routes = ROOT / "routes"
    settings = tomllib.loads(
        (routes / "skyline.plazas.toml").read_text(encoding="utf8")
    )
    guide = routes / (settings["guide"] + ".geojson")
    assert settings["guide_sha256"] == project.sha(guide)
    assert settings["lanes_sha256"] == project.sha(guide.with_suffix(".lanes.toml"))
    assert len(settings["gate"]) == 2 and len(settings["median"]) == 5
    assert all(item["source"] for item in settings["median"] + settings["gate"])


def test_reject_outside_or_unregistered_gate_and_unsourced_median():
    settings, station, grid = fixture()
    with pytest.raises(ValueError, match="station grid"):
        list(plaza.geometry(settings, station[::-1], grid))
    with pytest.raises(ValueError, match="outside road"):
        list(plaza.geometry(settings, station + 100, grid))
    settings["median"][0]["source"] = " "
    with pytest.raises(ValueError, match="evidence"):
        list(plaza.geometry(settings, station, grid))


def record():
    key = plaza.PREFIX + "0001"
    file = f"render/{plaza.PREFIX}roof.dds"
    summary = {
        "collision": False,
        "enabled": True,
        "side_clearance_m": 0.24,
        "gates": 1,
        "overhead_m": 6.1,
        "strips": 1,
        "triangles": {"roof": 4},
    }
    strip = {
        "decor": True,
        "bodies": [{"shapes": []}],
        "acr_strip": {
            "texture": file,
            "line": [[0, 0, 0], [3, 0, 0]],
            "height_m": 1,
            "repeat_m": 1,
        },
    }
    stage = {
        "id": "ridge",
        "validation": {"plazas": summary},
        "objects": {
            "templates": {key: strip},
            "instances": [{"id": key, "template": key}],
        },
    }
    objects = {
        "templates": {key: "strip"},
        "strip:" + file: f"4 triangles, {file} through a MIC",
    }
    report = {"stage": "ridge", "cell": {"visuals": {"objects": objects}}}
    return stage, report, key


def test_postbuild_requires_exact_textured_geometry_without_colliders():
    assert not plaza.verify_plazas({"validation": {}}, {})["enabled"]
    stage, report, key = record()
    assert plaza.verify_plazas(stage, report)["strips"] == 1
    stage["objects"]["templates"][key]["bodies"][0]["shapes"].append({})
    with pytest.raises(ValueError, match="collider"):
        plaza.verify_plazas(stage, report)
    stage, report, key = record()
    stage["objects"]["instances"] *= 2
    with pytest.raises(ValueError, match="duplicate"):
        plaza.verify_plazas(stage, report)
    stage, report, key = record()
    stage["validation"]["plazas"]["triangles"]["roof"] = 8
    with pytest.raises(ValueError, match="triangle"):
        plaza.verify_plazas(stage, report)
    stage, report, key = record()
    report["cell"]["visuals"]["objects"] = {"templates": {key: "strip"}}
    with pytest.raises(ValueError, match="untextured"):
        plaza.verify_plazas(stage, report)
    report["cell"]["visuals"]["objects"] = {}
    with pytest.raises(ValueError, match="Lost plaza"):
        plaza.verify_plazas(stage, report)
