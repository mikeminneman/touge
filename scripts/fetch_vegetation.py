"""Get corridor vegetation from Japan MOE Biodiversity Center's 2024 map."""

import argparse
import hashlib
import json
from pathlib import Path

import requests
import shapely as sh
from pyproj import Transformer
from shapely.geometry import mapping, shape

SERVICE = "https://svr-moej.gisservice.jp/arcgis/rest/services/Hosted/veg2024bk{}/FeatureServer/0"
TERMS = "https://www.biodic.go.jp/copyright/terms_of_service.html"
CREDIT = "現存植生図2024 (環境省生物多様性センター), processed by Touge"


def vegetation(block, boundary, refresh=False):
    url = SERVICE.format(block)
    params = {
        "f": "geojson",
        "geometryType": "esriGeometryEnvelope",
        "geometry": ",".join(f"{x:.6f}" for x in boundary),
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "outSR": 4326,
        "outFields": "*",
    }
    key = hashlib.sha256(json.dumps(params).encode()).hexdigest()[:12]
    file = Path("data/raw/vegetation") / f"2024-{block}-{key}.geojson"
    if file.exists() and not refresh:
        return json.loads(file.read_bytes())["features"]
    response = requests.get(url + "/query", params=params, timeout=60)
    response.raise_for_status()
    data = response.json()
    if data.get("error") or "features" not in data:
        raise ValueError(data.get("error", "Missing MOE features"))
    if data.get("exceededTransferLimit") or data.get("properties", {}).get(
        "exceededTransferLimit"
    ):
        raise ValueError("MOE clipped the results. Use a smaller route.")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(response.content)
    return data["features"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", type=Path, default=Path("routes/hakone.geojson"))
    parser.add_argument(
        "--blocks", type=int, nargs="+", default=[5, 3], choices=range(1, 9)
    )
    parser.add_argument("--radius", type=float, default=100)
    parser.add_argument("--crs", type=int, default=6676)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    project = Transformer.from_crs(4326, args.crs, always_xy=True)
    revert = Transformer.from_crs(args.crs, 4326, always_xy=True)
    route = shape(json.loads(args.route.read_bytes())["geometry"])
    corridor = sh.transform(route, project.transform, interleaved=False).buffer(
        args.radius
    )
    if corridor.is_empty or corridor.envelope.area > 5e7:
        raise ValueError("Use a nonempty route with an envelope of at most 50 km²")
    boundary = sh.transform(
        corridor.buffer(1), revert.transform, interleaved=False
    ).bounds
    features, local = [], []
    for block in sorted(set(args.blocks)):
        for record in vegetation(block, boundary, args.refresh):
            feature = sh.transform(
                shape(record["geometry"]), project.transform, interleaved=False
            )
            clipped = sh.make_valid(feature).intersection(corridor)
            if not clipped.area:
                continue
            local.append(clipped)
            p = record["properties"]
            features.append(
                {
                    "type": "Feature",
                    "id": f"moe/{block}/{p['fid']}",
                    "properties": {
                        "fid": p["fid"],
                        "legend": p["凡例名"],
                        "code": p["凡例コード"],
                        "source_year": p["作成年度"],
                        "naturalness": p["植生自然度区分"],
                        "source": CREDIT,
                        "license": TERMS,
                        "source_url": SERVICE.format(block),
                    },
                    "geometry": mapping(
                        sh.transform(clipped, revert.transform, interleaved=False)
                    ),
                }
            )
    coverage = sh.union_all(local).area / corridor.area
    result = {
        "type": "FeatureCollection",
        "source": CREDIT,
        "license": TERMS,
        "coverage_fraction": round(coverage, 6),
        "radius_m": args.radius,
        "features": sorted(features, key=lambda x: x["id"]),
    }
    out = Path("data/processed") / args.route.stem / "vegetation.geojson"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(out, len(features), "features", f"{coverage:.2%} corridor coverage")


if __name__ == "__main__":
    main()
