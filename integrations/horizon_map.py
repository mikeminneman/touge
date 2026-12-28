"""Local map of a prepared horizon. XY is projected east and north in metres."""

import base64
import hashlib
import io
import re
from pathlib import Path

import numpy as np
import shapely as sh
import trimesh
from PIL import Image

from touge import horizon

ROOT = Path(__file__).resolve().parents[1]


def _relief(bounds, origin, hashes):
    """A compact, north-up preview of the same cached Terrarium data."""
    west, south, east, north = bounds
    x, y = (west + east) / 2, (south + north) / 2
    step = max(east - west, north - south) / 180
    u, v = np.meshgrid(np.arange(480) + 0.5 - 240, 135 - np.arange(270) - 0.5)
    xy = np.column_stack([u.ravel(), v.ravel()]) * step + [x, y] + origin
    try:
        z, tiles = horizon.regional_heights(ROOT / ".work/relief", xy, fetch=False)
    except FileNotFoundError:
        return None
    if not tiles.items() <= hashes.items():
        raise ValueError("Map terrain cache differs from the prepared horizon")
    h = z.reshape(u.shape)
    dy, dx = np.gradient(h, step)
    # Oblique northwest light, subtle contours each 100 vertical metres.
    light = (0.50 + dx - dy) / np.sqrt(1 + dx**2 + dy**2)
    tone = 0.24 + 0.32 * light + 0.20 * np.clip((h - 600) / 650, 0, 1)
    tone += 0.095 * np.maximum(0, 1 - abs((h + 50) % 100 - 50) / 9)
    picture = Image.fromarray(np.clip(tone * 63, 0, 63).astype("uint8"))
    picture.putpalette(
        np.linspace([13, 28, 32], [54, 91, 80], 64).astype("uint8").ravel().tolist()
    )
    buf = io.BytesIO()
    picture.save(buf, "PNG", optimize=True)
    return {
        "width_m": 480 * step,
        "png": "data:image/png;base64,"
        + base64.b64encode(buf.getvalue()).decode("ascii"),
    }


def map_data(prepared: Path, stage: dict) -> dict:
    """Include the complete survey path, including approach and runoff."""
    key = stage["id"].removesuffix("Reverse")
    origin = stage["coordinates"]["origin"]
    if not re.fullmatch("[A-Za-z0-9_-]+", key) or origin["crs"] != "EPSG:6676":
        raise ValueError("Expected a Zone VIII project")
    stats = stage["validation"]["horizon"]
    source = ROOT / "routes" / (key + ".lake.geojson")
    vista = prepared / "render/vista.glb"
    for path, digest in ((source, "lake_sha256"), (vista, "vista_sha256")):
        if hashlib.sha256(path.read_bytes()).hexdigest() != stats[digest]:
            raise ValueError("Map source differs from the prepared horizon")
    anchor = np.array([origin["easting"], origin["northing"]])
    lake, _, fields = horizon.read_lake(source, anchor)
    # The horizon builder stores the exact LiDAR perimeter first.
    scene = trimesh.load_scene(vista, process=False)
    rim = scene.geometry["vista"].vertices[: stats["rim_vertices"]]
    survey = sh.Polygon(np.asarray(rim)[:, [0, 2]] * [1, -1])
    road = sh.LineString(np.asarray(stage["road_line"])[:, [0, 2]] * [1, -1])
    if not survey.is_valid or not survey.covers(road) or lake.distance(survey) <= 250:
        raise ValueError("Mismatched survey, road or shoreline")
    bounds = sh.total_bounds([lake, survey])

    def line(geom, tolerance):
        return sh.get_coordinates(geom.simplify(tolerance)).round(2).tolist()

    return {
        "bounds": bounds.tolist(),
        "lake": line(lake.exterior, 10),
        "lakeName": fields.get("name:en") or fields.get("name", "Lake"),
        "lakeLabel": list(lake.representative_point().coords[0]),
        "road": line(road, 2),
        "roadName": stage["name"],
        "survey": line(survey.exterior, 4),
        "relief": _relief(bounds, anchor, stats["source_tiles"]),
    }
