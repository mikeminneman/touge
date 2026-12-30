"""Reproduce Blackboards inputs from Sonny's UK 20 m v2 GeoTIFF or its saved crop."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
import rasterio
from rasterio.errors import RasterioError
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from rasterio.windows import Window

# The TIFF tie point is the first pixel centre. Rasterio's transform uses corners.
FULL_SIZE = (32973, 61058)
WINDOW = Window(11529, 37523, 371, 162)
GRID = from_origin(394728.4722930412, 5999472.251608479, 20, 20)
PIXEL_SHA256 = "24443f3ac5ec68d78c90ee4447ca3bb93302931e0e69d8dcd1685ccae48c7a0d"
TAGS = {
    "CREDIT": (
        "Blackboards crop of DTM United Kingdom 20 m v2 by Sonny "
        "https://sonny.4lima.de/ (CC BY 4.0), Isle of Man Department of Infrastructure DTM 20 m"
    ),
    "VERTICAL_REFERENCE": "Unmodified source elevation, specific datum unconfirmed",
    "AREA_OR_POINT": "Point",
}


def read_window(path):
    """Read native pixels including nodata. Never resample or reproject."""
    if not path.is_file():
        raise FileNotFoundError(f"Choose an existing local GeoTIFF: {path}")
    with (
        rasterio.Env(GDAL_PAM_ENABLED="NO"),
        rasterio.open(path.resolve(), driver="GTiff", GEOREF_SOURCES="INTERNAL") as src,
    ):
        size = (src.width, src.height)
        if size == FULL_SIZE:
            window = WINDOW
        elif size == (WINDOW.width, WINDOW.height):
            window = Window(0, 0, *size)
        else:
            raise ValueError("Expected Sonny UK 20 m v2 or its exact Blackboards crop")
        if src.crs != rasterio.crs.CRS.from_epsg(32630):
            raise ValueError("Expected EPSG:32630 (WGS 84 / UTM zone 30N)")
        if src.tags().get("AREA_OR_POINT") != "Point" or not src.window_transform(
            window
        ).almost_equals(GRID, precision=1e-8):
            raise ValueError("Unexpected pixel registration on the Blackboards grid")
        if (
            src.dtypes != ("float32",)
            or src.scales != (1.0,)
            or src.offsets != (0.0,)
            or src.nodata != -32767
            or src.units[0] not in (None, "", "m")
        ):
            raise ValueError("Expected one Float32 metre band with NoData -32767")
        z = src.read(1, window=window)
        if not np.array_equal(src.read_masks(1, window=window) > 0, z != src.nodata):
            raise ValueError("Unexpected mask in the Blackboards window")
    if (
        hashlib.sha256(z.astype("<f4", copy=False).tobytes()).hexdigest()
        != PIXEL_SHA256
    ):
        raise ValueError(
            "Blackboards pixel SHA-256 mismatch. Verify the original UK 20 m v2 data."
        )
    return z


CONTOUR = Path("build/blackboards/contour/Blackboards-20m-interpolated-to-10m.tif")


def encode(z, *, contour=False):
    grid, tags = GRID, TAGS.copy()
    if contour:
        # Subdivide intervals between native point samples. A missing endpoint
        # invalidates the midpoint. Do not extrapolate past the outer centres.
        a = np.where(z == -32767, np.nan, z)
        finer = np.empty((2 * len(a) - 1, 2 * a.shape[1] - 1), dtype="float32")
        finer[::2, ::2] = a
        finer[::2, 1::2] = (a[:, :-1] + a[:, 1:]) / 2
        finer[1::2] = (finer[:-1:2] + finer[2::2]) / 2
        z = np.where(np.isfinite(finer), finer, -32767)
        grid = (
            GRID @ rasterio.Affine.translation(0.25, 0.25) @ rasterio.Affine.scale(0.5)
        )
        tags["CREDIT"] += (
            ". Bilinear interpolation to 10 m spacing. Native detail remains 20 m."
        )
    with MemoryFile() as buf:
        with buf.open(
            driver="GTiff",
            width=z.shape[1],
            height=z.shape[0],
            count=1,
            dtype="float32",
            crs="EPSG:32630",
            transform=grid,
            compress="none" if contour else "deflate",
            nodata=-32767,
        ) as dst:
            dst.write(z, 1)
            dst.set_band_unit(1, "m")
            dst.update_tags(**tags)
        return buf.read()


def prepare(path, *, contour=False):
    root = Path("data/raw/blackboards")
    source = read_window(path)
    outputs = {
        root / "ground.tif": encode(source),
        root / "route.geojson": Path("routes/blackboards.geojson").read_bytes(),
    }
    if contour:
        outputs[CONTOUR] = encode(source, contour=True)
    # Check both first. An edited guide must also prevent a partial terrain refresh.
    pending = []
    for dest, payload in outputs.items():
        if dest.is_symlink() or (dest.exists() and dest.read_bytes() != payload):
            raise FileExistsError(
                f"Conflicting existing file. Preserve or move it first: {dest}"
            )
        if not dest.exists():
            pending.append(dest)
    for dest in pending:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(outputs[dest])
    return pending


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--contour",
        action="store_true",
        help="Also write a separate 10 m compatibility grid interpolated from the 20 m DTM",
    )
    parser.add_argument(
        "path", type=Path, help="Local full UK 20 m v2 TIFF or blackboards-20m.tif"
    )
    args = parser.parse_args()
    try:
        added = prepare(args.path, contour=args.contour)
    except (OSError, ValueError, RasterioError) as exc:
        parser.error(str(exc))
    print(f"Verified the Blackboards grid and route. Wrote {len(added)} new files.")
    if args.contour:
        print(f"Contour trial only. Source detail remains 20 m. {CONTOUR}")


if __name__ == "__main__":
    main()
