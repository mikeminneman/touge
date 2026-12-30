"""Write a separate, uncompressed Float32 GeoTIFF for local import trials."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.windows import Window, subdivide

from .dtm import open_dtm


def _source_tags(tags):
    """Carry provenance and pixel interpretation, excluding stale raw band stats."""
    keys = {
        "AREA_OR_POINT",
        "TIFFTAG_COPYRIGHT",
        "TIFFTAG_ARTIST",
        "TIFFTAG_IMAGEDESCRIPTION",
        "ATTRIBUTION",
        "COPYRIGHT",
        "AUTHOR",
        "CREDIT",
        "CREDITS",
        "PROVIDER",
        "LICENCE",
        "LICENSE",
        "SOURCE",
        "VERTICAL_DATUM",
        "VERTICAL_REFERENCE",
    }
    return {key: value for key, value in tags.items() if key.upper() in keys}


def _write_float(raster, path):
    src = raster.dataset
    count = 0
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        dtype="float32",
        count=1,
        height=src.height,
        width=src.width,
        transform=src.transform,
        crs=src.crs,
        nodata=np.nan,
        compress="none",
        bigtiff="NO",
    ) as out:
        out.update_tags(**_source_tags(src.tags()))
        out.update_tags(1, **_source_tags(src.tags(1)))
        if raster.info["unit"]:
            out.set_band_unit(1, "m")
        for window in subdivide(Window(0, 0, src.width, src.height), 512, 512):
            heights = raster.read(window)
            if np.any(abs(heights) > np.finfo(np.float32).max):
                raise ValueError(
                    "Elevation exceeds Float32 range. Check the DTM scale and NoData."
                )
            count += np.count_nonzero(np.isfinite(heights))
            out.write(heights.astype("float32"), 1, window=window)
    if not count:
        raise ValueError("No usable ground elevations. Check NoData and the QGIS crop.")
    return int(count)


def float_copy(path: Path, destination: Path) -> dict:
    """Apply band scale/offset and encode every invalid cell as NaN without resampling."""
    if destination.suffix.lower() not in {".tif", ".tiff"}:
        raise ValueError("Choose a new .tif or .tiff for the Float32 copy")
    if any(Path(str(destination) + ext).exists() for ext in ("", ".msk", ".aux.xml")):
        raise FileExistsError(
            f"Choose a new filename. Found an existing file or sidecar for {destination}"
        )
    with open_dtm(path) as raster:
        pixels = raster.dataset.width * raster.dataset.height
        if min(raster.dataset.shape) < 2:
            raise ValueError("Choose a crop with at least two rows and two columns")
        if pixels > 64_000_000:
            raise ValueError(
                "Crop in QGIS to at most 64 million pixels for the Contour trial"
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=destination.parent) as work:
            temp = Path(work) / "copy.tif"
            try:
                count = _write_float(raster, temp)
            except rasterio.errors.RasterioError as exc:
                raise ValueError(f"Could not write the Float32 copy. {exc}") from exc
            # Publish the completed TIFF without replacing a competing writer.
            # Windows rename is exclusive and also works on removable FAT media.
            if os.name == "nt":
                temp.rename(destination)
            else:
                destination.hardlink_to(temp)
        warnings = list(raster.info["warnings"])
        if max(raster.info["resolution_m"]) > 10:
            warnings.append(
                "The tested Contour importer requires pixels no larger than 10 m."
            )
        return {
            "file": destination.name,
            "crs": raster.info["crs"],
            "vertical_crs": raster.info["vertical_crs"],
            "resolution_m": raster.info["resolution_m"],
            "dtype": "float32",
            "valid_pixels": count,
            "nodata_pixels": pixels - count,
            "warnings": warnings,
        }
