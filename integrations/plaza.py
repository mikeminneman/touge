"""Visual proposals for reviewed toll openings and divider islands in Stage IR."""

import itertools
import json
import sys
import tomllib
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh

from touge import acr, project, terrain_ir
from touge.acr import _require
from touge.survey import write_json
from touge.terrain import perimeter

PREFIX = "touge_plaza_"
UP = np.array([0.0, 1.0, 0.0])


def texture(role):
    """Original repeating panels. A strip's upper edge is UV v=0."""
    y, x = (np.indices((128, 128)) + 0.5) / 128
    grain = np.random.default_rng(530).normal(size=x.shape)
    palette = {
        "kerb": (148, 143, 131),
        "steel": (176, 184, 171),
        "glazing": (45, 72, 75),
        "roof": (57, 78, 78),
        "hazard": (240, 168, 38),
        "reflector": (247, 222, 124),
    }
    color = np.broadcast_to(palette[role], (*x.shape, 3)).astype(float).copy()
    shade = grain * 2
    if role == "hazard":
        color[((x * 3 + y * 1.5) % 1) < 0.45] = (38, 35, 31)
    elif role == "kerb":
        shade = grain * 7 - 24 * (x < 0.015) - 22 * y
    elif role == "glazing":
        shade += 20 * np.sin((x - 0.65 * y) * 5) - 27 * y
        color[(x < 0.055) | (y < 0.055) | (y > 0.94)] = (165, 178, 170)
    elif role == "roof":
        color[(y > 0.45) & (y < 0.63)] = (218, 210, 180)
        shade -= 16 * (x < 0.03)
    elif role == "steel":
        shade += 6 * np.cos(x * 19) - 14 * (x < 0.03)
    return np.clip(color + shade[:, :, None], 0, 255).astype("u1")


def box(role, center, along, across, height, repeat):
    """Four sides and a double-sided top. No gameplay shapes."""
    p = center + height * UP / 2 - (along + across) / 2
    rim = np.array([p, p + along, p + along + across, p + across, p])
    yield role, rim, -height * UP, repeat
    yield role, rim[:2], across, repeat


def frame(rows, q):
    """Right to left across the prepared asphalt, Stage IR east/up/south."""
    right, left = rows(q)
    axis = (right + left) / 2
    across = left - right
    across[1] = 0
    across /= np.linalg.norm(across)
    return axis, np.cross(across, UP), across


def island(rows, start, end, side, full=False):
    """Short overlapping concrete segments follow the local grade and curb."""
    _require(side in (-1, 1) and 3 <= end - start <= 160, "Invalid island span")
    cuts = np.linspace(start, end, int(np.ceil((end - start) / 2)) + 1)
    width = 1.18 if full else 0.52
    anchors = []
    for q in cuts:
        edge = rows(q)[int(side > 0)]
        _, along, across = frame(rows, q)
        anchors.append(edge + side * (0.30 + width / 2) * across)
    for a, b in itertools.pairwise(anchors):
        centroid = (a + b) / 2
        run = b - a
        normal = np.cross(run, UP)
        normal /= np.linalg.norm(normal)
        yield from box(
            "kerb", centroid - 0.11 * UP, run * 1.01, width * normal, 0.56, 1.8
        )
    # Low amber markers on the leading tip. Keep poles out of the toll lane.
    _, along, across = frame(rows, start)
    tip = anchors[0] + 0.4 * along
    yield from box("hazard", tip + 0.5 * UP, 0.17 * along, 0.19 * across, 0.73, 0.5)
    yield from box("reflector", tip + 0.91 * UP, 0.18 * along, 0.20 * across, 0.11, 0.2)


def gate(rows, settings):
    q = settings["station"]
    length = settings["length"]
    lo, hi = settings["island"]
    _require(
        4 <= length <= 17 and lo < q - length / 2 < q + length / 2 < hi,
        "Gate outside island",
    )
    axis, along, across = frame(rows, q)
    # Lift the proxy ceiling above the entire local cross section.
    ceiling = max(rows(x)[:, 1].max() for x in np.linspace(lo, hi, 50)) + 6.15
    top = axis.copy()
    top[1] = ceiling
    half = np.linalg.norm(rows(q)[1, [0, 2]] - rows(q)[0, [0, 2]]) / 2
    span = (2 * half + 4.4) * across
    yield from box("roof", top + 0.28 * UP, length * along, span, 0.56, 1.5)
    yield (
        "steel",
        np.stack(
            [top - length * along / 2 - span / 2, top + length * along / 2 - span / 2]
        ),
        span,
        1.2,
    )
    for side in [-1, 1]:
        yield from island(rows, lo, hi, side, True)
        for k in [-1, 1]:
            pos = q + k * (length / 2 - 1.1)
            base = rows(pos)[int(side > 0)] + side * 0.95 * frame(rows, pos)[2]
            h = ceiling - base[1]
            yield from box(
                "steel", base + h / 2 * UP, 0.39 * along, 0.36 * across, h + 0.04, 1
            )
            yield from box(
                "hazard", base + 0.65 * UP, 0.42 * along, 0.39 * across, 1, 0.85
            )
    # In left-hand traffic the booth is on the driver's right at this gate.
    booth = rows(q)[0] - 0.94 * across
    for role, h, thick, depth, w, repeat in [
        ("steel", 0.64, 1.06, 2.24, 1.04, 1),
        ("glazing", 1.71, 1.09, 2.22, 1, 0.78),
        ("roof", 2.36, 0.23, 2.52, 1.18, 1.3),
    ]:
        yield from box(role, booth + h * UP, depth * along, w * across, thick, repeat)


def geometry(settings, station, grid):
    _require(
        np.all(np.diff(station) > 0) and len(station) == len(grid),
        "Invalid station grid",
    )
    edges = grid[:, [0, -1]].astype(float)

    def rows(q):
        _require(station[0] <= q <= station[-1], "Plaza outside road")
        j = int(np.clip(np.searchsorted(station, q), 1, len(station) - 1))
        return edges[j - 1] + (edges[j] - edges[j - 1]) * (
            (q - station[j - 1]) / (station[j] - station[j - 1])
        )

    for item in settings.get("gate", []):
        _require(item["source"].strip(), "Missing gate evidence")
        yield from gate(rows, item)
    for item in settings.get("median", []):
        _require(item["source"].strip(), "Missing median evidence")
        side = {"left": 1, "right": -1}.get(item["side"])
        yield from island(rows, item["start"], item["end"], side)


def check_clearance(parts, grid):
    """Test the footprint of each strip, including its ends and underside."""
    pavement = sh.Polygon(perimeter(grid)[:, [0, 2]])
    _require(pavement.is_valid, "Invalid road polygon")
    sh.prepare(pavement)
    nearest = float("inf")
    overhead = float("inf")
    for role, p, d, _ in parts:
        vertices = np.concatenate([p, p + d])
        _require(np.isfinite(vertices).all(), "Invalid plaza geometry")
        hull = sh.MultiPoint(vertices[:, [0, 2]]).convex_hull
        close = pavement.distance(hull)
        if close < 0.15:
            # Use the highest asphalt vertex in the whole local footprint
            # plus a 2 m guard around it, including any other nearby lane.
            x, z, X, Z = hull.bounds
            section = grid[:, [0, -1]]
            keep = (
                (section[:, :, 0].min(1) < X + 2)
                & (section[:, :, 0].max(1) > x - 2)
                & (section[:, :, 2].min(1) < Z + 2)
                & (section[:, :, 2].max(1) > z - 2)
            )
            _require(keep.any(), "No asphalt under gate")
            clearance = vertices[:, 1].min() - grid[keep, :, 1].max()
            _require(clearance > 5.5, f"Plaza {role} in road envelope")
            overhead = min(overhead, clearance)
        else:
            nearest = min(nearest, close)
    return {
        "side_clearance_m": round(float(nearest), 3) if np.isfinite(nearest) else None,
        "overhead_m": round(float(overhead), 3) if np.isfinite(overhead) else None,
    }


def add_plazas(stage_dir: Path, folder: Path):
    """Append non-colliding strips to the prepared stage for opted-in projects."""
    source = (
        Path(__file__).resolve().parents[1] / "routes" / (folder.name + ".plazas.toml")
    )
    if not source.is_file():
        return {"enabled": False}
    from acr_map_generator.export import dds
    from roadside import _strip, ensure_objects

    settings = tomllib.loads(source.read_text(encoding="utf8"))
    guide = source.with_name(settings["guide"] + ".geojson")
    _require(
        project.sha(guide) == settings["guide_sha256"]
        and project.sha(guide.with_suffix(".lanes.toml")) == settings["lanes_sha256"],
        "Review plaza registration against current guide and lanes",
    )
    stage, doc, data = terrain_ir._read(stage_dir)
    meta = stage["validation"]
    _require(
        stage["id"] == folder.name and "plazas" not in meta,
        "Wrong or repeated plaza stage",
    )
    vertices, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    _require(
        acr._position_digest(vertices[:count]) == meta["position_sha256"],
        "Stale pavement",
    )
    grid = vertices[:count].reshape(-1, meta["columns"], 3)
    with np.load(folder / "road.npz") as survey, np.load(folder / "mesh.npz") as mesh:
        station = np.interp(mesh["station"], survey["arc"], survey["s"])
        expected = acr._ir(mesh["vertices"], mesh["origin"][2])
        _require(
            np.array_equal(vertices[:count], expected.astype("<f4")), "Wrong plaza mesh"
        )
    parts = list(geometry(settings, station, grid))
    _require(parts, "Empty plaza settings")
    summary = check_clearance(parts, grid)
    obj = ensure_objects(stage, stage_dir)
    totals = Counter()
    for i, (role, p, d, repeat) in enumerate(parts):
        name = f"{PREFIX}{i:04d}"
        _require(name not in obj["templates"], "Duplicate plaza instance")
        template, instance = _strip(name, role, p, d, repeat)
        template["source"] = "Touge visual plaza proposal"
        template["acr_strip"]["texture"] = f"render/{PREFIX}{role}.dds"
        obj["templates"][name] = template
        obj["instances"].append(instance)
        totals[role] += 4 * (len(p) - 1)
    for field in ("instances_total", "instances_in_corridor"):
        obj[field] += len(parts)
    for role in totals:
        dest = stage_dir / "render" / f"{PREFIX}{role}.dds"
        _require(not dest.exists(), "Existing plaza texture")
        dds.write_bc1_dds(dest, texture(role))
    summary.update(
        enabled=True,
        source_sha256=project.sha(source),
        gates=len(settings.get("gate", [])),
        medians=len(settings.get("median", [])),
        strips=len(parts),
        triangles=dict(totals),
        collision=False,
    )
    meta["plazas"] = summary
    write_json(stage_dir / "stage.json", stage)
    return summary


def verify_plazas(stage, report):
    """Require the builder to emit every proposed non-colliding strip and material."""
    summary = stage["validation"].get("plazas")
    obj = stage.get("objects") or {}
    templates = {
        k: v for k, v in obj.get("templates", {}).items() if k.startswith(PREFIX)
    }
    instances = [
        i for i in obj.get("instances", []) if i["template"].startswith(PREFIX)
    ]
    if summary is None:
        _require(not templates and not instances, "Unregistered plaza objects")
        return {"enabled": False}
    _require(stage["id"] == report["stage"], "Wrong stage for plaza verification")
    _require(
        summary["enabled"] is True
        and summary["collision"] is False
        and summary["side_clearance_m"] >= 0.15
        and (summary["gates"] == 0 or summary["overhead_m"] > 5.5),
        "Invalid plaza clearance or collision state",
    )
    _require(
        len(templates) == len(instances) == summary["strips"] > 0
        and {item["template"] for item in instances} == set(templates)
        and all(item["id"] == item["template"] for item in instances),
        "Missing or duplicate plaza instance",
    )
    visuals = report["cell"]["visuals"].get("objects") or {}
    totals = Counter()
    for name, t in templates.items():
        _require(
            t.get("decor") is True
            and "acr_strip" in t
            and not any(body["shapes"] for body in t["bodies"]),
            "Plaza collider or invalid strip",
        )
        _require(
            visuals.get("templates", {}).get(name) == "strip",
            "Lost plaza strip: " + name,
        )
        strip = t["acr_strip"]
        _require(
            len(strip["line"]) >= 2 and strip["height_m"] > 0 and strip["repeat_m"] > 0,
            "Invalid plaza dimensions",
        )
        totals[strip["texture"]] += 4 * (len(strip["line"]) - 1)
    expected = {
        f"render/{PREFIX}{role}.dds": n for role, n in summary["triangles"].items()
    }
    _require(totals == expected, "Incorrect plaza triangle totals")
    for path, count in expected.items():
        _require(
            visuals.get("strip:" + path) == f"{count} triangles, {path} through a MIC",
            "Missing or untextured plaza geometry: " + path,
        )
    return summary


if __name__ == "__main__":
    prepared, report = map(Path, sys.argv[1:])
    print(
        "Plazas",
        verify_plazas(
            json.loads((prepared / "stage.json").read_bytes()),
            json.loads(report.read_bytes()),
        ),
    )
