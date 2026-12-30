"""Compare local relief along ICESat-2 passes, never adjust the Blackboards DTM."""

import json
from itertools import pairwise
from pathlib import Path

import numpy as np
import shapely as sh
from pyproj import Transformer

from touge import project, survey
from touge.dtm import open_dtm

PRODUCTS = {
    "ATL08": "Neuenschwander, A., et al. (2025). ATLAS/ICESat-2 L3A Land and Vegetation Height, Version 7. https://doi.org/10.5067/ATLAS/ATL08.007",
    "ATL03": "Neumann, T., et al. (2025). ATLAS/ICESat-2 L2A Global Geolocated Photon Data, Version 7. https://doi.org/10.5067/ATLAS/ATL03.007",
}
BASE = "https://openaltimetry.earthdatacloud.nasa.gov/data/api/icesat2/"
DATES = ["2024-07-07", "2025-04-06", "2026-01-04", "2026-04-05"]
BOXES = [
    ("2024-07-07", "-4.591", "54.108", "-4.587", "54.112"),
    ("2026-01-04", "-4.576", "54.110", "-4.572", "54.115"),
    ("2026-01-04", "-4.529", "54.123", "-4.526", "54.128"),
]
PROJECT = Transformer.from_crs(4326, 32630, always_xy=True)


def queries():
    for date in DATES:
        yield (
            f"atl08-321-{date}.json",
            (
                BASE + "atl08?minx=-4.61&miny=54.10&maxx=-4.50&maxy=54.136"
                f"&outputFormat=json&trackId=321&date={date}"
            ),
        )
    for date, w, s, e, n in BOXES:
        yield (
            f"atl03-321-{date}-{w}.json",
            (
                BASE + f"atl03?minx={w}&miny={s}&maxx={e}&maxy={n}"
                f"&trackId=321&photonConfidence=high&outputFormat=json&date={date}"
            ),
        )


def positions(rows, line):
    lat, lon, z = np.asarray(rows, dtype=float)[:, :3].T
    if not ((54.10 <= lat) & (lat <= 54.136) & (-4.61 <= lon) & (lon <= -4.50)).all():
        raise ValueError("Check latitude, longitude against the Blackboards search box")
    xy = np.column_stack(PROJECT.transform(lon, lat, errcheck=True))
    points = sh.points(xy)
    return xy, z, sh.line_locate_point(line, points), sh.distance(line, points)


def samples(xy, z, raster):
    """Preserve input order and gaps, including missing or unobserved endpoints."""
    values = np.full(len(z), np.nan)
    for i, point in enumerate(xy):
        if not np.isfinite(z[i]) or abs(z[i]) > 1e30:
            continue
        try:
            values[i] = raster.sample(point)
        except ValueError as exc:
            if not str(exc).startswith(("Outside GeoTIFF", "NoData")):
                raise
    return values


def pairs(xy, z, ground, raster):
    """Adjacent nominal 100 m centres, ordered south to north on RGT 321."""
    for i, (a, b) in enumerate(pairwise(xy)):
        step = float(np.linalg.norm(b - a))
        if not (90 <= step <= 110 and b[1] - a[1] > 0.95 * step):
            continue
        if not np.isfinite(ground[i : i + 2]).all():
            continue
        # Also reject a crossing of a masked cell between segment centres.
        try:
            raster.sample(np.linspace(a, b, 12))
        except ValueError as exc:
            if not str(exc).startswith("NoData"):
                raise
            continue
        satellite = float(z[i + 1] - z[i])
        dtm = float(ground[i + 1] - ground[i])
        yield {
            "from_index": i,
            "to_index": i + 1,
            "span_m": step,
            "atl08_change_m": satellite,
            "dtm_change_m": dtm,
            "signed_m": dtm - satellite,
            "absolute_m": abs(dtm - satellite),
        }


def stats(rows):
    if not rows:
        return {"pairs": 0}
    residuals = np.array([r["signed_m"] for r in rows])
    return {
        "pairs": len(rows),
        "median_signed_m": float(np.median(residuals)),
        "median_absolute_m": float(np.median(abs(residuals))),
        "p95_absolute_m": float(np.percentile(abs(residuals), 95)),
        "max_absolute_m": float(abs(residuals).max()),
    }


def compare(track, line, raster):
    if track.get("product") != "ATL08" or track.get("trackId") != 321:
        raise ValueError("Expected an ATL08 response for RGT 321")
    out = []
    for beam in track["series"]:
        rows = beam["lat_lon_elev_canopy"]
        if not rows:
            continue
        xy, z, s, d = positions(rows, line)
        ground = samples(xy, z, raster)
        heights = []
        for i in np.flatnonzero(np.isfinite(ground)):
            heights.append(
                {
                    "index": int(i),
                    "east_m": xy[i, 0],
                    "north_m": xy[i, 1],
                    "nearest_guide_m": s[i],
                    "offset_m": d[i],
                    "atl08_m": z[i],
                    "dtm_m": ground[i],
                }
            )
        changes = list(pairs(xy, z, ground, raster))
        for row in changes:
            row["both_within_100m"] = bool(
                max(d[row["from_index"]], d[row["to_index"]]) <= 100
            )
        out.append(
            {
                "beam": beam["beam"],
                "returned": len(rows),
                "positions": heights,
                "changes": changes,
                "summary": stats(changes),
            }
        )
    return out


def photon_counts(data, line):
    """Report spatial proximity only. High signal confidence does not classify ground."""
    out = []
    for beam in data:
        for series in beam["series"]:
            if series["name"] != "High" or not series["data"]:
                continue
            _, _, s, d = positions(series["data"], line)
            k = d.argmin()
            out.append(
                {
                    "beam": beam["beam_name"],
                    "high_signal": len(d),
                    "nearest_guide_m": s[k],
                    "offset_m": d[k],
                    "within_2_5m": int(np.count_nonzero(d <= 2.5)),
                    "within_5m": int(np.count_nonzero(d <= 5)),
                    "within_10m": int(np.count_nonzero(d <= 10)),
                }
            )
    return out


def main():
    directory = Path("data/raw/manx-sources/icesat2")
    raw = Path("data/raw/blackboards")
    dest = Path("data/processed/blackboards")
    profile = dest / "demo/geotiff.json"
    guide = json.loads(profile.read_bytes())
    ground = raw / "ground.tif"
    if (
        guide.get("crs") != "EPSG:32630"
        or guide.get("direction") != "forward"
        or guide.get("project") != "blackboards"
    ):
        raise ValueError("Expected the forward Blackboards profile in EPSG:32630")
    for file in (ground, raw / "route.geojson"):
        if guide["inputs_sha256"].get(file.name) != project.sha(file):
            raise ValueError("Regenerate the profile for the current route and DTM")
    line = sh.LineString(np.asarray(guide["samples"])[:, 1:3])
    report = {
        "project": "blackboards",
        "crs": guide["crs"],
        "vertical": guide["vertical"],
        "profile_sha256": project.sha(profile),
        "inputs_sha256": guide["inputs_sha256"],
        "credits": guide["credits"]
        + list(PRODUCTS.values())
        + [
            "NASA National Snow and Ice Data Center Distributed Active Archive Center via OpenAltimetry. Blackboards subsets accessed 2026-12-29."
        ],
        "method": "DTM change minus ATL08 change in metres at adjacent south-to-north positions on one beam and pass, 90–110 m spacing. No elevation adjustment. Off-road observations compare terrain relief only.",
        "caveats": [
            "OpenAltimetry supplies latitude, longitude, elevation and canopy. Use elevation only. Treat elevations as WGS84 ellipsoidal. The response omits exact field, processing version, vertical metadata and full quality flags.",
            "Pass labels are API query dates. The July 2024 request is a day earlier than the nearby V007 granule. Do not infer exact acquisition times from these labels.",
            "Relative differences limit constant datum effects. Local geoid slope, vegetation and footprint differences remain. No road registration or driving-surface validation.",
            "ATL03 high-confidence photons count signal observations only. Their positions are approximate and can include canopy or buildings.",
        ],
        "sources": [],
    }
    beams = []
    with open_dtm(ground) as raster:
        if raster.info["crs"] != guide["crs"]:
            raise ValueError("DTM CRS mismatch")
        for name, url in queries():
            path = directory / name
            data = json.loads(path.read_bytes())
            entry = {"file": name, "url": url, "sha256": project.sha(path)}
            if name.startswith("atl08"):
                entry["beams"] = compare(data, line, raster)
                beams.extend(entry["beams"])
            else:
                entry["photons"] = photon_counts(data, line)
            report["sources"].append(entry)
    changes = [r for beam in beams for r in beam["changes"]]
    offsets = [r["offset_m"] for beam in beams for r in beam["positions"]]
    if not changes:
        raise ValueError("No comparable ATL08 pairs inside this DTM")
    photons = [r for entry in report["sources"] for r in entry.get("photons", [])]
    report["summary"] = {
        "returned": sum(b["returned"] for b in beams),
        "usable_centres": len(offsets),
        "nearest_m": min(offsets),
        "within_100m": sum(float(d) <= 100 for d in offsets),
        "all": stats(changes),
        "both_within_100m": stats([r for r in changes if r["both_within_100m"]]),
        "atl03": {
            k: sum(r[k] for r in photons)
            for k in ("high_signal", "within_2_5m", "within_5m", "within_10m")
        },
    }
    survey.write_json(dest / "altimetry.json", report)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
