"""Optional non-solid utility poles and measured wire curves, EPSG:6676 and LAS m."""

import argparse
import hashlib
import json
import re
import sys
import tomllib
import zipfile
from collections import Counter
from pathlib import Path

import laspy
import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from touge import acr, project, road, survey, terrain_ir, width
from touge.acr import _require
from touge.terrain import perimeter

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from integrations import drive_clearance, fixtures, marker_builder, roadside
from scripts.check_gutters import heights

PREFIX = "touge_utility_"
UP = np.array([0.0, 1.0, 0.0])
RADIUS = 0.17
WIRE = 0.044


def _digest(data):
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def cloud(cfg, xy):
    """Read only the reviewed airborne sheet, retaining classification and strip ID."""
    code = cfg["tile"]
    _require(re.fullmatch(r"\d\d[A-Z]{2}\d{4}", code), "Unknown LP tile")
    path = (
        ROOT
        / "data/raw/2019/LP/Ground"
        / code[:2]
        / code[2:4]
        / code[4:6]
        / (code + ".zip")
    )
    _require(project.sha(path) == cfg["archive_sha256"], "Wrong utility LP archive")
    chunks = []
    with zipfile.ZipFile(path) as z, z.open(code + ".las") as raw, laspy.open(raw) as f:
        for chunk in f.chunk_iterator(500_000):
            en = np.c_[chunk.x, chunk.y]
            ids = np.flatnonzero(
                np.all((en >= xy.min(0) - 1) & (en <= xy.max(0) + 1), axis=1)
            )
            if len(ids):
                chunks.append(
                    np.c_[
                        en[ids],
                        np.asarray(chunk.z)[ids],
                        np.asarray(chunk.classification)[ids],
                        chunk.point_source_id[ids],
                    ]
                )
    _require(chunks, "No utility returns")
    return np.vstack(chunks)


def _model(t):
    return np.column_stack((1 - t, t, -4 * t * (1 - t)))


def _wire_params(xy, item):
    j = item["i"]
    _require(type(j) is int and 0 <= j < len(xy) - 1, "Unknown utility support")
    a, b = xy[j : j + 2]
    length = np.linalg.norm(b - a)
    lateral = np.asarray(item["offset_m"], float)
    z = np.asarray([*item["level_m"], item["sag_m"]], float)
    _require(
        12 < length < 65
        and lateral.shape == (2,)
        and z.shape == (3,)
        and np.max(abs(lateral)) <= 0.45
        and 0.10 <= z[2] <= 2.5
        and np.isfinite(z).all(),
        "Invalid utility span",
    )
    u = (b - a) / length
    return a, b, length, u, np.array([-u[1], u[0]]), lateral, z


def curve(xy, item):
    """Piecewise linear approximation with at most 10 mm vertical chord error."""
    a, b, _, _, normal, v, z = _wire_params(xy, item)
    count = max(6, int(np.ceil(np.sqrt(z[2] / 0.01))))
    design = _model(np.linspace(0, 1, count + 1))
    ends = np.stack((a, b)) + v[:, None] * normal
    return np.c_[design[:, :2] @ ends, design @ z]


def _hits(rows, flights, expected, minimum):
    by_flight = [int(np.count_nonzero(rows[:, 4] == k)) for k in flights]
    _require(
        by_flight == expected
        and min(by_flight) >= minimum
        and sum(by_flight) == len(rows),
        "Changed utility flight support",
    )
    return by_flight


def detect(cfg, pts):
    """Measure vertical stacks and fit each reviewed suspension trace twice."""
    poles, wires, flights = cfg["pole"], cfg["wire"], cfg["flights"]
    foot = np.array([i["foot"] for i in poles], float)
    xy = foot[:, :2]
    _require(
        len(set(flights)) == len(flights) == 2
        and len(poles) >= 2
        and foot.shape == (len(poles), 3)
        and np.isfinite(foot).all()
        and {i["i"] for i in wires} == set(range(len(poles) - 1)),
        "Incomplete utility chain",
    )
    tree = cKDTree(pts[:, :2])
    stacks, spans, levels = [], [], []
    for pole, centre in zip(poles, foot, strict=True):
        rows = pts[tree.query_ball_point(centre[:2], 0.29)]
        ground = rows[rows[:, 3] == 2, 2]
        _require(
            len(ground) and abs(np.median(ground) - centre[2]) < 0.003,
            "Utility pole ground changed",
        )
        high = rows[(rows[:, 3] == 1) & (rows[:, 2] > centre[2] + 0.8)]
        hits = _hits(high, flights, pole["hits"], 8)
        bins = len(np.unique(np.floor(high[:, 2] - centre[2])))
        _require(
            8 < pole["cap_m"] - centre[2] < 14
            and abs(high[:, 2].max() - pole["cap_m"]) < 0.05
            and bins >= 9,
            "Insufficient vertical utility support",
        )
        stacks.append({"hits": hits, "vertical_bins": bins, "ground_hits": len(ground)})
        levels.append(high[:, 2])

    used = np.zeros(len(pts), bool)
    for item in wires:
        a, b, length, u, normal, v, z = _wire_params(xy, item)
        contacts = []
        for k, h in enumerate(z[:2], item["i"]):
            observed = abs(levels[k] - h)
            _require(
                observed.min() < 0.36 and (observed < 0.5).sum() >= 2,
                "No observed pole height near wire attachment",
            )
            contacts.append(round(float(observed.min()), 4))
        ids = np.array(tree.query_ball_point((a + b) * 0.5, length * 0.5), dtype=int)
        delta = pts[ids, :2] - a
        t = (delta @ u) / length
        lateral = delta @ normal
        design = _model(t)
        dv = lateral - design[:, :2] @ v
        dz = pts[ids, 2] - design @ z
        ok = (
            (pts[ids, 3] == 1)
            & (t * length > 0.85)
            & ((1 - t) * length > 0.85)
            & (abs(dv) < 0.10)
            & (abs(dz) < 0.10)
        )
        rows = pts[ids[ok]]
        hits = _hits(rows, flights, item["hits"], 20)
        _require(not used[ids[ok]].any(), "Repeated utility returns")
        used[ids[ok]] = True
        error = []
        gaps = []
        for flight in flights:
            mask = ok & (pts[ids, 4] == flight)
            gaps.append(float(np.diff(np.r_[0, np.sort(t[mask]), 1]).max() * length))
            # Max errors on [0,1] are bounded by the sum of coefficient errors.
            f = design[mask]
            off = np.linalg.lstsq(f[:, :2], dv[mask], rcond=None)[0]
            height = np.linalg.lstsq(f, dz[mask], rcond=None)[0]
            error.append(
                float(np.hypot(abs(off).max(), abs(height[:2]).max() + abs(height[2])))
            )
        _require(
            max(gaps) < 6 and max(error) < 0.15, "Unconfirmed utility wire profile"
        )
        spans.append(
            {
                "hits": hits,
                "nearest_shaft_level_m": contacts,
                "largest_gaps_m": np.round(gaps, 4).tolist(),
                "fit_error_bounds_m": np.round(error, 4).tolist(),
            }
        )
    return {"poles": stacks, "wires": spans}


def approved(cfg):
    """Keep withheld poles and incident wires out of every geometry pass."""
    end = cfg["last_drawn_pole"]
    _require(
        type(end) is int and 1 <= end < len(cfg["pole"]), "Invalid utility terminal"
    )
    poles = cfg["pole"][: end + 1]
    if "terminal" in cfg:
        poles[-1] = {**poles[-1], **cfg["terminal"]}
    return {
        **cfg,
        "pole": poles,
        "wire": [w for w in cfg["wire"] if w["i"] < end],
    }


def register(cfg, folder, origin):
    """Independently check the guide, fitted frame, warnings and LP evidence."""
    guide = ROOT / "routes" / (cfg["guide"] + ".geojson")
    _require(
        project.sha(guide) == cfg["guide_sha256"]
        and project.sha(guide.with_suffix(".lanes.toml")) == cfg["lanes_sha256"]
        and cfg["credit"].strip(),
        "Changed utility reference",
    )
    line = survey.route(guide)
    foot = np.array([i["foot"] for i in cfg["pole"]], float)
    xy = foot[:, :2]
    with np.load(folder / "road.npz") as r:
        idx, along, _ = road.project(r["xy"], xy)
        stations = r["s"][idx] + along
        _require(
            width.frame_id(r) == cfg["frame"]
            and np.all(np.diff(stations) > 0)
            and all(
                abs(s - i["station_m"]) < 0.01
                and abs(line.project(sh.Point(p)) - i["guide_m"]) < 0.01
                for i, p, s in zip(cfg["pole"], xy, stations, strict=True)
            ),
            "Stale utility coordinates",
        )
        flags = r["flags"]
        if "terminal" in cfg:
            tip = cfg["terminal"]
            pos = np.array(tip["foot"][:2])
            final, ds, _ = road.project(r["xy"], pos[None, :])
            _require(
                abs(r["s"][final[0]] + ds[0] - tip["station_m"]) < 0.01
                and abs(line.project(sh.Point(pos)) - tip["guide_m"]) < 0.01,
                "Stale terminal shaft position",
            )
    pts = cloud(cfg, xy)
    audit = detect(cfg, pts)
    if "terminal" in cfg:
        from integrations import utility_camera

        audit["terminal"] = utility_camera.fit_shaft(cfg, pts)
        audit["terminal"]["road_flags"] = flags[final[0]].tolist()
    for rec, k in zip(audit["poles"], idx, strict=True):
        rec["road_flags"] = flags[k].tolist()
    cfg = approved(cfg)
    shift = np.r_[origin, 0.0]
    roots = acr._ir(np.array([i["foot"] for i in cfg["pole"]]) - shift, 0)
    paths = [acr._ir(curve(xy, i) - shift, 0) for i in cfg["wire"]]
    return roots, paths, audit


def parts(cfg, roots, paths):
    """Make two crossed ribbons per conductor and seat their ends on the shafts."""
    for root, item in zip(roots, cfg["pole"], strict=True):
        cap = root.copy()
        cap[1] = item["cap_m"]
        angle = np.linspace(0, 2 * np.pi, 9)
        rim = np.c_[np.cos(angle), np.zeros_like(angle), np.sin(angle)] * item.get(
            "radius_m", RADIUS
        )
        yield "cap", cap + rim, root - cap - 0.19 * UP, 0.9
    brackets = []
    for path, item in zip(paths, cfg["wire"], strict=True):
        for j, tip in enumerate(path[[0, -1]], item["i"]):
            offset = tip - roots[j]
            offset[1] = 0
            _require(
                4.0 < tip[1] - roots[j, 1]
                and tip[1] + WIRE / 2 < cfg["pole"][j]["cap_m"]
                and np.linalg.norm(offset) < 0.46,
                "Unsupported utility attachment",
            )
            # Incoming and outgoing fits meet within a common mounting
            # sleeve. Keep both surveyed endpoints, without doubled faces.
            if np.linalg.norm(offset) > cfg["pole"][j].get(
                "radius_m", RADIUS
            ) * 0.75 and all(np.linalg.norm(tip - prior) > 0.025 for prior in brackets):
                brackets.append(tip)
                _, ring, d, repeat = fixtures.tube(tip - offset, tip, 0.047)
                yield "cap", ring, d, repeat
        normal = np.cross(UP, path[-1] - path[0])
        for axis in [UP, normal / np.linalg.norm(normal)]:
            yield "cable", path + 0.5 * WIRE * axis, -WIRE * axis, 1.5


def _selection(obj, *, utility=True):
    """Exclude water and later plantings from the original furniture digest."""
    result = {}
    for instance in obj["instances"]:
        name = instance["template"]
        if name.startswith(PREFIX) != utility:
            continue
        t = obj["templates"][name]
        if not utility and (
            "acr_strip" not in t or t["acr_strip"]["texture"] == "render/touge_lake.dds"
        ):
            continue
        _require(
            name == instance["id"] and name not in result,
            "Repeated utility or furniture",
        )
        result[name] = (t, instance)
    return result


def _quads(selection):
    for template, instance in selection.values():
        spec = template["acr_strip"]
        pose = instance["transform"]
        _require(
            pose["scale"] == [1, 1, 1] and pose["matrix"] is None,
            "Scaled utility or furniture",
        )
        rot = Rotation.from_quat(pose["rotation"])
        a = rot.apply(spec["line"]) + pose["position"]
        b = a - rot.apply(UP * spec["height_m"])
        yield np.stack((a[:-1], a[1:], b[1:], b[:-1]), axis=1)


def _contacts(roots, land, faces, radius=RADIUS):
    """Check centres and the full octagonal rim on both terrain versions."""
    angle = np.arange(8) * np.pi / 4
    rim = np.vstack(([0.0, 0.0], np.c_[np.cos(angle), np.sin(angle)] * radius))
    xy = (roots[:, None, [0, 2]] + rim).reshape(-1, 2)
    near = np.all(
        (land[:, [0, 2]] >= xy.min(0) - 15) & (land[:, [0, 2]] <= xy.max(0) + 15),
        axis=1,
    )
    levels = heights(xy, land, faces[near[faces].any(axis=1)]).reshape(len(roots), -1)
    error = levels - roots[:, 1:2]
    _require(
        np.isfinite(error).all() and np.max(abs(error)) < 0.16,
        "Missing or displaced utility terrain",
    )
    return np.round(error[:, 0], 4).tolist()


def _markers(roots, xz, radius, shaft=RADIUS):
    _require(len(xz) > 0 and np.isfinite(xz).all(), "Missing utility marker positions")
    gap = cKDTree(xz).query(roots[:, [0, 2]])[0].min() - radius - shaft
    _require(gap > 0.25, "Utility support near marker")
    return round(float(gap), 4)


def clearance(stage, grid, roots, selection, radius=RADIUS):
    """Check actual serialized cable edges above the full surveyed road ribbon."""
    horizontal = roots[:, [0, 2]]
    pavement = sh.Polygon(perimeter(grid)[:, [0, 2]])
    _require(pavement.is_valid, "Invalid utility road footprint")
    edge = sh.distance(pavement, sh.points(horizontal)).min() - radius
    _require(edge >= 1, "Utility support inside road reserve")
    quad = np.vstack(list(_quads(selection)))
    projected = sh.convex_hull(sh.multipoints(quad[:, :, [0, 2]]))
    gate = cKDTree(np.array(stage["centreline"])[:, [0, 2]])
    _require(
        gate.query(quad[:, :, [0, 2]].reshape(-1, 2))[0].max() < 43,
        "Utility outside stage corridor",
    )
    overhead = []
    lo = np.minimum(grid[:-1].min(1), grid[1:].min(1))
    hi = np.maximum(grid[:-1].max(1), grid[1:].max(1))
    for faces, plan in zip(quad, projected, strict=True):
        if pavement.distance(plan) >= 1:
            continue
        x, z, X, Z = plan.bounds
        # Bound the full neighbouring cell, including edges that cross the
        # footprint with all four vertices outside it.
        near = (
            (lo[:, 0] <= X + 1)
            & (hi[:, 0] >= x - 1)
            & (lo[:, 2] <= Z + 1)
            & (hi[:, 2] >= z - 1)
        )
        _require(
            near.any() and faces[:, 1].min() - hi[near, 1].max() > 5.5,
            "Low utility wire over road",
        )
        overhead.append(float(faces[:, 1].min() - hi[near, 1].max()))
    obj = stage["objects"]
    # Plan may overlap a low rail or barrier below a wire. Test full 3D
    # intervals for those pairs. All posts must remain clear even in plan.
    furniture = np.vstack(list(_quads(_selection(obj, utility=False))))
    blocks = sh.convex_hull(sh.multipoints(furniture[:, :, [0, 2]]))
    tree = sh.STRtree(blocks)
    gap = (
        tree.query_nearest(sh.points(horizontal), return_distance=True)[1].min()
        - radius
    )
    _require(gap > 0.20, "Utility support conflicts with furniture")
    i, j = tree.query(projected, predicate="dwithin", distance=0.20)
    _require(
        np.all(
            (quad[i, :, 1].min(1) > furniture[j, :, 1].max(1) + 0.20)
            | (furniture[j, :, 1].min(1) > quad[i, :, 1].max(1) + 0.20)
        ),
        "Utility wire conflicts with furniture",
    )
    stems = [
        i["transform"]["position"]
        for i in obj["instances"]
        if "acr_strip" not in obj["templates"][i["template"]]
    ]
    stem_gap = None
    if stems:
        points = sh.points(np.asarray(stems)[:, [0, 2]])
        stem_gap = (
            sh.STRtree(points).query_nearest(projected, return_distance=True)[1].min()
        )
        _require(stem_gap > 1, "Utility conflicts with tree stem")
    edges = np.array([p for _, _, p in marker_builder.gate_points(stage)])[:, [0, 2]]
    return {
        "edge_m": round(float(edge), 4),
        "overhead_m": round(min(overhead), 4) if overhead else None,
        "furniture_m": round(float(gap), 4),
        "stem_m": round(float(stem_gap), 4) if stems else None,
        "marker_reserve_m": _markers(
            roots, edges, marker_builder.RADIUS + 0.75, radius
        ),
    }


def generate(cfg, roots, paths):
    drawn = {}
    counts = Counter()
    for k, (role, line, delta, repeat) in enumerate(parts(cfg, roots, paths)):
        key = f"{PREFIX}{k:04d}"
        drawn[key] = roadside._strip(key, role, line, delta, repeat)
        counts[role] += 4 * (len(line) - 1)
    return drawn, dict(counts)


def add_utility(stage_dir: Path, folder: Path, *, camera=None):
    """After fixtures, before horizon, planting, marker, surface or apron hashes."""
    path = ROOT / "routes" / (folder.name + ".utility.toml")
    if not path.is_file():
        return {"enabled": False}
    cfg = tomllib.loads(path.read_text("utf-8"))
    if camera is not None:
        cfg["last_drawn_pole"] = camera["last_drawn_pole"]
        cfg["terminal"] = camera["terminal"]
    radius = cfg.get("terminal", {}).get("radius_m", RADIUS)
    stage, doc, data = terrain_ir._read(stage_dir)
    meta = stage["validation"]
    obj = stage["objects"]
    ref = stage["coordinates"]["origin"]
    _require(
        stage["id"] == folder.name
        and ref["crs"] == "EPSG:6676"
        and "utility" not in meta
        and "native_cover" not in meta
        and not any(k.startswith(PREFIX) for k in obj["templates"]),
        "Wrong or repeated utility stage",
    )
    origin = [ref["easting"], ref["northing"]]
    v, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    land, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    with np.load(folder / "mesh.npz") as mesh:
        _require(
            np.allclose(origin, mesh["origin"][:2], rtol=0, atol=1e-6)
            and np.array_equal(
                v[:count], acr._ir(mesh["vertices"], mesh["origin"][2]).astype("<f4")
            )
            and acr._position_digest(v[:count]) == meta["position_sha256"]
            and acr._position_digest(land) == meta["terrain"]["position_sha256"]
            and project.sha(folder / "scenery.geojson")
            == meta["roadside"]["scenery_sha256"],
            "Stale utility registration",
        )
    roots, paths, audit = register(cfg, folder, origin)
    selection, counts = generate(approved(cfg), roots, paths)
    _require(
        counts.keys() <= meta["roadside"]["triangles"].keys(),
        "Missing shared utility materials",
    )
    result = {
        "enabled": True,
        "collision": False,
        "source": cfg["credit"],
        "source_sha256": project.sha(path),
        "archive_sha256": cfg["archive_sha256"],
        "collision_sha256": project.sha(stage_dir / "collision.glb"),
        "scenery_sha256": meta["roadside"]["scenery_sha256"],
        "furniture_sha256": _digest(_selection(obj, utility=False)),
        "strip_sha256": _digest(selection),
        "strips": len(selection),
        "triangles": counts,
        "material_sha256": {
            k: project.sha(stage_dir / "render" / f"touge_side_{k}.dds") for k in counts
        },
        "roots": roots.tolist(),
        "drawn_wires": len(paths),
        "flight_ids": cfg["flights"],
        "support": audit,
        "ground_minus_survey_m": _contacts(roots, land, faces, radius),
        "clearance": clearance(
            stage, v[:count].reshape(-1, meta["columns"], 3), roots, selection, radius
        ),
    }
    if camera is not None:
        result["camera"] = camera
    for key, (template, instance) in selection.items():
        obj["templates"][key] = template
        obj["instances"].append(instance)
    for field in ("instances_total", "instances_in_corridor"):
        obj[field] += len(selection)
    if cfg["credit"] not in stage["sources"]["attribution"]:
        stage["sources"]["attribution"].append(cfg["credit"])
    meta["utility"] = result
    survey.write_json(stage_dir / "stage.json", stage)
    return result


def combined_totals(meta):
    """The builder groups by DDS pathname across independently verified sets."""
    result = Counter(meta["roadside"]["triangles"])
    extra = meta.get("utility", {}).get("triangles", {})
    _require(
        not extra
        or (
            set(extra) == {"cap", "cable"}
            and extra.keys() <= result.keys()
            and all(type(n) is int and n > 0 for n in extra.values())
        ),
        "Invalid pooled utility triangles",
    )
    result.update(extra)
    if "path_fence" in meta:
        counts = meta["path_fence"].get("triangles", {})
        _require(
            set(counts) == {"cable"}
            and "cable" in result
            and type(counts["cable"]) is int
            and counts["cable"] > 0,
            "Invalid pooled path fence triangles",
        )
        result.update(counts)
    return dict(result)


def _replay(stage, report, selection, roots, radius=RADIUS):
    eyes = drive_clearance.replay_cameras(report)
    centers = np.array(stage["centreline"])
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(centers, axis=0), axis=1))]
    at = [c["at_m"] for c in report["cell"]["replay_cameras"]["cameras"]]
    targets = np.column_stack([np.interp(at, arc, v) for v in centers.T]) + 0.75 * UP
    rays = sh.linestrings(np.stack([eyes[:, [0, 2]], targets[:, [0, 2]]], axis=1))
    clearance = sh.distance(sh.points(roots[:, [0, 2]])[:, None], rays).min() - radius
    _require(clearance >= 0.5, "Utility support obstructs replay sightline")
    obj = {
        "templates": {k: t for k, (t, _) in selection.items()},
        "instances": [i for _, i in selection.values()],
    }
    _require(
        not drive_clearance.strip_hits({"objects": obj}, eyes, targets),
        "Utility strip obstructs replay ray",
    )
    return {
        "clear_replay_rays": len(eyes),
        "replay_margin_m": round(float(clearance), 4),
    }


def verify_utility(stage, report, markers=None):
    """Reject geometry drift, altered furniture, lost strips and additional collision."""
    meta = stage["validation"]
    obj = stage.get("objects") or {"instances": [], "templates": {}}
    selection = _selection(obj)
    names = {k for k in obj["templates"] if k.startswith(PREFIX)}
    summary = meta.get("utility")
    if summary is None:
        _require(not selection and not names, "Unregistered utility geometry")
        return {"enabled": False}
    _require(
        summary["enabled"] is True
        and summary["collision"] is False
        and stage["id"] == report["stage"]
        and selection.keys() == names
        and len(selection) == summary["strips"] > 0
        and _digest(_selection(obj, utility=False)) == summary["furniture_sha256"]
        and summary["scenery_sha256"] == meta["roadside"]["scenery_sha256"],
        "Utility stage or furniture changed",
    )
    visuals = report["cell"]["visuals"]
    actual = visuals["objects"]
    counts = Counter()
    for key, (t, _) in selection.items():
        _require(
            t["decor"] is True
            and "acr_strip" in t
            and "acr_tape" not in t
            and not any(b["shapes"] for b in t["bodies"])
            and actual["templates"].get(key) == "strip",
            "Missing or solid utility",
        )
        spec = t["acr_strip"]
        role = Path(spec["texture"]).stem.removeprefix("touge_side_")
        _require(
            role in ("cap", "cable")
            and spec["texture"] == f"render/touge_side_{role}.dds"
            and spec["height_m"] > 0
            and spec["repeat_m"] > 0
            and len(spec["line"]) > 1,
            "Wrong utility strip",
        )
        counts[role] += 4 * (len(spec["line"]) - 1)
    _require(
        dict(counts) == summary["triangles"]
        and _digest(selection) == summary["strip_sha256"],
        "Changed utility placement or counts",
    )
    totals = combined_totals(meta)
    for role in counts:
        rel = f"render/touge_side_{role}.dds"
        _require(
            actual.get("strip:" + rel)
            == f"{totals[role]} triangles, {rel} through a MIC",
            "Lost or miscounted utility material",
        )
    roots = np.asarray(summary["roots"])
    radius = summary.get("camera", {}).get("terminal", {}).get("radius_m", RADIUS)
    gap = None
    if markers is not None:
        posts = markers["posts"]
        _require(
            len(posts) == markers["count"] == visuals["edge_posts"]
            and markers["width_m"]
            == visuals["touge_post_width_m"]
            == marker_builder.WIDTH
            and all(i["edge"] == stage["gates"][i["gate"]][i["side"]] for i in posts),
            "Utility marker inventory changed",
        )
        positions = np.array([i["position"] for i in posts])[:, [0, 2]]
        gap = _markers(roots, positions, marker_builder.RADIUS, radius)
    else:
        _require("touge_post_width_m" not in visuals, "Missing utility marker plan")
    return {
        **summary,
        "marker_gap_m": gap,
        **_replay(stage, report, selection, roots, radius),
    }


def check_files(prepared, report, markers=None):
    stage = json.loads((prepared / "stage.json").read_bytes())
    data = json.loads(report.read_bytes())
    if "utility" not in stage["validation"]:
        return verify_utility(stage, data)
    plan = None
    if "touge_post_width_m" in data["cell"]["visuals"]:
        path = markers or report.parents[2] / "touge-markers.json"
        plan = json.loads(path.read_bytes())
        _require(
            plan["stage_sha256"] == project.sha(prepared / "stage.json"),
            "Stale utility marker plan",
        )
    result = verify_utility(stage, data, plan)
    source = ROOT / "routes" / (stage["id"] + ".utility.toml")
    _require(
        result["source_sha256"] == project.sha(source)
        and result["collision_sha256"] == project.sha(prepared / "collision.glb")
        and set(result["material_sha256"]) == set(result["triangles"])
        and all(
            project.sha(prepared / "render" / f"touge_side_{k}.dds") == digest
            for k, digest in result["material_sha256"].items()
        ),
        "Stale utility source, collision or texture",
    )
    # Recreate every strip from the approved geographic observations. The
    # camera check or a matching count alone does not prove exact placement.
    cfg = tomllib.loads(source.read_text("utf-8"))
    if "camera" in result:
        from integrations import utility_camera

        result["camera_review"] = utility_camera.check(prepared, stage, data, plan)
        cfg["last_drawn_pole"] = result["camera"]["last_drawn_pole"]
        cfg["terminal"] = result["camera"]["terminal"]
    ref = stage["coordinates"]["origin"]
    shift = np.array([ref["easting"], ref["northing"], 0.0])
    shown = approved(cfg)
    foot = np.array([i["foot"] for i in shown["pole"]])
    roots = acr._ir(foot - shift, 0)
    chord = np.array([p["foot"][:2] for p in cfg["pole"]])
    paths = [acr._ir(curve(chord, i) - shift, 0) for i in shown["wire"]]
    _require(
        np.array_equal(roots, result["roots"])
        and result["archive_sha256"] == cfg["archive_sha256"]
        and result["drawn_wires"] == len(paths)
        and result["strip_sha256"] == _digest(generate(shown, roots, paths)[0])
        and all(
            [v["hits"] for v in result["support"][k + "s"]]
            == [v["hits"] for v in cfg[k]]
            for k in ("wire", "pole")
        ),
        "Utility survey mismatch",
    )
    mesh = prepared / "render/touge_surface.glb"
    if mesh.exists():
        from integrations import apron

        v, f = terrain_ir._arrays(*apron.glb(mesh), 1, terrain_ir.GRASS)
        result["display_minus_survey_m"] = _contacts(
            roots, v, f, cfg.get("terminal", {}).get("radius_m", RADIUS)
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--markers", type=Path)
    print("Utility spans", check_files(**vars(parser.parse_args())))
