"""Check cropping, registration and local edit protection without survey downloads."""

import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from scripts import prepare_blackboards as prep
finally:
    sys.path.pop(0)


ROOT = Path("data/raw/blackboards")
GROUND = ROOT / "ground.tif"
ROUTE = ROOT / "route.geojson"
GUIDE = Path("routes/blackboards.geojson")


@pytest.fixture
def pixels(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    GUIDE.parent.mkdir()
    GUIDE.write_bytes(b'{"type":"LineString","coordinates":[[0,1],[1,2]]}\n')
    # Exercise the actual crop dimensions inside a much smaller fake UK tile.
    monkeypatch.setattr(prep, "FULL_SIZE", (380, 169))
    monkeypatch.setattr(prep, "WINDOW", Window(3, 2, 371, 162))
    z = np.arange(371 * 162, dtype="<f4").reshape(162, 371) / 10
    z[0, 0] = -32767
    monkeypatch.setattr(prep, "PIXEL_SHA256", hashlib.sha256(z.tobytes()).hexdigest())
    return z


def write_source(z, *, full=False, point="Point", **overrides):
    path = Path("source.tif")
    grid = prep.GRID
    if full:
        grid = grid @ rasterio.Affine.translation(-3, -2)
        z = np.pad(z, ((2, 5), (3, 6)))
    profile = {
        "driver": "GTiff",
        "width": z.shape[1],
        "height": z.shape[0],
        "count": 1,
        "crs": "EPSG:32630",
        "transform": grid,
        "dtype": "float32",
        "nodata": -32767,
    }
    profile.update(overrides)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(z, 1)
        dst.update_tags(AREA_OR_POINT=point)
    return path


def test_interpolation_retains_original_centres_and_never_bridges_holes(pixels):
    prep.prepare(write_source(pixels))
    assert not prep.CONTOUR.exists()
    assert prep.prepare(GROUND, contour=True) == [prep.CONTOUR]
    with rasterio.open(prep.CONTOUR) as grid, rasterio.open(GROUND) as original:
        assert grid.res == (10, 10) and grid.shape == (323, 741)
        assert "Bilinear interpolation" in grid.tags()["CREDIT"]
        assert grid.tags()["AREA_OR_POINT"] == "Point"
        for row, col in [(0, 0), (161, 370)]:
            assert grid.xy(2 * row, 2 * col) == original.xy(row, col)
        z = grid.read(1)
        np.testing.assert_array_equal(z[::2, ::2], pixels)
        assert np.all(z[:2, :2] == grid.nodata)
        assert z[3, 3] == pytest.approx(pixels[1:3, 1:3].mean())
    prep.CONTOUR.write_bytes(b"edited")
    with pytest.raises(FileExistsError):
        prep.prepare(GROUND, contour=True)
    assert prep.CONTOUR.read_bytes() == b"edited"


def test_full_tile_and_crop_equivalent_and_repeatable(pixels):
    assert prep.prepare(write_source(pixels, full=True)) == [GROUND, ROUTE]
    assert ROUTE.read_bytes() == GUIDE.read_bytes()
    with rasterio.open(GROUND) as src:
        assert src.crs.to_epsg() == 32630
        assert src.transform == prep.GRID
        assert src.units == ("m",)
        assert src.nodata == -32767
        assert src.tags().items() >= prep.TAGS.items()
        np.testing.assert_array_equal(src.read(1), pixels)
    before = [file.stat().st_mtime_ns for file in (GROUND, ROUTE)]
    assert prep.prepare(write_source(pixels)) == []
    assert prep.prepare(GROUND) == []
    assert [file.stat().st_mtime_ns for file in (GROUND, ROUTE)] == before
    ROUTE.unlink()
    assert prep.prepare(GROUND) == [ROUTE]
    assert GROUND.stat().st_mtime_ns == before[0]


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"crs": "EPSG:32629"}, "EPSG:32630"),
        (
            {"transform": prep.GRID @ rasterio.Affine.translation(0.5, 0)},
            "registration",
        ),
        ({"point": "Area"}, "registration"),
        ({"nodata": -9999}, "Float32"),
        ({"dtype": "float64"}, "Float32"),
    ],
)
def test_incompatible_metadata_rejected_even_when_pixels_match(
    pixels, options, message
):
    with pytest.raises(ValueError, match=message):
        prep.prepare(write_source(pixels, **options))
    assert not ROOT.exists()


def test_wrong_window_or_edited_elevation(pixels):
    with pytest.raises(ValueError, match="exact Blackboards crop"):
        prep.prepare(write_source(pixels[:, :-1]))
    pixels[-1, -1] += 1
    with pytest.raises(ValueError, match="pixel SHA-256"):
        prep.prepare(write_source(pixels, full=True))
    assert not ROOT.exists()


@pytest.mark.parametrize("edited", [ROUTE, GROUND])
def test_conflict_blocks_all_writes(pixels, edited):
    ROOT.mkdir(parents=True)
    edited.write_bytes(b"local edits")
    with pytest.raises(FileExistsError, match=edited.name):
        prep.prepare(write_source(pixels))
    assert list(ROOT.iterdir()) == [edited]
    assert edited.read_bytes() == b"local edits"
