"""Surveyed toll-side roof envelopes with inferred, visual-only facades.

The fitted planes are absolute LAS heights. The wall toes use the prepared
ground, leaving terrain, road, canopy, driving line and collision untouched.
"""

import itertools
import json
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from touge import acr, aprons, project, terrain_ir
from touge.acr import _require
from touge.survey import route, write_json
from touge.terrain import perimeter

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "touge_landmark_"
UP = np.array([0.0, 1.0, 0.0])
COLOURS = {"clay": (142, 91, 72), "slate": (66, 73, 74), "siding": (174, 170, 155)}
SETBACK = 0.35
MIN_CLEARANCE = 1.0


def texture(role):
    """Original painted seams and weathered panels. No survey pixels."""
    y, x = (np.indices((128, 128)) + 0.5) / 128
    grain = np.random.default_rng(749).normal(size=x.shape)
    seam = (x * (4 if role != "slate" else 2)) % 1
    shade = 2.5 * grain + 3 * np.cos(6.28 * seam) + 4 * np.sin(12.57 * (x + 0.03 * y))
    shade += 12 * (seam > 0.92) - 21 * (seam < 0.08)
    if role == "siding":
        shade -= 17 * (y < 0.035) + 16 * y**4
    elif role == "slate":
        shade += 9 * np.cos(3.14 * y) - 19 * ((y < 0.045) | (y > 0.94))
    return np.clip(COLOURS[role] + shade[..., None], 0, 255).astype("u1")


class Roof:
    def __init__(self, item, at, origin):
        self.item = item
        s = np.array([item["guide_m"]])
        anchor = at(s, np.zeros(1))[0]
        left = at(s, np.ones(1))[0] - anchor
        axes = np.array([left[::-1] * [1, -1], left])
        angle = np.radians(item["angle_deg"])
        c, d = np.cos(angle), np.sin(angle)
        self.offset = (anchor + item["centre"] @ axes - origin) * [1, -1]
        self.basis = np.array([[c, d], [-d, c]]) @ axes * [1, -1]

        if "outline" in item:
            shape = sh.Polygon(item["outline"])
        else:
            x, y = np.array(item["size"]) / 2
            _require(min(x, y) > 0, "Invalid roof size")
            shape = sh.box(-x, -y, x, y)
        self.shape = sh.orient_polygons(shape)
        self.wall = sh.orient_polygons(shape.buffer(-SETBACK, join_style="mitre"))
        steps = np.diff(sh.get_coordinates(shape), axis=0)
        l, r = item["slopes"]
        _require(
            re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", item["id"])
            and item["inliers"] > 0
            and item["confidence"].strip()
            and item["material"] in COLOURS
            and np.isfinite(self.offset).all()
            and np.isfinite(self.basis).all()
            and shape.is_valid
            and 10 < shape.area < 500
            and self.wall.geom_type == "Polygon"
            and not self.wall.is_empty
            and shape.bounds[0] < 0 < shape.bounds[2]
            and ((steps == 0).sum(axis=1) == 1).all()
            and (l == r == 0 or 0 < min(l, r) <= max(l, r) <= 0.65)
            and 2 < item["top_z_m"] - item["ground_z_m"] < 10,
            "Invalid landmark roof or missing evidence",
        )
        self.plan = sh.Polygon(self.xz(sh.get_coordinates(shape)))

    def xz(self, xy):
        return self.offset + xy @ self.basis

    def line(self, xy, z=None):
        x, south = self.xz(xy).T
        if z is None:
            a, b = self.item["slopes"]
            t = np.asarray(xy)[:, 0]
            z = self.item["top_z_m"] + np.minimum(a * t, -b * t)
        return np.column_stack([x, np.broadcast_to(z, x.shape), south])

    def rim(self, shape):
        # Split the gable end at the ridge so the wall meets both roof planes.
        xy = []
        for a, b in itertools.pairwise(sh.get_coordinates(shape)):
            xy.append(a)
            if a[0] * b[0] < 0:
                xy.append([0.0, a[1]])
        return self.line([*xy, xy[0]])

    def shell(self):
        # One common cut grid preserves both recesses of an orthogonal eave.
        xy = sh.get_coordinates(self.shape)
        xs = np.unique(np.r_[xy[:, 0], 0])
        ys = np.unique(xy[:, 1])
        for x1, x2 in itertools.pairwise(xs):
            for y1, y2 in itertools.pairwise(ys):
                if not sh.contains_xy(self.shape, (x1 + x2) / 2, (y1 + y2) / 2):
                    continue
                p = self.line([[x1, y1], [x2, y1]])
                delta = self.line([[x1, y2]])[0] - p[0]
                yield self.item["material"], p, delta, 1.95
                yield "slate", p - 0.14 * UP, delta, 1.7
        yield self.item["material"], self.rim(self.shape), -0.14 * UP, 1.5

    def parts(self, levels):
        lo, grade, hi = np.percentile(levels, [0, 50, 100])
        wall = self.rim(self.wall) - 0.11 * UP
        _require(
            np.isfinite(levels).all()
            and abs(grade - self.item["ground_z_m"]) <= 1.0
            and hi - lo < 2.0
            and wall[:, 1].min() - hi >= 1.55,
            "Missing or inconsistent landmark ground",
        )
        yield from self.shell()
        yield "siding", wall, -(wall[:, 1].max() - lo + 0.25) * UP, 1.8
        # Recess the walls under the eaves. Raised sashes and projecting
        # rain hoods face the road and the approach, never the rear banks.
        for a, b in itertools.pairwise(sh.get_coordinates(self.wall)):
            direction = b - a
            length = np.linalg.norm(direction)
            d = direction / length
            normal = d[::-1] * [1, -1]
            if normal.sum() > 0 or length < 3.6:
                continue
            bays = int(length // 2.8)
            width = min(2.0, length / bays - 0.75)
            head = min(grade + 2.12, wall[:, 1].min() - 0.14)
            for f in (np.arange(bays) + 0.5) / bays:
                mid = a + f * direction
                ends = mid + np.array([[-1], [1]]) * d * width / 2
                sash = np.vstack([ends[0], ends + 0.035 * normal, ends[1]])
                yield "slate", self.line(sash, head), -0.94 * UP, width + 0.07
                cap = self.line(ends + np.array([[-1], [1]]) * d * 0.08, head + 0.07)
                depth = self.line([a + 0.19 * normal], 0)[0] - self.line([a], 0)[0]
                yield "slate", cap, depth - 0.035 * UP, width
                yield "siding", cap + depth - 0.035 * UP, -0.06 * UP, width


def strip_xz(template, instance):
    strip = template["acr_strip"]
    t = instance["transform"]
    line = np.array(strip["line"])
    p = np.vstack([line, line - UP * strip["height_m"]])
    vertices = Rotation.from_quat(t["rotation"]).apply(p * t["scale"]) + t["position"]
    return vertices[:, [0, 2]]


def plaza_hulls(objects):
    """Keep every existing booth, divider and overhead canopy independent."""
    for item in objects["instances"]:
        name = item["template"]
        if not name.startswith("touge_plaza_"):
            continue
        yield sh.MultiPoint(strip_xz(objects["templates"][name], item)).convex_hull


def check_plans(roofs, road, gates, existing):
    """Whole eave polygons bound all the inferred architecture as well."""
    _require(
        road.is_valid and roofs and len({r.item["id"] for r in roofs}) == len(roofs),
        "Invalid road, missing or duplicate landmark",
    )
    tree = cKDTree(gates[:, [0, 2]])
    occupied = list(existing)
    distances = []
    for roof in roofs:
        d = roof.plan.distance(road)
        _require(d >= MIN_CLEARANCE, "Landmark in driving envelope")
        rim = sh.get_coordinates(roof.plan.segmentize(0.5))
        nearest = tree.query(rim)[0]
        _require(
            nearest.min() >= 3 and nearest.max() <= 43.5,
            "Landmark outside gate or park clearance",
        )
        _require(
            all(roof.plan.distance(p) > 0.2 for p in occupied),
            "Overlapping landmark or plaza canopy",
        )
        distances.append(d)
        occupied.append(roof.plan)
    return round(float(min(distances)), 3)


def add_landmarks(stage_dir: Path, folder: Path):
    """Add the reviewed buildings after the toll gates and before display meshes."""
    source = ROOT / "routes" / (folder.name + ".landmarks.toml")
    if not source.is_file():
        return {"enabled": False}
    from acr_map_generator.export import dds
    from roadside import _strip, ensure_objects
    from trees import _heights

    settings = tomllib.loads(source.read_text(encoding="utf8"))
    guide = source.with_name(settings["guide"] + ".geojson")
    _require(
        settings["source"].strip()
        and project.sha(guide) == settings["guide_sha256"]
        and project.sha(guide.with_suffix(".lanes.toml")) == settings["lanes_sha256"],
        "Unregistered landmark survey",
    )
    stage, doc, data = terrain_ir._read(stage_dir)
    meta = stage["validation"]
    ref = stage["coordinates"]["origin"]
    _require(
        stage["id"] == folder.name
        and "landmarks" not in meta
        and ref["crs"] == "EPSG:6676"
        and stage["respawn"]["method"] == "gates",
        "Wrong or repeated landmark stage",
    )
    origin = np.array([ref["easting"], ref["northing"]])
    road, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    land, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    with np.load(folder / "mesh.npz") as mesh:
        _require(
            np.allclose(mesh["origin"][:2], origin, atol=1e-6, rtol=0)
            and acr._position_digest(road[:count]) == meta["position_sha256"]
            and np.array_equal(
                road[:count], acr._ir(mesh["vertices"], mesh["origin"][2]).astype("<f4")
            )
            and acr._position_digest(land) == meta["terrain"]["position_sha256"],
            "Stale landmark registration",
        )
    pavement = sh.Polygon(
        perimeter(road[:count].reshape(-1, meta["columns"], 3))[:, [0, 2]]
    )
    line = route(guide)
    _require(
        all(0 <= r["guide_m"] <= line.length for r in settings["roof"]),
        "Landmark station outside guide",
    )
    at = aprons.frame(line)
    roofs = [Roof(item, at, origin) for item in settings["roof"]]
    obj = ensure_objects(stage, stage_dir)
    distance = check_plans(
        roofs, pavement, np.array(stage["centreline"]), plaza_hulls(obj)
    )
    probes = [r.xz(sh.get_coordinates(r.wall.segmentize(0.5))) for r in roofs]
    values = _heights(np.vstack(probes), land, faces)
    levels = np.split(values, np.cumsum(list(map(len, probes)))[:-1])
    totals = Counter()
    records = []
    strips = 0
    for roof, ground in zip(roofs, levels, strict=True):
        item = roof.item
        for role, p, d, repeat in roof.parts(ground):
            name = f"{PREFIX}{item['id']}_{strips:04d}"
            _require(name not in obj["templates"], "Duplicate landmark strip")
            template, instance = _strip(name, role, p, d, repeat)
            template["source"] = "Touge survey roof and inferred facade"
            template["acr_strip"]["texture"] = f"render/{PREFIX}{role}.dds"
            obj["templates"][name] = template
            obj["instances"].append(instance)
            totals[role] += 4 * (len(p) - 1)
            strips += 1
        records.append(
            {
                "id": item["id"],
                "top_z_m": item["top_z_m"],
                "confidence": item["confidence"],
                "survey_inliers": item["inliers"],
                "eaves_xz": sh.get_coordinates(roof.plan).round(6).tolist(),
                "ground_z_m": np.percentile(ground, [0, 50, 100]).round(3).tolist(),
            }
        )
    for field in ("instances_total", "instances_in_corridor"):
        obj[field] += strips
    paths = {role: stage_dir / "render" / f"{PREFIX}{role}.dds" for role in totals}
    _require(
        not any(path.exists() for path in paths.values()), "Existing landmark texture"
    )
    for role, path in paths.items():
        dds.write_bc1_dds(path, texture(role))
    summary = {
        "enabled": True,
        "collision": False,
        "walls": "inferred",
        "source": settings["source"],
        "source_sha256": project.sha(source),
        "buildings": len(records),
        "side_clearance_m": distance,
        "strips": strips,
        "triangles": dict(totals),
        "roofs": records,
    }
    meta["landmarks"] = summary
    write_json(stage_dir / "stage.json", stage)
    return summary


def check_cameras(records, centres, report):
    """Reject even a partial footprint crossing a nominated replay sightline."""
    from integrations.drive_clearance import replay_cameras

    eyes = replay_cameras(report)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(centres, axis=0), axis=1))]
    at = [item["at_m"] for item in report["cell"]["replay_cameras"]["cameras"]]
    aim = np.column_stack([np.interp(at, arc, c) for c in centres[:, [0, 2]].T])
    rays = sh.linestrings(np.stack([eyes[:, [0, 2]], aim], axis=1))
    distance = min(sh.distance(sh.Polygon(r["eaves_xz"]), rays).min() for r in records)
    _require(distance >= 0.5, "Landmark obstructs replay sightline")
    return round(float(distance), 3)


def verify_landmarks(stage, report):
    summary = stage["validation"].get("landmarks")
    obj = stage.get("objects") or {}
    templates = {
        k: v for k, v in obj.get("templates", {}).items() if k.startswith(PREFIX)
    }
    placed = [i for i in obj.get("instances", []) if i["template"].startswith(PREFIX)]
    if summary is None:
        _require(not templates and not placed, "Unregistered landmark objects")
        return {"enabled": False}
    _require(
        stage["id"] == report["stage"]
        and summary["enabled"] is True
        and summary["collision"] is False
        and summary["walls"] == "inferred"
        and summary["side_clearance_m"] >= MIN_CLEARANCE,
        "Invalid landmark clearance, stage or collision state",
    )
    records = summary["roofs"]
    _require(
        len(records) == summary["buildings"] > 0
        and len(templates) == len(placed) == summary["strips"] > 0
        and {i["template"] for i in placed} == set(templates)
        and all(i["template"] == i["id"] for i in placed),
        "Missing or duplicate landmark instance",
    )
    visuals = report["cell"]["visuals"].get("objects") or {}
    totals = Counter()
    for name, t in templates.items():
        _require(
            t.get("decor") is True
            and "acr_strip" in t
            and not any(b["shapes"] for b in t["bodies"]),
            "Landmark collider or invalid strip",
        )
        strip = t["acr_strip"]
        _require(
            visuals.get("templates", {}).get(name) == "strip"
            and len(strip["line"]) >= 2
            and strip["height_m"] > 0
            and strip["repeat_m"] > 0,
            "Lost landmark strip",
        )
        totals[strip["texture"]] += 4 * (len(strip["line"]) - 1)
    expected = {
        f"render/{PREFIX}{role}.dds": n for role, n in summary["triangles"].items()
    }
    _require(
        totals == expected and set(summary["triangles"]) <= COLOURS.keys(),
        "Incorrect landmark triangles or materials",
    )
    # Reconstruct the placed extent before using survey polygons for replay checks.
    envelopes = {r["id"]: sh.Polygon(r["eaves_xz"]).buffer(0.002) for r in records}
    prefixes = {i["id"].removeprefix(PREFIX).rsplit("_", 1)[0] for i in placed}
    _require(prefixes == set(envelopes), "Missing landmark envelope")
    for item in placed:
        name = item["id"]
        key = name.removeprefix(PREFIX).rsplit("_", 1)[0]
        vertices = strip_xz(templates[name], item)
        _require(
            sh.contains_xy(envelopes[key], *vertices.T).all(), "Moved landmark strip"
        )
    for path, n in expected.items():
        _require(
            visuals.get("strip:" + path) == f"{n} triangles, {path} through a MIC",
            "Missing or untextured landmark geometry",
        )
    distance = check_cameras(records, np.array(stage["centreline"]), report)
    return {**summary, "replay_plan_clearance_m": distance}


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    prepared, report = map(Path, sys.argv[1:])
    print(
        "Landmarks",
        verify_landmarks(
            json.loads((prepared / "stage.json").read_bytes()),
            json.loads(report.read_bytes()),
        ),
    )
