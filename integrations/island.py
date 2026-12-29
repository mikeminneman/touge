"""Optional surveyed splitter island. The driving surface is never edited."""

import hashlib
import itertools
import json
import sys
import tomllib
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.ndimage import gaussian_filter

from touge import acr, aprons, project, terrain_ir
from touge.acr import _require
from touge.survey import route
from touge.terrain import perimeter

PREFIX = "touge_island_"
SOURCE = "Touge surveyed splitter island"
CLEARANCE = 0.30
DOWN = np.array([0.0, 0.0, -1.0])


def texture(role):
    """Original subdued verges and plain concrete. White dashes are on asphalt."""
    rng = np.random.default_rng(4978)
    y, x = (np.indices((128, 128)) + 0.5) / 128
    grain = rng.normal(size=x.shape)
    if role == "grass":
        base = (116, 106, 73)
        shade = 14 * grain + 28 * gaussian_filter(grain, (3.0, 1.3), mode="wrap")
    else:
        _require(role == "kerb", "Unknown island finish")
        base = (139, 134, 124)
        shade = 7 * grain - 15 * y**3 - 18 * (x < 0.012)
    return np.clip(base + shade[..., None], 0, 255).astype("u1")


def replace_median(settings, cfg):
    """Only the single reviewed median may be removed from the in-memory plan."""
    selected = cfg["replace"]
    retained = [
        p for p in settings["median"] if any(p[k] != v for k, v in selected.items())
    ]
    _require(
        set(selected) == {"start", "end", "side"}
        and len(retained) + 1 == len(settings["median"])
        and selected["start"] <= cfg["guide_m"] + 16
        and selected["end"] >= cfg["guide_m"],
        "Missing or ambiguous island median",
    )
    return {**settings, "median": retained}


def outline(cfg):
    survey = np.asarray(cfg["rim"], float)
    original = sh.Polygon(survey[:, :2])
    _require(
        cfg["source"].strip()
        and survey.shape[1] == 3
        and np.isfinite(survey).all()
        and original.is_valid
        and original.exterior.is_ccw
        and 20 < original.area < 160,
        "Invalid surveyed island",
    )
    points = survey.copy()
    for index, left in cfg["setback"]:
        _require(
            0 <= index < len(points) and 0 < left - points[index, 1] <= 0.30,
            "Invalid island setback",
        )
        points[index, 1] = left
    plan = sh.Polygon(points[:, :2])
    _require(
        plan.is_valid
        and original.covers(plan)
        and original.area - plan.area < 0.03 * original.area,
        "Island setback outside survey",
    )
    return points, plan


def fill_z(cfg, uv):
    return sum(
        np.interp(uv[:, i], *np.asarray(cfg[name]).T)
        for i, name in enumerate(("z_u", "dz_v"))
    )


def cut_border(cfg, ring):
    """Split the skirt at the same height knots as every horizontal course."""
    samples = []
    knots = [np.asarray(cfg[k])[:, 0] for k in ("z_u", "dz_v")]
    for a, b in itertools.pairwise(ring):
        samples.append(a)
        j = int(np.argmax(abs(b - a)))
        if abs(b[j] - a[j]) < 0.001:
            continue
        positions = knots[j]
        cuts = positions[
            (positions > min(a[j], b[j]) + 0.00025)
            & (positions < max(a[j], b[j]) - 0.00025)
        ]
        for t in cuts if b[j] > a[j] else cuts[::-1]:
            v = a.copy()
            v[j] = t
            samples.append(v)
    return np.vstack([*samples, ring[-1]])


def courses(cfg, plan):
    """Inset rows of grass tucked under the rim. Shared heights are separable.

    Each strip follows the same piecewise longitudinal profile. The lateral
    rise is constant across its width, preserving every common edge.
    """
    inner = plan.buffer(-0.09, join_style="mitre")
    x0, y0, x1, y1 = inner.bounds
    levels = np.unique(
        np.r_[
            np.arange(y0 + 0.005, y1 - 0.005, 0.075),
            y1 - 0.005,
            [v for v, _ in cfg["dz_v"] if y0 < v < y1],
        ]
    )
    samples = sh.linestrings(
        np.stack([np.c_[levels * 0 + x, levels] for x in (x0 - 1, x1 + 1)], axis=1)
    )
    spans = sh.intersection(inner, samples)
    _require(
        all(p.geom_type == "LineString" and not p.is_empty for p in spans),
        "Island must have one interior span per row",
    )
    bounds = sh.bounds(spans)
    stops = np.asarray(cfg["z_u"])[:, 0]
    for i, (v, w) in enumerate(itertools.pairwise(levels)):
        left = bounds[i : i + 2, 0].max()
        right = bounds[i : i + 2, 2].min()
        _require(right - left > 0.005 and w - v > 0.0002, "Degenerate grass course")
        u = np.r_[
            left, stops[(stops > left + 0.0002) & (stops < right - 0.0002)], right
        ]
        xy = np.c_[u, np.full(len(u), v)]
        p = np.c_[xy, fill_z(cfg, xy)]
        dz = fill_z(cfg, np.array([[left, w]]))[0] - p[0, 2]
        yield "grass", p, np.array([0.0, w - v, dz]), 1.5 + 0.041 * (i % 13)


def skirt(role, vertices, depth):
    good = np.r_[
        True, np.linalg.norm(np.diff(vertices[:, :2], axis=0), axis=1) > 0.00025
    ]
    v = vertices[good]
    for i in range(0, len(v) - 1, 80):
        yield role, v[i : i + 81], depth * DOWN, 1.2


def geometry(cfg):
    """Local forward, left and absolute Z. The original outline stays editable."""
    p, plan = outline(cfg)
    loop = np.vstack([p, p[0]])
    yield from skirt("kerb", loop, 0.40)
    edges = np.diff(loop[:, :2], axis=0)
    normals = edges[:, ::-1] * [-1, 1] / np.linalg.norm(edges, axis=1)[:, None]
    caps = np.c_[0.19 * normals, np.full(len(edges), -0.012)]
    lining = []
    top = []
    for i, delta in enumerate(caps):
        path = loop[i : i + 2]
        yield "kerb", path, delta, 1.25
        lining.extend(path + delta)
        top.append(sh.Polygon(np.vstack([path, path[::-1] + delta])[:, :2]))
        # Close a concave turn with a small overlapping return under the turf.
        if np.linalg.det(normals[[i - 1, i]]) < 0:
            a, b = caps[[i - 1, i]] * 0.98
            c = p[i]
            yield "kerb", np.vstack([c, c + a]), b, 0.6
            top.append(sh.Polygon(np.array([c, c + a, c + a + b, c + b])[:, :2]))
    yield from skirt("kerb", np.vstack([*lining, lining[0]]), 0.15)
    rows = []
    for role, line, delta, repeat in courses(cfg, plan):
        yield role, line, delta, repeat
        rows.append(sh.box(*line[0, :2], *(line[-1] + delta)[:2]))
    field = sh.union_all(rows)
    _require(
        field.geom_type == "Polygon"
        and plan.covers(field)
        and plan.difference(sh.union_all([field, *top])).area < 1e-6,
        "Open or misplaced island surface",
    )
    # A short skirt hides the cut edge where grass rises above the lip.
    border = cut_border(cfg, sh.get_coordinates(field.exterior))
    yield from skirt("grass", np.c_[border, fill_z(cfg, border)], 0.16)


def frame(guide, cfg, ref):
    station = np.array([cfg["guide_m"]])
    line = route(guide)
    _require(
        ref["crs"] == "EPSG:6676" and 0 <= station[0] <= line.length,
        "Unregistered island",
    )
    at = aprons.frame(line)
    anchor = at(station, np.zeros(1))[0]
    left = at(station, np.ones(1))[0] - anchor
    origin = [ref["easting"], ref["northing"]]
    basis = np.array([left[::-1] * [1, -1], left]) * [1, -1]
    return (anchor - origin) * [1, -1], basis


def world(p, offset, basis):
    x, z = (p[:, :2] @ basis + offset).T
    return np.c_[x, p[:, 2], z]


def check_lip(rim, floor, review):
    delta = rim[:, 1] - floor
    _require(
        np.isfinite(delta).all() and delta.min() > 0.07 and delta.max() < 0.34,
        "Island kerb unsupported or buried",
    )
    medians = np.array([np.median(delta[idx]) for idx in review["sections"]])
    for key in ("lp", "mms"):
        measurements = np.asarray(review[key])
        _require(
            medians.shape == measurements.shape == (3,)
            and np.all(abs(medians - measurements) < 0.065),
            "Island kerb disagrees with " + key,
        )
    return medians.round(3).tolist()


def supports(cfg, settings, offset, basis, plan):
    """Match only named panel anchors within the grassy interior."""
    result = {}
    for item in settings["fixture"]:
        if item["id"] not in cfg["supports"]:
            continue
        point = np.array(item["supports"])
        xz = (point[:, :2] - settings["origin"]) * [1, -1]
        uv = (xz - offset) @ np.linalg.inv(basis)
        surface = fill_z(cfg, uv)
        _require(
            item["kind"] in ("rectangle", "inverted_triangle")
            and plan.buffer(-0.23).covers(sh.MultiPoint(xz))
            and abs(point[:, 2] - surface).max() < 0.12
            and np.min(np.array(item["profile"])[:, 2]) - surface.max() > 0.55,
            "Island sign crosses kerb or top",
        )
        result[item["id"]] = {
            "supports_xz": xz.round(6).tolist(),
            "top_z_m": surface.round(3).tolist(),
        }
    _require(set(result) == set(cfg["supports"]), "Missing registered island supports")
    return result


def lane_clearance(footprint, pavement):
    distance = pavement.distance(footprint)
    _require(CLEARANCE <= distance < 0.70, "Island lane setback")
    return distance


def prepare(source, settings, stage, guide, grid, doc, data):
    """Validate the registered replacement without mutating the base settings."""
    from trees import _heights

    path = source.with_suffix("").with_suffix(".island.toml")
    config = tomllib.loads(path.read_text(encoding="utf8"))
    signs = tomllib.loads(
        path.with_suffix("").with_suffix(".fixtures.toml").read_text(encoding="utf8")
    )
    ref = stage["coordinates"]["origin"]
    signs["origin"] = [ref["easting"], ref["northing"]]
    offset, basis = frame(guide, config, ref)
    p, local = outline(config)
    rim = world(p, offset, basis)
    footprint = sh.Polygon(rim[:, [0, 2]])
    pavement = sh.Polygon(perimeter(grid)[:, [0, 2]])
    distance = lane_clearance(footprint, pavement)
    v, f = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)

    _require(
        acr._position_digest(v) == stage["validation"]["terrain"]["position_sha256"],
        "Stale island ground",
    )
    floor = _heights(rim[:, [0, 2]], v, f)
    diagnostics = check_lip(rim, floor, config["review"])
    seats = supports(config, signs, offset, basis, footprint)
    parts = []
    for role, line, delta, repeat in geometry(config):
        points = world(line, offset, basis)
        shift = world(delta[None], np.zeros(2), basis)[0]
        actual = np.vstack([points, points + shift])[:, [0, 2]]
        _require(
            sh.contains_xy(footprint.buffer(0.001), *actual.T).all(),
            "Island strip outside measured envelope",
        )
        parts.append((role, points, shift, repeat))
    summary = {
        "enabled": True,
        "source": config["source"],
        "source_sha256": project.sha(path),
        "collision": False,
        "replaced": config["replace"],
        "supports": seats,
        "footprint_xz": sh.get_coordinates(footprint).round(6).tolist(),
        "survey_area_m2": round(sh.Polygon(np.array(config["rim"])[:, :2]).area, 3),
        "area_m2": round(local.area, 3),
        "side_clearance_m": round(distance, 3),
        "rim_x_y_z": rim.round(6).tolist(),
        "kerb_height_m": diagnostics,
        "review": config["review"],
    }
    return replace_median(settings, config), parts, summary


def add(stage_dir, stage, obj, parts, summary):
    from acr_map_generator.export import dds
    from fixtures import obstacles
    from roadside import _strip

    footprint = sh.Polygon(summary["footprint_xz"])
    _require(
        all(p.distance(footprint) > 0.20 for p in obstacles(obj)),
        "Island overlaps existing scenery",
    )
    totals = Counter()
    for i, (role, line, delta, repeat) in enumerate(parts):
        name = f"{PREFIX}{i:04d}"
        _require(name not in obj["templates"], "Duplicate island strip")
        template, instance = _strip(name, role, line, delta, repeat)
        template["source"] = SOURCE
        template["acr_strip"]["texture"] = f"render/{PREFIX}{role}.dds"
        obj["templates"][name] = template
        obj["instances"].append(instance)
        totals[role] += 4 * (len(line) - 1)
    for field in ("instances_total", "instances_in_corridor"):
        obj[field] += len(parts)
    for role in totals:
        file = stage_dir / "render" / f"{PREFIX}{role}.dds"
        _require(not file.exists(), "Existing island texture")
        dds.write_bc1_dds(file, texture(role))
    summary.update(
        strips=len(parts), triangles=dict(totals), strip_sha256=strip_digest(obj)
    )
    stage["validation"]["island"] = summary


def strip_digest(obj):
    values = {
        i["id"]: [obj["templates"][i["template"]]["acr_strip"], i["transform"]]
        for i in obj["instances"]
        if i["template"].startswith(PREFIX)
    }
    return hashlib.sha256(
        json.dumps(values, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def check_surface(summary, v, f, ids, *, branch_faces=()):
    """The display ground and apron selector arrive after placement."""
    if __package__:
        from .trees import _heights
    else:
        from trees import _heights
    rim = np.array(summary["rim_x_y_z"])
    footprint = sh.Polygon(rim[:, [0, 2]])
    paving = sh.polygons(v[f[ids]][:, :, [0, 2]])
    distances = sh.distance(paving, footprint)
    branch = np.isin(ids, branch_faces)
    _require(
        len(branch_faces) == len(set(branch_faces)) == int(branch.sum())
        and (~branch).any()
        and np.all(distances[~branch] > 0.05),
        "Island intersects apron paving or branch faces changed",
    )
    if len(branch_faces):
        from integrations.branch_apron import INSET

        _require(np.all(distances[branch] >= INSET), "Branch violates kerb inset")
    floor = _heights(rim[:, [0, 2]], v, f)
    lip = check_lip(rim, floor, summary["review"])
    result = {
        "apron_clearance_m": round(float(distances.min()), 6),
        "display_kerb_m": lip,
    }
    if len(branch_faces):
        result["prior_clearance_m"] = round(float(distances[~branch].min()), 6)
        result["branch_clearance_m"] = round(float(distances[branch].min()), 6)
    return result


def verify_island(stage, report, stage_dir=None):
    summary = stage["validation"].get("island")
    obj = stage.get("objects") or {}
    templates = {
        k: v for k, v in obj.get("templates", {}).items() if k.startswith(PREFIX)
    }
    placed = [i for i in obj.get("instances", []) if i["template"].startswith(PREFIX)]
    if summary is None:
        _require(not templates and not placed, "Unregistered island geometry")
        return {"enabled": False}
    if __package__:
        from .landmarks import check_cameras
    else:
        from landmarks import check_cameras
    _require(
        stage["id"] == report["stage"]
        and summary["enabled"] is True
        and summary["collision"] is False
        and summary["side_clearance_m"] >= CLEARANCE
        and len(templates) == len(placed) == summary["strips"] > 0
        and {i["template"] for i in placed} == set(templates)
        and all(i["id"] == i["template"] for i in placed),
        "Invalid island placement",
    )
    visuals = report["cell"]["visuals"].get("objects") or {}
    counts = Counter()
    for key, t in templates.items():
        _require(
            t.get("source") == SOURCE
            and t.get("decor") is True
            and "acr_strip" in t
            and not any(b["shapes"] for b in t["bodies"])
            and visuals.get("templates", {}).get(key) == "strip",
            "Missing island strip or unexpected collider",
        )
        strip = t["acr_strip"]
        counts[strip["texture"]] += 4 * (len(strip["line"]) - 1)
    expected = {f"render/{PREFIX}{k}.dds": n for k, n in summary["triangles"].items()}
    _require(
        counts == expected
        and set(summary["triangles"]) == {"kerb", "grass"}
        and strip_digest(obj) == summary["strip_sha256"],
        "Incorrect island geometry",
    )
    if "touge_island_finish" in report["cell"]["visuals"]:
        from integrations import island_finish

        _require(stage_dir is not None, "Missing island finish register")
        row = island_finish.registration(stage_dir, report["cell"]["visuals"])
        _require(
            row["input_grass"] == expected[island_finish.GRASS],
            "Island source cost changed",
        )
        expected[island_finish.GRASS] = row["grass"]
    for path, n in expected.items():
        _require(
            visuals.get("strip:" + path) == f"{n} triangles, {path} through a MIC",
            "Untextured island",
        )
    fixtures = stage["validation"].get("fixtures")
    if fixtures:
        items = {i["id"]: i for i in fixtures["items"]}
        for key, record in summary["supports"].items():
            _require(
                key in items and record["supports_xz"] == items[key]["supports_xz"],
                "Unregistered island sign",
            )
    view = check_cameras(
        [{"eaves_xz": summary["footprint_xz"]}], np.asarray(stage["centreline"]), report
    )
    result = {**summary, "replay_plan_clearance_m": view}
    if stage_dir is not None:
        if __package__:
            from .apron import read_surface
        else:
            from apron import read_surface
        register = Path(stage_dir) / "render/touge_apron.json"
        added = []
        if register.exists() and "branch_review" in json.loads(register.read_bytes()):
            from integrations import branch_apron

            # Only a complete replay of the position, assignment and package
            # checks may designate the individually reviewed kerb faces.
            data = branch_apron.verify(stage_dir, report)
            added = [
                i
                for role in branch_apron.ROLES[:4]
                for i in data["groups"][role]["faces"]
            ]
        result.update(
            check_surface(summary, *read_surface(stage_dir), branch_faces=added)
        )
    return result


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    prepared, report = map(Path, sys.argv[1:])
    print(
        "Island",
        verify_island(
            json.loads((prepared / "stage.json").read_bytes()),
            json.loads(report.read_bytes()),
            prepared,
        ),
    )
