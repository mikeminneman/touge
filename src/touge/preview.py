"""Local menu cartography and checks for the staged ACR builder input."""

import argparse
import json
import re
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageOps, PngImagePlugin
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from scipy.spatial import cKDTree

from . import terrain_ir


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _camera(road):
    """Frame the strongest sustained bend. Use the same location art in reverse."""
    if tuple(road[0, :2]) > tuple(road[-1, :2]):
        road = road[::-1]
    stations = np.r_[0, np.cumsum(np.linalg.norm(np.diff(road[:, :2], axis=0), axis=1))]
    _require(
        stations[-1] >= 130 and np.all(np.diff(stations) > 0), "Need 130 m of road"
    )
    s = np.arange(0, stations[-1])
    xy = np.array([np.interp(s, stations, col) for col in road[:, :2].T]).T
    curve = gaussian_filter1d(xy, 6, axis=0)
    # Shortest chord over a fixed arc, avoiding either end of the source strip.
    chord = np.linalg.norm(curve[70:] - curve[:-70], axis=1)
    # Stay 20 m away from the end effects of the Gaussian window.
    i = 55 + np.argmin(chord[20:-20])
    x = xy[i + 35] - xy[i - 35]
    x /= np.linalg.norm(x)
    y = np.array([x[1], -x[0]])
    if y @ ((xy[i + 35] + xy[i - 35]) / 2 - xy[i]) < 0:
        x, y = -x, -y
    return xy[i] + 10 * y, np.array([x, y])


def _surface(points, rgb, classes, size, width):
    """Grid the classified ground, canopy and survey colours, in camera metres."""
    w, h = size
    scale = width / w
    grid = np.mgrid[0:h, 0:w].reshape(2, -1)[::-1].T
    xy = (grid + 0.5 - [w / 2, h / 2]) * scale
    _require((classes == 2).sum() >= 10, "Missing ground for the preview")

    def interpolate(p, values):
        d, ids = cKDTree(p[:, :2]).query(xy, k=4)
        weights = 1 / (d * d + 0.015)
        weights /= weights.sum(axis=1, keepdims=True)
        z = np.einsum("ij,ijk->ik", weights, values[ids])
        return z.reshape(h, w, -1), d[:, 0].reshape(h, w)

    ground = points[classes == 2]
    floor, _ = interpolate(ground, ground[:, 2:3])
    survey, distance = interpolate(points, np.column_stack((points[:, 2], rgb)))
    _require((distance < 2).mean() > 0.92, "Menu crop has too little survey coverage")
    ground = gaussian_filter(floor[..., 0], 0.65 / scale)
    canopy = gaussian_filter(np.maximum(0, survey[..., 0] - ground), 0.32 / scale)
    relief = ground + canopy
    dy, dx = np.gradient(relief, scale)
    # Grazing light on the canopy and a dark, cool shadow palette.
    light = (0.65 - 0.58 * dx - 0.48 * dy) / np.sqrt(1 + dx * dx + dy * dy)
    brightness = np.clip((survey[..., 1:].mean(axis=2) - 45) / 163, 0, 1)
    tone = np.clip(0.49 * brightness + 0.33 * light + 0.14, 0, 1)
    tone *= np.clip(1.3 - distance / 3, 0, 1)
    return tone, ground


def render(road, points, rgb, classes, *, portrait=False):
    """Draw measured relief, two-metre contours, pavement limits and a route line."""
    origin, axes = _camera(road)
    width, height, span = 1920, 1080, 98.0
    if portrait:
        width, height, span = 812, 1474, 54.0
        axes = np.array([-axes[1], axes[0]])
    pixel = span / width
    pos = (points[:, :2] - origin) @ axes.T
    keep = (np.abs(pos) < np.array([width, height]) * pixel / 2 + 4).all(axis=1)
    p = np.column_stack((pos[keep], points[keep, 2]))
    tone, ground = _surface(
        p, rgb[keep], classes[keep], (width // 3, height // 3), span
    )
    colours = np.array(
        [[6, 21, 31], [14, 47, 53], [35, 81, 74], [115, 137, 91], [232, 200, 112]]
    )
    rgb8 = np.stack(
        [np.interp(tone, np.linspace(0, 1, len(colours)), v) for v in colours.T], axis=2
    )
    # Interpolate the scalar elevation before drawing contours to keep lines thin.
    y, x = np.mgrid[:height, :width]
    z = map_coordinates(
        ground,
        [
            (y + 0.5) * len(ground) / height - 0.5,
            (x + 0.5) * ground.shape[1] / width - 0.5,
        ],
        mode="nearest",
    )
    delta = np.abs((z + 1) % 2 - 1)
    gradient = np.hypot(*np.gradient(z))
    alpha = np.clip(1.2 - delta / np.maximum(1e-5, gradient), 0, 1)[..., None] * 0.31
    image = Image.fromarray(rgb8.astype("u1")).resize(
        (width, height), Image.Resampling.BICUBIC
    )
    out = np.asarray(image) * (1 - alpha) + np.array([228, 229, 171]) * alpha
    image = Image.fromarray(out.astype("u1"))
    # Centre the route symbol on the IR road midpoint. It illustrates
    # the reconstructed road and makes no claim about stripe position.
    plan = (road[:, :2] - origin) @ axes.T / pixel + [width / 2, height / 2]
    normal = np.gradient(plan, axis=0)[:, ::-1] * [-1, 1]
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    half = normal * road[:, 2:3] / (2 * pixel)
    layer = Image.new("RGBA", (2 * width, 2 * height))
    draw = ImageDraw.Draw(layer)

    def stroke(radius, colour):
        polygon = np.vstack((plan + radius, (plan - radius)[::-1]))
        draw.polygon(list(map(tuple, 2 * polygon)), fill=colour)

    stroke(half, (227, 222, 178))
    stroke(half - normal * 0.16 / pixel, (23, 39, 44))
    stroke(normal * 0.47 / pixel, (255, 116, 60))
    layer = layer.resize((width, height), Image.Resampling.LANCZOS)
    image.paste(layer, (0, 0), layer)
    return image


def _menu_metadata(stage):
    title = stage.get("name")
    _require(isinstance(title, str) and title.strip(), "Missing stage name")
    # The CLI labels reverse drives separately. They share their location artwork.
    if stage.get("id", "").endswith("Reverse"):
        title = title.removesuffix(" Reverse")
    credits = stage.get("sources", {}).get("attribution")
    _require(
        isinstance(credits, list)
        and credits
        and all(isinstance(c, str) and c.strip() for c in credits),
        "Missing geographic credits",
    )
    info = PngImagePlugin.PngInfo()
    info.add_itxt("Copyright", " · ".join(credits))
    info.add_itxt(
        "Description",
        f"Touge · {title}. Survey relief, 2 m contours and highlighted road alignment.",
    )
    return info


def _photo_menu(target, stage, photo):
    """Encode the selected location photograph in the two native menu aspect ratios."""
    path, item = photo
    credit = " · ".join(
        item[key] for key in ("title", "creator", "source", "license", "terms")
    )
    credit += " · Cropped and resized for Touge"
    stage["sources"]["attribution"].append(credit)
    stage.setdefault("validation", {})["menu_photo"] = {
        "sha256": item["sha256"],
        "credit": credit,
    }
    info = PngImagePlugin.PngInfo()
    info.add_itxt("Copyright", credit)
    info.add_itxt("Description", item["title"])
    sizes = {"art.png": (1920, 1080), "tile.png": (812, 1474)}
    folder = target / "menu"
    folder.mkdir(exist_ok=True)
    with Image.open(path) as raw:
        source = ImageOps.exif_transpose(raw).convert("RGB")
        for name, size in sizes.items():
            image = ImageOps.fit(
                source, size, Image.Resampling.LANCZOS, centering=(0.72, 0.92)
            )
            image.save(folder / name, pnginfo=info, exif=b"")
    (target / "stage.json").write_text(
        json.dumps(stage, ensure_ascii=False, allow_nan=False, indent=2),
        encoding="utf8",
    )
    return sizes


def prepare(target: Path, cloud: Path, photo=None):
    """Create both images under the prepared IR so gen-ir-spec discovers them."""
    stage = json.loads((target / "stage.json").read_bytes())
    source = stage["coordinates"]["origin"]
    _require(source["crs"] == "EPSG:6676", "Expected EPSG:6676 survey coordinates")
    info = _menu_metadata(stage)
    if photo:
        return _photo_menu(target, stage, photo)
    origin = [source["easting"], source["northing"]]
    line = np.asarray(stage["road_line"], dtype=float)
    road = line[:, [0, 2, 3]].copy()
    road[:, 1] *= -1
    with np.load(cloud) as data:
        p = data["p"]
        p[:, :2] -= origin
        focus, _ = _camera(road)
        keep = (np.abs(p[:, :2] - focus) < 82).all(axis=1)
        p, rgb, classes = p[keep], data["rgb"][keep], data["cls"][keep]
    folder = target / "menu"
    folder.mkdir(exist_ok=True)
    results = {}
    for name, portrait in [("art.png", False), ("tile.png", True)]:
        image = render(road, p, rgb, classes, portrait=portrait)
        image.save(folder / name, pnginfo=info)
        results[name] = image.size
    return results


def check_spec(target: Path, spec: dict):
    """Fail early if any donor pictures or the distant host park would remain."""
    _require(
        Path(spec["IrDir"]).resolve() == target.resolve(),
        "Spec refers to another stage",
    )
    menu = spec.get("Menu", {})
    _require(menu.get("Images") is True, "Stage menu images disabled")
    _require(
        spec.get("ServicePark", "").endswith("ServicePark"),
        "Service park relocation disabled",
    )
    for key, path, size in [
        ("ArtPng", "art.png", (1920, 1080)),
        ("TilePng", "tile.png", (812, 1474)),
    ]:
        entry = (menu if key == "ArtPng" else spec["Location"]).get(key)
        filename = target / "menu" / path
        _require(
            entry and Path(entry).resolve() == filename.resolve(),
            f"Missing local {key}",
        )
        with Image.open(filename) as im:
            _require(
                im.mode == "RGB" and im.size == size and im.format == "PNG",
                f"Bad {key} image",
            )
            _require(im.info.get("Copyright"), f"Missing credits for {key}")
            im.verify()
    return {
        "stage_art": "menu/art.png",
        "location_tile": "menu/tile.png",
        "service_park": spec["ServicePark"],
    }


def _rotation(angle):
    a = np.radians(angle)
    return np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])


def pad_coverage(pad, point, terrain, faces):
    """Fraction of a pad supported by the prepared triangles, plus target coverage."""
    tri = np.asarray(terrain)[:, [0, 2]][faces]
    bounds = np.asarray(pad.bounds)
    near = (
        (tri.max(axis=1) >= bounds[:2] - 1) & (tri.min(axis=1) <= bounds[2:] + 1)
    ).all(axis=1)
    ground = shapely.coverage_union_all(shapely.polygons(tri[near]))
    return ground.intersection(pad).area / pad.area, bool(ground.covers(point))


def check_park(report, park, terrain, faces):
    """Check stage-build's relocation and test the reported pad against survey triangles.

    The report gives Unreal metres and rounded local bounds. Convert those
    points back to IR X,Z before checking the horizontal ground footprint.
    """
    info = report.get("service_park", {})
    _require(
        info.get("level") == "/Game/Levels/" + park, "Missing relocated service park"
    )
    _require(
        "LevelStreamingAlwaysLoaded" in info.get("streaming_export", ""),
        "Park is not streamed",
    )
    _require(
        info.get("host_park_hidden", {}).get("actors", 0) > 0, "Host park still visible"
    )
    _require(
        any(
            t.startswith("ServiceParkTargetPoint:") and "->" in t
            for t in info.get("target_points", [])
        ),
        "Service park target did not move",
    )
    placement = info["placement"]
    _require(
        "samples" in placement["ground_over_pad_m"], "No measured ground beneath park"
    )
    _require(
        placement["clearance_from_road_m"] >= 50, "Service park too close to the road"
    )
    _require(
        report.get("cell", {}).get("visuals", {}).get("service_park_pad"),
        "No visible pad",
    )
    moved = report.get("baked", {}).get("service_park_pad", "")
    _require(
        re.match(r"[1-9]\d* vertices", moved),
        "No collision vertices moved onto the pad",
    )
    box = re.match(r"X (-?\d+)\.\.(-?\d+), Y (-?\d+)\.\.(-?\d+)", info["pad_local_m"])
    _require(box, "Unknown service park report format")
    x0, x1, y0, y1 = map(float, box.groups())
    park_xy = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
    transform = report["placement"]

    def ir(p):
        shifted = p - [transform["tx"], transform["tz"]]
        return shifted @ _rotation(transform["theta_deg"]) + [
            transform["cx"],
            transform["cz"],
        ]

    origin = np.array(list(map(float, placement["translation_m"].split(","))))
    target = np.array(list(map(float, placement["target_point_m"].split(","))))
    pad = shapely.Polygon(ir(park_xy @ _rotation(placement["yaw_deg"]) + origin[:2]))
    point = shapely.Point(ir(target[:2]))
    _require(pad.buffer(0.75).contains(point), "Service target outside reported pad")
    covered, supported = pad_coverage(pad, point, terrain, faces)
    _require(supported, "No terrain at service target")
    return {
        "pad_ground": placement["ground_over_pad_m"],
        "target_above_pad_m": round(float(target[2] - placement["pad_z_m"]), 2),
        "target_ir_xz_m": next(iter(point.coords)),
        "pad_ir_xz_m": list(pad.exterior.coords)[:-1],
        "estimated_pad_coverage": round(covered, 4),
        "check": "Inspect terrain boundary at park"
        if covered < 0.9999
        else "Covered to report precision",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    spec = json.loads(args.spec.read_bytes())
    result = check_spec(args.prepared, spec)
    if args.report:
        report = json.loads(args.report.read_bytes())
        stage, doc, raw = terrain_ir._read(args.prepared)
        _require(report["stage"] == stage["id"], "Report refers to another stage")
        terrain, faces = terrain_ir._arrays(doc, raw, 1, terrain_ir.GRASS)
        result["placement"] = check_park(report, spec["ServicePark"], terrain, faces)
    print(json.dumps(result, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
