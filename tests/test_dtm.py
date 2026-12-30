"""Synthetic embedded GeoTIFFs only. Coordinates are easting, northing in metres."""

import json

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine, from_origin

from touge import dtm


def terrain(tmp_path, data=None, *, unit=None, mask=None, scale=1, offset=0, **options):
    if data is None:
        data = np.arange(20, dtype="float32").reshape(4, 5)
    path = tmp_path / "hill.tif"
    settings = {
        "driver": "GTiff",
        "height": data.shape[0],
        "width": data.shape[1],
        "dtype": data.dtype,
        "count": 1,
        "crs": "EPSG:27700",
        "transform": from_origin(1000, 2000, 2, 3),
    }
    with rasterio.open(path, "w", **(settings | options)) as dst:
        dst.write(data, 1)
        dst.scales = [scale] * dst.count
        dst.offsets = [offset] * dst.count
        if unit:
            dst.set_band_unit(1, unit)
        if mask is not None:
            dst.write_mask(mask)
    return path


def test_scaled_integer_pixel_centres_and_bilinear(tmp_path):
    path = terrain(
        tmp_path,
        np.arange(20, dtype="int16").reshape(4, 5),
        unit="m",
        scale=0.5,
        offset=-7,
    )
    with dtm.open_dtm(path) as raster:
        assert raster.crs.to_epsg() == 27700
        info = json.loads(json.dumps(raster.info, allow_nan=False))
        assert info["resolution_m"] == [2, 3]
        assert info["bounds_m"] == [1000, 1988, 1010, 2000]
        assert info["shape"] == [4, 5]
        assert (info["unit"], info["scale"], info["offset"]) == ("m", 0.5, -7)
        assert raster.sample([1001, 1998.5]) == -7
        assert raster.sample([1009, 1989.5]) == 2.5
        assert raster.sample([1001.5, 1997]) == -5.625
        assert raster.sample(np.empty((2, 0, 2))).shape == (2, 0)


def test_windows_share_samples_and_preserve_shape(tmp_path, monkeypatch):
    row, col = np.indices((600, 600))
    path = terrain(tmp_path, (row * 2 + col * 3).astype("float32"))
    with dtm.open_dtm(path) as raster:
        windows = []
        read = raster.read

        def save_window(window):
            windows.append(window)
            return read(window)

        monkeypatch.setattr(raster, "read", save_window)
        u = np.array([[599, 255.5, 256], [0, 256.25, 255.5]])
        v = np.array([[512, 255.25, 256], [0, 256.25, 255.25]])
        xy = np.stack((1001 + u * 2, 1998.5 - v * 3), axis=-1)
        np.testing.assert_allclose(raster.sample(xy), 2 * v + 3 * u)
        assert len(windows) == 3
        assert max(max(w.width, w.height) for w in windows) <= 257


def test_embedded_vertical_crs_preserved_and_horizontal_separated(tmp_path):
    with dtm.open_dtm(terrain(tmp_path, crs="EPSG:7405")) as raster:
        assert raster.crs.to_epsg() == 27700
        assert raster.info["vertical_crs"] == "ODN height"
        assert raster.dataset.crs.to_epsg() == 7405


def test_outer_centre_with_large_northing_and_small_cells(tmp_path):
    path = terrain(
        tmp_path, crs="EPSG:32630", transform=from_origin(600000, 6100000, 0.1, 0.1)
    )
    with dtm.open_dtm(path) as raster:
        assert raster.sample([600000.05, 6099999.95]) == 0
        with pytest.raises(ValueError, match="Outside GeoTIFF"):
            raster.sample([600000.05, 6099999.9501])


@pytest.mark.parametrize("bad", [-9999, np.nan, np.inf])
def test_invalid_neighbour_only_where_weighted(tmp_path, bad):
    data = np.ones((4, 5), dtype="float32")
    data[1, 1] = bad
    path = terrain(tmp_path, data, nodata=bad if np.isfinite(bad) else np.nan)
    with dtm.open_dtm(path) as raster:
        json.dumps(raster.info, allow_nan=False)
        assert any("no unit" in warning for warning in raster.info["warnings"])
        assert raster.sample([1001, 1997]) == 1
        with pytest.raises(ValueError, match="NoData.*1002.*1997"):
            raster.sample([[1001, 1997], [1002, 1997]])


def test_internal_mask_and_nodata_both_apply(tmp_path):
    mask = np.ones((4, 5), dtype="uint8") * 255
    mask[0, 1] = 0
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
        path = terrain(tmp_path, mask=mask, nodata=0)
    with dtm.open_dtm(path) as raster:
        for x in (1001, 1003):
            with pytest.raises(ValueError, match="NoData"):
                raster.sample([x, 1998.5])
        assert raster.sample([1005, 1998.5]) == 2


def test_reject_external_mask(tmp_path):
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=False):
        path = terrain(tmp_path, mask=np.zeros((4, 5), dtype="uint8"))
    with pytest.raises(ValueError, match="external .msk"), dtm.open_dtm(path):
        pass


def test_external_metadata_cannot_change_samples(tmp_path):
    path = terrain(tmp_path)
    path.with_suffix(".tif.aux.xml").write_text(
        '<PAMDataset><PAMRasterBand band="1"><NoDataValue>1</NoDataValue>'
        "<Scale>3</Scale><Offset>7</Offset><UnitType>feet</UnitType>"
        "</PAMRasterBand></PAMDataset>"
    )
    with rasterio.Env(GDAL_PAM_ENABLED="YES"), rasterio.open(path) as src:
        assert src.nodata == 1 and src.scales == (3,) and src.offsets == (7,)
    with dtm.open_dtm(path) as raster:
        assert raster.sample([1003, 1998.5]) == 1
        assert raster.info["unit"] is None
        assert raster.info["nodata"] is None


def test_colour_table_is_not_elevation(tmp_path):
    path = terrain(tmp_path, dtype="uint16")
    with rasterio.open(path, "r+") as dst:
        dst.write_colormap(1, {1: (123, 234, 234)})
    with pytest.raises(ValueError, match="palette"), dtm.open_dtm(path):
        pass


@pytest.mark.parametrize(
    "xy", [[1000.99, 1998], [1009.1, 1997], [1002, 1989], [1003, 1998.51]]
)
def test_no_clamping_or_wrapping_at_outer_half_pixel(tmp_path, xy):
    with (
        dtm.open_dtm(terrain(tmp_path)) as raster,
        pytest.raises(ValueError, match="Outside GeoTIFF"),
    ):
        raster.sample(xy)


@pytest.mark.parametrize(
    "options, message",
    [
        ({"count": 3}, "single-band"),
        ({"dtype": "uint8"}, "8-bit"),
        ({"dtype": "complex64"}, "complex"),
        ({"dtype": "complex_int16"}, "complex"),
        ({"crs": None}, "embedded"),
        ({"crs": "EPSG:4326"}, "projected"),
        ({"crs": "EPSG:2263"}, "metres"),
        ({"unit": "feet"}, "metres"),
        ({"transform": Affine(1, 0.1, 10, 0, -1, 10)}, "north-up"),
        ({"transform": Affine(1, 0, 10, 0, 1, 10)}, "north-up"),
    ],
)
def test_invalid_source(tmp_path, options, message):
    path = terrain(tmp_path, **options)
    with pytest.raises(ValueError, match=message), dtm.open_dtm(path):
        pass


def test_unreadable_geotiff(tmp_path):
    path = tmp_path / "bad.tif"
    path.write_text("invalid")
    with pytest.raises(ValueError, match="GeoTIFF"), dtm.open_dtm(path):
        pass
