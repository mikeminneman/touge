"""Optional, non-colliding fixtures from surveyed supports and measured profiles.

World placement and clearance
    EPSG:6676 east/north, unshifted LAS elevation, IR east/up/south in metres.
Visual proposal
    Galvanized fittings, blank faces and unlit mast heads. No game assets.
"""

import hashlib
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

from touge import acr, project, terrain_ir
from touge.acr import _require
from touge.survey import route, write_json
from touge.terrain import perimeter

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "touge_fixture_"
SOURCE = "Touge survey fixture proposal"
UP = np.array([0.0, 1.0, 0.0])
COLOURS = {"indigo": (36, 61, 114), "oxide": (144, 49, 49), "metal": (139, 145, 142)}


def texture(role):
    """Original, unlettered enamel or galvanized steel. No emissive channel."""
    y, x = (np.indices((128, 128)) + 0.5) / 128
    grain = np.random.default_rng(4973).normal(size=x.shape)
    if role == "metal":
        light = 4 * grain + 4 * np.cos(x * 25.13) - 12 * y**4
    else:
        light = 2 * grain + 3 * np.sin(x * 6.28)
    return np.clip(COLOURS[role] + light[..., None], 0, 255).astype("u1")


def register(item, origin, guide):
    """Keep the three-dimensional survey independent of asset selection."""
    bases = np.array(item["supports"], float)
    profile = np.array(item["profile"], float)
    _require(
        re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", item["id"])
        and item["source"].strip()
        and item["confidence"] in {"medium", "medium-high", "high"}
        and bases.ndim == profile.ndim == 2
        and bases.shape[1] == profile.shape[1] == 3
        and np.isfinite(bases).all()
        and np.isfinite(profile).all()
        and 1 <= len(bases) <= 2
        and 2 <= len(profile) <= 16,
        "Invalid fixture survey or missing evidence",
    )
    centre = sh.Point(bases[:, :2].mean(0))
    _require(
        abs(guide.project(centre) - item["guide_m"]) < 0.5
        and guide.distance(centre) <= 40,
        "Fixture guide registration",
    )
    return tuple(acr._ir(p - [*origin, 0.0], 0.0) for p in (bases, profile))


def tube(a, b, radius):
    """Hexagonal upright or arm segment. Each end extends through its joint."""
    delta = b - a
    length = np.linalg.norm(delta)
    _require(length > 0.045, "Degenerate fixture tube")
    d = delta / length
    axis = np.cross(d, [1.0, 0.0, 0.0] if abs(d[0]) < 0.8 else [0.0, 0.0, 1.0])
    axis /= np.linalg.norm(axis)
    angle = np.linspace(0, 2 * np.pi, 7)[:, None]
    rim = radius * (np.cos(angle) * axis + np.sin(angle) * np.cross(d, axis))
    return "metal", a + rim - 0.035 * d, delta + 0.07 * d, 0.6


def mast(base, profile):
    """The housing ends at the arm tip. Its section and finish are inferred."""
    run = profile[-1] - profile[0]
    run[1] = 0.0
    _require(
        np.linalg.norm((profile[0] - base)[[0, 2]]) < 0.2
        and 6.5 < profile[0, 1] - base[1] < 12
        and 1.5 < np.linalg.norm(run) < 4.0
        and 0.4 < profile[-1, 1] - profile[0, 1] < 2.4
        and np.all(np.diff(profile[:, 1]) >= 0)
        and np.all(np.linalg.norm(np.diff(profile, axis=0), axis=1) < 1.3),
        "Unsupported mast profile",
    )
    arm = profile - 0.065 * UP
    yield tube(base - 0.20 * UP, arm[0], 0.083)
    yield tube(base - 0.16 * UP, base + 0.36 * UP, 0.108)
    for a, b in itertools.pairwise(arm):
        yield tube(a, b, 0.049)
    forward = run / np.linalg.norm(run)
    half = np.cross(UP, forward) * 0.115
    tip = profile[-1]
    top = np.array(
        [
            tip - half,
            tip + half,
            tip + half - 0.49 * forward,
            tip - half - 0.49 * forward,
            tip - half,
        ]
    )
    yield "metal", top, -0.12 * UP, 0.7
    for h in (0.0, 0.12):
        yield "metal", top[:2] - h * UP, -0.49 * forward, 0.7


def plate(kind, colour, profile):
    """A dull back and rolled rim. The shallow relief clears the uprights."""
    a, b = profile[:2].copy()
    a[1] = b[1]
    width = np.linalg.norm(b - a)
    height = np.ptp(profile[:, 1])
    _require(
        colour in ("indigo", "oxide") and 0.45 < width < 2 and 0.4 < height < 2,
        "Invalid sign dimensions or finish",
    )
    axis = (b - a) / width
    normal = np.cross(UP, axis)
    if kind == "rectangle":
        rim = np.array([a, b, b - height * UP, a - height * UP, a])
        yield "metal", rim + 0.01 * normal, 0.039 * normal, 1.0
        yield "metal", rim[:2] + 0.01 * normal, -height * UP, 1.0
        yield colour, rim[:2] + 0.046 * normal, -height * UP, width
        # A narrow return covers the edge of the enamel on all four sides.
        for left, right in itertools.pairwise(rim):
            line = np.array([left, right]) + 0.049 * normal
            yield (
                "metal",
                line,
                np.cross(normal, right - left) * (0.018 / np.linalg.norm(right - left)),
                1.0,
            )
        return
    tip = profile[-1]
    _require(
        np.isclose(profile[0, 1], b[1])
        and tip[1] < b[1]
        and np.linalg.norm(tip + height * UP - (a + b) / 2) < 0.055,
        "Malformed triangular panel",
    )
    # Native strips are parallelograms. Inscribe narrow courses and bridge
    # the stair steps with a continuous folded rim on the two sloping edges.
    n = 16
    top = np.array([a, b])
    for material, depth in [(colour, 0.046), ("metal", 0.01)]:
        for i in range(1, n):
            yield (
                material,
                tip + (top - tip) * i / n + depth * normal,
                UP * height / n,
                1.0,
            )
        extra = 0.003 if material == colour else -0.003
        for end, inward in [(a, axis), (b, -axis)]:
            line = np.array([end, tip]) + (depth + extra) * normal
            yield "metal", line, inward * (width / (2 * n) + 0.004), 1.0
    yield "metal", top + 0.049 * normal, -0.022 * UP, 1.0
    yield "metal", np.array([a, b, tip, a]) + 0.007 * normal, 0.042 * normal, 1.0


def parts(item, bases, profile, ground):
    """Bury only the feet. Neither the road nor the measured tops are moved."""
    _require(
        len(ground) == len(bases)
        and np.isfinite(ground).all()
        and np.max(abs(ground - bases[:, 1])) <= 0.45,
        "Missing or inconsistent fixture ground",
    )
    feet = bases.copy()
    feet[:, 1] = ground
    kind = item["kind"]
    if kind == "mast":
        _require(len(feet) == 1 and len(profile) >= 3, "Invalid mast survey")
        yield from mast(feet[0], profile)
        return
    _require(
        (kind == "rectangle" and len(profile) == 2 and profile[0, 1] < profile[1, 1])
        or (kind == "inverted_triangle" and len(profile) == 3),
        "Unknown fixture geometry",
    )
    rail = sh.LineString(profile[:2, [0, 2]])
    _require(
        all(rail.distance(sh.Point(p[[0, 2]])) < 0.045 for p in feet)
        and 0.5 < profile[:, 1].min() - ground.max() < 3.0
        and profile[:, 1].max() - ground.min() < 4.5,
        "Sign does not meet its supports",
    )
    for p in feet:
        yield tube(p - 0.18 * UP, p + (profile[:, 1].max() - p[1] - 0.09) * UP, 0.032)
    yield from plate(kind, item["finish"], profile)


def obstacles(objects, *, island=False):
    """Test already placed strips and trees. Keep later planting outside item hulls."""
    if __package__:
        from .landmarks import strip_xz
    else:
        from landmarks import strip_xz
    for item in objects["instances"]:
        t = objects["templates"][item["template"]]
        if island and item["template"].startswith("touge_island_"):
            # The complete surveyed footprint is checked per fixture below.
            continue
        if "acr_strip" in t:
            if t["acr_strip"]["texture"] != "render/touge_lake.dds":
                yield sh.MultiPoint(strip_xz(t, item)).convex_hull
        else:
            # Tree placement caps the sum of crown radius and gate distance
            # at 44 m. Use this loose upper bound rather than inspect assets.
            p = np.asarray(item["transform"]["position"])[[0, 2]]
            yield sh.Point(p).buffer(44.0)


def island_obstacle(island, item, bases, profile):
    """Reserve the planting bed except for explicitly surveyed supports."""
    footprint = sh.Polygon(island["footprint_xz"])
    seat = island["supports"].get(item["id"])
    if seat is None:
        return [footprint]
    _require(
        item["kind"] in ("rectangle", "inverted_triangle")
        and np.allclose(bases[:, [0, 2]], seat["supports_xz"], rtol=0, atol=1e-5)
        and footprint.buffer(-0.23).covers(sh.MultiPoint(bases[:, [0, 2]]))
        and profile[:, 1].min() - max(seat["top_z_m"]) > 0.55,
        "Moved or buried island sign",
    )
    return []


def clearance(strips, road, grid, gate_tree, occupied):
    """Separate shaft/plate clearance from any arm above the through lane."""
    footprints = []
    side, overhead = np.inf, np.inf
    for role, p, d, repeat in strips:
        v = np.vstack([p, p + d])
        _require(
            role in COLOURS and np.isfinite(v).all() and repeat > 0,
            "Invalid fixture strip",
        )
        hull = sh.MultiPoint(v[:, [0, 2]]).convex_hull
        footprints.append(hull)
        margin = road.distance(hull)
        if margin >= 1.0:
            side = min(side, margin)
            continue
        x, z, X, Z = hull.bounds
        rim = grid[:, [0, -1]]
        mask = (
            (rim[:, :, 0].min(1) < X + 2)
            & (rim[:, :, 0].max(1) > x - 2)
            & (rim[:, :, 2].min(1) < Z + 2)
            & (rim[:, :, 2].max(1) > z - 2)
        )
        _require(mask.any(), "No nearby lane for overhead check")
        gap = v[:, 1].min() - grid[mask, :, 1].max()
        _require(gap > 5.5, "Fixture inside driving envelope")
        overhead = min(overhead, gap)
    plan = sh.GeometryCollection(footprints).convex_hull.buffer(0.025, quad_segs=2)
    _require(
        np.isfinite(side) and gate_tree.query(sh.get_coordinates(plan))[0].max() < 43.5,
        "Invalid fixture gate or park clearance",
    )
    _require(
        not len(occupied) or sh.distance(occupied, plan).min() > 0.20,
        "Fixture overlaps existing scenery or vegetation",
    )
    return (
        plan,
        round(float(side), 3),
        round(float(overhead), 3) if np.isfinite(overhead) else None,
    )


def strip_digest(objects):
    """Bind clearance results to the exact profiles and 3D transforms."""
    strips = {
        i["id"]: [objects["templates"][i["template"]]["acr_strip"], i["transform"]]
        for i in objects["instances"]
        if i["template"].startswith(PREFIX)
    }
    raw = json.dumps(strips, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def add_fixtures(stage_dir: Path, folder: Path):
    """Opt-in after prepared scenery, before generating dependent render layers."""
    path = ROOT / "routes" / (folder.name + ".fixtures.toml")
    if not path.is_file():
        return {"enabled": False}
    from acr_map_generator.export import dds
    from roadside import _strip, ensure_objects
    from trees import _heights

    cfg = tomllib.loads(path.read_text(encoding="utf8"))
    guide = path.with_name(cfg["guide"] + ".geojson")
    _require(
        cfg["credit"].strip()
        and project.sha(guide) == cfg["guide_sha256"]
        and project.sha(guide.with_suffix(".lanes.toml")) == cfg["lanes_sha256"],
        "Unregistered fixtures",
    )
    stage, doc, data = terrain_ir._read(stage_dir)
    meta = stage["validation"]
    ref = stage["coordinates"]["origin"]
    _require(
        stage["id"] == folder.name
        and "fixtures" not in meta
        and ref["crs"] == "EPSG:6676"
        and stage["respawn"]["method"] == "gates",
        "Wrong or repeated fixture stage",
    )
    origin = [ref["easting"], ref["northing"]]
    v, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    land, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    with np.load(folder / "mesh.npz") as mesh:
        _require(
            np.allclose(origin, mesh["origin"][:2], atol=1e-6, rtol=0)
            and acr._position_digest(v[:count]) == meta["position_sha256"]
            and np.array_equal(
                v[:count], acr._ir(mesh["vertices"], mesh["origin"][2]).astype("<f4")
            )
            and acr._position_digest(land) == meta["terrain"]["position_sha256"],
            "Stale fixture registration",
        )
    grid = v[:count].reshape(-1, meta["columns"], 3)
    pavement = sh.Polygon(perimeter(grid)[:, [0, 2]])
    entries = cfg["fixture"]
    _require(
        pavement.is_valid
        and entries
        and len({i["id"] for i in entries}) == len(entries),
        "Invalid pavement or duplicate fixture",
    )
    line = route(guide)
    surveyed = [register(i, origin, line) for i in entries]
    xy = np.vstack([b[:, [0, 2]] for b, _ in surveyed])
    ground = _heights(xy, land, faces)
    obj = ensure_objects(stage, stage_dir)
    island = meta.get("island")
    blocked = list(obstacles(obj, island=island is not None))
    gates = cKDTree(np.asarray(stage["centreline"])[:, [0, 2]])
    totals = Counter()
    records = []
    n = 0
    for item, (bases, profile) in zip(entries, surveyed, strict=True):
        levels, ground = ground[: len(bases)], ground[len(bases) :]
        strips = list(parts(item, bases, profile, levels))
        occupied = blocked
        if island is not None:
            occupied = blocked + island_obstacle(island, item, bases, profile)
        plan, side, headroom = clearance(strips, pavement, grid, gates, occupied)
        blocked.append(plan)
        records.append(
            {
                "id": item["id"],
                "kind": item["kind"],
                "source": item["source"],
                "confidence": item["confidence"],
                "footprint_xz": sh.get_coordinates(plan).round(6).tolist(),
                "supports_xz": bases[:, [0, 2]].round(6).tolist(),
                "ground_minus_survey_m": (levels - bases[:, 1]).round(3).tolist(),
                "side_clearance_m": side,
                "overhead_m": headroom,
            }
        )
        for role, p, d, repeat in strips:
            key = f"{PREFIX}{item['id']}_{n:04d}"
            _require(key not in obj["templates"], "Duplicate fixture strip")
            t, instance = _strip(key, role, p, d, repeat)
            t["source"] = SOURCE
            t["acr_strip"]["texture"] = f"render/{PREFIX}{role}.dds"
            obj["templates"][key] = t
            obj["instances"].append(instance)
            totals[role] += 4 * (len(p) - 1)
            n += 1
    for key in ("instances_total", "instances_in_corridor"):
        obj[key] += n
    paths = {k: stage_dir / "render" / f"{PREFIX}{k}.dds" for k in totals}
    _require(not any(v.exists() for v in paths.values()), "Existing fixture texture")
    for role, output in paths.items():
        dds.write_bc1_dds(output, texture(role))
    summary = {
        "enabled": True,
        "collision": False,
        "emissive": False,
        "source": cfg["credit"],
        "source_sha256": project.sha(path),
        "strip_sha256": strip_digest(obj),
        "items": records,
        "strips": n,
        "triangles": dict(totals),
        "side_clearance_m": min(i["side_clearance_m"] for i in records),
        "overhead_m": min(
            (i["overhead_m"] for i in records if i["overhead_m"] is not None),
            default=None,
        ),
    }
    meta["fixtures"] = summary
    write_json(stage_dir / "stage.json", stage)
    return summary


def verify_fixtures(stage, report):
    """Check instance count, actual decoration footprints, appearances and replay."""
    summary = stage["validation"].get("fixtures")
    obj = stage.get("objects") or {}
    templates = {
        k: t for k, t in obj.get("templates", {}).items() if k.startswith(PREFIX)
    }
    placed = [i for i in obj.get("instances", []) if i["template"].startswith(PREFIX)]
    if summary is None:
        _require(not templates and not placed, "Unregistered fixture objects")
        return {"enabled": False}
    if __package__:
        from .landmarks import check_cameras, strip_xz
    else:
        from landmarks import check_cameras, strip_xz
    records = summary["items"]
    _require(
        stage["id"] == report["stage"]
        and summary["enabled"] is True
        and summary["collision"] is False
        and summary["emissive"] is False
        and records
        and all(
            r["side_clearance_m"] >= 1.0
            and (r["overhead_m"] is None or r["overhead_m"] > 5.5)
            for r in records
        ),
        "Invalid fixture clearance, stage or collision state",
    )
    _require(
        len(templates) == len(placed) == summary["strips"] > 0
        and {i["template"] for i in placed} == set(templates)
        and all(i["template"] == i["id"] for i in placed),
        "Missing or duplicate fixture instance",
    )
    visuals = report["cell"]["visuals"].get("objects") or {}
    totals = Counter()
    plans = {r["id"]: sh.Polygon(r["footprint_xz"]) for r in records}
    seen = set()
    for instance in placed:
        name = instance["id"]
        t = templates[name]
        _require(
            t.get("source") == SOURCE
            and t.get("decor") is True
            and "acr_strip" in t
            and not any(b["shapes"] for b in t["bodies"]),
            "Fixture collider or invalid strip",
        )
        strip = t["acr_strip"]
        _require(
            visuals.get("templates", {}).get(name) == "strip"
            and len(strip["line"]) >= 2
            and strip["height_m"] > 0
            and strip["repeat_m"] > 0,
            "Lost fixture strip",
        )
        totals[strip["texture"]] += 4 * (len(strip["line"]) - 1)
        key = name.removeprefix(PREFIX).rsplit("_", 1)[0]
        _require(
            key in plans and sh.contains_xy(plans[key], *strip_xz(t, instance).T).all(),
            "Moved fixture strip",
        )
        seen.add(key)
    _require(strip_digest(obj) == summary["strip_sha256"], "Stale fixture clearance")
    expected = {
        f"render/{PREFIX}{role}.dds": n for role, n in summary["triangles"].items()
    }
    _require(
        seen == set(plans)
        and len(seen) == len(records)
        and totals == expected
        and set(summary["triangles"]) <= COLOURS.keys(),
        "Incorrect fixture totals",
    )
    for path, n in expected.items():
        _require(
            visuals.get("strip:" + path) == f"{n} triangles, {path} through a MIC",
            "Missing or untextured fixture geometry",
        )
    outlines = [{"eaves_xz": r["footprint_xz"]} for r in records]
    distance = check_cameras(outlines, np.array(stage["centreline"]), report)
    return {**summary, "replay_plan_clearance_m": distance}


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    prepared, report = map(Path, sys.argv[1:])
    print(
        "Fixtures",
        verify_fixtures(
            json.loads((prepared / "stage.json").read_bytes()),
            json.loads(report.read_bytes()),
        ),
    )
