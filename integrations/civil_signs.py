"""Registered Kojiri sign faces and amber pavement numerals for the local viewer."""

import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as sh
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial import cKDTree

from integrations import civil_speed, stage_preview, verge_sites
from touge.acr import _require
from touge.project import sha

REGISTER = Path(__file__).resolve().parents[1] / "routes/skyline.civil-speed.json"
SPEED_PIN = "938926e61f0dd9236101de58d09d9bcfc497a5d37cff161a218ef8edcd71d899"
ARCHIVE_PIN = "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"


def _font():
    for name in ("BIZ-UDGothicB.ttc", "BIZUDGothic-Bold.ttf"):
        try:
            return ImageFont.truetype(name, 144)
        except OSError:
            pass
    raise FileNotFoundError(
        "Install BIZ UDGothic Bold locally for the Japanese sign study"
    )


def artwork(font):
    """Original shapes in reading order. The scan's positive horizontal axis points left."""
    blue, white = "#213b79", "#eeeede"
    board = Image.new("RGB", (904, 1190), blue)
    pen = ImageDraw.Draw(board)
    pen.rectangle((0, 0, 903, 259), fill="#e7e8e2")

    def label(image, text, center, size, color=white):
        x0, y0, x1, y1 = font.getbbox(text)
        mask = Image.new("L", (x1 - x0, y1 - y0))
        ImageDraw.Draw(mask).text((-x0, -y0), text, font=font, fill=255)
        mask = mask.resize(size, Image.Resampling.LANCZOS)
        x, y = center
        image.paste(
            color,
            (
                x - size[0] // 2,
                y - size[1] // 2,
                x + (size[0] + 1) // 2,
                y + (size[1] + 1) // 2,
            ),
            mask,
        )

    label(board, "富士山ビュースポット", (467, 134), (754, 115), "#2a3651")
    for y, text in zip((324, 438, 552), ("元箱根", "関所跡", "箱根峠")):
        for x, char in zip((277, 463, 648), text):
            label(board, char, (x, y), (125, 99))
    label(board, "仙石原", (207, 809), (289, 97))
    label(board, "大涌谷", (207, 1096), (289, 97))
    pen.polygon(
        [
            (465, 630),
            (557, 736),
            (508, 736),
            (508, 1158),
            (423, 1158),
            (423, 736),
            (375, 736),
        ],
        white,
    )
    pen.polygon(
        [
            (243, 938),
            (349, 861),
            (349, 912),
            (443, 912),
            (443, 963),
            (349, 963),
            (349, 1016),
        ],
        white,
    )
    # A small Fuji silhouette and side legend. The lowest line remains unresolved.
    pen.polygon(
        [(552, 862), (645, 804), (698, 782), (762, 782), (830, 822), (873, 862)],
        "#3564a1",
    )
    pen.polygon(
        [
            (660, 802),
            (698, 782),
            (762, 782),
            (803, 811),
            (755, 804),
            (745, 818),
            (701, 806),
            (679, 819),
        ],
        "#aebdd2",
    )
    label(board, "三国峠", (668, 912), (179, 67))
    stop = Image.new("RGB", (711, 650), "#b33034")
    stroke = ImageDraw.Draw(stop)
    # Existing metal rim and rear remain underneath. One UV spans all 15 courses.
    stroke.line(
        [(355, 24), (670, 24), (355, 609), (41, 24), (355, 24)],
        fill=white,
        width=14,
        joint="curve",
    )
    label(stop, "止まれ", (356, 174), (366, 120))
    return board, stop


def plate(mesh, stop):
    """Attach a continuous face inside the existing rim, 1.5 mm above the enamel."""
    vertices, _ = mesh
    _require(len(vertices) == (120 if stop else 8), "Unexpected sign course count")
    if stop:
        # Each course is 1/16 of the measured height. Recover the exact ends by
        # extending the first and final lower corners to their intersections.
        a, b = vertices[:2]
        c, d = vertices[56:58]
        tip = ((a + b) - (c + d - a - b) / 14) / 2
        xyz = np.array([c + (c - a) / 14, d + (d - b) / 14, tip])
        uv = np.array([[1.0, 0.0], [0.0, 0.0], [0.5, 1.0]])
        faces = np.array([[0, 1, 2]])
    else:
        xyz = vertices[:4].copy()
        uv = np.array([[1.0, 0.0], [0.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
        faces = np.array([[0, 1, 2], [0, 2, 3]])
    axis = xyz[1] - xyz[0]
    height = np.ptp(xyz[:, 2])
    _require(
        abs(height - (0.65 if stop else 1.19)) < 0.001
        and abs(np.linalg.norm(axis) - (0.711 if stop else 0.904)) < 0.001,
        "Changed sign profile",
    )
    normal = np.cross([0.0, 0.0, 1.0], axis)
    normal /= np.linalg.norm(normal)
    # Keep full-sized texture coordinates at the very edge of a folded border.
    xyz = xyz.mean(0) + (xyz - xyz.mean(0)) * (0.94 if stop else 0.965)
    xyz += 0.0015 * normal
    return stage_preview.packed(xyz, faces, 0.006 + 0.988 * uv)


def footprint(row, origin):
    """Convert a registered driver-local forty to the archive's EN plane."""
    axes = np.array(row["axes"])
    center = np.array(row["anchor"]) - origin[:2]
    x, y, w, h, skew = row["pose"]
    _require(
        np.allclose(axes @ axes.T, np.eye(2), atol=1e-7)
        and np.linalg.det(axes) > 0
        and row["direction"] in (-1, 1)
        and 0.75 < w < 1.32
        and 0.82 < h < 1.22
        and abs(skew) < 0.15,
        "Invalid stencil registration",
    )
    transform = np.array([[w, 0], [skew, h]])
    local = sh.transform(civil_speed.stencil(), lambda p: p @ transform + [x, y])
    _require(local.bounds[2] < -0.35, "Numerals encroach on centre stripe")
    return sh.transform(local, lambda p: p @ axes + center)


def _nearby(mesh, marks):
    v, f = mesh
    # Use each triangle's own radius, so even an unusually long parent spanning
    # the complete stencil cannot disappear from the coverage/clearance check.
    xyz = v[f]
    center = xyz[:, :, :2].mean(axis=1)
    radius = np.linalg.norm(xyz[:, :, :2] - center[:, None, :], axis=2).max(1)
    tree = cKDTree([m.centroid.coords[0] for m in marks])
    dist = tree.query(center)[0]
    return xyz[dist < radius + 5]


def drape(mark, triangles):
    """Clip both strokes to every display parent and interpolate the existing Z."""
    polygons = sh.polygons(triangles[:, :, :2])
    ids = np.flatnonzero(sh.intersects(polygons, mark))
    parts = sh.intersection(polygons[ids], mark)
    _require(
        len(ids)
        and abs(sh.area(parts).sum() - mark.area) < 1e-5
        and mark.difference(sh.union_all(parts)).area < 1e-5,
        "Uncovered or doubled numeral surface",
    )
    pieces, parent = sh.get_parts(
        sh.constrained_delaunay_triangles(parts), return_index=True
    )
    xy = sh.get_coordinates(pieces).reshape(-1, 4, 2)[:, :3]
    tri = triangles[ids[parent]]
    rel = tri[:, 1:] - tri[:, :1]
    gradient = np.linalg.solve(rel[:, :, :2], rel[:, :, 2:])
    z = tri[:, :1, 2:] + (xy - tri[:, :1, :2]) @ gradient
    result = np.dstack((xy, z)).astype("<f4")
    # Float32 may collapse sub-mm slivers at the southern end of the stage.
    a, b, c = result.transpose(1, 0, 2).astype(float)
    cross = np.cross(b - a, c - a)[:, 2]
    result[cross < 0] = result[cross < 0, ::-1]
    _require(
        abs(np.abs(cross).sum() / 2 - mark.area) < 0.005,
        "Numeral lost area in the display frame",
    )
    return result[cross != 0]


def numerals(rows, origin, road, paints):
    marks = [footprint(row, origin) for row in rows]
    asphalt = _nearby(road, marks)
    paint = np.vstack([_nearby(mesh, marks) for mesh in paints])
    paint = sh.polygons(paint[:, :, :2])
    parts, checks = [], []
    for row, mark in zip(rows, marks):
        clearance = sh.distance(mark, paint).min()
        _require(clearance > 0.05, "Numeral overlaps existing paint")
        parts.append(drape(mark, asphalt))
        checks.append(
            {
                "guide_m": row["guide_m"],
                "direction": row["direction"],
                "area_m2": round(mark.area, 4),
                "paint_clearance_m": round(float(clearance), 4),
                "flags": row["flags"],
                "min_cross_flight": row["min_checks"][0],
            }
        )
    points, indices = np.unique(
        np.vstack(parts).reshape(-1, 3), axis=0, return_inverse=True
    )
    return stage_preview.packed(points.astype(float), indices.reshape(-1, 3)), checks


def generate(source: Path, out: Path, *, replacements=()):
    """Additional display meshes only. Keep the archive and installed stage intact."""
    source, out = Path(source), Path(out)
    raw = REGISTER.read_text(encoding="utf8")
    _require(
        sha(source / "index.json") == ARCHIVE_PIN
        and hashlib.sha256(raw.encode()).hexdigest() == SPEED_PIN
        and not out.resolve().is_relative_to(source.resolve()),
        "Review changed Skyline archive or stencil evidence first",
    )
    index = json.loads((source / "index.json").read_bytes())
    reg = json.loads(raw)
    _require(
        index["frame"] == reg["frame"] == civil_speed.FRAME
        and index["project"] == "skyline"
        and index["axes"] == "ENU"
        and index["archive"] == 43,
        "Wrong civil sign reference",
    )
    names = [m["name"] for m in replacements]
    _require(
        not names
        or sorted(names) in (["paint", "road"], ["civil_yellow", "paint", "road"]),
        "Expected paired road and paint",
    )

    def mesh(name):
        if name in names:
            return verge_sites._mesh(out, {"meshes": replacements}, name)
        return verge_sites._mesh(source, index, name)

    signs = [
        plate(mesh("touge_fixture_" + role), role == "oxide")
        for role in ("indigo", "oxide")
    ]
    speed, checks = numerals(
        reg["estimated"],
        index["origin"],
        mesh("road"),
        [
            mesh(k)
            for k in ("paint", "touge_flank", "touge_approach_paint", "touge_vermilion")
        ]
        + ([mesh("civil_yellow")] if "civil_yellow" in names else []),
    )
    font = _font()
    images = artwork(font)
    out.mkdir(exist_ok=True, parents=True)
    meshes = []
    for name, (vertices, faces), image in zip(
        ("civil_k4", "civil_k5", "civil_40"), [*signs, speed], [*images, None]
    ):
        path = out / (name + ".bin")
        path.write_bytes(vertices.tobytes() + faces.tobytes())
        entry = {
            "name": name,
            "file": path.name,
            "vertices": len(vertices),
            "indices": faces.size,
            "sha256": sha(path),
        }
        if image is not None:
            texture = path.with_suffix(".png")
            image.save(texture)
            entry.update(
                kind="fixture", texture=texture.name, texture_sha256=sha(texture)
            )
        else:
            entry.update(kind="paint", color="#db922f")
        meshes.append(entry)
    return {
        "meshes": meshes,
        "report": {
            "estimated": True,
            "collision_changed": False,
            "credit": reg["credit"],
            "font": " ".join(font.getname()),
            "plates": ["K4", "K5"],
            "speed_kmh": 40,
            "markings": checks,
            "held": reg["held"],
            "register_sha256": SPEED_PIN,
        },
    }
