"""Offline CLI round trips from a known metre plane, without pilot files."""

import json
import shutil
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest
import rasterio
from pyproj import Transformer
from rasterio.transform import from_origin

from touge import cli, survey

PROJECT = ["--project", "hill"]
SETUP = [
    "import",
    "--provider",
    "geotiff",
    *PROJECT,
    "--width",
    "6",
    "--country",
    "im",
    "--vertical",
    "Local control A",
    "--credit",
    'Guide "A" ©',
    "--dem-credit",
    "DTM B",
]
RAW = Path("data/raw/hill")
GUIDE = RAW / "route.geojson"
DEM = RAW / "ground.tif"
CONFIG = Path("routes/hill.toml")
PREVIEW = Path("site/generated/projects/hill/geotiff.json")
STAGE = Path("build/hill/stage")
ORIGIN = np.array([235000.0, 470000.0])


def trace(xy, crs="27700"):
    line = {"type": "LineString", "coordinates": (ORIGIN + np.array(xy)).tolist()}
    survey.write_json(
        GUIDE,
        {
            "type": "FeatureCollection",
            "crs": {
                "type": "name",
                "properties": {"name": "urn:ogc:def:crs:EPSG::" + crs},
            },
            "features": [{"type": "Feature", "geometry": line, "properties": {}}],
        },
    )


@pytest.fixture
def command(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(survey, "fetch", lambda *_: pytest.fail("unexpected fetch"))
    monkeypatch.setattr(
        survey, "inventory", lambda *_: pytest.fail("unexpected survey")
    )
    monkeypatch.setattr(
        cli.subprocess, "run", lambda *_args, **_kw: pytest.fail("unexpected builder")
    )
    RAW.mkdir(parents=True)
    trace([[10, 15], [330, 15]])
    r, c = np.indices((32, 350))
    z = 70 + (c + 0.5) * 0.02 + (31.5 - r) * 0.04
    with rasterio.open(
        DEM,
        "w",
        driver="GTiff",
        count=1,
        width=350,
        height=32,
        crs="EPSG:27700",
        dtype="float32",
        nodata=-9999,
        transform=from_origin(ORIGIN[0], ORIGIN[1] + 32, 1, 1),
    ) as ds:
        ds.write(z.astype("float32"), 1)

    def run(*args, error=None):
        monkeypatch.setattr(sys, "argv", ["touge", *args])
        if error:
            with pytest.raises(SystemExit) as exit_info:
                cli.main()
            assert exit_info.value.code == 2
            assert error in capsys.readouterr().err
            return None
        cli.main()
        return json.loads(capsys.readouterr().out)

    return run


def test_round_trip(command):
    planned = command(*SETUP, "--start", "50", "--length", "220")
    assert planned == command("plan", *PROJECT)
    assert not Path("build").exists()
    assert not Path("data/processed").exists()
    assert tomllib.loads(CONFIG.read_text(encoding="utf8"))["section"]["width"] == 6
    original = CONFIG.read_bytes()
    command(*SETUP, error="unused")
    assert CONFIG.read_bytes() == original
    generated = command("generate", *PROJECT, "--site")
    assert generated["ir"]["max_shared_gap_m"] == 0
    assert generated["ir"]["open_interior_edges"] == 0
    assert generated["ir"]["total_distance_m"] == pytest.approx(220)
    assert set(generated["inputs_sha256"]) == {
        "ground.tif",
        "route.geojson",
        "hill.toml",
    }
    assert generated["export_sha256"] == command("validate", *PROJECT)["export_sha256"]
    assert generated["export_sha256"] == command("generate", *PROJECT)["export_sha256"]
    stage = json.loads((STAGE / "stage.json").read_bytes())
    assert stage["location"]["country"] == "IM"
    assert stage["sources"]["attribution"] == ['Guide "A" ©', "DTM B"]
    assert stage["coordinates"]["origin"] == {
        "crs": "EPSG:27700",
        "easting": 235060,
        "northing": 470015,
    }
    assert stage["coordinates"]["vertical_reference"] == "Local control A"
    assert "proposed" in stage["collision"]["source"].lower()
    assert "Shizuoka" not in str(stage)
    demo = json.loads(PREVIEW.read_bytes())
    assert "ground_z" not in demo and demo["smoothing"] == {}
    assert (
        PREVIEW.read_bytes()
        == Path("data/processed/hill/demo/geotiff.json").read_bytes()
    )
    assert demo["timing"] == [gate["distance"] for gate in stage["timing"]]
    assert demo["samples"][0] == pytest.approx([0, 235060, 470015, 71.8])
    assert demo["samples"][-1] == pytest.approx([220, 235280, 470015, 76.2])
    assert not Path("site/generated/width.json").exists()
    with np.load("data/processed/hill/mesh.npz") as mesh:
        grid = mesh["vertices"].reshape(221, 7, 3) + mesh["origin"]
        assert np.allclose(grid[:, :, 2], np.asarray(demo["samples"])[:, None, 3])
        assert np.allclose(grid[:, -1, 1] - grid[:, 0, 1], 6.0)
    reverse = command("export", *PROJECT, "--reverse")
    assert command("validate", *PROJECT, "--reverse") == reverse
    assert reverse["direction"] == "reverse"
    assert reverse["export_sha256"] != generated["export_sha256"]
    assert command("inspect", *PROJECT)["export_sha256"] == generated["export_sha256"]
    assert json.loads(PREVIEW.read_bytes()) == demo


@pytest.mark.parametrize(
    "filename", [GUIDE, DEM, CONFIG, STAGE / "stage.json", STAGE / "collision.glb"]
)
def test_changed_file_fails_validation_without_regenerating(command, filename):
    command(*SETUP)
    command("generate", *PROJECT)
    assert not PREVIEW.exists()
    with filename.open("ab") as file:
        file.write(b" ")
    command("validate", *PROJECT, error="changed")
    assert filename.read_bytes().endswith(b" ")


def test_project_wgs84_and_ignore_gpx_elevation(command):
    xy = ORIGIN + [[20, 15], [315, 15]]
    lon, lat = Transformer.from_crs(27700, 4326, always_xy=True).transform(*xy.T)
    coords = np.column_stack([lon, lat, [-200, -200]])
    survey.write_json(GUIDE, {"type": "LineString", "coordinates": coords.tolist()})
    result = command(*SETUP)
    assert result["guide_metres"] == pytest.approx(295, abs=0.02)
    assert result["height_range_m"] == pytest.approx([71, 76.9], abs=0.01)
    assert any("transformation" in w for w in result["warnings"])
    survey.write_json(
        GUIDE, {"type": "LineString", "coordinates": coords[:, [1, 0]].tolist()}
    )
    command("plan", *PROJECT, error="Outside")


@pytest.mark.parametrize(
    "xy,reason",
    [
        ([[10, 2], [220, 2]], "Outside"),
        ([[10, 15], [120, 15], [120, 25], [11, 25]], "folds"),
        ([[10, 5], [200, 25], [10, 25], [200, 5]], "non-crossing"),
        ([[10, 4], [108, 4]], "100"),
        ([[12, 17], [12, 17]], "non-crossing"),
    ],
)
def test_bad_alignment(command, xy, reason):
    trace(xy)
    command(*SETUP, error=reason)
    assert not CONFIG.exists()


def test_gap_only_on_road_edge_fails_before_export(command):
    with rasterio.open(DEM, "r+") as ds:
        z = ds.read(1)
        z[13, 170] = -9999
        ds.write(z, 1)
    command(*SETUP, error="NoData")
    assert not CONFIG.exists()


def configure(settings):
    text = CONFIG.read_text(encoding="utf8")
    CONFIG.write_text(
        text.replace("[section]", "[section]\n" + settings), encoding="utf8"
    )


def test_smoothed_profile_preserves_observations_and_mirrors_timing(command):
    command(*SETUP)
    trace([[10, 15], [155, 15], [170, 24], [200, 15], [330, 15]])
    with rasterio.open(DEM, "r+") as ds:
        heights = ds.read(1)
        heights[:, 101:105] += 3
        ds.write(heights, 1)
    configure("plan_sigma_m = 6\nprofile_sigma_m = 5\ntiming_m = [60, 251]")
    result = command("generate", *PROJECT, "--site")
    assert result["peak_ground_grade_percent"] > result["peak_road_grade_percent"]
    assert result["smoothing"]["max_shift_m"] > 0.1
    assert result["smoothing"]["max_delta_z_m"] > 1
    demo = json.loads(PREVIEW.read_bytes())
    assert np.array(demo["timing"])[[0, -1]] == pytest.approx([60, 251], abs=0.51)
    with np.load("data/processed/hill/mesh.npz") as mesh:
        assert mesh["guide_xy"][:, 1].max() > np.max(np.array(demo["samples"])[:, 2])
        assert np.allclose(demo["ground_z"], mesh["ground_z"])
        x, y = np.array(demo["samples"])[:, 1:3].T - ORIGIN[:, None]
        ramp = 70 + 0.02 * x + 0.04 * y
        assert np.allclose(mesh["ground_z"][x > 110], ramp[x > 110])
    reverse = command("export", *PROJECT, "--reverse")["ir"]
    assert reverse["length_m"] == pytest.approx(result["ir"]["length_m"])
    assert reverse["approach_m"] == pytest.approx(result["ir"]["runoff_m"])


def test_rounding_cannot_conceal_missing_guide_coverage(command):
    command(*SETUP)
    trace([[10, 15], [145, 15], [160, 31], [175, 15], [330, 15]])
    configure("plan_sigma_m = 15")
    with rasterio.open(DEM, "r+") as ds:
        heights = ds.read(1)
        heights[:3, 158:162] = -9999
        ds.write(heights, 1)
    command("generate", *PROJECT, error="NoData")
    assert not STAGE.exists()


@pytest.mark.parametrize(
    "settings,reason",
    [
        ("plan_sigma_m = -1", "smoothing"),
        ("profile_sigma_m = nan", "smoothing"),
        ("timing_m = [25]", "pair"),
        ("timing_m = [30, 400]", "inside"),
        ("timing_m = [45, 15]", "inside"),
        ("timing_m = [5, 200]", "15 m"),
        ("timing_m = [40, 62]", "50 timed"),
    ],
)
def test_reject_invalid_proposals_before_export(command, settings, reason):
    command(*SETUP)
    configure(settings)
    command("plan", *PROJECT, error=reason)
    assert not STAGE.exists()


def test_wrong_grid_and_multiple_features(command):
    trace([[20, 5], [210, 5]], "32630")
    command(*SETUP, error="DTM CRS")
    doc = json.loads(GUIDE.read_bytes())
    doc["features"] *= 2
    survey.write_json(GUIDE, doc)
    command(*SETUP, error="exactly one")


@pytest.mark.parametrize(
    "flag,value",
    [
        ("--credit", " "),
        ("--dem-credit", ""),
        ("--vertical", ""),
        ("--country", "GBR"),
        ("--width", "nan"),
        ("--start", "-1"),
        ("--length", "900"),
    ],
)
def test_required_project_metadata_and_limits(command, flag, value):
    command(*SETUP, flag, value, error=flag)
    assert not CONFIG.exists()


@pytest.mark.parametrize(
    "folder", ["build/hill", "data/processed/hill", "site/generated/projects/hill"]
)
def test_existing_outputs_reserved(command, folder):
    Path(folder).mkdir(parents=True)
    command(*SETUP, error="unused")
    assert not CONFIG.exists()


def test_provider_routing_and_unsupported_commands(command):
    command(*SETUP)
    command(
        "generate", *PROJECT, "--provider", "virtual-shizuoka", error="uses geotiff"
    )
    command(
        "generate", *PROJECT, "--route", "routes/hakone.geojson", error="not allowed"
    )
    command("generate", *PROJECT, "--length", "200", error="on import")
    for step in ("notes", "build", "scenery", "fetch"):
        command(step, *PROJECT, error="unavailable")
    assert not Path("build").exists()


def test_standalone_info_and_copy(command):
    meta = command("geotiff", "--dem", str(DEM))
    assert meta["shape"] == [32, 350]
    assert not CONFIG.exists()
    args = ["geotiff", "--dem", str(DEM), "--float32", "build/copied terrain.tif"]
    assert command(*args)["valid_pixels"] == 32 * 350
    command(*args, error="existing file")
    command("geotiff", "--example", "--dem", str(DEM), error="separately")


def test_demo_is_repeatable_and_preserves_input_edits(command):
    config = Path("routes/ridge-demo.toml")
    config.parent.mkdir()
    shutil.copyfile(Path(__file__).resolve().parents[1] / config, config)
    first = command("geotiff", "--example", "--site")
    assert first["ir"]["length_m"] == pytest.approx(628.9, abs=0.1)
    assert first == command("geotiff", "--example", "--site")
    path = Path("data/raw/ridge-demo/route.geojson")
    path.write_bytes(b"private input")
    command("geotiff", "--example", "--site", error="Changed")
    assert path.read_bytes() == b"private input"
