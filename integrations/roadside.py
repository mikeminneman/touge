"""Visual-only roadside structures on the existing private Stage IR surface."""

import hashlib
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.ndimage import gaussian_filter
from scipy.spatial.transform import Rotation

from touge import acr, terrain_ir
from touge.acr import _require
from touge.survey import FWD, write_json
from touge.terrain import perimeter

PREFIX = "touge_side_"
UP = np.array([0.0, 1.0, 0.0])
STYLES = {
    "guardrail": ("roadside/guardrail", "roadside/cable_rail", "roadside/w_beam"),
    "retaining_wall": ("roadside/retaining_wall", "roadside/diamond_block"),
}


def texture(role):
    """Deterministic sRGB paint, weathering and materials, without third-party images."""
    n = 512 if role == "blocks" else 128
    rng = np.random.default_rng(7325)
    y, x = (np.indices((n, n)) + 0.5) / n

    def noise(sigma):
        f = gaussian_filter(rng.standard_normal(x.shape), sigma, mode="wrap")
        return f / f.std()

    grain = noise(0.4)
    rough = noise(2.5)
    stain = noise((32, 3))
    colour = np.zeros((*x.shape, 3))
    if role == "blocks":
        # Rotated concrete block courses. The two diagonal grids wrap horizontally.
        a = (x + y) * 4 + 0.009 * rough
        b = (x - y) * 4 + 0.009 * rough
        light = 11 * np.sin(1.57 * (np.floor(a) + np.floor(b))) + 6 * grain + 5 * rough
        joint = np.minimum(np.abs(a - np.round(a)), np.abs(b - np.round(b)))
        light -= 31 * np.clip(1 - joint / 0.039, 0, 1)
        light += 13 * ((joint >= 0.036) & (joint < 0.063) & ((a % 1) < 0.5))
        light -= 13 * np.maximum(stain, 0)
        light += 31 * (grain + rough * 0.75 > 2.6) + 17 * np.maximum(0, noise(9) - 1.25)
        moss = np.clip(1 - 7 * y + 0.38 * noise(14), 0, 1)
        colour += [82, 80, 74]
        colour += moss[:, :, None] * [-18, 3, -37]
        # Weep holes recessed into the lower face.
        d = np.hypot(((x + 0.125) % 0.5) - 0.25, y - 0.79)
        light += 15 * ((d < 0.017) & (d >= 0.012)) - 54 * (d < 0.012)
    elif role == "cable":
        colour += [99, 77, 62]
        light = (
            7 * rough
            + 5 * grain
            + 25 * np.sin(y * 6.28)
            + 8 * np.sin(6.28 * (x * 14 + y))
        )
    elif role == "post":
        colour += [213, 211, 196]
        light = 6 * rough + 4 * grain - 40 * y**3 - 70 * (np.abs(y - 0.065) < 0.009)
    elif role == "beam":
        colour += [218, 219, 210]
        light = 29 * np.cos(4 * np.pi * y) + 5 * rough + 4 * grain - 9 * y
        light -= 61 * (np.hypot(x - 0.5, (y - 0.5) * 0.23) < 0.016)
    elif role in ("cap", "curb"):
        colour += [103, 105, 87] if role == "cap" else [131, 129, 121]
        light = 8 * grain + 7 * rough + 9 * stain - 30 * (x < 0.008)
    else:
        raise ValueError("Unknown roadside texture")
    return np.clip(np.rint(colour + light[:, :, None]), 0, 255).astype(np.uint8)


def _interp(s, p, q):
    return np.column_stack([np.interp(q, s, c) for c in p.T])


def _rail(base, height, beam, floor):
    """The dark cables and off-white poles are visual hypotheses."""
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(base[:, [0, 2]], axis=0), axis=1))]
    spacing = 4.0 if beam else 3.0
    posts = np.linspace(0, s[-1], max(2, int(np.ceil(s[-1] / spacing)) + 1))
    # Join the cables at the same nodes used to centre each post.
    samples = np.unique(np.round(np.r_[s, posts], 5))
    samples = samples[np.r_[True, np.diff(samples) > 0.001]]
    path = _interp(s, base, samples)
    parts = []
    if beam:
        parts.append(("beam", path + height * UP, -0.30 * UP, 2.0))
    else:
        for level in np.linspace(0.31, 0.91, 4):
            parts.append(("cable", path + height * level * UP, -0.026 * UP, 0.34))
    angle = np.linspace(0, 2 * np.pi, 9)
    ring = 0.054 * np.column_stack([np.cos(angle), np.zeros_like(angle), np.sin(angle)])
    for anchor, ground in zip(
        _interp(s, base, posts), np.interp(posts, s, floor), strict=True
    ):
        top = anchor + (height + 0.04) * UP
        parts.append(
            ("post", top + ring, -UP * (top[1] - min(anchor[1], ground) + 0.12), 0.34)
        )
    return parts


def _wall(base, heights, batter, outward, floor):
    """Extrude short sloped panels away from the lane, with a buried toe and coping."""
    parts = []
    # Keep a narrow overlap at panel joints as the normal turns around a bend.
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(base[:, [0, 2]], axis=0), axis=1))]
    starts = [0]
    for j in range(1, len(base) - 1):
        i = starts[-1]
        if s[j] - s[i] >= 4 or outward[i] @ outward[j] < 0.99:
            starts.append(j)
    starts.append(len(base) - 1)
    for a, b in itertools.pairwise(starts):
        facing = outward[a : b + 1].mean(axis=0)
        facing /= np.linalg.norm(facing)
        axis = UP + batter * facing
        h = float(np.median(heights[a : b + 1]))
        # A slightly proud surface keeps the wall legible over the measured bank.
        foot = base[a : b + 1].copy() - 0.09 * facing
        foot[:, 1] = np.maximum(foot[:, 1], floor[a : b + 1] - 0.06)
        tangent = foot[-1] - foot[0]
        tangent /= np.linalg.norm(tangent)
        if a:
            foot[0] -= 0.07 * tangent
        if b < len(base) - 1:
            foot[-1] += 0.07 * tangent
        crest = foot + h * axis
        parts.append(("blocks", crest, -axis * (h + 0.08), np.linalg.norm(axis) * h))
        lip = foot + 0.11 * UP - 0.018 * facing
        parts.append(("curb", lip, -0.34 * UP, 2.0))
        parts.append(("curb", lip, 0.14 * facing, 2.0))
        parts.append(("cap", crest - 0.025 * facing, 0.39 * facing, 1.6))
        parts.append(("cap", crest - 0.025 * facing, -UP * 0.075, 1.6))
        for end in [0, -1]:
            parts.append(
                (
                    "cap",
                    np.stack((crest[end], crest[end] + 0.36 * facing)),
                    -axis * (h + 0.08),
                    1.6,
                )
            )
    return parts


def _strip(name, role, points, delta, repeat):
    """Rotate the builder's local downward extrusion onto the desired 3D vector."""
    length = np.linalg.norm(delta)
    _require(length > 0 and repeat > 0, "Invalid strip dimensions")
    y = -delta / length
    x = np.cross(y, [0, 0, 1] if abs(y[2]) < 0.9 else [1, 0, 0])
    x /= np.linalg.norm(x)
    rotation = Rotation.from_matrix(np.column_stack((x, y, np.cross(x, y))))
    origin = points[0]
    local = rotation.inv().apply(points - origin)
    _require(
        np.all(np.linalg.norm(np.diff(local[:, [0, 2]], axis=0), axis=1) > 0.0001),
        "Degenerate strip",
    )
    template = {
        "source": "Touge visual roadside",
        "renderables": [name],
        "inactive_subentities": 0,
        "constraints": 0,
        "bodies": [
            {"sub_entity": name, "static": True, "renderable": name, "shapes": []}
        ],
        "decor": True,
        "acr_strip": {
            "texture": f"render/{PREFIX}{role}.dds",
            "line": local.round(6).tolist(),
            "height_m": round(float(length), 6),
            "repeat_m": round(float(repeat), 6),
        },
    }
    instance = {
        "id": name,
        "template": name,
        "kind": "basic",
        "tag": None,
        "transform": {
            "position": origin.round(6).tolist(),
            "rotation": rotation.as_quat().round(9).tolist(),
            "scale": [1] * 3,
            "matrix": None,
        },
    }
    return template, instance


def ensure_objects(stage, stage_dir):
    """The pinned loader requires an objects GLB even when drawing only strips."""
    path = stage_dir / "render/objects.glb"
    if stage.get("objects") is not None:
        _require(path.is_file(), "Missing existing render prototypes")
        return stage["objects"]
    from acr_map_generator.export import gltf

    _require(not path.exists(), "Existing render file would be overwritten")
    path.parent.mkdir(exist_ok=True)
    # One private uninstantiated triangle. Actual strips come from the IR.
    gltf.write_glb_meshes(
        path,
        {
            "touge_strip_loader": (
                np.eye(3),
                np.full((3, 3), 1 / np.sqrt(3)),
                np.array([[0, 1, 2]]),
                "loader",
            )
        },
    )
    stage["objects"] = {
        "sources": {"producer": "Touge roadside"},
        "corridor_m": 44,
        "instances_total": 0,
        "instances_in_corridor": 0,
        "render": {
            "file": "render/objects.glb",
            "materials": None,
            "prototypes": 1,
            "triangles": 1,
        },
        "templates": {},
        "instances": [],
    }
    return stage["objects"]


def _world(feature, origin):
    props = feature["properties"]
    geom = feature["geometry"]
    if geom["type"] == "Point":
        geom = props.get("footprint") or geom
    _require(geom["type"] == "LineString", "Preview needs a geographic line")
    xy = np.asarray(geom["coordinates"], float)
    _require(
        xy.ndim == 2
        and len(xy) >= 2
        and xy.shape[1] in (2, 3)
        and np.isfinite(xy).all(),
        "Invalid roadside coordinates",
    )
    x, y = FWD.transform(xy[:, 0], xy[:, 1], errcheck=True)
    _require(origin["crs"] == "EPSG:6676", "Expected survey coordinates")
    return np.column_stack(
        (
            x - origin["easting"],
            xy[:, 2] if xy.shape[1] == 3 else np.full(len(xy), np.nan),
            origin["northing"] - y,
        )
    )


def _geometry(feature, base, floor, road, forbidden):
    p = feature["properties"]
    category = p["category"]
    styles = STYLES[category]
    asset = p.get("asset") or styles[0]
    result = {
        "id": feature["id"],
        "category": category,
        "asset": asset,
        "confidence": p["confidence"],
    }

    def skip(reason):
        return result | {"status": reason}, []

    if asset not in styles:
        return skip("unsupported_asset")
    if not np.all(np.isfinite(floor)):
        return skip("outside_terrain")
    base = base.copy()
    base[:, 1] = np.where(np.isnan(base[:, 1]), floor, base[:, 1])
    xz = base[:, [0, 2]]
    path = sh.LineString(xz)
    if (
        not path.is_simple
        or path.length < 1
        or np.any(np.linalg.norm(np.diff(xz, axis=0), axis=1) < 0.002)
    ):
        return skip("degenerate_line")
    result.update(
        length_m=round(path.length, 3), clearance_m=round(path.distance(road), 3)
    )
    if path.distance(road) < 0.25:
        return skip("pavement_clearance")
    if np.any(sh.distance(sh.points(xz), road) > 12):
        return skip("outside_corridor")
    if np.max(abs(base[:, 1] - floor)) > 1.0:
        return skip("ground_disagreement")
    h = p.get("height_m")
    if not isinstance(h, (int, float)) or not np.isfinite(h) or h <= 0:
        return skip("missing_height")
    if category == "guardrail":
        if not 0.4 <= h <= 1.5:
            return skip("rail_height")
        parts = _rail(base, h, asset == "roadside/w_beam", floor)
    else:
        heights = np.asarray(p.get("heights_m", np.full(len(base), h)), float)
        if heights.shape != (len(base),) or not np.all(
            (heights >= 0.35) & (heights <= 10)
        ):
            return skip("wall_height")
        batter = float(p.get("batter", 0.4))
        if not 0 <= batter <= 1:
            return skip("wall_batter")
        closest = sh.get_coordinates(
            sh.get_point(sh.shortest_line(road, sh.points(xz)), 0)
        )
        normals = xz - closest
        normals /= np.linalg.norm(normals, axis=1)[:, None]
        outward = np.column_stack((normals[:, 0], np.zeros(len(base)), normals[:, 1]))
        if np.min(np.sum(normals[1:] * normals[:-1], axis=1)) < 0.65:
            return skip("abrupt_turn")
        parts = _wall(base, heights, batter, outward, floor)
    # The builder deliberately permits strips crossing the road. Test every swept
    # segment, including the rotated coping and the post perimeter, in plan.
    for _, points, delta, _ in parts:
        xz = points[:, [0, 2]]
        sweep = delta[[0, 2]]
        if np.any(sweep):
            rings = np.stack([xz[:-1], xz[1:], xz[1:] + sweep, xz[:-1] + sweep], axis=1)
            shape = sh.convex_hull(sh.multipoints(rings))
        else:
            shape = sh.LineString(xz)
        if np.any(sh.intersects(forbidden, shape)):
            return skip("pavement_clearance")
    result.update(
        status="placed", strips=len(parts), posts=sum(t[0] == "post" for t in parts)
    )
    return result, parts


def add_roadside(stage_dir: Path, folder: Path):
    """Consume the resolved inventory after tree placement, preserving every collider."""
    from acr_map_generator.export import dds
    from trees import _heights

    stage, doc, data = terrain_ir._read(stage_dir)
    meta = stage["validation"]
    _require(
        stage["id"] in (folder.name, folder.name + "Reverse"), "Wrong roadside project"
    )
    _require("roadside" not in meta, "Roadside already prepared")
    raw = (folder / "scenery.geojson").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    _require(
        meta["trees"]["scenery_sha256"] == digest,
        "Scenery changed since tree placement",
    )
    collection = json.loads(raw)
    features = sorted(
        [f for f in collection["features"] if f["properties"]["category"] in STYLES],
        key=lambda f: f["id"],
    )
    _require(
        len({f["id"] for f in features}) == len(features), "Duplicate roadside feature"
    )
    review = []
    selected = []
    for feature in features:
        p = feature["properties"]
        if p.get("preview") is not True or p.get("skip", False):
            review.append(
                {
                    "id": feature["id"],
                    "category": p["category"],
                    "status": "review_only",
                }
            )
            continue
        selected.append((feature, _world(feature, stage["coordinates"]["origin"])))
    totals = Counter()
    if selected:
        vertices, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
        count = (meta["gate_rows"][-1] + 1) * meta["columns"]
        road = sh.Polygon(
            perimeter(vertices[:count].reshape(-1, meta["columns"], 3))[:, [0, 2]]
        )
        _require(
            road.is_valid
            and acr._position_digest(vertices[:count]) == meta["position_sha256"],
            "Stale pavement",
        )
        forbidden = road.buffer(0.08)
        sh.prepare(forbidden)
        terrain, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
        _require(
            acr._position_digest(terrain) == meta["terrain"]["position_sha256"],
            "Stale terrain",
        )
        coords = np.concatenate([b[:, [0, 2]] for _, b in selected])
        floor = _heights(coords, terrain, faces)
        pos = 0
        for feature, base in selected:
            record, parts = _geometry(
                feature, base, floor[pos : pos + len(base)], road, forbidden
            )
            pos += len(base)
            review.append(record)
            if not parts:
                continue
            obj = ensure_objects(stage, stage_dir)
            key = PREFIX + hashlib.sha256(feature["id"].encode()).hexdigest()[:15]
            record["prefix"] = key
            for j, (role, points, delta, repeat) in enumerate(parts):
                name = f"{key}_{j}"
                _require(name not in obj["templates"], "Duplicate roadside template")
                template, instance = _strip(name, role, points, delta, repeat)
                obj["templates"][name] = template
                obj["instances"].append(instance)
                totals[role] += 4 * (len(points) - 1)
            for field in ("instances_total", "instances_in_corridor"):
                obj[field] += len(parts)
            for credit in feature["properties"]["attribution"].split(" | "):
                if credit not in stage["sources"]["attribution"]:
                    stage["sources"]["attribution"].append(credit)
        for role in totals:
            dest = stage_dir / "render" / f"{PREFIX}{role}.dds"
            _require(not dest.exists(), "Existing roadside material")
            dds.write_bc1_dds(dest, texture(role))
    chosen = [r for r in review if r["status"] == "placed"]
    result = {
        "scenery_sha256": digest,
        "statuses": dict(Counter(r["status"] for r in review)),
        "metres": {
            k: round(sum(r["length_m"] for r in chosen if r["category"] == k), 2)
            for k in STYLES
        },
        "posts": sum(r["posts"] for r in chosen),
        "strips": sum(r["strips"] for r in chosen),
        "triangles": dict(totals),
    }
    meta["roadside"] = result
    write_json(stage_dir / "roadside-review.json", review)
    write_json(stage_dir / "stage.json", stage)
    return result


def verify_roadside(stage, report):
    """Reject silent fallback, lost bands or accidental solid roadside shapes."""
    summary = stage["validation"]["roadside"]
    _require(stage["id"] == report["stage"], "Wrong stage for roadside")
    objects = stage.get("objects") or {}
    templates = {
        k: t for k, t in objects.get("templates", {}).items() if k.startswith(PREFIX)
    }
    instances = [
        x["template"]
        for x in objects.get("instances", [])
        if x["template"].startswith(PREFIX)
    ]
    _require(
        len(templates) == len(instances) == summary["strips"]
        and set(templates) == set(instances),
        "Missing roadside instance",
    )
    visuals = report["cell"]["visuals"].get("objects") or {}
    counts = Counter()
    for k, t in templates.items():
        _require(
            t.get("decor") is True
            and "acr_strip" in t
            and not any(b["shapes"] for b in t["bodies"]),
            "Roadside collider or invalid strip",
        )
        _require(
            visuals.get("templates", {}).get(k) == "strip", "Roadside strip lost: " + k
        )
        strip = t["acr_strip"]
        counts[strip["texture"]] += 4 * (len(strip["line"]) - 1)
    _require(
        counts
        == {
            f"render/{PREFIX}{role}.dds": n for role, n in summary["triangles"].items()
        },
        "Roadside triangle counts disagree with prepared IR",
    )
    for role, count in summary["triangles"].items():
        rel = f"render/{PREFIX}{role}.dds"
        _require(
            visuals.get("strip:" + rel) == f"{count} triangles, {rel} through a MIC",
            "Missing or untextured roadside section: " + role,
        )
    return summary


if __name__ == "__main__":
    prepared, report = map(Path, sys.argv[1:])
    print(
        "Roadside",
        verify_roadside(
            json.loads((prepared / "stage.json").read_bytes()),
            json.loads(report.read_bytes()),
        ),
    )
