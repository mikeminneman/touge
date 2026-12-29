"""Geographic candidates, evidence, and replaceable asset choices for a road corridor."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import shapely as sh
from scipy import ndimage as ndi
from shapely.geometry import mapping, shape

from . import gutters
from .survey import FWD, INV, write_json

LIDAR = "Virtual Shizuoka FY2019 LP"
LIDAR_CREDIT = (
    "静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, processed by Touge, "
    "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/"
)
OSM = "OpenStreetMap"
OSM_CREDIT = (
    "© OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright"
)
MOE = "Japan MOE vegetation map 2024"
MOE_CREDIT = (
    "現存植生図2024 (環境省生物多様性センター), processed by Touge, "
    "https://www.biodic.go.jp/copyright/terms_of_service.html"
)


def _read(path):
    return json.loads(path.read_bytes())["features"] if path.exists() else []


def _project(geom):
    return sh.transform(geom, FWD.transform, interleaved=False)


def _geographic(geom):
    return sh.transform(geom, INV.transform, interleaved=False)


def candidate(uid, category, geom, source, confidence, attribution, **details):
    """Keep source geometry in WGS84, independent of any stage origin or game asset."""
    return {
        "type": "Feature",
        "id": uid,
        "geometry": mapping(geom),
        "properties": {
            "id": uid,
            "category": category,
            "width_m": None,
            "depth_m": None,
            "height_m": None,
            "heading_deg": None,
            "ground_z_m": None,
            "vegetation": None,
            "source": source,
            "confidence": confidence,
            "attribution": attribution,
            **details,
        },
    }


def osm_category(tags):
    for key, value, category in [
        ("barrier", "guard_rail", "guardrail"),
        ("barrier", "retaining_wall", "retaining_wall"),
        ("barrier", "gate", "gate"),
        ("barrier", "toll_booth", "toll_booth"),
        ("natural", "cliff", "rock_face"),
        ("natural", "tree", "tree"),
        ("natural", "wood", "woodland"),
        ("landuse", "forest", "woodland"),
        ("power", "pole", "utility_pole"),
        ("man_made", "utility_pole", "utility_pole"),
        ("amenity", "parking", "parking"),
        ("tourism", "viewpoint", "viewpoint"),
        ("waterway", "ditch", "drainage"),
        ("waterway", "drain", "drainage"),
        ("waterway", "canal", "waterway"),
        ("highway", "stop", "stop"),
        ("highway", "crossing", "crossing"),
    ]:
        if tags.get(key) == value:
            return category
    for key in ("building", "traffic_sign", "road_marking"):
        if tags.get(key) not in (None, "no"):
            return key
    return None


def dimensions(geom):
    """Long footprint axis and transverse size. Axis direction is ambiguous by 180°."""
    if geom.geom_type != "Polygon":
        return {}
    corners = sh.get_coordinates(sh.oriented_envelope(geom))
    edges = np.diff(corners, axis=0)
    lengths = np.linalg.norm(edges, axis=1)
    dx, dy = edges[np.argmax(lengths)]
    return {
        "width_m": round(float(lengths.min()), 2),
        "depth_m": round(float(lengths.max()), 2),
        "heading_deg": round(math.degrees(math.atan2(dx, dy)) % 180, 2) % 180,
    }


def mapped(osm, vegetation):
    for item in osm:
        p = item["properties"]
        category = osm_category(p["tags"])
        if not category:
            continue
        geom = shape(item["geometry"])
        dim = {} if p["clipped"] else dimensions(_project(geom))
        yield candidate(
            "osm/" + item["id"],
            category,
            geom,
            OSM,
            0.65,
            OSM_CREDIT,
            source_url=p["source_url"],
            clipped=p["clipped"],
            **dim,
        )
    for zone in vegetation:
        p = zone["properties"]
        yield candidate(
            zone["id"],
            "vegetation_zone",
            shape(zone["geometry"]),
            MOE,
            0.35,
            MOE_CREDIT,
            vegetation=p["legend"],
            source_year=p["source_year"],
            source_url=p["source_url"],
        )


def canopy_grid(points, classes):
    """One-metre absolute grid. Discard cells unsupported by nearby ground or canopy."""
    ground, objects = points[classes == 2], points[classes == 1]
    if not len(ground) or not len(objects):
        return None
    origin = np.floor(points[:, :2].min(0)).astype(int)
    size = np.floor(points[:, :2].max(0)).astype(int) - origin + 1
    if int(size[0]) * int(size[1]) > 3_000_000:
        raise ValueError("Split canopy detection into smaller projected tiles")
    cells = int(np.prod(size))

    def index(p):
        return np.ravel_multi_index((np.floor(p[:, :2]).astype(int) - origin).T, size)

    gi = index(ground)
    count = np.bincount(gi, minlength=cells)
    z = np.bincount(gi, weights=ground[:, 2], minlength=cells) / np.maximum(count, 1)
    distance, nearest = ndi.distance_transform_edt(
        (count == 0).reshape(size), return_indices=True
    )
    surface = z.reshape(size)[tuple(nearest)]
    oi = index(objects)
    heights = objects[:, 2] - surface.ravel()[oi]
    high = (heights >= 4) & (heights < 45)
    top = np.zeros(cells)
    np.maximum.at(top, oi[high], heights[high])
    support = np.bincount(oi[high], minlength=cells)
    valid = (distance <= 4) & (support.reshape(size) >= 3)
    observed = ((count + np.bincount(oi, minlength=cells)) >= 3).reshape(size)
    # A 3x3 median prevents a single tall return from becoming a false crown.
    canopy = ndi.median_filter(
        np.where(valid, top.reshape(size), 0.0), size=3, mode="constant"
    )
    return origin, surface, distance, canopy, observed


def canopy_candidates(grid, obstacles):
    origin, surface, distance, canopy, observed = grid
    smooth = ndi.gaussian_filter(canopy, 0.9)
    peaks = (smooth == ndi.maximum_filter(smooth, 7)) & (smooth >= 5) & (canopy >= 5)
    peaks &= observed & (distance <= 4)
    labels, n = ndi.label(peaks)
    for k, region in enumerate(ndi.find_objects(labels, max_label=n), 1):
        # Flat plateaus produce one candidate, chosen deterministically.
        indices = np.argwhere(labels[region] == k)
        i, j = indices[len(indices) // 2] + [r.start for r in region]
        x, y = origin + [i, j]
        point = sh.Point(x + 0.5, y + 0.5)
        if obstacles.intersects(point):
            continue
        window = canopy[max(0, i - 3) : i + 4, max(0, j - 3) : j + 4]
        # A local crown proxy is censored when the whole window is above threshold.
        crown = window >= 0.75 * canopy[i, j]
        diameter = (
            None
            if crown.all() or crown.shape != (7, 7)
            else round(2 * math.sqrt(int(crown.sum()) / math.pi), 2)
        )
        score = 0.40 + 0.2 * float(crown.mean()) + 0.1 * (1 - distance[i, j] / 4)
        yield candidate(
            f"lp/peak/{x}/{y}",
            "tree",
            _geographic(point),
            LIDAR,
            round(float(score), 3),
            LIDAR_CREDIT,
            width_m=diameter,
            height_m=round(float(canopy[i, j]), 2),
            ground_z_m=round(float(surface[i, j]), 2),
            method="canopy_peak",
        )
    # Remove exposed raster borders so the crop edge is not mistaken for a forest edge.
    mask = ndi.binary_closing(canopy >= 4, iterations=2)
    support = ndi.binary_erosion(
        ndi.binary_closing(observed, iterations=2), iterations=3
    )
    if mask.any() and support.any():

        def area(active):
            xx, yy = (np.argwhere(active) + origin).T
            return sh.coverage_union_all(sh.box(xx, yy, xx + 1, yy + 1))

        edge = area(mask).boundary.intersection(area(support))
        for part in sh.get_parts(sh.line_merge(edge)):
            if part.length < 12:
                continue
            line = part.simplify(1.0)
            uid = hashlib.sha256(sh.to_wkb(line, byte_order=1)).hexdigest()[:16]
            yield candidate(
                "lp/edge/" + uid,
                "forest_edge",
                _geographic(line),
                LIDAR,
                0.5,
                LIDAR_CREDIT,
                method="canopy_boundary",
            )


def procedural(vegetation, osm, excluded):
    """Low-confidence decorative suggestions outside the surveyed crop only."""
    if not vegetation or not osm:
        return
    protected = []
    for item in osm:
        tags = item["properties"]["tags"]
        if "highway" in tags or "building" in tags or tags.get("amenity") == "parking":
            protected.append(_project(shape(item["geometry"])).buffer(12))
    if not protected:
        return
    blocked = sh.union_all(protected + [excluded])
    emitted = set()
    for zone in sorted(vegetation, key=lambda f: f.get("id", "")):
        p = zone["properties"]
        if p["naturalness"] not in {"二次林", "植林地", "自然林"}:
            continue
        category = "shrub" if "低木" in p["legend"] else "tree"
        region = _project(shape(zone["geometry"]))
        x0, y0, x1, y1 = region.bounds
        for x in range(math.floor(x0 / 25) * 25, math.ceil(x1 / 25) * 25, 25):
            for y in range(math.floor(y0 / 25) * 25, math.ceil(y1 / 25) * 25, 25):
                uid = f"proposal/{x}/{y}"
                jitter = hashlib.sha256(uid.encode()).digest()
                point = sh.Point(x + 4 + jitter[0] / 15, y + 4 + jitter[1] / 15)
                if (
                    uid not in emitted
                    and region.contains(point)
                    and not blocked.intersects(point)
                ):
                    emitted.add(uid)
                    yield candidate(
                        uid,
                        category,
                        _geographic(point),
                        "Procedural",
                        0.10,
                        MOE_CREDIT + " | " + OSM_CREDIT,
                        vegetation=p["legend"],
                        source_year=p["source_year"],
                        method="decorative_only",
                    )


def detect(folder):
    osm, vegetation = (
        _read(folder / (name + ".geojson")) for name in ("osm", "vegetation")
    )
    objects = list(mapped(osm, vegetation))
    buildings = [
        _project(shape(f["geometry"]))
        for f in objects
        if f["properties"]["category"] == "building"
    ]
    excluded = sh.Polygon()
    if (folder / "cloud.npz").is_file():
        with np.load(folder / "cloud.npz") as data:
            points = data["p"]
            if len(points):
                excluded = sh.box(*points[:, :2].min(0), *points[:, :2].max(0)).buffer(
                    10
                )
                classes = data["cls"]
                grid = canopy_grid(points, classes)
                if grid:
                    objects.extend(
                        canopy_candidates(grid, sh.union_all(buildings).buffer(2))
                    )
                del grid
                for item in gutters.detect(folder, points, classes, LIDAR_CREDIT):
                    objects.append(
                        candidate(
                            item["id"],
                            geom=shape(item["geometry"]),
                            **item["properties"],
                        )
                    )
    polygons = [shape(zone["geometry"]) for zone in vegetation]
    index = sh.STRtree(polygons)
    for obj in objects:
        props = obj["properties"]
        if props["category"] == "tree":
            hits = index.query(shape(obj["geometry"]), predicate="within")
            if len(hits) == 1:
                zone = vegetation[hits[0]]
                props["vegetation"] = zone["properties"]["legend"]
                props["zone_id"] = zone["id"]
                props["zone_year"] = zone["properties"]["source_year"]
                props["attribution"] += " | " + MOE_CREDIT
    for item in _read(folder / "markings.geojson") + _read(folder / "roadside.geojson"):
        p = dict(item["properties"])
        uid = item.get("id") or p.get("id")
        if not uid:
            raise ValueError("Linear feature requires a stable id")
        p.pop("id", None)
        objects.append(candidate(str(uid), geom=shape(item["geometry"]), **p))
    suggestions = list(procedural(vegetation, osm, excluded))
    return objects, suggestions


def choose_asset(properties):
    """Logical asset family only. Leave areas and uncertain structures unassigned."""
    if properties["category"] in {"guardrail", "retaining_wall"} and properties.get(
        "asset"
    ):
        return properties["asset"]
    if properties["category"] == "tree" and "植林" in (
        properties.get("vegetation") or ""
    ):
        return "vegetation/plantation_tree"
    return {
        "tree": "vegetation/tree",
        "shrub": "vegetation/shrub",
        "guardrail": "roadside/guardrail",
        "utility_pole": "roadside/pole",
        "building": "structure/building",
        "gate": "roadside/gate",
        "toll_booth": "structure/toll_booth",
        "road_marking": "road/paint",
    }.get(properties["category"])


def resolve(feature, patch):
    if not isinstance(patch, dict):
        raise TypeError("Each override must be an object")
    allowed = {
        "category",
        "geometry",
        "asset",
        "width_m",
        "depth_m",
        "height_m",
        "heading_deg",
        "ground_z_m",
        "skip",
        "preview",
        "note",
    }
    unknown = set(patch) - allowed
    if unknown:
        raise ValueError(f"Invalid override fields {sorted(unknown)}")
    geom = shape(patch.get("geometry", feature["geometry"]))
    if (
        geom.is_empty
        or not geom.is_valid
        or not sh.box(-180, -90, 180, 90).covers(geom)
    ):
        raise ValueError(f"Invalid WGS84 geometry for {feature['id']}")
    props = {
        **feature["properties"],
        **{k: v for k, v in patch.items() if k != "geometry"},
    }
    if not isinstance(props.get("preview", False), bool):
        raise TypeError("Use a boolean for preview")
    if "category" in patch and patch["category"] != feature["properties"]["category"]:
        props.pop("asset", None)
        props["preview"] = patch.get("preview", False)
    if "geometry" in patch or "height_m" in patch:
        props.pop("heights_m", None)
    if "geometry" in patch:
        for original in (
            "stations_m",
            "margin_m",
            "outward",
            "echo_stations_m",
            "samples",
        ):
            props.pop(original, None)
    inherited = props.get("source_override", False)
    props["override"] = bool(patch) or inherited
    asset = (
        props.get("asset")
        if inherited and "category" not in patch
        else choose_asset(props)
    )
    props["asset"] = patch.get("asset", asset)
    if not isinstance(props.get("skip", False), bool):
        raise TypeError("Use a boolean for skip")
    if props["heading_deg"] is not None and not 0 <= props["heading_deg"] < 360:
        raise ValueError("Heading must be between 0 inclusive and 360 exclusive")
    for key in ("width_m", "depth_m", "height_m"):
        if props[key] is not None and not 0 < props[key] < 1e5:
            raise ValueError(f"Invalid extent {key} for {feature['id']}")
    linear = props["category"] in {"guardrail", "retaining_wall", "drainage_channel"}
    if (
        linear
        and (feature["id"].startswith("lp/roadside/") or props.get("preview"))
        and (
            geom.geom_type != "LineString"
            or not np.isfinite(sh.get_coordinates(geom, include_z=True)).all()
        )
    ):
        raise ValueError("Roadside placement requires a finite 3D polyline")
    if (
        props["category"] != "road_marking"
        and geom.geom_type != "Point"
        and not (linear and geom.geom_type == "LineString")
    ):
        props["footprint"] = mapping(geom)
        geom = geom.representative_point()
    return {**feature, "properties": props, "geometry": mapping(geom)}


def generate(folder: Path, overrides: Path):
    """Rebuild evidence and asset tables while keeping the human-authored file intact."""
    return write_collection(folder, overrides, *detect(folder))


def write_collection(folder: Path, overrides: Path, detected, proposed):
    """Store detections and resolve local edits independently of the detector."""
    folder.mkdir(parents=True, exist_ok=True)
    edits = json.loads(overrides.read_bytes()) if overrides.exists() else {}
    if not isinstance(edits, dict):
        raise TypeError("Override file must be a JSON object keyed by detection id")
    current = []
    suggestions = []
    seen = set()
    with closing(sqlite3.connect(folder / "scenery.sqlite")) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS detections (
                id TEXT PRIMARY KEY, category TEXT, geometry_wgs84 TEXT, width_m REAL,
                depth_m REAL, height_m REAL, heading_deg REAL, source TEXT,
                confidence REAL CHECK (confidence BETWEEN 0 AND 1), attribution TEXT,
                properties TEXT);
            CREATE TABLE IF NOT EXISTS placements (id TEXT PRIMARY KEY, asset TEXT, skipped INTEGER);
            CREATE TABLE IF NOT EXISTS overrides (id TEXT PRIMARY KEY, patch TEXT);
            CREATE TABLE IF NOT EXISTS video_frames (
                sequence_id TEXT, frame_ms INTEGER, utc_time TEXT, longitude REAL, latitude REAL,
                altitude_m REAL, vertical_datum TEXT, heading_deg REAL, pitch_deg REAL,
                roll_deg REAL, gps_error_m REAL, calibration_id TEXT, projection TEXT,
                rights TEXT, local_reference TEXT, PRIMARY KEY(sequence_id,frame_ms));
        """)
        db.execute("DELETE FROM detections")
        db.execute("DELETE FROM placements")
        db.execute("DELETE FROM overrides")
        db.executemany(
            "INSERT INTO overrides VALUES (?,?)",
            [(k, json.dumps(v, ensure_ascii=False)) for k, v in sorted(edits.items())],
        )
        for items, output in [(detected, current), (proposed, suggestions)]:
            for f in sorted(items, key=lambda item: item["id"]):
                uid, p = f["id"], f["properties"]
                selected = resolve(f, edits.get(uid, {}))
                seen.add(uid)
                db.execute(
                    "INSERT INTO detections VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        uid,
                        p["category"],
                        json.dumps(f["geometry"]),
                        p["width_m"],
                        p["depth_m"],
                        p["height_m"],
                        p["heading_deg"],
                        p["source"],
                        p["confidence"],
                        p["attribution"],
                        json.dumps(p, ensure_ascii=False),
                    ),
                )
                skipped = bool(selected["properties"].get("skip"))
                db.execute(
                    "INSERT INTO placements VALUES (?,?,?)",
                    (uid, selected["properties"]["asset"], skipped),
                )
                if not skipped:
                    output.append(selected)
    collection = {
        "type": "FeatureCollection",
        "features": current,
        "unmatched_overrides": sorted(set(edits) - seen),
    }
    write_json(folder / "scenery.geojson", collection)
    write_json(
        folder / "proposals.geojson",
        {"type": "FeatureCollection", "features": suggestions},
    )
    return collection
