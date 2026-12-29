"""Optional skyline wall grades for the registered display strips (IR metres)."""

import hashlib
import json
from itertools import pairwise
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.optimize import linprog
from scipy.sparse import bmat, diags, eye
from scipy.spatial import cKDTree

from integrations import (
    coping_control,
    marker_builder,
    roadside,
    stage_preview,
    trees,
    verge_sites,
    visual_coping,
)
from touge import acr, terrain_ir
from touge.acr import _require
from touge.project import sha
from touge.terrain import perimeter

_ARCHIVE = "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"
_LAYERS = ("touge_side_blocks", "touge_side_cap", "touge_side_curb")
_TOES = {
    "lp/roadside/a8f81d7fa28b10159c79/retaining_wall/left/1700025",
    "lp/roadside/fd4b8c6debe3ee34410b/retaining_wall/left/2763974",
}


def grades(s, raw, profile, toe):
    """Minimise crest area lost plus total grade change, on real station spacings.

    Height is bounded by the supporting observations, the old fascia and toe.
    A short active feature is allowed to force a break, never a discontinuity.
    Yield gentler alternatives in case the full solution intersects other assets.
    """
    n = len(s)
    d = np.diff(s)
    _require(
        n >= 3
        and all(
            v.shape == (n,) and np.isfinite(v).all() for v in (s, raw, profile, toe)
        )
        and np.all(d >= 0.002)
        and np.all((profile <= raw) & (profile > toe + 0.1)),
        "Invalid graded wall profile",
    )
    lower = np.maximum(profile - 0.6, toe + 0.75 * (profile - toe))
    lower = np.maximum(lower, np.minimum(toe + 0.25, raw))
    upper = np.minimum(raw, profile + 0.25)
    yield from _fit(s, profile, lower, upper)


def _fit(s, profile, lower, upper):
    n = len(s)
    d = np.diff(s)
    slope = diags([-1 / d, 1 / d], [0, 1], shape=(n - 1, n), format="csr")
    turn = slope[1:] - slope[:-1]
    # Upper and lower inequalities bound the absolute turn at each knot.
    unit = eye(n - 2)
    # Share one peak curvature bound over the run. This keeps a forced grade
    # break from forming a sharp kink at an isolated return.
    mid = (d[1:] + d[:-1]) / 2
    matrix = bmat(
        [[turn, -unit, None], [-turn, -unit, None], [None, unit, -mid[:, None]]],
        format="csr",
    )
    offset = profile[0]
    limits = np.c_[lower - offset, upper - offset]
    weights = (np.r_[0, d] + np.r_[d, 0]) / 2
    candidates = []
    # If a rounded transition fails clearance, try straight grades with a
    # sharper break before blending back toward the earlier fascia.
    for change, peak in ((50.0, 50.0), (25.0, 0.0)):
        fit = linprog(
            np.r_[-weights, np.full(n - 2, change), peak],
            A_ub=matrix,
            b_ub=np.zeros(matrix.shape[0]),
            bounds=np.vstack((limits, np.tile([0.0, np.inf], (n - 1, 1)))),
            method="highs-ds",
        )
        if not fit.success or not np.isfinite(fit.x).all():
            continue
        candidate = np.clip(fit.x[:n] + offset, lower, upper)
        if abs(turn @ candidate).sum() >= 0.95 * abs(turn @ profile).sum():
            continue
        candidates.append(candidate)
        yield candidate
    for strength in (0.75, 0.5, 0.25):
        for candidate in candidates:
            yield profile + strength * (candidate - profile)


def _pack(stage, elevation):
    """Use the existing strip transform, UV and double-sided winding for both."""
    layers = {key: [] for key in _LAYERS}
    objects = stage["objects"]
    for instance in objects["instances"]:
        template = objects["templates"][instance["template"]]
        if "acr_strip" not in template:
            continue
        spec = template["acr_strip"]
        name = Path(spec["texture"]).stem
        if name in layers:
            layers[name].append(
                stage_preview.strip_quads(spec, instance["transform"], elevation)
            )
    result = {}
    for name, parts in layers.items():
        vertices, indices = stage_preview.packed(*stage_preview.double_sided(parts))
        result[name] = vertices.tobytes() + indices.tobytes()
    return result


def _profile(parts):
    return np.concatenate(
        [parts[4][1][:1, 1]] + [part[1][1:, 1] for part in parts[4::6]]
    )


def _nearby(guard, xy):
    low, high = xy.min(0), xy.max(0)
    bounds = guard.bounds
    hit = np.all(bounds[:, :2] <= high, axis=1) & np.all(bounds[:, 2:] >= low, axis=1)
    return guard.vertices[guard.faces[hit]]


def _toe_guard(guard, lip, drop):
    """Check both lip edges against every crossed ground triangle."""
    tri = _nearby(guard, lip[:, ::2])
    invert = [1, -1, 1]
    return not (
        visual_coping._terrain_check(lip, tri)
        or visual_coping._terrain_check((lip + drop) * invert, tri * invert)
    )


def face_clearance(guard, parts):
    """Least vertical separation of the face above its lip from display ground.

    A wedge can pass through a battered face *between* both lip and crest.
    The vertical difference on each clipped polygon is affine, so its minimum
    occurs at a vertex. Check footprint coverage before accepting the result.
    """
    lip = parts[0][1][:, 1]
    sections = []
    start = 0
    for _, line, axis, _ in parts[1::6]:
        depth = (lip[start : start + len(line)] - line[:, 1]) / axis[1]
        if np.any((depth <= 0) | (depth > 1)):
            return None
        bottom = line + depth[:, None] * axis
        sections.append(
            np.stack((line[:-1], line[1:], bottom[1:], bottom[:-1]), axis=1)
        )
        start += len(line) - 1
    quads = np.vstack(sections)
    xz = quads[:, :, [0, 2]]
    tri = _nearby(guard, xz.reshape(-1, 2))
    walls = sh.polygons(xz)
    if not sh.is_valid(walls).all() or np.any(sh.area(walls) < 1e-8):
        return None
    terrain = sh.polygons(tri[:, :, [0, 2]])
    i, j = sh.STRtree(terrain).query(walls, predicate="intersects")
    clip = sh.intersection(walls[i], terrain[j])
    covered = np.bincount(i, weights=sh.area(clip), minlength=len(quads))
    if not np.allclose(covered, sh.area(walls), atol=1e-9, rtol=0):
        return None
    xy, k = sh.get_coordinates(clip, return_index=True)

    def elevation(faces):
        a, b, c = faces[:, :3].transpose(1, 0, 2)
        normal = np.cross(b - a, c - a)
        return a[:, 1] - (normal[:, ::2] * (xy - a[:, ::2])).sum(1) / normal[:, 1]

    return float(np.min(elevation(quads[i[k]]) - elevation(tri[j[k]])))


def _shield(parts, s, outward, guard):
    """Trim the raked blocks behind the plinth and keep their toes out of view."""
    result = list(parts)
    lip = parts[0][1].copy()
    need = np.zeros(len(lip))
    start = 0
    for i in range(1, len(parts), 6):
        _, line, axis, repeat = parts[i]
        end = start + len(line)
        # One extrusion per panel. Cover the full top of the concrete with
        # 30 mm of hidden face even at the highest end of the masonry.
        top = lip[start:end]
        height = (line[:, 1] - top[:, 1]).max() + 0.03
        scale = min(1, height / -axis[1])
        axis = axis * scale
        result[i] = ("blocks", line, axis, repeat * scale)
        for k in (i + 4, i + 5):
            role, edge, _, uv = parts[k]
            result[k] = (role, edge, axis, uv)
        inset = ((line + axis - top) * outward[start:end]).sum(1)
        need[start:end] = np.maximum(need[start:end], 0.03 - inset)
        start = end - 1
    # Blend the largest required projections along neighbouring panels so
    # the lane-side edge does not trace a sawtooth under the joints.
    extra = np.max(need[:, None] - 0.04 * abs(s[:, None] - s), axis=0)
    if extra.max() > 0.27:
        return None
    lip -= extra[:, None] * outward
    drop = np.array([0.0, -0.92, 0.0])
    if not _toe_guard(guard, lip, drop):
        return None
    result[0] = ("curb", lip, drop, 2.0)
    start = 0
    for i in range(2, len(parts), 6):
        role, line, width, uv = parts[i]
        end = start + len(line)
        reach = 0.28 + extra[start:end].max()
        result[i] = (role, lip[start:end], width * (reach / np.linalg.norm(width)), uv)
        start = end - 1
    front = np.vstack([parts[4][1][:1]] + [p[1][1:] for p in parts[4::6]])
    if guard.check(result, front):
        return None
    return result


def _footing(base, batter, parts, guard):
    """Replace the visible plinth, keeping the measured base and crest heights."""
    old = parts[0][1]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(base[:, ::2], axis=0), axis=1))]
    outward = (base - old) / 0.108
    outward[:, 1] = 0.0
    (index, _), distance = guard.border.query_nearest(
        sh.points(base[:, ::2]), all_matches=False, return_distance=True
    )
    margin = np.empty(len(base))
    margin[index] = distance
    # Solve downward so the first objective minimises exposed concrete.
    # The 100 mm bias below gives -100 / +300 mm on the visible lip.
    down = -old[:, 1]
    guide = next(_fit(s, down, down - 0.40, down), None)
    if guide is None:
        return parts
    profile = _profile(parts)
    drop = np.array([0, -0.76, 0])
    for limit in (0.22, 0.18, 0.14):
        pull = np.clip(margin - 0.315, 0.0, limit)
        shifted = base - pull[:, None] * outward
        lip = shifted - 0.128 * outward
        lip[:, 1] = -guide - 0.10
        if (profile - lip[:, 1]).min() < 0.25 or not _toe_guard(guard, lip, drop):
            continue
        strips = list(parts)
        strips[0] = ("curb", lip, drop, 2.0)
        start = 0
        for i in range(2, len(parts), 6):
            _, segment, width, repeat = parts[i]
            end = start + len(segment)
            strips[i] = ("curb", lip[start:end], width * 2, repeat)
            start = end - 1
        _require(start == len(lip) - 1, "Incomplete plinth")
        result, status = visual_coping._assemble(
            profile,
            shifted,
            batter,
            outward,
            strips,
            guard,
            s,
            old[:, 1] - 0.11,
            margin - pull,
            (len(parts) - 1) // 6,
        )
        if status == "continuous":
            revised = _shield(result, s, outward, guard)
            if revised is None:
                continue
            clearance = face_clearance(guard, revised)
            if clearance is not None and clearance > 0.011:
                return revised
    return parts


def footing(feature, base, parts, guard):
    p = feature["properties"]
    if feature["id"] not in _TOES or not guard.graded:
        return parts
    _require(
        p["frame"] == "a4d5ebe7fbf8424ccc68"
        and p.get("method") == "steep_ground_profile"
        and not p.get("override"),
        "Wrong plinth source",
    )
    return _footing(base, p["batter"], parts, guard)


def lap_margin(base, parts):
    """Minimum tangent overlap on each rounded panel pair, including its foot."""
    xyz = []
    for part in parts[1::6]:
        template, instance = roadside._strip("check", *part)
        enu, _ = stage_preview.strip_quads(
            template["acr_strip"], instance["transform"], 0
        )
        xyz.append(enu[:, [0, 2, 1]] * [1, 1, -1])
    knot = 0
    margins = []
    for a, b in pairwise(xyz):
        knot += len(a) // 4
        normal = base[knot] - parts[0][1][knot]
        tangent = np.cross([0, 1, 0], normal)
        tangent /= np.linalg.norm(tangent)
        if tangent @ (base[knot + 1] - base[knot - 1]) < 0:
            tangent *= -1
        low = max(a[-2, 1], b[3, 1])
        high = min(a[-3, 1], b[0, 1])
        _require(low < high, "No common panel height")
        y = np.array([low, high])[:, None]
        u, v = a[-2] - a[-3], b[3] - b[0]
        left = a[-3] + u * ((y - a[-3, 1]) / u[1])
        right = b[0] + v * ((y - b[0, 1]) / v[1])
        margins.append(float(np.min((left - right) @ tangent)))
    _require(all(m >= 0.01 for m in margins), "Open graded panel joint")
    return min(margins, default=None)


def _report(row, base, path, before, after):
    """Total grade variation and departure from the chord over a 5 m window."""
    xy = base[:, ::2]
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    old, new = map(_profile, (before, after))

    def measure(z):
        slope = np.diff(z) / np.diff(s)
        centres = np.linspace(2.5, s[-1] - 2.5, max(2, int(s[-1] * 10)))
        width = min(s[-1], 5.0)
        if s[-1] < 5:
            centres = np.array([s[-1] / 2])
        surround = np.interp(centres[:, None] + np.array([-0.5, 0.5]) * width, s, z)
        bow = np.interp(centres, s, z) - surround.mean(1)
        return {
            "total_grade_change": float(abs(np.diff(slope)).sum()),
            "bow_rms_mm": float(1000 * np.mean(bow**2) ** 0.5),
        }

    return {
        "id": row["id"],
        "length_m": float(s[-1]),
        "timed_m": path[1][path[0].query(xy[[0, -1]])[1]].tolist(),
        "max_shift_m": float(np.max(abs(old - new))),
        "joints": len(after[4::6]) - 1,
        "min_lap_m": lap_margin(base, after),
        "before": measure(old),
        "after": measure(new),
        "toe_before": measure(before[0][1][:, 1]),
        "toe_after": measure(after[0][1][:, 1]),
        "toe_shift_m": float(
            np.linalg.norm((before[0][1] - after[0][1])[:, ::2], axis=1).max()
        ),
    }


def _regrade(stage, review, features, collision, guard, path):
    obj = stage["objects"]
    instances = {r["id"]: r for r in obj["instances"]}
    origin = stage["coordinates"]["origin"]
    selected = []
    accepted = stage["validation"]["roadside"]["coping"]["walls"]
    for row in review:
        if accepted.get(row["id"]) != "continuous":
            continue
        f = features[row["id"]]
        _require(coping_control._eligible(row, f["properties"]), "Changed wall source")
        selected.append((row, f, roadside._world(f, origin)))
    _require(
        len(selected) == list(accepted.values()).count("continuous"), "Missing wall"
    )
    floor = trees._heights(
        np.concatenate([v[:, ::2] for _, _, v in selected]), *collision
    )
    forbidden = guard.road.buffer(0.08)
    sh.prepare(forbidden)
    reports = []
    start = 0
    for row, f, base in selected:
        values = f, base, floor[start : start + len(base)], guard.road, forbidden
        start += len(base)
        guard.graded = False
        source, before = roadside._geometry(*values, guard=guard)
        guard.graded = True
        trial, after = roadside._geometry(*values, guard=guard)
        _require(
            source == trial and source.get("coping") == "continuous",
            "Changed coping registration",
        )
        result = footing(f, base, after, guard)
        coping_control._replace(
            obj, instances, row["prefix"], before, result, plinth=result is not after
        )
        after = result
        report = _report(row, base, path, before, after)
        if report["toe_shift_m"] > 0:
            report["face_gap_before_m"] = face_clearance(guard, before)
            report["face_gap_after_m"] = face_clearance(guard, after)
        reports.append(report)
    return reports


def _prepared(root, pins):
    for manifest in sorted(
        (root / ".work/acr/checks").glob("*/paths.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    ):
        data = json.loads(manifest.read_bytes())
        report = manifest.parent / data["report"]
        if report.is_file() and sha(report) == pins["report"]:
            return manifest.parent / data["prepared"], manifest.parent / data["markers"]
    raise ValueError("Missing local Build 43 preparation")


def preview(archive: Path, output: Path) -> dict:
    """Replay the graded option on a local, pinned archive. Never edit its inputs."""
    root = Path(__file__).resolve().parents[1]
    survey = root / "data/processed/skyline"
    _require(
        sha(archive / "index.json") == _ARCHIVE
        and archive.resolve() != output.resolve(),
        "Expected separate output and the registered Build 43 preview",
    )
    index = json.loads((archive / "index.json").read_bytes())
    pins = index["hashes"]
    folder, markers = _prepared(root, pins)
    _require(
        sha(markers) == pins["markers"]
        and all(sha(folder / k) == pins[k] for k in ("stage.json", "collision.glb"))
        and all(sha(survey / k) == pins[k] for k in ("mesh.npz", "scenery.geojson")),
        "Unregistered wall or marker inputs",
    )
    stage, doc, data = terrain_ir._read(folder)
    _require(
        sha(folder / "roadside-review.json")
        == stage["validation"]["roadside"]["chords"]["review"],
        "Stale roadside review",
    )
    z0 = index["origin"][2]
    old = _pack(stage, z0)
    meshes = [m for m in index["meshes"] if m["name"] in _LAYERS]
    for entry in meshes:
        _require(
            hashlib.sha256(old[entry["name"]]).hexdigest()
            == entry["sha256"]
            == sha(archive / entry["file"]),
            "Changed source wall strips",
        )
    with np.load(survey / "mesh.npz") as mesh:
        path, _ = stage_preview.station_path(stage, mesh)
    path = cKDTree(path[:, 1:3] * [1, -1]), path[:, 0]
    meta = stage["validation"]
    points, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    grid = points[:count].reshape(-1, meta["columns"], 3)
    road = sh.Polygon(perimeter(grid)[:, ::2])
    ground, faces = verge_sites._mesh(archive, index, "ground")
    obstacles = []
    for layer in ("touge_side_post", "touge_side_cable", "touge_gutter"):
        v, f = verge_sites._mesh(archive, index, layer)
        obstacles.extend(sh.convex_hull(sh.multipoints(v[f, :2] * [1, -1])))
    posts = json.loads(markers.read_bytes())["posts"]
    guard = visual_coping.Guard(
        road,
        ground[:, [0, 2, 1]] * [1, 1, -1] + [0, z0, 0],
        faces,
        np.array([p["position"] for p in posts])[:, ::2],
        marker_builder.RADIUS,
        obstacles=obstacles,
    )
    features = json.loads((survey / "scenery.geojson").read_bytes())["features"]
    reports = _regrade(
        stage,
        json.loads((folder / "roadside-review.json").read_bytes()),
        {f["id"]: f for f in features},
        terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS),
        guard,
        path,
    )
    new = _pack(stage, z0)
    output.mkdir(parents=True, exist_ok=True)
    for entry in meshes:
        key = entry["name"]
        _require(len(old[key]) == len(new[key]) and old[key] != new[key], "Wall budget")
        entry["sha256"] = hashlib.sha256(new[key]).hexdigest()
        (output / entry["file"]).write_bytes(new[key])
    return {"meshes": meshes, "walls": reports}
