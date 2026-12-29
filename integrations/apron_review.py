"""Opt-in material review of whole terrain faces using pinned mobile evidence.

Replay LP and photo gates against the prepared geometry. The two presumptive
vehicles are exceptions only at the reviewed returns and on those exact faces.
All survey rejections remain visible in the prior and final diagnostic counts.
"""

import hashlib
import json
import re
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from integrations import apron, apron_edges, island
from touge import aprons, project, survey, width
from touge.acr import _require

WARNING = (
    "Possible transient vehicles in airborne data. Keep the original flags. "
    "Visual paving only. No added driving lanes or collision changes."
)


def _hash(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def _registered(stage, folder=None):
    name = stage["id"]
    _require(re.fullmatch(r"[a-zA-Z0-9_-]+", name), "Invalid stage name")
    root = apron.ROOT / "routes"
    source = root / (name + ".apron-review.toml")
    cfg = aprons.read(source)
    ref = stage["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    guide = root / (name + ".aprons.toml")
    plan = root / (name + ".island.toml")
    meta = stage["validation"]["island"]
    _require(
        cfg["stage"] == name
        and stage["direction"] == "forwards"
        and ref["crs"] == "EPSG:6676"
        and aprons.read(guide)["guide_sha256"] == cfg["guide_sha256"]
        and meta["enabled"]
        and not meta["collision"]
        and project.sha(plan) == cfg["island_sha256"] == meta["source_sha256"]
        and aprons.read(plan)["guide_m"] == cfg["station_m"]
        and cfg["credit"].strip()
        and len({p["id"] for p in cfg["patch"]}) == len(cfg["patch"]) > 0,
        "Unregistered apron review or mismatched island",
    )
    if folder is not None:
        with np.load(folder / "road.npz") as road, np.load(folder / "mesh.npz") as mesh:
            _require(
                folder.name == name
                and width.frame_id(road) == cfg["frame"]
                and np.array_equal(mesh["origin"][:2], origin),
                "Stale apron review frame",
            )
    line, at, areas = aprons.outlines(guide)
    area = next(a for a in areas if a["id"] == cfg["area"])
    s = np.array([cfg["station_m"]])
    _require(0 < s[0] < line.length, "Invalid apron station")
    anchor = at(s, np.zeros(1))[0]
    left = at(s, np.ones(1))[0] - anchor
    axes = np.array([left[::-1] * [1, -1], left])
    return cfg, project.sha(source), origin, anchor, axes, area, aprons.read(plan)


def _selection(patch, uv, faces, points, paved):
    """Recover the measured footprint, including narrow triangles at the edge."""
    contour = sh.Polygon(patch["uv"])
    _require(
        contour.is_valid
        and 0 < contour.area < 10
        and np.max(np.abs(contour.bounds)) < 20
        and 0 < patch["mobile_max_sample_distance_m"] < 0.07
        and 0 <= patch["mobile_max_plane_error_m"] <= 0.10
        and 0 <= patch["mobile_max_rise_m"] < 0.15
        and patch["mobile_points"] >= 2 * patch["mobile_cells"] > 0
        and abs(patch["mobile_cells"] * 0.04**2 - contour.area) < 0.03,
        "Missing or conflicting mobile evidence",
    )
    # Four decimals in the register, so allow 0.1 mm at the boundary.
    # The ordered vertex digest below must still match byte for byte.
    region = contour.buffer(0.0001)
    sh.prepare(region)
    within = sh.contains_xy(region, *uv.T)
    ids = np.flatnonzero(within[faces].all(1))
    ids = ids[sh.covers(region, sh.polygons(uv[faces[ids]]))]
    shape = sh.coverage_union_all(sh.polygons(uv[faces[ids]]))
    _require(
        len(ids) == patch["triangles"] > 0
        and not np.isin(ids, paved).any()
        and _hash(points[faces[ids]].astype("<f4")) == patch["positions_sha256"]
        and shape.geom_type == "Polygon"
        and shape.is_valid
        and not shape.interiors
        and shape.boundary.hausdorff_distance(contour.boundary) < 0.0001,
        "Changed or partly paved review footprint",
    )
    return ids, shape


def _reclassify(patch, tri, rgb, ground, raised):
    """Only an exact set of previously reviewed LP points may be ignored."""
    before = aprons.classify(tri, rgb, ground, raised)
    kind = patch["review"]
    _require(kind in ("transient", "kerb"), "Unknown material review")
    if kind == "kerb":
        _require(
            patch["lp_hits"] == 0 and np.all(before == "supported"),
            "Unsupported kerb exterior",
        )
        return
    _require(np.all(before == "raised"), "Changed transient evidence")
    # Match the original 40 cm XY search and 24 cm to 3 m height window.
    found = np.zeros(len(raised), bool)
    for xyz in tri.mean(1):
        dx, dy, dz = (raised[:, :3] - xyz).T
        found |= (dx**2 + dy**2 <= 0.4**2) & (dz > 0.24) & (dz < 3)
    mm = np.rint(raised[found, :3] * 1000).astype("<i8")
    _require(
        len(mm) == patch["lp_hits"] > 0
        and _hash(mm[np.lexsort(mm.T)]) == patch["lp_sha256"],
        "Changed airborne returns",
    )
    after = aprons.classify(tri, rgb, ground, raised[~found])
    _require(
        np.all(after == "supported"), "Remaining obstruction or unsupported ground"
    )


def _protect(patch, cfg, area, shape, lips, fixtures):
    """Keep every other split and both versions of the island inviolate."""
    cuts = [name for name, poly in area["cuts"] if poly.intersects(shape)]
    _require(
        area["bounds"].covers(shape)
        and cuts == ([cfg["kerb_split"]] if patch["review"] == "kerb" else [])
        and min(shape.distance(lip) for lip in lips) >= 0.10
        and shape.distance(fixtures) >= 0.35,
        "Outside reviewed apron or touching a protected feature",
    )


def _interface(uv, faces, paved, ids, rim):
    """Each patch must touch existing paving and shorten its exposed edge."""

    def sides(rows):
        return Counter(
            tuple(sorted((a, b)))
            for a, b in zip(
                rows.ravel(), np.roll(rows, -1, axis=1).ravel(), strict=True
            )
        )

    candidates = np.zeros(len(uv), bool)
    candidates[faces[ids]] = True
    local = candidates[faces].sum(axis=1) >= 2
    existing = sides(faces[paved[local[paved]]])
    total = sides(faces[local])
    before, after = 0.0, 0.0
    for edge, count in sides(faces[ids]).items():
        a, b = edge
        _require(count <= total[edge] <= 2, "Non-manifold material boundary")
        if count == 2:
            continue
        if total[edge] == 1:
            _require(b < rim, "Unpaired interior material edge")
        elif existing[edge]:
            before += np.linalg.norm(uv[a] - uv[b])
        else:
            after += np.linalg.norm(uv[a] - uv[b])
    _require(before > 0 and after <= before, "Fragmented apron material")


def _evaluate(stage, folder, info, points, faces, paved, rim):
    cfg, digest, origin, anchor, axes, area, plan = _registered(stage, folder)
    scene = folder / "scenery.geojson"
    cloud = folder / "junctions/cloud.npz"
    _require(
        info["ground_sha256"] == project.sha(cloud)
        and project.sha(scene) == stage["validation"]["roadside"]["scenery_sha256"],
        "Stale LP or roadside input",
    )
    hazard = apron.obstacles(stage, json.loads(scene.read_bytes()), points)
    en = points[:, [0, 2]].astype(float) * [1, -1] + origin
    uv = (en - anchor) @ axes.T
    meta = stage["validation"]
    lip = sh.Polygon(np.asarray(plan["rim"])[:, :2])
    actual = sh.Polygon(np.asarray(meta["island"]["footprint_xz"]) * [1, -1] + origin)
    surveyed = sh.transform(lip, lambda p: p @ axes + anchor)
    _require(
        actual.hausdorff_distance(
            sh.transform(island.outline(plan)[1], lambda p: p @ axes + anchor)
        )
        < 0.002,
        "Island registration changed",
    )
    items = meta["fixtures"]["items"]
    fixtures = sh.union_all(
        [sh.Polygon(np.asarray(i["footprint_xz"]) * [1, -1] + origin) for i in items]
    )
    _require(
        set(meta["island"]["supports"]) <= {i["id"] for i in items}
        and not fixtures.is_empty,
        "Missing island supports",
    )
    with np.load(cloud) as archive:
        p, c = archive["p"], archive["cls"]
        near = np.max(np.abs(p[:, :2] - anchor), axis=1) < 35
        ground = p[near & (c == 2)]
        raised = p[near & (c != 2) & (c != 7)]
    records = []
    features = []
    added = []
    for patch in cfg["patch"]:
        ids, shape = _selection(patch, uv, faces, points, paved)
        _interface(uv, faces, paved, ids, rim)
        footprint = sh.transform(shape, lambda p: p @ axes + anchor)
        _protect(patch, cfg, area, footprint, (surveyed, actual), fixtures)
        xz = sh.transform(footprint, lambda p: (p - origin) * [1, -1])
        _require(
            not len(hazard.query(xz, predicate="dwithin", distance=0.02)),
            "Prepared obstacle at apron review",
        )
        tri = np.dstack((en[faces[ids]], points[faces[ids], 1]))
        tiles = {}
        rgb = aprons.photos(tri.mean(1)[:, :2], tiles)
        _require(
            tiles and tiles.items() <= info["tiles"].items(), "Changed Ortho input"
        )
        _reclassify(patch, tri, rgb, ground, raised)
        records.append({**patch, "faces": ids.tolist(), "m2": shape.area})
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "area": cfg["area"],
                    "role": "visual_proposal",
                    "evidence": patch["id"],
                    "review": True,
                    "driving_lane": False,
                },
                "geometry": sh.geometry.mapping(
                    sh.transform(footprint, survey.INV.transform, interleaved=False)
                ),
            }
        )
        added.extend(ids.tolist())
    _require(len(set(added)) == len(added), "Overlapping review patches")
    selected = faces[np.r_[paved, added]]
    _require(
        aprons.connected(selected, sh.area(sh.polygons(en[selected]))).all(),
        "Isolated apron patch",
    )
    return {
        "settings_sha256": digest,
        "area": cfg["area"],
        "patches": records,
        "warning": WARNING,
        "credit": cfg["credit"],
    }, features


def _summary(info, review):
    """Keep the edge solver counts and all rejection reasons for comparison."""
    result = deepcopy(info)
    key = review["area"]
    areas = {row["id"]: row for row in result["areas"]}
    area = areas[key]
    edge = result["edge_alignment"]["areas"][key]
    prior = np.asarray(info["faces"], dtype="<i8")
    extra = [i for row in review["patches"] for i in row["faces"]]
    m2 = sum(row["m2"] for row in review["patches"])
    _require(
        "material_review" not in info
        and extra
        and len(set(extra)) == len(extra)
        and not np.isin(extra, prior).any(),
        "Duplicate apron review",
    )
    result["material_review"] = {
        **review,
        "before": {
            "area": deepcopy(area),
            "edge": deepcopy(edge),
            "faces_sha256": _hash(prior),
            "triangles": len(prior),
        },
        "added_triangles": len(extra),
        "added_m2": m2,
    }
    area["triangles"] += len(extra)
    area["m2"] = round(area["m2"] + m2, 2)
    edge["new_paving"] += len(extra)
    result["faces"] = sorted(info["faces"] + extra)
    result["triangles"] = len(result["faces"])
    apron_edges.verify(result)
    return result


def prepare(stage_dir, folder, info):
    """Run immediately after apron.prepare, before apron.patch and gutters."""
    render = stage_dir / "render"
    layer = render / apron.LAYER
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    path = layer.with_suffix(".json")
    saved = json.loads(path.read_bytes())
    _require(
        "edge_alignment" in saved
        and "material_review" not in saved
        and info == {**saved, "sha256": project.sha(path)}
        and all(
            project.sha(layer.with_suffix(ext)) == digest
            for ext, digest in saved["outputs"].items()
        ),
        "Expected original aligned apron",
    )
    apron_edges.verify(saved)
    points, faces, paved = apron.read_surface(stage_dir)
    compact = json.loads((render / "touge_surface.json").read_bytes())
    _require(
        compact["visual_sha256"] == saved["surface_sha256"]
        and compact["collision_sha256"] == saved["collision_sha256"]
        and compact["open_interior_edges"] == compact["max_shared_gap_m"] == 0,
        "Stale compact surface",
    )
    rim = 2 * (compact["road"]["retained_rows"] + stage["validation"]["columns"]) - 4
    review, features = _evaluate(stage, folder, saved, points, faces, paved, rim)
    result = _summary(saved, review)
    regions = json.loads(layer.with_suffix(".geojson").read_bytes())
    regions["features"].extend(features)
    regions["attribution"] = result["credit"] = review["credit"]
    # Publish the new manifest last. A stale or incomplete bundle fails verification.
    with TemporaryDirectory(dir=render) as tmp:
        out = Path(tmp) / layer.name
        out.with_suffix(".glb").write_bytes(
            apron.preview(points, faces[result["faces"]])
        )
        survey.write_json(out.with_suffix(".geojson"), regions)
        for ext in (".glb", ".geojson"):
            result["outputs"][ext] = project.sha(out.with_suffix(ext))
        survey.write_json(out.with_suffix(".json"), result)
        for ext in (".glb", ".geojson", ".json"):
            out.with_suffix(ext).replace(layer.with_suffix(ext))
    return {**result, "sha256": project.sha(path)}


def verify(stage_dir, report):
    """Require the registered patch shapes plus all original face decisions."""
    apron.verify(stage_dir, report, align_edges=True)
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    cfg, digest, origin, anchor, axes, _, _ = _registered(stage)
    info = json.loads((stage_dir / "render" / (apron.LAYER + ".json")).read_bytes())
    audit = info.get("material_review", {})
    _require(
        audit.get("settings_sha256") == digest
        and audit["area"] == cfg["area"]
        and audit["warning"] == WARNING
        and info["credit"] == audit["credit"] == cfg["credit"]
        and len(audit["patches"]) == len(cfg["patch"]),
        "Missing or stale material review",
    )
    points, faces, paved = apron.read_surface(stage_dir)
    uv = (points[:, [0, 2]].astype(float) * [1, -1] + origin - anchor) @ axes.T
    added = []
    for patch, record in zip(cfg["patch"], audit["patches"], strict=True):
        ids, shape = _selection(patch, uv, faces, points, [])
        _require(
            record == {**patch, "faces": ids.tolist(), "m2": shape.area},
            "Changed review result",
        )
        added.extend(ids.tolist())
    previous = np.setdiff1d(paved, added)
    before = audit["before"]
    _require(
        _hash(previous.astype("<i8")) == before["faces_sha256"]
        and len(previous) == before["triangles"]
        and len(previous) + len(added) == len(paved),
        "Lost prior apron faces",
    )
    original = deepcopy(info)
    original.pop("material_review")
    original.update(faces=previous.tolist(), triangles=len(previous))
    original["areas"] = [
        before["area"] if a["id"] == audit["area"] else a for a in info["areas"]
    ]
    original["edge_alignment"]["areas"][audit["area"]] = before["edge"]
    apron_edges.verify(original)
    _require(
        _summary(original, audit) == info, "Changed apron review counts or warnings"
    )
    return {
        "area": audit["area"],
        "triangles": len(added),
        "added_m2": audit["added_m2"],
        "warning": WARNING,
    }
