"""Offline menu image and service park checks, using only synthetic inputs."""

import json

import numpy as np
import pytest
from PIL import Image

from touge import park_fit, preview


def _stage(tmp_path):
    road = np.arange(-110.0, 111.0)
    stage = {
        "name": "試験峠",
        "coordinates": {
            "origin": {"crs": "EPSG:6676", "easting": 150, "northing": 200}
        },
        "sources": {"attribution": ["Synthetic ground · Touge"]},
        "road_line": [[x, 900, 20 * np.cos(x / 26), 7] for x in road],
    }
    (tmp_path / "stage.json").write_text(json.dumps(stage))
    i, j = np.mgrid[-110.0:111.0, -110.0:111.0]
    p = np.column_stack((150 + i.ravel(), 200 + j.ravel(), 900 + i.ravel() * 0.08))
    cloud = tmp_path / "cloud.npz"
    np.savez(cloud, p=p, cls=np.full(len(p), 2), rgb=np.full_like(p, 100, dtype="u1"))
    return cloud, stage


def test_menu_preview_generates_credited_art_and_rejects_donor_fallback(tmp_path):
    cloud, stage = _stage(tmp_path)
    road = np.asarray(stage["road_line"])[:, [0, 2, 3]]
    for a, b in zip(preview._camera(road), preview._camera(road[::-1]), strict=True):
        np.testing.assert_allclose(a, b)
    result = preview.prepare(tmp_path, cloud)
    assert result == {"art.png": (1920, 1080), "tile.png": (812, 1474)}
    for name in result:
        with Image.open(tmp_path / "menu" / name) as im:
            assert im.info["Copyright"] == "Synthetic ground · Touge"
            assert im.info["Description"].startswith("Touge · 試験峠.")
            assert im.getextrema()[0][1] > 240
    spec = {
        "IrDir": str(tmp_path),
        "ServicePark": "MonteCarloServicePark",
        "Location": {"TilePng": str(tmp_path / "menu" / "tile.png")},
        "Menu": {"Images": True, "ArtPng": str(tmp_path / "menu" / "art.png")},
    }
    assert preview.check_spec(tmp_path, spec)["service_park"] == spec["ServicePark"]
    for override, reason in [
        ({"ServicePark": "none"}, "relocation"),
        ({"Menu": {"Images": True}}, "ArtPng"),
        ({"Location": {}}, "TilePng"),
    ]:
        with pytest.raises(ValueError, match=reason):
            preview.check_spec(tmp_path, spec | override)


@pytest.mark.parametrize("suffix", ["", " Reverse"])
def test_location_art_title_unchanged_for_both_drives(tmp_path, suffix):
    info = preview._menu_metadata(
        {
            "id": "hakone" + suffix.strip(),
            "name": "Hakone Skyline" + suffix,
            "sources": {"attribution": ["Survey", "Route"]},
        }
    )
    path = tmp_path / "tiny.png"
    Image.new("RGB", (1, 1)).save(path, pnginfo=info)
    with Image.open(path) as im:
        assert im.info["Copyright"] == "Survey · Route"
        assert im.info["Description"] == (
            "Touge · Hakone Skyline. Survey relief, 2 m contours and highlighted road alignment."
        )


def test_menu_rejects_missing_title_or_attribution():
    with pytest.raises(ValueError, match="stage name"):
        preview._menu_metadata({"name": " "})
    with pytest.raises(ValueError, match="geographic credits"):
        preview._menu_metadata({"name": "Test Pass", "sources": {"attribution": [" "]}})


def test_preview_needs_measured_ground():
    with pytest.raises(ValueError, match="Missing ground"):
        preview._surface(
            np.zeros((10, 3)), np.zeros((10, 3)), np.ones(10), (30, 30), 10
        )


@pytest.fixture
def park_report():
    return {
        "placement": {"theta_deg": 90, "cx": 15, "cz": 21, "tx": 100, "tz": 300},
        "cell": {"visuals": {"service_park_pad": {"terrain": "20 vertices"}}},
        "baked": {"service_park_pad": "20 vertices moved to the pad"},
        "service_park": {
            "level": "/Game/Levels/MonteCarloServicePark",
            "streaming_export": "ServiceParkStreaming (LevelStreamingAlwaysLoaded), export 41",
            "host_park_hidden": {"actors": 4},
            "target_points": [
                "ServiceParkTargetPoint: (100, 190, 344) yaw 0 -> (105, 301, 320) yaw 0"
            ],
            "pad_local_m": "X -8..8, Y -4..4 (6 floor actors), floor Z 300",
            "placement": {
                "ground_over_pad_m": "310..330 (16 samples)",
                "clearance_from_road_m": 50,
                "translation_m": "105, 301, 20",
                "target_point_m": "105, 301, 320.04",
                "pad_z_m": 320,
                "yaw_deg": 90,
            },
        },
    }


def _check(report, shift=0):
    # Undoing stage and park rotations puts the pad in x=6..22, z=22..30.
    terrain = np.array([[6, 900, 22], [22, 900, 22], [22, 900, 30], [6, 900, 30]]) + [
        shift,
        0,
        0,
    ]
    return preview.check_park(
        report, "MonteCarloServicePark", terrain, np.array([[0, 1, 2], [2, 3, 0]])
    )


def test_rotated_pad_and_target_have_supported_ground(park_report):
    result = _check(park_report)
    assert result["target_ir_xz_m"] == pytest.approx((14, 26))
    assert result["estimated_pad_coverage"] == 1
    assert result["target_above_pad_m"] == 0.04
    assert _check(park_report, 4)["estimated_pad_coverage"] == 0.75
    with pytest.raises(ValueError, match="terrain"):
        _check(park_report, 90)


@pytest.mark.parametrize(
    "key,value,error",
    [
        ("host_park_hidden", {"actors": 0}, "Host park"),
        ("target_points", [], "target did not move"),
        ("streaming_export", "", "not streamed"),
    ],
)
def test_missing_relocation_is_rejected(park_report, key, value, error):
    park_report["service_park"][key] = value
    with pytest.raises(ValueError, match=error):
        _check(park_report)


def test_gate_height_fallback_is_not_evidence_of_ground(park_report):
    park_report["service_park"]["placement"]["ground_over_pad_m"] = (
        "no ground: first gate road height"
    )
    with pytest.raises(ValueError, match="No measured ground"):
        _check(park_report)


def test_survey_summaries_and_local_build_reports_agree(park_report):
    text = """==== MonteCarloServicePark
target point (0, 0, 0.04) yaw 0; floor Z 0 from 6 actors; pad X -8..8, Y -4..4
  other text
==== TestServicePark
target point (-3.2, 1.1, 2) yaw 60; floor Z -1 from 12 actors; pad X -9..12, Y -3..8
"""
    parsed = park_fit.templates(text)
    assert len(parsed) == 2
    result = park_fit.templates(json.dumps(park_report))
    position, box = result["MonteCarloServicePark"]
    expected, xz = parsed["MonteCarloServicePark"]
    np.testing.assert_allclose(position, expected)
    assert box == xz
    assert parsed["TestServicePark"][0].tolist() == [-3.2, 1.1]
    with pytest.raises(ValueError, match="summaries"):
        park_fit.templates("incomplete survey")


def test_forecast_uses_first_feasible_pad_and_reports_coverage():
    # Stage facing due south in IR. A 90 degree stage placement sends the
    # forward points towards +X, blocking the first several candidate bearings.
    stage = {
        "coordinates": {
            "origin": {"crs": "EPSG:6676", "easting": 43000, "northing": -84000}
        },
        "gates": [
            {"crossing": [0, 900, z], "left": [3, 900, z], "right": [-3, 900, z]}
            for z in (0, 10, 20, 30)
        ],
    }
    terrain = np.array(
        [[-200, 900, -200], [-200, 900, 200], [200, 900, 200], [200, 900, -200]]
    )
    faces = np.array([[0, 1, 2], [2, 3, 0]])
    result = park_fit.forecast(
        stage, 90, terrain, faces, {"test": (np.zeros(2), [-8, 8, -4, 4])}
    )[0]
    assert result["estimated_pad_coverage"] == 1
    assert result["target_supported"] and result["tiles_with_blend"]
    x, z = result["target_ir_xz_m"]
    assert np.hypot(x, z) == pytest.approx(55)
    assert z < 0
    assert result["reach_from_first_gate_with_blend_m"] > 95
    stage["coordinates"]["origin"]["crs"] = "EPSG:4326"
    with pytest.raises(ValueError, match="EPSG:6676"):
        park_fit.forecast(stage, 90, terrain, faces, {})
