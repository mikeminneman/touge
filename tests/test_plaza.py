"""Exercise visual plazas with no package or proprietary files."""

import importlib.util
import tomllib
from pathlib import Path

import numpy as np
import pytest

from touge import project

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = tomllib.loads(
    (ROOT / "routes/skyline.plazas.toml").read_text(encoding="utf8")
)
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


def test_surveyed_divider_uses_guide_coordinates_and_absolute_heights():
    item = SETTINGS["divider"][0]

    def draw(settings):
        return list(
            plaza.divider(
                settings, lambda s, ofs: np.c_[s, ofs], [700.0, 0], (0, 14000)
            )
        )

    parts = draw(item)
    assert len([1 for role, *_ in parts if role == "steel"]) == 12
    # The fifth corner closes the side loop, duplicating the first vertex.
    np.testing.assert_allclose(parts[0][1][:4, 1].mean(), (957.84 + 957.88) / 2)
    np.testing.assert_allclose(parts[-1][1][:, 0].mean(), 31.25)
    with pytest.raises(ValueError, match="Upright"):
        draw({**item, "uprights": [[725.0, 3.0, 2.0]]})
    with pytest.raises(ValueError, match="divider"):
        draw({**item, "anchors": item["anchors"][::-1]})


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


@pytest.mark.parametrize(
    "index,material,rise,panels,triangles",
    [(0, "sand", 2.4, 3, 40), (1, "mist", 0, 2, 24)],
)
def test_reviewed_canopy_closes_at_both_ends(index, material, rise, panels, triangles):
    cfg = SETTINGS["gate"][index]
    roof = cfg["canopy"]
    assert (roof["material"], roof["rise"]) == (material, rise)
    origin = np.array([125.0, 850.0, -4.0])
    along, across = np.eye(3)[[0, 2]]
    parts = list(
        plaza.canopy(
            origin, along, across, cfg["length"], roof["width"], rise, material
        )
    )
    (_, top, run, _), (_, bottom, _, _), front, back, left, right = parts
    assert len(top) == panels
    assert np.ptp(top[:, 1]) == pytest.approx(rise)
    assert np.ptp(top[:, 2]) == pytest.approx(roof["width"])
    np.testing.assert_allclose(top + front[2], bottom)
    np.testing.assert_allclose(front[1], top)
    np.testing.assert_allclose(back[1] + back[2], bottom + run)
    for face, i in [(left, 0), (right, -1)]:
        np.testing.assert_allclose(face[1] + face[2], [bottom[i], bottom[i] + run])
    assert sum(4 * (len(p) - 1) for _, p, _, _ in parts) == triangles


def test_gate_materials_and_island_tips_follow_site_evidence():
    settings, station, grid = fixture()
    for i, gate in enumerate(SETTINGS["gate"]):
        settings["gate"] = [{**gate, "station": 128, "island": [117, 139]}]
        parts = list(plaza.geometry(settings, station, grid))
        result = plaza.check_clearance(parts, grid)
        assert result["side_clearance_m"] >= 0.29
        assert result["overhead_m"] > 5.5
        assert any(role == "nose" for role, *_ in parts) == (i == 0)
    warm, cool = [plaza.texture(name).mean(axis=(0, 1)) for name in ("sand", "mist")]
    assert warm[0] > warm[2] and cool[2] > cool[0]


@pytest.mark.parametrize(
    "field,value",
    [("width", 4), ("offset", -8), ("rise", -1), ("rise", 9), ("material", "unknown")],
)
def test_reject_unsupported_or_implausible_canopy(field, value):
    settings, station, grid = fixture()
    settings["gate"][0]["canopy"] = {**SETTINGS["gate"][0]["canopy"], field: value}
    with pytest.raises(ValueError, match="canopy"):
        list(plaza.geometry(settings, station, grid))


@pytest.mark.parametrize("offset", [0, 5.45])
def test_strip_over_road_cannot_cross_or_clip_car(offset):
    _, _, grid = fixture()
    # Corner samples all clear the road in plan. The panel spans across it.
    p = np.array([[10, 850.6 + offset, -3], [10, 850.6 + offset, 3]])
    with pytest.raises(ValueError, match="envelope"):
        plaza.check_clearance([("steel", p, np.array([1, 0, 0]), 1)], grid)


def test_review_configuration_binds_to_exact_guide_and_lane_file():
    routes = ROOT / "routes"
    settings = SETTINGS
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
