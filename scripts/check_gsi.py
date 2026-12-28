"""Compare an OSM toll route against GSI experimental road centreline tiles."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import requests
import shapely as sh
from pyproj import Transformer
from shapely.geometry import shape

URL = "https://cyberjapandata.gsi.go.jp/xyz/experimental_rdcl/16/{}/{}.geojson"


def tile(lon, lat):
    x = math.floor((lon + 180) / 360 * 65536)
    y = math.floor((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * 32768)
    return x, y


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", type=Path, default=Path("routes/hakone.geojson"))
    parser.add_argument("--crs", type=int, default=6676)
    args = parser.parse_args()
    transform = Transformer.from_crs(4326, args.crs, always_xy=True).transform
    route = shape(json.loads(args.route.read_bytes())["geometry"])
    line = sh.transform(route, transform, interleaved=False)
    # Check tile boundaries as well as OSM vertices.
    tiles = {
        tile(lon + dx, lat + dy)
        for lon, lat in route.segmentize(0.0001).coords
        for dx in [-0.0003, 0.0003]
        for dy in [-0.0003, 0.0003]
    }
    if len(tiles) > 80:
        raise ValueError("Split the route before fetching over 80 GSI tiles.")
    roads = []
    with requests.Session() as client:
        for x, y in sorted(tiles):
            cache = Path("data/raw/gsi/rdcl") / f"{x}-{y}.geojson"
            if not cache.is_file():
                r = client.get(URL.format(x, y), timeout=20)
                r.raise_for_status()
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.write_bytes(r.content)
            for ft in json.loads(cache.read_bytes())["features"]:
                if ft["properties"].get("tollSect") == "有料":
                    roads.append(
                        sh.transform(
                            shape(ft["geometry"]), transform, interleaved=False
                        )
                    )
    if not roads:
        raise ValueError("No toll centreline found in GSI tiles")
    stations = np.arange(0, line.length, 1.0)
    samples = sh.line_interpolate_point(line, stations)
    distances = sh.distance(samples, sh.MultiLineString(roads))
    print(f"{len(tiles)} GSI tiles / {len(roads)} toll lines / {len(samples)} samples")
    print(
        "Median, p95, maximum separation in metres",
        np.percentile(distances, [50, 95, 100]),
    )
    print("Worst at projected station in metres", stations[distances.argmax()])


if __name__ == "__main__":
    main()
