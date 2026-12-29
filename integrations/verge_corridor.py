"""Propose low roadside vegetation for a joined forward stage. No IR writes.

Use ENU metres relative to the survey origin (EPSG:6676, unmodified survey Z).
Keep guide, fitted stripe and timed midpoint distances distinct. All growth is
procedural, even where a placed cable or observed canopy supports the choice.
"""

import argparse
import hashlib
import json
import tomllib
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from touge import acr, link_scenery, rail_review, scenery, terrain_ir
from touge.acr import _require
from touge.project import sha
from touge.terrain import perimeter

if __package__:
    from . import rail_ground, stage_preview, verge_sites
else:
    import rail_ground
    import stage_preview
    import verge_sites


GRASS = (
    "ススキ群団（V）",
    "フジアカショウマ－シモツケソウ群集",
    "アズマネザサ－ススキ群集",
    "路傍・空地雑草群落",
)
WOOD = (
    "スギ・ヒノキ・サワラ植林",
    "クリ－ミズナラ群集",
    "クリ－コナラ群集",
    "ヤマボウシ－ブナ群集",
    "モミ植林",
)
SIDES = ("right", "left")


def _read(path):
    return json.loads(path.read_bytes())


def _table(path):
    return tomllib.loads(path.read_text(encoding="utf8"))


def _surface(prepared, stage, doc, data, grid, origin, frame, hashes, preview):
    """Use serialized display triangles if present. Never snap to a new lattice."""
    meta = stage["validation"]
    road, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    ground, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    rim = perimeter(grid)
    _require(
        acr._position_digest(road) == meta["paint"]["position_sha256"]
        and acr._position_digest(ground) == meta["terrain"]["position_sha256"]
        and np.array_equal(grid.reshape(-1, 3), road[: grid.size // 3])
        and np.array_equal(ground[: len(rim)], rim),
        "Road or terrain mismatch",
    )
    display = prepared / "render/touge_surface.glb"
    if not preview:
        _require(not display.exists(), "Provide the reduced surface preview")
        return stage_preview.local(ground, origin[2]).astype("<f4").astype(float), faces

    preview = Path(preview)
    index = _read(preview / "index.json")
    keys = ("stage.json", "collision.glb", "mesh.npz", "road.npz", "scenery.geojson")
    _require(
        index["project"] == stage["id"]
        and index["axes"] == "ENU"
        and frame == index["frame"]
        and np.array_equal(index["origin"], origin)
        and all(hashes[k] == index["hashes"][k] for k in keys)
        and index["surface"] == ("visual" if display.exists() else "collision"),
        "Preview does not match joined survey",
    )
    if display.exists():
        _require(
            index["hashes"]["render/touge_surface.glb"] == sha(display),
            "Wrong display surface",
        )
    hashes["index.json"] = sha(preview / "index.json")
    return verge_sites._mesh(preview, index, "ground")


def _inputs(prepared, folder, preview):
    stage, doc, data = terrain_ir._read(prepared)
    meta = stage["validation"]
    hashes = {
        k: sha(prepared / k)
        for k in (
            "stage.json",
            "collision.glb",
            "tree-review.json",
            "roadside-review.json",
        )
    }
    hashes.update(
        {k: sha(folder / k) for k in ("mesh.npz", "road.npz", "scenery.geojson")}
    )
    road = link_scenery._load(folder)
    collection = _read(folder / "scenery.geojson")
    features = {f["id"]: f["properties"] for f in collection["features"]}
    _require(
        stage["id"] == folder.name
        and not collection["unmatched_overrides"]
        and len(features) == len(collection["features"])
        and meta["trees"]["scenery_sha256"]
        == hashes["scenery.geojson"]
        == meta["roadside"]["scenery_sha256"]
        and {p["frame"] for p in features.values() if "frame" in p} == {road["frame"]},
        "Stale or unmatched corridor scenery",
    )
    with np.load(folder / "mesh.npz") as mesh:
        path, _ = stage_preview.station_path(stage, mesh)
        axis = rail_review.alignment(stage, mesh)
        origin = mesh["origin"]
        grid = (
            acr._ir(mesh["vertices"], origin[2]).astype("<f4").reshape(len(path), -1, 3)
        )
    _require(
        acr._position_digest(grid) == meta["position_sha256"]
        and np.allclose(axis[1][[0, -1]], road["arc"][[0, -1]], rtol=0, atol=1e-4),
        "Stale survey lattice",
    )
    terrain = _surface(
        prepared, stage, doc, data, grid, origin, road["frame"], hashes, preview
    )
    return (
        stage,
        hashes,
        road,
        features,
        path,
        axis,
        origin,
        stage_preview.local(grid, origin[2]),
        terrain,
    )


def _register_routes(stage, routes, hashes):
    """Protect every through-lane connector using its registered guide interval."""
    config = _table(routes / (stage["id"] + ".toml"))
    source = routes / (stage["id"] + ".plazas.toml")
    layout = _table(source)
    guide = routes / (config["guide"] + ".geojson")
    lanes = guide.with_suffix(".lanes.toml")
    for path in (source, guide, lanes):
        hashes[path.name] = sha(path)
    _require(
        hashes[source.name] == stage["validation"]["plazas"]["source_sha256"]
        and hashes[guide.name] == layout["guide_sha256"]
        and hashes[lanes.name] == layout["lanes_sha256"],
        "Wrong gate, guide or lane registration",
    )
    windows = _table(lanes)["lane"]
    _require(
        windows
        and all(row["start"] < row["end"] for row in windows)
        and all(
            any(row["start"] <= g["station"] <= row["end"] for row in windows)
            for g in layout.get("gate", [])
        ),
        "Missing lane or canopy exclusion",
    )
    return config["region"], [[w["start"], w["end"], w["id"]] for w in windows]


def _targets(summary, targets, frame, hashes):
    absolute = list(targets)
    if summary:
        summary = Path(summary)
        info = _read(summary)
        _require(
            info["frame"] == frame
            and all(
                info["sha256"][k] == hashes[k]
                for k in ("stage.json", "collision.glb", "tree-review.json")
            ),
            "Sightline audit belongs to another frame or stage",
        )
        hashes["sightlines"] = sha(summary)
        absolute.append([*info["target_EN_m"], info["target_height_m"]])
    values = np.asarray(absolute, dtype=float)
    _require(
        not absolute
        or (values.shape == (len(absolute), 3) and np.isfinite(values).all()),
        "Expected absolute east, north and height in metres",
    )
    return values.reshape(-1, 3)


def _sightline(eye, target, xy, top, radius):
    """Reject cylinders reaching a sample's line of sight, even on a hidden approach.

    Index directions from the target, so distant hairpins remain in the test
    without an O(cameras × sites) array. Allow extra 25 cm in plan and height.
    """
    vectors = eye[:, :2] - target[:2]
    length = np.linalg.norm(vectors, axis=1)
    _require((length > 0).all(), "Target overlaps the camera path")
    directions = vectors / length[:, None]
    site = xy - target[:2]
    distance = np.linalg.norm(site, axis=1)
    reach = radius + 0.25
    ok = distance > reach
    test = np.flatnonzero(ok)
    angles = np.arcsin(reach[test] / distance[test])
    nearby = cKDTree(directions).query_ball_point(
        site[test] / distance[test, None], 2 * np.sin(angles / 2) + 1e-10
    )
    if not len(nearby):
        return ok
    i = np.repeat(test, [len(a) for a in nearby])
    j = np.concatenate(nearby).astype(int)
    # Distance from the observer to the nearest possible occluding point.
    along = length[j] - (site[i] * directions[j]).sum(1)
    pitch = (target[2] - eye[j, 2]) / length[j] - length[j] / (2 * 6371000)
    at = np.clip(along - np.sign(pitch) * reach[i], 0, length[j])
    close = (along > -reach[i]) & (top[i] + 0.25 >= eye[j, 2] + pitch * at)
    ok[i[close]] = False
    return ok


def _camera(path):
    d = path[:, 0] - path[0, 0]
    station = np.r_[np.arange(0, d[-1], 5), d[-1]]
    return np.column_stack([np.interp(station, d, c) for c in path[:, 1:].T]) + [
        0,
        0,
        1.32,
    ]


def _registration_windows(mapped, road):
    """Open views and access aprons on both sides, including their approach."""
    windows = []
    axis = cKDTree(road["xy"])
    for item in mapped:
        if item["properties"]["category"] not in (
            "parking",
            "viewpoint",
            "gate",
            "crossing",
            "toll_booth",
        ):
            continue
        polygon = scenery._project(sh.geometry.shape(item["geometry"]))
        distance, index = axis.query(sh.get_coordinates(polygon))
        if distance.min() < 35:
            guide = road["s"][index]
            windows.append([float(guide.min()), float(guide.max()), item["id"]])
    return windows


def _vegetation(zones, origin, xy, kind, near_forest):
    """Coarse map classes choose a palette. A canopy edge alone is insufficient."""
    polygons, groups = [], []
    for feature in zones:
        p = feature["properties"]
        polygons.append(scenery._project(sh.geometry.shape(feature["geometry"])))
        name = p["vegetation"]
        groups.append(
            1
            if name in verge_sites.LOW_COVER
            else 2
            if name in GRASS
            else 3
            if name in WOOD
            else -1
        )
    layer = np.zeros(len(xy), int)
    i, j = sh.STRtree(polygons).query(sh.points(xy + origin[:2]), predicate="within")
    layer[i] = np.asarray(groups, int)[j]
    # Defer urban, maintained lawn or ambiguous overlapping labels. Outside
    # map coverage require both nearby survey canopy and an observed margin.
    layer[np.bincount(i, minlength=len(xy)) > 1] = -1
    accepted = (layer == 1) | ((layer == 2) & (kind == 0))
    return accepted | (((layer == 0) | (layer == 3)) & near_forest), layer


def _forest(features, stage, prepared, origin, xy):
    instances = {t["id"]: t for t in stage["objects"]["instances"]}
    points = []
    for row in _read(prepared / "tree-review.json"):
        if row["status"] == "placed":
            p = features[row["id"]]
            position = instances[row["instance"]]["transform"]["position"]
            _require(
                not p.get("skip")
                and p["method"] == "canopy_peak"
                and position == row["position"],
                "Stale canopy record",
            )
            points.append(position)
    _require(
        len(points) == stage["validation"]["trees"]["statuses"]["placed"],
        "Missing canopy",
    )
    edges = [
        scenery._project(sh.geometry.shape(p["footprint"]))
        for p in features.values()
        if p["category"] == "forest_edge"
        and p["method"] == "canopy_boundary"
        and not p.get("skip")
    ]
    close = np.zeros(len(xy), bool)
    if edges and points:
        peaks = stage_preview.local(points, origin[2])[:, :2]
        idx = np.flatnonzero(cKDTree(peaks).query(xy)[0] < 14)
        match, _ = sh.STRtree(edges).query(
            sh.points(xy[idx] + origin[:2]), predicate="dwithin", distance=5
        )
        close[idx[match]] = True
    return close


def _cables(stage, rows, features, origin, axis):
    rails, posts = rail_ground._decode(stage["objects"], rows)
    meta = stage["validation"]["roadside"]
    _require(rails and len(posts) == meta["posts"], "Missing cable supports")
    for row in rows:
        if row["category"] == "guardrail" and row["status"] == "placed":
            uid = row["id"]
            p = features[uid]
            _require(
                p["side"] in SIDES
                and not p.get("skip")
                and row["asset"] != "roadside/w_beam"
                and row["prefix"]
                == "touge_side_" + hashlib.sha256(uid.encode()).hexdigest()[:15],
                "Unsupported or unregistered cable",
            )
            row.update(side=p["side"], method=p["method"])
    runs, lines, samples = [], [], []
    time, survey, _ = axis
    for uid, segment, lower, upper in sorted(
        rails, key=lambda r: (r[0], r[1]["start_m"])
    ):
        p = features[uid]
        a, b = segment["start_m"], segment["end_m"]
        _require(p["start_m"] <= a < b <= p["end_m"], "Stale support interval")
        runs.append(
            {
                "id": uid,
                "side": p["side"],
                "method": p["method"],
                "confidence": p["confidence"],
                "survey_m": [a, b],
                "offset_max_m": segment["offset_max_m"],
                "project": p["source_project"],
            }
        )
        lines.append(stage_preview.local(upper, origin[2]))
        _, _, bottom, _ = rail_ground._samples(lower, upper, 0.1)
        samples.append(stage_preview.local(bottom, origin[2]))
    gaps, full = {}, {}
    for side in SIDES:
        profile = rail_review.coverage(rows, axis, side)
        _require(not profile["unregistered"], "Unregistered cable intervals")
        gaps[side] = profile["gaps"]
        all_gaps = rail_review.coverage(
            rows, (time - time[0], survey, time[-1] - time[0]), side
        )["gaps"]
        full[side] = np.asarray(all_gaps) + time[0]
    return runs, lines, samples, gaps, full


def _candidates(grid, runs, lines, seed):
    """Seed each cable independently and each bank in fixed survey-row windows."""
    picks = []

    def emit(line, key, idx, left, bank):
        digest = hashlib.sha256(f"{seed}/{key}".encode()).digest()
        rng = np.random.default_rng(int.from_bytes(digest[:8], "big"))
        for chunk in verge_sites._patches(line, left, rng):
            # Use sparser bands on the upper banks. The downslope apron stays open.
            if not len(chunk):
                continue
            keep = [22, 49, 60][int(chunk[0, 4])] if bank else 100
            chosen = chunk[(chunk[:, 5].astype(int) % 100) < keep]
            if len(chosen):
                picks.append(np.column_stack((chosen, np.full(len(chosen), idx))))

    for i, (run, line) in enumerate(zip(runs, lines, strict=True)):
        emit(line, f"{run['id']}/{run['survey_m'][0]}", i, run["side"] == "left", False)

    # Offset the patch generator outward before sampling the higher bank.
    # The right edge is traversed backward so both sides use bank dimensions.
    across = grid[:, -1, :2] - grid[:, 0, :2]
    across /= np.linalg.norm(across, axis=1)[:, None]
    for side, col, sign in (("right", 0, -1), ("left", -1, 1)):
        key = f"{side}-bank"
        runs.append({"id": key, "side": side, "method": "uphill_bank"})
        edge = grid[:, col].copy()
        edge[:, :2] += across * (sign * 2.65)
        for a in range(0, len(edge) - 1, 500):
            part = edge[a : a + 501]
            emit(part[::sign], f"{key}/{a}", len(runs) - 1, True, True)
    return np.vstack(picks).T


def _furniture(stage, origin, xy, radius):
    """Reject plan overlaps with strips, gates, buildings and optional fixtures."""
    blocks = []
    validation = stage.get("validation", {})
    landmarks = validation.get("landmarks")
    for item in stage["objects"]["instances"]:
        spec = stage["objects"]["templates"][item["template"]].get("acr_strip")
        if not spec:
            continue
        name = Path(spec["texture"]).stem
        if name.startswith("touge_landmark_"):
            _require(landmarks and landmarks.get("enabled"), "Unregistered landmark")
        if name.startswith("touge_island_"):
            _require(validation.get("island", {}).get("enabled"), "Unregistered island")
        if name.startswith(("touge_plaza_", "touge_island_")) or name in (
            "touge_side_blocks",
            "touge_side_cap",
            "touge_side_curb",
        ):
            vertices, _ = stage_preview.strip_quads(spec, item["transform"], origin[2])
            blocks.append(vertices[:, :2].reshape(-1, 4, 2))
    # Reserve all gate edges, including unplaced gates and the small revised
    # markers with up to 0.75 m outward displacement.
    gates = stage_preview.local(
        [g[s] for g in stage["gates"] for s in SIDES], origin[2]
    )
    keep = cKDTree(gates[:, :2]).query(xy)[0] > radius + 1.25

    def reserve(items, key, label, margin):
        # IR loops are local x/z (east/south). Preserve concave corners.
        polygons = []
        for item in items:
            loop = np.asarray(item.get(key), float)
            _require(
                loop.ndim == 2
                and loop.shape[1] == 2
                and len(loop) >= 4
                and np.isfinite(loop).all()
                and np.array_equal(loop[0], loop[-1]),
                f"Invalid {label} loop ({key})",
            )
            footprint = sh.Polygon(loop * [1, -1])
            _require(
                footprint.is_valid and footprint.area > 0, f"Invalid {label} footprint"
            )
            polygons.append(footprint)
        if polygons:
            overlap, _ = sh.STRtree(polygons).query(
                sh.points(xy), predicate="dwithin", distance=radius + margin
            )
            keep[overlap] = False

    if landmarks and landmarks.get("enabled"):
        roofs = landmarks.get("roofs", [])
        _require(
            len({item["id"] for item in roofs})
            == len(roofs)
            == landmarks["buildings"]
            > 0,
            "Missing or duplicate landmark footprint",
        )
        # Preserve a clear margin at inferred doors and wall bases.
        reserve(roofs, "eaves_xz", "landmark", 1.5)
    if "island" in validation:
        reserve([validation["island"]], "footprint_xz", "island", 0.35)
    if "fixtures" in validation:
        # Include projecting arms and panels, with the same margin as strips.
        reserve(
            validation["fixtures"].get("items", []), "footprint_xz", "fixture", 0.35
        )
    if blocks:
        tree = sh.STRtree(sh.convex_hull(sh.multipoints(np.vstack(blocks))))
        overlap, _ = tree.query(
            sh.points(xy), predicate="dwithin", distance=radius + 0.35
        )
        keep[overlap] = False
    return keep


def _clearance(grid, lines, features, origin, xy, radius, kind, bank):
    road = sh.Polygon(perimeter(grid)[:, :2])
    _require(road.is_valid, "Invalid pavement")
    sh.prepare(road)
    points = sh.points(xy)
    pavement = (
        verge_sites._distance([np.asarray(road.exterior.coords)], points) - radius
    )
    cable = verge_sites._distance(lines, points) - radius
    accepted = ~sh.contains(road, points) & (pavement > np.where(bank, 3, 0.45))
    accepted &= cable > np.where((kind == 2) | bank, 2, 0.12)
    drains = [
        np.asarray(p["samples"])[:, 1:3] - origin[:2]
        for p in features.values()
        if p["category"] == "drainage_channel"
        and not p.get("skip")
        and p.get("samples")
    ]
    if drains:
        accepted &= verge_sites._distance(drains, points) > radius + 0.4
    return accepted, pavement, cable


def _thresholds(station, guide, radius, left, bank, openings, windows):
    # Gaps refer to overlapping cable coverage only. Separate uphill proposals
    # must pass the wider physical clearance and every foothold elevation check.
    ok = np.ones(len(station), bool)
    for side in SIDES:
        selected = ~bank & (left == (side == "left"))
        ok[selected] = verge_sites._clear_of_gaps(
            station[selected], radius[selected], openings[side]
        )
    for a, b, _ in windows:
        ok &= (guide + radius < a - 15) | (guide - radius > b + 15)
    return ok


def _attach(terrain, samples, xy, radius, height, anchor_z, bank):
    bottom = np.vstack(samples)
    probes = xy[:, None] + radius[:, None, None] * np.array(
        [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]
    )
    ground, grade = verge_sites._surface(
        *terrain, np.vstack((bottom[:, :2], probes.reshape(-1, 2)))
    )
    buried, margin = verge_sites._terminal_clearance(
        xy, radius, bottom, ground[: len(bottom)]
    )
    z = ground[len(bottom) :].reshape(-1, 5)
    slope = grade[len(bottom) :].reshape(-1, 5)
    keep = verge_sites._supported(z, slope, height, anchor_z, bank)
    keep &= (~bank | (z.min(1) > anchor_z + 0.15)) & (margin > 5)
    delta = bottom[:, 2] - ground[: len(bottom)]
    # One worst sample per affected run. Exclude every buried sample above.
    worst = []
    offset = 0
    for run, line in enumerate(samples):
        at = offset + int(np.argmin(delta[offset : offset + len(line)]))
        if delta[at] < 0:
            worst.append([run, *bottom[at, :2], delta[at]])
        offset += len(line)
    return keep, z[:, 0], margin, len(buried), np.asarray(worst).reshape(-1, 4)


def _profile(profile, kind, seeds, xy):
    """Keep an exact subset with irregular pockets, independent of draw order."""
    if profile == "mixed":
        return np.ones(len(kind), bool)
    _require(profile == "lean", "Unknown verge profile")
    # A second signal in world metres thins whole groups together, so sprouts
    # stay clustered on both densely planted cables and sparse upper slopes.
    pocket = np.sin(xy @ [0.86, 0.49]) + np.cos(xy @ [-0.37, 0.78])
    rate = np.choose(kind, [17, 25, 31]) * np.clip(1 + 0.85 * pocket, 0, 2)
    return (seeds.astype(int) // 100 % 100) + 0.5 < rate


def generate(
    prepared,
    folder,
    *,
    profile="lean",
    seed=7325,
    routes=Path("routes"),
    vegetation=None,
    preview=None,
    sightlines=None,
    targets=(),
):
    """Build a JSON-safe proposal without touching the stage or live dashboard.

    Optional targets are (easting, northing, survey elevation) in metres. The
    sightline summary adds one independently registered target. A reduced stage
    needs the matching preview directory to avoid floating with the old ground.
    """
    prepared, folder, routes = map(Path, (prepared, folder, routes))
    stage, hashes, road, features, path, axis, origin, grid, terrain = _inputs(
        prepared, folder, preview
    )
    region, windows = _register_routes(stage, routes, hashes)
    targets = _targets(sightlines, targets, road["frame"], hashes)
    zones = (
        Path(vegetation)
        if vegetation
        else folder.parent / region / "vegetation.geojson"
    )
    osm = folder.parent / region / "osm.geojson"
    hashes.update({"vegetation.geojson": sha(zones), "osm.geojson": sha(osm)})
    mapped = list(scenery.mapped(_read(osm)["features"], _read(zones)["features"]))
    windows.extend(_registration_windows(mapped, road))
    labels = [m for m in mapped if m["properties"]["category"] == "vegetation_zone"]
    rows = _read(prepared / "roadside-review.json")
    runs, lines, samples, gaps, openings = _cables(stage, rows, features, origin, axis)
    x, y, r, h, kind, seeds, anchor_z, run_id = _candidates(grid, runs, lines, seed)
    run_id, kind = run_id.astype(int), kind.astype(int)
    xy = np.column_stack((x, y)).round(4)
    r, h = r.round(4), h.round(4)
    bank = run_id >= len(lines)
    left = np.asarray([row["side"] == "left" for row in runs])[run_id]
    timed = verge_sites._station(path, xy)
    guide = np.interp(np.interp(timed, axis[0], axis[1]), road["arc"], road["s"])
    near = _forest(features, stage, prepared, origin, xy)
    accepted, source = _vegetation(labels, origin, xy, kind, near)
    accepted &= _thresholds(timed, guide, r, left, bank, openings, windows)
    accepted &= _furniture(stage, origin, xy, r)
    allowed, pavement, cable = _clearance(
        grid, lines, features, origin, xy, r, kind, bank
    )
    accepted &= allowed
    i = np.flatnonzero(accepted)
    _require(len(i) > 0, "No supported verge")
    ok, roots, terminal, buried, worst = _attach(
        terrain, samples, xy[i], r[i], h[i], anchor_z[i], bank[i]
    )
    for (run, _, _, depth), station in zip(
        worst, verge_sites._station(path, worst[:, 1:3]), strict=True
    ):
        runs[int(run)].update(
            min_edge_m=round(float(depth), 4), worst_timed_m=round(float(station), 3)
        )
    z = np.full(len(xy), np.nan)
    z[i] = roots.round(5)
    accepted[i] = ok
    before = int(accepted.sum())
    eye = _camera(path)
    for target in targets:
        j = np.flatnonzero(accepted)
        accepted[j] = _sightline(eye, target - origin, xy[j], z[j] + h[j], r[j])
    excluded = before - int(accepted.sum())
    selected = accepted & _profile(profile, kind, seeds, xy)
    ids = np.flatnonzero(selected)
    _require(len(ids) > 0, "No supported proposal survived the review checks")
    ids = ids[np.argsort(timed[ids], kind="stable")]
    sites = [
        [
            *xy[j].tolist(),
            float(z[j]),
            float(r[j]),
            float(h[j]),
            int(kind[j]),
            int(seeds[j]),
            round(float(timed[j]), 3),
            int(run_id[j]),
        ]
        for j in ids
    ]

    def counts(mask):
        return np.bincount(kind[selected & mask], minlength=3).tolist()

    def minimum(v):
        return round(float(v.min()), 4) if v.size and np.isfinite(v).all() else None

    return {
        "project": stage["id"],
        "frame": road["frame"],
        "origin": origin.tolist(),
        "axes": "ENU",
        "length": stage["length_m"],
        "total": stage["total_distance_m"],
        "hashes": hashes,
        "sources": [scenery.LIDAR_CREDIT, scenery.MOE_CREDIT, scenery.OSM_CREDIT],
        "evidence": "Procedural visual proposals only. ENU offsets, EPSG:6676 and original survey Z. Forward timed metres. Coverage and canopy observations do not identify individual plants or species.",
        "profile": profile,
        "seed": seed,
        "targets": targets.tolist(),
        "windows_guide_m": windows,
        "runs": runs,
        "sites": sites,
        "stats": {
            "proposed": len(xy),
            "mixed": int(accepted.sum()),
            "counts": counts(True),
            "left": counts(left),
            "right": counts(~left),
            "banks": counts(bank),
            "gaps": gaps,
            "buried_samples": buried,
            "buried_runs": len(worst),
            "min_road_m": minimum(pavement[ids]),
            "min_cable_m": minimum(cable[ids]),
            "min_tall_cable_m": minimum(cable[selected & (kind == 2)]),
            "min_bank_road_m": minimum(pavement[selected & bank]),
            "min_buried_m": minimum(terminal[selected[i]]),
            "sightline_exclusions": excluded,
            "camera_samples": len(eye),
            "per_km": round(1000 * len(sites) / stage["total_distance_m"], 1),
            "evidence": dict(
                Counter(
                    ("unmapped_canopy", "low", "grass", "mapped_canopy")[k]
                    for k in source[ids]
                )
            ),
            "by_km": np.bincount(
                ((timed[ids] - path[0, 0]) // 1000).astype(int),
                minlength=int(np.ceil(stage["total_distance_m"] / 1000)),
            ).tolist(),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    parser.add_argument("--profile", choices=("mixed", "lean"), default="lean")
    parser.add_argument("--preview", type=Path)
    parser.add_argument("--sightlines", type=Path)
    parser.add_argument("--targets", type=float, nargs=3, action="append", default=[])
    parser.add_argument("--out", type=Path, required=True)
    args = vars(parser.parse_args())
    out = args.pop("out")
    result = generate(**args)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf8") as f:
        json.dump(result, f, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    print(json.dumps(result["stats"], indent=2))
