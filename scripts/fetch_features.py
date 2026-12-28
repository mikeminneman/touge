"""Fetch a small, attributed OSM scene inventory along a LineString."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import requests
import shapely as shp
from pyproj import Transformer
from shapely.geometry import mapping, shape

KEYS = (
    "highway|natural|landuse|building|amenity|barrier|tourism|man_made|historic|leisure|"
    "power|utility|waterway|traffic_sign|road_marking|tower:type|mountain_pass|crossing|"
    "bridge|tunnel|embankment|cutting|street_lamp|railway|surface|parking"
)
ENDPOINT = "https://overpass-api.de/api/interpreter"
CREDIT = "© OpenStreetMap contributors"
LICENSE = "https://opendatacommons.org/licenses/odbl/1-0/"


def overpass_query(line, radius):
    # Include a small margin for crossing features. Overpass selects node hits
    # inside the box, so a polygon entirely surrounding the box can still be missed.
    west, south, east, north = line.bounds
    pad = max(
        0.002,
        (radius + 50) / (110000 * math.cos(math.radians(max(abs(north), abs(south))))),
    )
    if (north - south + 2 * pad) * (east - west + 2 * pad) > 0.02:
        raise ValueError(
            "Split this request into smaller road sections before querying Overpass"
        )
    bounds = [south - pad, west - pad, north + pad, east + pad]
    bbox = ",".join(f"{x:.5f}" for x in bounds)
    return f'[out:json][timeout:50];nwr[~"^({KEYS})$"~"."]({bbox});out geom;'


def download(query, refresh, endpoint):
    key = hashlib.sha256(query.encode()).hexdigest()[:16]
    cache = Path("data/raw/osm") / f"{key}.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_bytes())
    response = requests.get(
        endpoint,
        params={"data": query},
        headers={"User-Agent": "Touge-Route/0.1 (OpenStreetMap route study)"},
        timeout=65,
    )
    response.raise_for_status()
    data = response.json()
    if data.get("remark") or "elements" not in data:
        raise ValueError(data.get("remark", "Missing Overpass elements"))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(response.content)
    return data


def coords(element):
    return [(p["lon"], p["lat"]) for p in element["geometry"]]


def geometry(element):
    tags = element["tags"]
    if element["type"] == "node":
        return shp.Point(element["lon"], element["lat"])
    if element["type"] == "way":
        xy = coords(element)
        area = (
            tags.get("area") == "yes"
            or "building" in tags
            or "landuse" in tags
            or tags.get("amenity") == "parking"
            or tags.get("natural")
            in {"wood", "water", "scrub", "grassland", "bare_rock"}
        )
        if area and tags.get("area") != "no" and len(xy) >= 4 and xy[0] == xy[-1]:
            return shp.make_valid(shp.Polygon(xy))
        return shp.LineString(xy)
    if tags.get("type") == "multipolygon":
        # Build the rings together so holes survive clipping.
        parts = [coords(m) for m in element["members"] if m["type"] == "way"]
        if parts:
            return shp.build_area(shp.MultiLineString(parts))
    return None


def extract(data, line, radius, crs):
    project = Transformer.from_crs(4326, crs, always_xy=True)
    unproject = Transformer.from_crs(crs, 4326, always_xy=True)
    corridor = shp.transform(line, project.transform, interleaved=False).buffer(radius)
    features = []
    for item in data["elements"]:
        geom = geometry(item)
        if geom is None:
            continue
        local = shp.transform(geom, project.transform, interleaved=False)
        clipped = local.intersection(corridor)
        if clipped.is_empty:
            continue
        uid = f"{item['type']}/{item['id']}"
        features.append(
            {
                "type": "Feature",
                "id": uid,
                "properties": {
                    "osm_id": item["id"],
                    "osm_type": item["type"],
                    "tags": item["tags"],
                    "source": CREDIT,
                    "source_url": "https://www.openstreetmap.org/" + uid,
                    "license": LICENSE,
                    "clipped": not corridor.covers(local),
                },
                "geometry": mapping(
                    shp.transform(clipped, unproject.transform, interleaved=False)
                ),
            }
        )
    return {
        "type": "FeatureCollection",
        "source": CREDIT,
        "attribution_url": "https://www.openstreetmap.org/copyright",
        "license": LICENSE,
        "osm_base": data["osm3s"]["timestamp_osm_base"],
        "radius_m": radius,
        "features": sorted(features, key=lambda x: x["id"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", type=Path, default=Path("routes/hakone.geojson"))
    parser.add_argument(
        "--radius", type=float, default=100.0, help="Metres to each side"
    )
    parser.add_argument("--crs", type=int, default=6676, help="Local metre-based EPSG")
    parser.add_argument("--endpoint", default=ENDPOINT)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    if not 0 < args.radius <= 500:
        parser.error("Provide a radius in (0, 500] m")
    route = shape(json.loads(args.route.read_bytes())["geometry"])
    query = overpass_query(route, args.radius)
    data = download(query, args.refresh, args.endpoint)
    result = extract(data, route, args.radius, args.crs)
    out = Path("data/processed") / args.route.stem / "osm.geojson"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(out, len(result["features"]), "features")


if __name__ == "__main__":
    main()
