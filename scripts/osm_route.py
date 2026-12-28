"""Assemble a directed route from OSM ways with exact shared nodes."""

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import requests
from pyproj import Geod

OVERPASS = "https://overpass-api.de/api/interpreter"
CREDIT = "© OpenStreetMap contributors"
COPYRIGHT = "https://www.openstreetmap.org/copyright"
LICENSE = "https://opendatacommons.org/licenses/odbl/1-0/"


def fetch(ids, endpoint):
    selector = ",".join(str(abs(i)) for i in ids)
    query = f"[out:json][timeout:35];way(id:{selector});out geom;"
    response = requests.get(
        endpoint,
        params={"data": query},
        headers={"User-Agent": "Touge-Route/0.1 (OpenStreetMap route study)"},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()


def assemble(spec, data):
    if "remark" in data:
        raise ValueError(data["remark"])
    ways = {e["id"]: e for e in data["elements"] if e["type"] == "way"}
    path = []
    for signed_id in spec["ways"]:
        way = ways.get(abs(signed_id))
        if not way or not way.get("tags", {}).get("highway"):
            raise ValueError(f"Road way {abs(signed_id)} absent or changed")
        oneway = way["tags"].get("oneway")
        if (signed_id < 0 and oneway in {"yes", "true", "1"}) or (
            signed_id > 0 and oneway == "-1"
        ):
            raise ValueError(f"Wrong direction for one-way road {signed_id}")
        part = list(zip(way["nodes"], way["geometry"], strict=True))
        if signed_id < 0:
            part.reverse()
        if path:
            if path[-1] != part[0]:
                raise ValueError(f"Disconnected way {signed_id}. Check OSM for splits.")
            part = part[1:]
        path.extend(part)

    nodes = [p[0] for p in path]
    landmarks = []
    begin = 0
    for point in spec["landmarks"]:
        index = nodes.index(point["node"], begin)
        landmarks.append({**point, "index": index})
        begin = index + 1
    start = landmarks[0]["index"]
    xy = [[p["lon"], p["lat"]] for _, p in path[start:begin]]
    geod = Geod(ellps="WGS84")
    for point in landmarks:
        point["index"] -= start
        segment = xy[: point["index"] + 1]
        point["distance_m"] = round(geod.line_length(*zip(*segment)), 2)

    properties = {
        **spec,
        "landmarks": landmarks,
        "length_m": landmarks[-1]["distance_m"],
        "source": CREDIT,
        "attribution_url": COPYRIGHT,
        "license": LICENSE,
        "osm_base": data["osm3s"]["timestamp_osm_base"],
        "quality": "OSM road alignment, uncorrected for survey offsets",
    }
    return {
        "type": "Feature",
        "properties": properties,
        "geometry": {"type": "LineString", "coordinates": xy},
    }


def gpx(feature):
    properties = feature["properties"]
    root = ET.Element(
        "gpx", version="1.1", creator="Touge", xmlns="http://www.topografix.com/GPX/1/1"
    )
    metadata = ET.SubElement(root, "metadata")
    ET.SubElement(metadata, "name").text = properties["name"]
    ET.SubElement(
        metadata, "desc"
    ).text = f"{CREDIT}, ODbL 1.0. {properties['quality']}."
    copyright_ = ET.SubElement(
        metadata, "copyright", author="OpenStreetMap contributors"
    )
    ET.SubElement(copyright_, "license").text = LICENSE
    ET.SubElement(metadata, "link", href=COPYRIGHT)
    track = ET.SubElement(root, "trk")
    ET.SubElement(track, "name").text = properties["name"]
    segment = ET.SubElement(track, "trkseg")
    by_index = {p["index"]: p for p in properties["landmarks"]}
    for i, (lon, lat) in enumerate(feature["geometry"]["coordinates"]):
        point = ET.SubElement(segment, "trkpt", lat=f"{lat:.7f}", lon=f"{lon:.7f}")
        if i in by_index:
            ET.SubElement(point, "name").text = by_index[i]["name"]
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="Input <name>.osm.json")
    parser.add_argument("--endpoint", default=OVERPASS)
    parser.add_argument("--refresh", action="store_true", help="Bypass the local cache")
    parser.add_argument(
        "--output", type=Path, help="Output file stem, without extension"
    )
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    stem = args.spec.with_suffix("").with_suffix("")
    out = args.output or stem
    cache = Path(".work/route") / f"{stem.name}.overpass.json"
    remote = args.refresh or not cache.is_file()
    data = (
        fetch(spec["ways"], args.endpoint)
        if remote
        else json.loads(cache.read_text(encoding="utf-8"))
    )
    feature = assemble(spec, data)
    if remote:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".geojson").write_text(
        json.dumps(feature, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    out.with_suffix(".gpx").write_bytes(gpx(feature))
    print(out, feature["properties"]["length_m"], "metres")


if __name__ == "__main__":
    main()
