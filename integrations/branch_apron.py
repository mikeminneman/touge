"""Optional, registered branch paving on the display terrain of a reviewed apron."""

import json
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from scipy.sparse import coo_matrix, csgraph
from scipy.spatial import cKDTree

from integrations import apron, apron_edges, apron_review, island
from touge import acr, aprons, project, survey, terrain_ir
from touge.acr import _require

WARNING = (
    "Display-only side road ends at the reviewed terrain limit. "
    "Mixed LP signals and the visual kerb setback are provisional. "
    "Original rejections retained. No new driving lane or collision."
)
ROLES = ("survey", "mobile", "mixed", "setback", "unresolved", "detached", "rim")
# Two small insets keep float32 cuts on the outside of the installed kerb.
INSET = 0.005


def _read(path):
    return json.loads(path.read_bytes())


def _registered(stage, folder=None):
    prior, key, origin, anchor, axes, _, plan = apron_review._registered(stage, folder)
    source = apron.ROOT / "routes" / (stage["id"] + ".branch.toml")
    cfg = aprons.read(source)
    validation = stage["validation"]
    _require(
        cfg["stage"] == stage["id"]
        and cfg["area"] == prior["area"]
        and cfg["frame"] == prior["frame"]
        and cfg["station_m"] == prior["station_m"]
        and cfg["review_sha256"] == key
        and cfg["island_sha256"] == prior["island_sha256"]
        and cfg["fixtures_sha256"] == validation["fixtures"]["source_sha256"]
        and validation["fixtures"]["enabled"]
        and not validation["fixtures"]["collision"]
        and cfg["credit"] == prior["credit"],
        "Unregistered branch or stale review",
    )
    offset = (anchor - origin) * [1, -1]
    basis = axes * [1, -1]
    lip = sh.Polygon(np.asarray(plan["rim"])[:, :2])
    installed = island.outline(plan)[1]
    built = validation["island"]
    actual = sh.Polygon((np.asarray(built["footprint_xz"]) - offset) @ basis.T)
    supports = np.vstack([r["supports_xz"] for r in built["supports"].values()])
    outer = sh.Polygon(cfg["boundary_uv"])
    _require(
        outer.is_valid
        and 0 < outer.area < cfg["max_area_m2"] + lip.area + 100
        and installed.hausdorff_distance(actual) < 0.001
        and set(built["supports"]) == set(plan["supports"])
        and installed.contains(sh.MultiPoint((supports - offset) @ basis.T))
        and abs(outer.bounds[3] - cfg["limit_v_m"]) < 0.001,
        "Invalid branch or displaced island",
    )
    shape = outer.difference(installed.buffer(INSET, quad_segs=4))
    return (
        cfg,
        project.sha(source),
        origin,
        offset,
        basis,
        shape,
        lip,
        installed,
        sh.MultiPoint(supports),
    )


def _split(points, faces, fixed, mask, frame, span):
    """Cut both incident triangles at one interpolated position per edge."""
    origin, axes = frame
    ids, remap = np.unique(faces, return_inverse=True)
    local = (points[ids, ::2] - origin) @ axes.T
    idx = remap.reshape(faces.shape)
    a = idx.astype(np.int64)
    b = np.roll(a, -1, axis=1)
    keys = np.minimum(a, b) * len(ids) + np.maximum(a, b)
    codes, rev, counts = np.unique(
        keys.ravel(), return_inverse=True, return_counts=True
    )
    i, j = np.divmod(codes, len(ids))
    lines = sh.linestrings(np.stack([local[i], local[j]], 1))
    candidates = (counts == 2) & ~np.isin(codes, keys[fixed])
    if span:
        # Bound the length of a chord that might otherwise span a curved rim.
        tri = sh.polygons(local[idx])
        near = sh.intersects(tri, mask.boundary) & ~fixed
        overlap = sh.area(sh.intersection(tri[near], mask))
        mixed = (overlap > 0.0002) & (overlap < sh.area(tri[near]) - 0.0002)
        cut = np.flatnonzero(
            candidates & np.isin(codes, keys[near][mixed]) & (sh.length(lines) > span)
        )
        fraction = np.full(len(cut), 0.5)
    else:
        targets = np.flatnonzero(
            candidates
            & sh.intersects(lines, mask.boundary)
            & (sh.length(lines) > 0.025)
        )
        cut = []
        fraction = []
        for index, part in zip(
            targets, sh.intersection(lines[targets], mask.boundary), strict=True
        ):
            x, y = local[i[index]], local[j[index]]
            length = np.linalg.norm(y - x)
            d = np.linalg.norm(sh.get_coordinates(part) - x, axis=1)
            d = d[np.minimum(d, length - d) > 0.008]
            if len(d):
                cut.append(index)
                fraction.append(np.median(d) / length)
        cut = np.array(cut, int)
        fraction = np.asarray(fraction)
    left = points[ids[i[cut]]].astype(float)
    right = points[ids[j[cut]]].astype(float)
    extra = (left + fraction[:, None] * (right - left)).astype(points.dtype)
    for _ in range(16):
        if not len(cut):
            return points, faces, fixed, 0.0
        tags = np.full(len(codes), -1, dtype=int)
        tags[cut] = np.arange(len(cut)) + len(points)
        mid = tags[rev].reshape(keys.shape)
        changed = np.flatnonzero(np.any(mid >= 0, axis=1))
        _require(not fixed[changed].any(), "Split of previously paved face")
        children, which = aprons.subdivide(faces[changed], mid[changed])
        parent = changed[which]
        v = np.vstack([points, extra])
        p, q, r = v[children].astype(float).transpose(1, 0, 2)
        twice_area = np.cross(q - p, r - p)[:, 1]
        base = points[faces[parent]].astype(float)
        n = np.cross(base[:, 1] - base[:, 0], base[:, 2] - base[:, 0])
        error = np.max(
            abs(np.einsum("ijk,ik->ij", v[children] - base[:, :1], n) / n[:, 1, None]),
            axis=1,
        )
        bad = (twice_area < 1e-5) | (error > 0.001)
        if not bad.any():
            break
        # Quantization can create a sliver. Withdraw its cuts on both sides.
        keep = ~np.isin(np.arange(len(cut)), np.unique(mid[parent[bad]]) - len(points))
        cut, extra = cut[keep], extra[keep]
    else:
        raise ValueError("Unstable branch subdivision")
    changed, first = np.unique(parent, return_index=True)
    f = faces.copy()
    f[changed] = children[first]
    f = np.vstack([f, np.delete(children, first, axis=0)])
    _require(len(f) - len(faces) == 2 * len(extra), "Unpaired branch cuts")
    return v, f, np.r_[fixed, np.zeros(len(f) - len(faces), bool)], float(error.max())


def _refine(points, faces, paved, mask, frame):
    origin, axes = frame
    xy = (points[:, ::2] - origin) @ axes.T
    a, b, c, d = mask.bounds
    near = (
        (xy[:, 0] >= a - 8)
        & (xy[:, 0] <= c + 8)
        & (xy[:, 1] >= b - 8)
        & (xy[:, 1] <= d + 8)
    )
    subset = np.flatnonzero(near[faces].any(1))
    local = faces[subset]
    fixed = np.isin(subset, paved)
    v = points
    error = 0.0
    inset = mask.buffer(-INSET, quad_segs=4)
    for span in (1.80, 1.10, 0.65, 0.0, 0.0):
        v, local, fixed, dz = _split(v, local, fixed, inset, frame, span)
        error += dz
    f = faces.copy()
    f[subset] = local[: len(subset)]
    f = np.vstack([f, local[len(subset) :]])
    rows = np.r_[subset, np.arange(len(faces), len(f))]
    _require(
        np.array_equal(f[paved], faces[paved])
        and np.array_equal(v[: len(points)], points)
        and len(f) - len(faces) == 2 * (len(v) - len(points))
        and error <= 0.001,
        "Branch changed original paving or terrain",
    )
    return v, f, rows, error


def _candidates(v, f, rows, paved, mask, frame):
    origin, axes = frame
    rows = rows[~np.isin(rows, paved)]
    uv = (v[f[rows]][:, :, [0, 2]] - origin) @ axes.T
    polys = sh.polygons(uv)
    hit = np.flatnonzero(sh.covers(mask, polys))
    _require(len(hit) > 0, "No branch candidates")
    # Global indices can change when distant terrain is refined. The actual
    # triangle positions, including their winding, must reproduce exactly.
    xyz = v[f[rows[hit]]].astype("<f4")
    order = np.lexsort(xyz.reshape(-1, 9).T[::-1])
    chosen = hit[order]
    return rows[chosen], polys[chosen], apron_review._hash(xyz[order])


def _linked(faces, existing, proposed):
    """Include only components sharing an edge with the earlier apron."""
    f = faces[np.r_[existing, proposed]]
    edges = np.sort(
        np.stack([f, np.roll(f, -1, axis=1)], axis=-1).reshape(-1, 2), axis=1
    )
    _, rev, n = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    _require(n.max() <= 2, "Non-manifold branch")
    e = (np.cumsum(n) - 1)[n == 2]
    owners = np.argsort(rev) // 3
    graph = coo_matrix(
        (np.ones(len(e)), (owners[e], owners[e - 1])), shape=(len(f), len(f))
    )
    _, tags = csgraph.connected_components(graph, directed=False)
    return np.isin(tags[len(existing) :], tags[: len(existing)])


def _sources(tri, cfg, temp):
    # The normal junction crop stops partway along the branch. Read only
    # registered local Ground tiles. No archive fetch or game files involved.
    paths = []
    for tile, digest in cfg["lp"].items():
        _require(len(tile) == 8 and tile.isalnum(), "Invalid branch tile")
        path = (
            apron.ROOT
            / survey.RAW
            / "2019/LP/Ground"
            / tile[:2]
            / tile[2:4]
            / tile[4:6]
            / (tile + ".zip")
        )
        _require(project.sha(path) == digest, "Stale LP branch archive")
        paths.append(path)
    crop = temp / "points.npz"
    xy = tri[:, :, :2].reshape(-1, 2)
    center = (xy.max(0) + xy.min(0)) / 2
    survey.crop(
        paths, center[None], np.linalg.norm(xy - center, axis=1).max() + 2, crop
    )
    with np.load(crop) as cloud:
        points, cls = cloud["p"], cloud["cls"]
    inventory = {}
    rgb = aprons.photos(tri.mean(1)[:, :2], inventory)
    _require(inventory == cfg["ortho"], "Unregistered branch photography")
    ground = points[cls == 2]
    raised = points[(cls != 2) & (cls != 7)]
    status = aprons.classify(tri, rgb, ground, raised)
    samples = np.concatenate(
        [tri.mean(1)[:, None, :], 0.6 * tri + 0.4 * tri.mean(1)[:, None, :]], axis=1
    )
    raw = points[cls != 7]
    dist, idx = cKDTree(raw[:, :2]).query(samples[:, :, :2], k=10)
    n = ((dist < 0.4) & (abs(raw[idx, 2] - samples[:, :, 2, None]) < 0.10)).sum(2)
    return status, n.min(1) >= 3


def _roles(status, low, polys, lip, installed, cfg):
    review = cfg["mobile"]
    ids = np.asarray(review["indices"], dtype=int)
    _require(
        len(ids) == review["faces"] > 0
        and np.all(np.diff(ids) > 0)
        and ids[0] >= 0
        and ids[-1] < len(status)
        and 0 < review["radius_m"] <= 0.07
        and 0 <= review["residual_m"] <= 0.10,
        "Invalid mobile face review",
    )
    # Assignments overlapping the deliberately narrowed visual island are
    # design decisions, even if the ordinary surface classifier accepts them.
    setback = sh.intersects(polys, lip)
    margin = sh.distance(polys, installed)
    _require(
        not setback[ids].any()
        and np.all(margin[ids] < 1.0)
        and not np.isin(status[ids], ["supported", "steep"]).any(),
        "Detached mobile review",
    )
    mixed = low & (margin <= 0.45)
    roles = np.select(
        [setback, status == "supported", mixed],
        ["setback", "survey", "mixed"],
        default="unresolved",
    )
    roles[ids] = "mobile"
    return roles.astype("<U12")


def _layer_height(tri, xy):
    a, b, c = tri.transpose(1, 0, 2)
    n = np.cross(b - a, c - a)
    _require(np.all(n[:, 1] > 0), "Degenerate branch plane")
    return a[:, 1] - np.sum(n[:, ::2] * (xy - a[:, ::2]), axis=1) / n[:, 1]


def _contact(display, collision):
    """Find every linear height extremum on the triangle overlay."""
    xz = display[:, :, ::2]
    a = sh.polygons(xz)
    b = sh.polygons(collision[:, :, ::2])
    i, j = sh.STRtree(b).query(a, predicate="intersects")
    pieces = sh.intersection(a[i], b[j])
    area = np.bincount(i, weights=sh.area(pieces), minlength=len(display))
    _require(
        np.allclose(area, sh.area(a), rtol=1.0e-7, atol=1.0e-9),
        "Missing or overlapping collision coverage under branch",
    )
    xy, k = sh.get_coordinates(pieces, return_index=True)
    dz = abs(_layer_height(display[i[k]], xy) - _layer_height(collision[j[k]], xy))
    _require(
        len(dz) > 0 and np.max(dz) <= 0.10, "Excessive branch display height mismatch"
    )
    return float(dz.max())


def _clearance(stage_dir, stage, folder, points, display, supports, grid):
    area = sh.coverage_union_all(sh.polygons(display[:, :, ::2]))
    scene = folder / "scenery.geojson"
    _require(
        project.sha(scene) == stage["validation"]["roadside"]["scenery_sha256"],
        "Stale branch scenery",
    )
    hazard = apron.obstacles(stage, _read(scene), points)
    _require(
        area.is_valid
        and area.geom_type == "Polygon"
        and area.distance(supports) >= 0.35
        and not len(hazard.query(area, predicate="dwithin", distance=0.02))
        and area.intersection(sh.Polygon(apron.perimeter(grid)[:, ::2])).area < 1e-7,
        "Branch overlaps supports, road or roadside furniture",
    )
    v, f = terrain_ir._arrays(
        *apron.glb(stage_dir / "collision.glb"), 1, terrain_ir.GRASS
    )
    lo = display[:, :, ::2].min((0, 1))
    hi = display[:, :, ::2].max((0, 1))
    candidates = ((v[f][:, :, ::2].max(1) >= lo) & (v[f][:, :, ::2].min(1) <= hi)).all(
        1
    )
    error = _contact(display, v[f[candidates]].astype(float))
    return {"support_gap_m": area.distance(supports), "max_contact_error_m": error}


def _on_pavement(stage_dir, stage, triangles):
    """Withhold whole faces straddling a full-resolution pavement chord."""
    road, _ = terrain_ir._arrays(*apron.glb(stage_dir / "collision.glb"), 0, acr.CODE)
    meta = stage["validation"]
    n, k = meta["gate_rows"][-1] + 1, meta["columns"]
    rim = apron.perimeter(road[: n * k].reshape(n, k, 3))[:, ::2]
    xy = triangles[:, :, ::2].astype(float)
    rect = sh.box(*(xy.min((0, 1)) - 0.1), *(xy.max((0, 1)) + 0.1))
    boundary = sh.Polygon(rim).intersection(rect)
    return sh.area(sh.intersection(boundary, sh.polygons(xy))) > 1.0e-9


def _decide(cfg, polys, candidates, f, paved, status, low, lip, installed, rim):
    roles = _roles(status, low, polys, lip, installed, cfg)
    roles[rim] = "rim"
    use = np.isin(roles, ROLES[:4])
    linked = _linked(f, paved, candidates[use])
    roles[np.flatnonzero(use)[~linked]] = "detached"
    chosen = np.isin(roles, ROLES[:4])
    _require(chosen.any(), "Disconnected branch")
    gap = sh.distance(polys[chosen], installed).min()
    areas = sh.area(polys)
    _require(
        gap >= INSET
        and areas[chosen].sum() <= cfg["max_area_m2"]
        and apron_review._hash(roles.astype("S12")) == cfg["roles_sha256"],
        "Unreviewed branch assignment or encroachment",
    )
    groups = {}
    for name in ROLES:
        select = roles == name
        groups[name] = {
            "faces": candidates[select].tolist(),
            "m2": float(areas[select].sum()),
            "status": dict(Counter(status[select].tolist())),
        }
    return candidates[chosen], groups, float(gap)


def _update(info, branch, extra, shared):
    # Replay the original material review on top of the enlarged base. Its
    # three patches and their original evidence must still verify independently.
    result = deepcopy(info)
    prior = result.pop("material_review")
    before = prior["before"]
    key = branch["area"]
    earlier = [i for row in prior["patches"] for i in row["faces"]]
    original = np.setdiff1d(result["faces"], earlier)
    _require(
        len(original) + len(earlier) == len(result["faces"])
        and len(original) == before["triangles"]
        and apron_review._hash(original.astype("<i8")) == before["faces_sha256"]
        and not np.isin(extra, result["faces"]).any(),
        "Lost original apron or duplicate paving",
    )
    area = deepcopy(before["area"])
    area["triangles"] += len(extra)
    area["m2"] = round(area["m2"] + branch["added_m2"], 2)
    edge = deepcopy(before["edge"])
    edge["new_paving"] += len(extra)
    result["areas"] = [area if r["id"] == key else r for r in result["areas"]]
    result["edge_alignment"]["areas"][key] = edge
    result["faces"] = np.sort(np.r_[original, extra]).tolist()
    result["triangles"] = len(result["faces"])
    stats = result["refinement"]
    stats["added_vertices"] += branch["added_vertices"]
    stats["added_triangles"] += branch["added_triangles"]
    stats["max_height_error_m"] += branch["max_plane_error_m"]
    stats["shared_edges"] = shared
    result["branch_review"] = {**branch, "original_before": before}
    return apron_review._summary(result, prior)


def _features(groups, points, faces, origin, area):
    for role, data in groups.items():
        if not data["faces"]:
            continue
        xy = points[faces[data["faces"]]][:, :, [0, 2]].astype(float) * [1, -1] + origin
        region = sh.coverage_union_all(sh.polygons(xy))
        wgs = sh.transform(region, survey.INV.transform, interleaved=False)
        yield {
            "type": "Feature",
            "properties": {
                "area": area,
                "role": "branch_" + role,
                "display_paving": role in ROLES[:4],
                "m2": data["m2"],
            },
            "geometry": sh.geometry.mapping(wgs),
        }


def prepare(stage_dir, folder, info):
    """After apron_review.prepare, before the apron patch and gutter split."""
    stage_dir, folder = Path(stage_dir), Path(folder)
    render = stage_dir / "render"
    layer = render / apron.LAYER
    path = layer.with_suffix(".json")
    saved = _read(path)
    stage = _read(stage_dir / "stage.json")
    cfg, digest, origin, offset, basis, shape, lip, installed, supports = _registered(
        stage, folder
    )
    _require(
        "branch_review" not in saved
        and "material_review" in saved
        and saved["material_review"]["settings_sha256"] == cfg["review_sha256"]
        and saved["material_review"]["area"] == cfg["area"]
        and saved["ground_sha256"] == project.sha(folder / "junctions/cloud.npz")
        and saved["settings_sha256"]
        == project.sha(apron.ROOT / "routes" / (stage["id"] + ".aprons.toml"))
        and not (render / "touge_gutter.json").exists()
        and info == {**saved, "sha256": project.sha(path)}
        and all(
            project.sha(layer.with_suffix(ext)) == value
            for ext, value in saved["outputs"].items()
        ),
        "Requires an intact reviewed apron before gutter preparation",
    )
    apron_edges.verify(saved)
    grid = apron.surface(stage_dir, stage)[2]
    points, faces, paved = apron.read_surface(stage_dir)
    v, f, rows, drift = _refine(points, faces, paved, shape, (offset, basis))
    candidates, polys, positions = _candidates(
        v, f, rows, paved, shape, (offset, basis)
    )
    _require(
        positions == cfg["positions_sha256"]
        and len(candidates) == cfg["candidates"]
        and len(f) - len(faces) == cfg["added_triangles"],
        "Changed local branch triangles",
    )
    source = render / apron.SURFACE
    with TemporaryDirectory(dir=render) as tmp:
        root = Path(tmp)
        tri = v[f[candidates]][:, :, [0, 2, 1]].astype(float) * [1, -1, 1] + [
            *origin,
            0,
        ]
        status, low = _sources(tri, cfg, root)
        rim = _on_pavement(stage_dir, stage, v[f[candidates]])
        added, groups, gap = _decide(
            cfg, polys, candidates, f, paved, status, low, lip, installed, rim
        )
        clearance = _clearance(
            stage_dir, stage, folder, v, v[f[added]].astype(float), supports, grid
        )
        target = root / source.name
        apron.write_surface(source, target, v, f)
        test, idx = terrain_ir._arrays(*apron.glb(target), 1, terrain_ir.GRASS)
        _require(
            np.array_equal(test, v) and np.array_equal(idx, f),
            "Branch surface did not round-trip",
        )
        shared, attached = terrain_ir._check_tin(
            grid, test, idx, stage["validation"]["terrain"]["outer_count"]
        )
        _require(
            attached == saved["refinement"]["attachment_edges"],
            "Changed branch road rim",
        )
        branch = {
            "area": cfg["area"],
            "settings_sha256": digest,
            "input_sha256": saved["refined_sha256"],
            "positions_sha256": positions,
            "limit_v_m": cfg["limit_v_m"],
            "groups": groups,
            "added_vertices": len(v) - len(points),
            "added_triangles": len(f) - len(faces),
            "new_paving": len(added),
            "added_m2": sum(groups[name]["m2"] for name in ROLES[:4]),
            "kerb_gap_m": gap,
            "max_plane_error_m": drift,
            **clearance,
            "warning": WARNING,
        }
        result = _update(saved, branch, added, shared)
        result["refined_sha256"] = project.sha(target)
        regions = _read(layer.with_suffix(".geojson"))
        regions["features"].extend(_features(groups, v, f, origin, cfg["area"]))
        out = root / layer.name
        out.with_suffix(".glb").write_bytes(apron.preview(v, f[result["faces"]]))
        survey.write_json(out.with_suffix(".geojson"), regions)
        for ext in (".glb", ".geojson"):
            result["outputs"][ext] = project.sha(out.with_suffix(ext))
        survey.write_json(out.with_suffix(".json"), result)
        target.replace(source)
        for ext in (".glb", ".geojson", ".json"):
            out.with_suffix(ext).replace(layer.with_suffix(ext))
    return {**result, "sha256": project.sha(path)}


def verify(stage_dir, report):
    """Validate the emitted material and the independently registered face groups."""
    stage_dir = Path(stage_dir)
    apron_review.verify(stage_dir, report)
    stage = _read(stage_dir / "stage.json")
    cfg, digest, _, _offset, _basis, _, _, _, _ = _registered(stage)
    info = _read(stage_dir / "render" / (apron.LAYER + ".json"))
    audit = info.get("branch_review", {})
    _require(
        audit.get("settings_sha256") == digest
        and audit["warning"] == WARNING
        and audit["area"] == cfg["area"]
        and audit["positions_sha256"] == cfg["positions_sha256"]
        and audit["added_triangles"]
        == cfg["added_triangles"]
        == 2 * audit["added_vertices"]
        and 0 <= audit["max_contact_error_m"] <= 0.10
        and audit["support_gap_m"] >= 0.35
        and audit["kerb_gap_m"] >= INSET,
        "Missing or stale branch review",
    )
    points, faces, paved = apron.read_surface(stage_dir)
    labels = [name for name in ROLES for _ in audit["groups"][name]["faces"]]
    ids = np.array([i for name in ROLES for i in audit["groups"][name]["faces"]])
    _require(
        len(ids) == len(set(ids)) == cfg["candidates"]
        and ids.min() >= 0
        and ids.max() < len(faces),
        "Invalid branch review faces",
    )
    xyz = points[faces[ids]].astype("<f4")
    order = np.lexsort(xyz.reshape(-1, 9).T[::-1])
    used = np.isin(labels, ROLES[:4])
    _require(
        apron_review._hash(xyz[order]) == cfg["positions_sha256"]
        and apron_review._hash(np.asarray(labels, dtype="S12")[order])
        == cfg["roles_sha256"]
        and np.array_equal(used, np.isin(ids, paved))
        and used.sum() == audit["new_paving"],
        "Changed branch positions or decisions",
    )
    return audit
