"""Exercise the optional Float32 transfer using local synthetic ground only."""

import json

import numpy as np
import pytest
import rasterio
from PIL import Image
from rasterio.transform import from_origin

from touge.dtm_copy import float_copy


def source(path, shape=(4, 5), crs="EPSG:27700", **kwargs):
    return rasterio.open(
        path,
        "w",
        driver="GTiff",
        count=1,
        height=shape[0],
        width=shape[1],
        crs=crs,
        transform=from_origin(230000.25, 480000.75, 1.5, 2),
        **kwargs,
    )


@pytest.mark.parametrize("pixel_type", ["Area", "Point"])
def test_scaled_masked_dtm_keeps_pixel_centres_and_credits(tmp_path, pixel_type):
    path, output = tmp_path / "crop.tif", tmp_path / "out/copy.tif"
    raw = np.arange(514 * 513, dtype=np.int32).reshape(514, 513)
    raw[0, 1] = -9999
    mask = np.ones(raw.shape, bool)
    mask[513, 511] = False
    with (
        rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True),
        source(path, raw.shape, dtype="int32", nodata=-9999, compress="deflate") as src,
    ):
        src.scales, src.offsets = (0.001,), (-20.25,)
        src.set_band_unit(1, "metres")
        src.write(raw, 1)
        src.write_mask(mask)
        src.update_tags(AREA_OR_POINT=pixel_type, TIFFTAG_COPYRIGHT="Survey team")
        src.update_tags(1, credit="Field crew", STATISTICS_MINIMUM="0")
    before = path.read_bytes()
    report = float_copy(path, output)
    json.dumps(report, allow_nan=False)
    assert path.read_bytes() == before
    assert report["valid_pixels"] == raw.size - 2
    assert report["nodata_pixels"] == 2
    expected = raw * 0.001 - 20.25
    expected[(raw == -9999) | ~mask] = np.nan
    with rasterio.open(path) as src, rasterio.open(output) as dst:
        assert src.crs == dst.crs and src.transform == dst.transform
        assert dst.scales == (1,) and dst.offsets == (0,) and dst.units == ("m",)
        assert np.isnan(dst.nodata) and dst.dtypes == ("float32",)
        assert dst.tags()["AREA_OR_POINT"] == pixel_type
        assert dst.tags()["TIFFTAG_COPYRIGHT"] == "Survey team"
        assert dst.tags(1) == {"credit": "Field crew"}
        np.testing.assert_array_equal(dst.read_masks(1) != 0, np.isfinite(expected))
    # Check the ordinary TIFF reader used by the other tool as well as GDAL.
    with Image.open(output) as image:
        assert image.mode == "F" and image.tag_v2[259] == 1
        np.testing.assert_array_equal(np.asarray(image), expected.astype("f4"))


def test_copy_rejects_existing_destination_and_source(tmp_path):
    path = tmp_path / "crop.tif"
    with source(path, dtype="float32") as src:
        src.write(np.ones(src.shape, dtype="f4"), 1)
    original = path.read_bytes()
    output = tmp_path / "existing.tiff"
    output.write_bytes(b"keep")
    for target in (path, output):
        with pytest.raises(FileExistsError):
            float_copy(path, target)
    assert output.read_bytes() == b"keep" and path.read_bytes() == original


def test_float_copy_preserves_compound_vertical_reference(tmp_path):
    path, output = tmp_path / "crop.tif", tmp_path / "copy.tif"
    with source(path, crs="EPSG:7405", dtype="float64") as src:
        src.write(np.ones(src.shape), 1)
    report = float_copy(path, output)
    assert report["file"] == "copy.tif"
    assert report["crs"] == "EPSG:27700"
    assert report["vertical_crs"] == "ODN height"
    with rasterio.open(output) as result:
        assert result.crs.to_epsg() == 7405


@pytest.mark.parametrize("value,reason", [(np.nan, "No usable"), (1e60, "Float32")])
def test_bad_data_leaves_no_copy(tmp_path, value, reason):
    path, output = tmp_path / "crop.tif", tmp_path / "copy.tif"
    with source(path, dtype="float64") as src:
        src.write(np.full(src.shape, value), 1)
    with pytest.raises(ValueError, match=reason):
        float_copy(path, output)
    assert list(tmp_path.iterdir()) == [path]


def test_contour_pixel_limit_checked_before_reading(tmp_path):
    path = tmp_path / "crop.tif"
    with source(path, (8000, 8001), dtype="int16", sparse_ok=True):
        pass
    with pytest.raises(ValueError, match="64 million"):
        float_copy(path, tmp_path / "copy.tif")
