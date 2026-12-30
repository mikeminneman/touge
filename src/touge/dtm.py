"""Sample a self-contained local ground GeoTIFF in easting, northing metres."""

import math
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import rasterio
from pyproj import CRS
from pyproj.exceptions import CRSError
from rasterio.enums import ColorInterp
from rasterio.errors import RasterioError
from rasterio.windows import Window


@contextmanager
def open_dtm(path):
    """Only embedded georeferencing counts. Keep the input receipt to one file."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Choose an existing local GeoTIFF file ({path.name})")
    try:
        with rasterio.Env(GDAL_PAM_ENABLED="NO"):
            src = rasterio.open(
                path.resolve(), driver="GTiff", GEOREF_SOURCES="INTERNAL"
            )
    except RasterioError as exc:
        raise ValueError(f"Cannot read the GeoTIFF {path.name}. {exc}") from exc
    with src:
        try:
            raster = DTM(src)
        except (RasterioError, CRSError, rasterio.errors.CRSError) as exc:
            raise ValueError(
                f"Check the GeoTIFF metadata in {path.name}. {exc}"
            ) from exc
        yield raster


def _horizontal_crs(src):
    if not src.crs:
        raise ValueError("GeoTIFF needs an embedded projected CRS in metres")
    crs = CRS.from_wkt(src.crs.to_wkt())
    axes = crs.axis_info
    if not (
        crs.is_projected
        and len(axes) in (2, 3)
        and {axis.direction for axis in axes[:2]} == {"east", "north"}
        and all(axis.unit_conversion_factor == 1 for axis in axes[:2])
    ):
        raise ValueError("Reproject the DTM into a projected east/north CRS in metres")
    if len(axes) == 3 and (
        axes[2].direction != "up" or axes[2].unit_conversion_factor != 1
    ):
        raise ValueError("The vertical CRS must measure elevation upwards in metres")
    code = crs.to_2d().to_epsg()
    if code is None:
        raise ValueError("Choose a projected CRS with an EPSG code for stage export")
    vertical = crs.sub_crs_list[-1].name if crs.is_compound else None
    return CRS.from_epsg(code), vertical


class DTM:
    def __init__(self, src):
        self.dataset = src
        if (
            src.count != 1
            or not src.dtypes[0].startswith(("int", "uint", "float"))
            or src.dtypes[0] in ("int8", "uint8")
            or src.colorinterp[0] not in (ColorInterp.gray, ColorInterp.undefined)
        ):
            raise ValueError(
                "Export raw single-band ground heights (e.g. Float32). "
                "RGB, palette, complex and 8-bit images are unsupported."
            )
        if any(name.lower().endswith(".msk") for name in src.files):
            raise ValueError("Embed the external .msk mask or use internal NoData")
        self.crs, vertical = _horizontal_crs(src)
        t = src.transform
        if not (np.isfinite(t).all() and t.a > 0 > t.e and t.b == t.d == 0):
            raise ValueError("Warp the DTM to a north-up, unrotated grid")
        self.scale, self.offset = src.scales[0], src.offsets[0]
        if not self.scale or not np.isfinite([self.scale, self.offset]).all():
            raise ValueError("Check the GeoTIFF elevation scale and offset")
        unit = src.units[0]
        warnings = [
            "Confirm that these are bare-ground heights. Shading and surface models can look similar."
        ]
        if unit and unit.strip().lower() not in {
            "m",
            "metre",
            "metres",
            "meter",
            "meters",
        }:
            raise ValueError(
                f"Convert heights from {unit!r} to metres before importing"
            )
        if not unit:
            warnings.append(
                "The band has no unit tag. Confirm the scaled values are metres."
            )
        nodata = src.nodata
        if nodata is not None and not math.isfinite(nodata):
            nodata = str(nodata)
        self.info = {
            "crs": self.crs.to_string(),
            "vertical_crs": vertical,
            "resolution_m": [t.a, -t.e],
            "bounds_m": list(src.bounds),
            "shape": list(src.shape),
            "dtype": src.dtypes[0],
            "nodata": nodata,
            "unit": unit,
            "scale": self.scale,
            "offset": self.offset,
            "warnings": warnings,
        }

    def read(self, window):
        """Decode valid samples into float64 metres. All missing values become NaN."""
        src = self.dataset
        try:
            values = src.read(
                1, window=window, masked=True, out_dtype="float64"
            ).filled(np.nan)
        except RasterioError as exc:
            raise ValueError(f"Cannot read elevation pixels. {exc}") from exc
        # An internal mask can take precedence over the band's NoData flag in GDAL.
        if src.nodata is not None:
            values[values == src.nodata] = np.nan
        with np.errstate(over="ignore", invalid="ignore"):
            values *= self.scale
            values += self.offset
        values[~np.isfinite(values)] = np.nan
        return values

    def sample(self, xy):
        """Bilinear height at (..., 2) projected positions, without extrapolation."""
        xy = np.asarray(xy, dtype=float)
        if xy.shape[-1:] != (2,) or not np.isfinite(xy).all():
            raise ValueError("Supply finite easting, northing pairs in metres")
        points = xy.reshape(-1, 2)
        if not len(points):
            return np.empty(xy.shape[:-1])
        t = self.dataset.transform
        uv = (points - [t.c, t.f]) / [t.a, t.e] - 0.5
        # Subtracting a large northing loses a few nanometres, even with 10 cm
        # pixels. A missing zero-weight neighbour must not invalidate a centre.
        near = np.rint(uv)
        uv = np.where(np.abs(uv - near) * [t.a, -t.e] <= 1e-8, near, uv)
        outside = (
            (uv < 0) | (uv > [self.dataset.width - 1, self.dataset.height - 1])
        ).any(axis=1)
        if outside.any():
            east, north = points[outside.argmax()]
            raise ValueError(
                f"Outside GeoTIFF pixel centres at E {east:.3f}, N {north:.3f} m. "
                "Check the route CRS and crop with a margin around the whole road."
            )

        # Group by the top left pixel of each stencil. Read at most 257 x 257
        # pixels, including the halo, even for a diagonal many kilometres long.
        col, row = np.floor(uv).astype(np.int64).T
        key = (row // 256) * ((self.dataset.width + 255) // 256) + col // 256
        order = key.argsort()
        result = np.empty(len(points))
        for idx in np.split(order, np.flatnonzero(np.diff(key[order])) + 1):
            origin = uv[idx].min(axis=0).astype(int)
            end = np.ceil(uv[idx].max(axis=0)).astype(int)
            z = self.read(Window(*origin, *(end - origin + 1)))
            local = uv[idx] - origin
            x, y = local.astype(int).T
            x1, y1 = np.ceil(local).astype(int).T
            dx, dy = local.T - [x, y]
            top = z[y, x] * (1 - dx) + z[y, x1] * dx
            bottom = z[y1, x] * (1 - dx) + z[y1, x1] * dx
            result[idx] = top * (1 - dy) + bottom * dy
        missing = ~np.isfinite(result)
        if missing.any():
            east, north = points[missing.argmax()]
            raise ValueError(
                f"NoData or invalid height near E {east:.3f}, N {north:.3f} m. "
                "Check the ground raster for holes along the road."
            )
        return result.reshape(xy.shape[:-1])
