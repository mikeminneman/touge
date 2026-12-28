"""Offline Virtual Shizuoka point provider for ACRMapGenerator 0.13.0.

Run in the upstream environment with Touge's src/ on PYTHONPATH. See docs/ACR.md.
"""

import argparse
import json
import tomllib
import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely
from acr_map_generator.core import manifest, registry
from acr_map_generator.core.area import Area
from acr_map_generator.core.copc import Points
from acr_map_generator.core.stage import Stage, StageConfig
from acr_map_generator.process.pointcloud import BAND, fetch_pointcloud
from scipy.spatial import cKDTree
from shapely.ops import substring

from touge import survey


class CachedShizuoka:
    """Serve the downloaded LP Ground ZIPs without duplicating the raw cache."""

    info = registry.SourceInfo(
        id="jp_shizuoka_lp2019",
        kind="pointcloud",
        title="Virtual Shizuoka FY2019 LP Ground",
        country="JP",
        crs="EPSG:6676",
        coverage="Cached Zone VIII sheets only",
        licence="CC BY 4.0",
        attribution="Shizuoka Prefecture, VIRTUAL SHIZUOKA FY2019 via AIGID",
        url="https://registry.opendata.aws/virtual_shizuoka/",
        classes=(1, 2),
    )

    def __init__(self, raw=survey.RAW):
        self.catalog = {
            survey.BASE + p.relative_to(raw).as_posix(): p
            for p in sorted(Path(raw).glob("2019/LP/Ground/08/*/*/*.zip"))
        }

    def tiles(self, bbox, cache):
        codes = survey.tiles(shapely.box(*bbox))
        return [
            {"name": path.stem, "url": url}
            for url, path in self.catalog.items()
            if path.stem in codes
        ]

    def covers(self, area):
        return area.crs == self.info.crs and bool(
            self.tiles(area.projected_bbox(), None)
        )

    def state(self, area):
        return [
            f"{url} {p.stat().st_size} {p.stat().st_mtime_ns}"
            for url, p in self.catalog.items()
        ]

    def fetch(self, area, out_dir):
        raise NotImplementedError(
            "Use fetch_pointcloud(stage) to read only the road corridor"
        )

    def read_near(self, tile_url, pts, band, cache):
        path = self.catalog[tile_url]
        tree = cKDTree(pts)
        parts = []
        chunks = 0
        with (
            zipfile.ZipFile(path) as z,
            z.open(path.stem + ".las") as raw,
            laspy.open(raw) as las,
        ):
            for batch in las.chunk_iterator(250000):
                chunks += 1
                xy = np.column_stack((batch.x, batch.y))
                within = ((xy >= tree.mins - band) & (xy <= tree.maxes + band)).all(
                    axis=1
                )
                idx = np.flatnonzero(within)
                keep = idx[
                    np.isfinite(tree.query(xy[idx], distance_upper_bound=band)[0])
                ]
                if len(keep):
                    p = batch[keep]
                    last = (p.number_of_returns > 0) & (
                        p.return_number == p.number_of_returns
                    )
                    parts.append(
                        Points(
                            xy[keep, 0],
                            xy[keep, 1],
                            np.asarray(p.z),
                            np.asarray(p.intensity),
                            np.asarray(p.classification),
                            last,
                        )
                    )
        return Points.concat(parts), {
            "requests": 0,
            "bytes": 0,
            "chunks": chunks,
            "cached": chunks,
        }


def benchmark(route: Path, out: Path):
    """Exercise the real registry, Stage model, fetcher, GeoTIFF writer and manifest."""
    cfg = tomllib.loads(route.with_suffix(".toml").read_text(encoding="utf-8"))[
        "section"
    ]
    line = substring(survey.route(route), cfg["start"], cfg["start"] + cfg["length"])
    provider = registry.register(CachedShizuoka())
    area = Area(
        route.stem,
        route.stem,
        *survey.INV.transform_bounds(*line.bounds),
        provider.info.crs,
        0.5,
        {"pointcloud": provider.info.id},
        root=out,
    )
    config = StageConfig(
        schema="acrmg/stage",
        version=1,
        location={"id": route.stem, "name": route.stem, "country": "JP"},
        stage={"name": route.stem},
        route={"surface": "TarmacSmooth"},
    )
    stage = Stage(route.stem, config, area, out / "stage.toml")
    needed = set(survey.tiles(line.buffer(BAND)))
    missing = needed - {p.stem for p in provider.catalog.values()}
    if missing:
        print("Missing 20 m buffer sheets:", ", ".join(sorted(missing)))
    guide = area.data_dir / "reach.geojson"
    survey.write_json(
        guide,
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": shapely.geometry.mapping(line),
                    "properties": {},
                }
            ],
        },
    )
    manifest.record_derived(area, "reach", guide, inputs=[], osm_derived=True)
    index = fetch_pointcloud(stage)
    stats = json.loads(index.read_text(encoding="utf-8"))
    if stats["requests"] or not stats["ground_points"]:
        raise RuntimeError("Expected local ground returns with no network requests")
    print(f"{len(stats['tiles'])} GeoTIFFs written. Index at {index}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", type=Path, default=Path("routes/hakone.geojson"))
    parser.add_argument("--out", type=Path, default=Path(".work/acr/sample"))
    args = parser.parse_args()
    benchmark(args.route, args.out)
