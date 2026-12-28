"""Private IR style selection and package reports, using synthetic fixtures."""

from copy import deepcopy

import pytest

from touge.asphalt import STYLE, apply_asphalt, verify_asphalt


@pytest.fixture
def builder(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/visuals.toml").write_text(
        r"""
[textured.tarmac_alsace_dark]
road = "/fixture/MI_SaverneAsphalt2"
road_edge = "/fixture/MI_SaverneAsphalt2SideFirstChildInner"
road_uv0_across_m = 2.3
road_uv0_along_m = 3.9
road_uv1_along_m = 7.9
[checks]
advisory = ["\d+"]
""",
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture
def stage():
    return {
        "surface_segments": [
            {"from": a, "to": b, "surface": "TarmacSmooth", "code": "TSD+"}
            for a, b in [(0, 25), (25, 50)]
        ],
        "surfaces": [
            {"code": "TSD+", "acr_physical_material": "PM_SurfaceTarmacSmooth"},
            {"code": "GRS+", "acr_physical_material": "PM_SurfaceGrass"},
        ],
        "collision": {"file": "collision.glb"},
    }


def test_only_road_appearance_changes(stage, builder):
    before = deepcopy(stage)
    assert apply_asphalt(stage, builder)["segments"] == 2
    assert apply_asphalt(stage, builder)["style"] == "tarmac_alsace_dark"
    for segment in stage["surface_segments"]:
        assert segment.pop("style") == "tarmac_alsace_dark"
    assert stage == before


@pytest.mark.parametrize("change", [{"code": "GRS+"}, {"style": "custom"}])
def test_refuse_unexpected_road_without_partial_change(stage, builder, change):
    stage["surface_segments"][-1].update(change)
    before = deepcopy(stage)
    with pytest.raises(ValueError):
        apply_asphalt(stage, builder)
    assert stage == before


@pytest.mark.parametrize("old", ["tarmac_alsace_dark", "MI_SaverneAsphalt2", "7.9"])
def test_changed_builder_config_rejected(stage, builder, old):
    cfg = builder / "config/visuals.toml"
    cfg.write_text(cfg.read_text().replace(old, "0"), encoding="utf-8")
    with pytest.raises(ValueError):
        apply_asphalt(stage, builder)
    assert "style" not in stage["surface_segments"][0]


def test_report_checks_actual_style_strip_and_scale():
    edge = "MI_SaverneAsphalt2SideFirstChildInner"
    strip = {
        "name": f"road:edge_{STYLE}",
        "material": f"/fixture/{edge}",
        "triangles": 8,
    }
    uv = {"road_vertices": 100, "uv0_within_tolerance": 0.96}
    visuals = {
        "materials": ["MI_SaverneAsphalt2", edge],
        "textured": uv,
        "road_edges": {"strips": [strip], "edge_without_strip_m": 2},
    }
    options = {"visuals_style": STYLE, "visuals_textured": True}
    report = {"options": options, "cell": {"visuals": visuals}}
    assert verify_asphalt(report)["edge_without_strip_m"] == 2
    for part, key, bad in [
        (options, "visuals_style", "tarmac"),
        (options, "visuals_textured", False),
        (visuals, "materials", [edge]),
        (strip, "triangles", 0),
        (strip, "material", "/fixture/other"),
        (uv, "uv0_within_tolerance", 0.94),
    ]:
        good, part[key] = part[key], bad
        with pytest.raises(ValueError):
            verify_asphalt(report)
        part[key] = good
