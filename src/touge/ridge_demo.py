"""Small QGIS-style fixtures generated locally. No downloaded imagery or survey."""

import filecmp
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.transform import from_origin

from .survey import write_json


def example():
    config = Path("routes/ridge-demo.toml")
    if not config.is_file():
        raise FileNotFoundError("Run from the folder containing routes/ridge-demo.toml")
    raw = Path("data/raw/ridge-demo")
    raw.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=raw.parent) as workspace:
        folder = Path(workspace) / "ridge-demo"
        folder.mkdir()
        east, north = 235000, 470000
        y, x = np.mgrid[:600, :480] + 0.5
        y = 600 - y
        z = (
            115
            + 0.035 * y
            - 0.023 * x
            + 4 * np.sin(y / 60)
            + 2.8 * np.cos((x + y) / 56)
        )
        with rasterio.open(
            folder / "ground.tif",
            "w",
            driver="GTiff",
            width=480,
            height=600,
            dtype="float32",
            count=1,
            crs="EPSG:27700",
            transform=from_origin(east, north + 600, 1, 1),
            nodata=-9999,
        ) as dataset:
            dataset.set_band_unit(1, "m")
            dataset.update_tags(CREDIT="Touge synthetic test surface. No real LiDAR.")
            dataset.write(z.astype("float32"), 1)
        t = np.linspace(0, 1, 301)
        x = (
            60
            + 340 * t
            + 110 * np.sin(3 * np.pi * t) * np.sin(np.pi * t)
            + 15 * np.sin(7 * np.pi * t)
        )
        xy = np.column_stack([east + x, north + 40 + 520 * t])
        write_json(
            folder / "route.geojson",
            {
                "type": "FeatureCollection",
                "crs": {
                    "type": "name",
                    "properties": {"name": "urn:ogc:def:crs:EPSG::27700"},
                },
                "features": [
                    {
                        "type": "Feature",
                        "properties": {},
                        "geometry": {
                            "type": "LineString",
                            "coordinates": xy.round(4).tolist(),
                        },
                    }
                ],
            },
        )
        if not raw.exists():
            folder.rename(raw)
        elif not all(
            (raw / f).is_file() and filecmp.cmp(folder / f, raw / f, shallow=False)
            for f in ("ground.tif", "route.geojson")
        ):
            raise ValueError(
                f"Changed or incomplete example in {raw}. Keep your own ground.tif and route.geojson under a new project ID."
            )
    return config
