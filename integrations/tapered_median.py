"""Optional visual-only material partition for a surveyed tapered median."""

import hashlib
import json
import re
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import laspy
import numpy as np
import shapely as sh
from scipy.spatial import Delaunay, cKDTree

from integrations import apron, apron_review, drainage_lining, landing_mobile
from integrations import branch_apron as branch
from touge import aprons, project, survey, terrain_ir
from touge.acr import _require

LAYER = "touge_tapered_median"
MANIFEST = LAYER + ".json"
SURFACE = "touge_tapered_surface.glb"
WARNING = "Measured taper, inferred 19 cm concrete width. Flush on the unmodified display slope. Unconfirmed shoulders stay grass. No mobile data on most of the approach. No game contact claim."
REMOVED = {
    "touge_plaza_kerb": 220,
    "touge_plaza_hazard": 20,
    "touge_plaza_reflector": 20,
}


def _read(file):
    return json.loads(file.read_bytes())


def _sha(array):
    return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


def _strip_support(samples, raw, rim):
    """Evaluate each scan strip *alone* at the exact same XY as all four display probes.

    The simplex must be on the apron side of the median, independently measured
    and local. No extrapolation across the lip or the ends of a strip.
    """
    q = samples.reshape(-1, 3)
    result = {}
    disagree = np.zeros(len(q), bool)
    valid = (raw[:, 3] == 2) & ~sh.contains_xy(rim, *raw[:, :2].T)
    for k in np.unique(raw[valid, 5]):
        pts = np.unique(raw[valid & (raw[:, 5] == k), :3], axis=0)
        ok = np.zeros(len(q), bool)
        if len(pts) >= 3 and np.linalg.matrix_rank(pts[:, :2] - pts[0, :2]) == 2:
            tin = Delaunay(pts[:, :2])
            ids = tin.find_simplex(q[:, :2])
            present = np.unique(ids[ids >= 0])
            triangles = pts[tin.simplices[present]]
            normal = np.cross(
                triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]
            )
            good = (abs(normal[:, 2]) > 1e-10) & (
                np.linalg.norm(normal[:, :2], axis=1) <= 0.16 * abs(normal[:, 2])
            )
            good &= ~sh.intersects(sh.polygons(triangles[:, :, :2]), rim)
            use = np.flatnonzero(np.isin(ids, present[good]))
            tri = pts[tin.simplices[ids[use]]]
            n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            radius = np.linalg.norm(tri[:, :, :2] - q[use, None, :2], axis=2).max(1)
            dz = np.abs(np.sum(n * (q[use] - tri[:, 0]), axis=1) / n[:, 2])
            disagree[use] |= (radius <= 0.70) & (dz > 0.10)
            ok[use] = (radius <= 0.70) & (dz <= 0.10)
        result[str(int(k))] = ok.reshape(samples.shape[:2]).all(1)
    return result, disagree.reshape(samples.shape[:2]).any(1)


def _evidence(tri, raw, rgb, grid, rim):
    """Keep the unmodified apron verdict and explicit evidence for exceptions."""
    ground = raw[raw[:, 3] == 2, :3]
    raised = raw[(raw[:, 3] != 2) & (raw[:, 3] != 7), :3]
    status = aprons.classify(tri, rgb, ground, raised)
    mobile, _reach, _error = landing_mobile.check(tri, grid)
    center = tri.mean(1)[:, None, :]
    samples = np.concatenate([center, 0.60 * tri + 0.40 * center], axis=1)
    points = raw[raw[:, 3] != 7, :3]
    d, i = cKDTree(points[:, :2]).query(samples[:, :, :2], k=10)
    low = (
        ((d < 0.4) & (abs(points[i, 2] - samples[:, :, 2, None]) < 0.10)).sum(2) >= 3
    ).all(1)
    # Recheck each non-grade clause of aprons.classify at the unchanged XYZ.
    r, g, b = rgb.astype(float).T
    image = (
        (rgb.mean(1) >= 85)
        & (g - b < 34)
        & (g - r < 20)
        & (r - b < 45)
        & (rgb.max(1) > 18)
    )
    hits = cKDTree(raised[:, :2]).query_ball_point(center[:, 0, :2], 0.40)
    clean = np.array(
        [
            not np.any((raised[i, 2] > h + 0.24) & (raised[i, 2] < h + 3))
            for i, h in zip(hits, center[:, 0, 2], strict=True)
        ]
    )
    other = image & clean & aprons.supported(tri, ground, cKDTree(ground[:, :2]))
    strips, veto = _strip_support(samples, raw, rim)
    count = sum(strips.values())
    return status, mobile, low, other & ~veto, count, strips


def _labels(status, mobile, low, other, count):
    role = np.full(len(status), "hold", dtype="U16")
    role[status == "supported"] = "survey"
    role[(status == "steep") & (mobile == 1) & low & other] = "mobile_grade"
    role[(status == "steep") & (mobile == 0) & low & other & (count >= 2)] = (
        "strip_grade"
    )
    role[mobile == 2] = "disagree"
    return role


def _airborne(cfg, anchor, basis):
    lo, hi = np.array(cfg["crop_uv"]).reshape(2, 2)
    parts = []
    for key, digest in cfg["lp"].items():
        _require(re.fullmatch(r"08[A-Z]{2}\d{4}", key), "Invalid median tile")
        path = (
            apron.ROOT
            / survey.RAW
            / "2019/LP/Ground/08"
            / key[2:4]
            / key[4:6]
            / (key + ".zip")
        )
        _require(project.sha(path) == digest, "Changed median survey archive")
        with (
            zipfile.ZipFile(path) as archive,
            archive.open(key + ".las") as stream,
            laspy.open(stream) as lp,
        ):
            for p in lp.chunk_iterator(500000):
                uv = (np.c_[p.x, p.y] - anchor) @ basis.T
                hit = ((uv > lo) & (uv < hi)).all(1)
                if hit.any():
                    parts.append(
                        np.column_stack(
                            [
                                uv[hit],
                                p.z[hit],
                                p.classification[hit],
                                p.intensity[hit],
                                p.point_source_id[hit],
                            ]
                        )
                    )
    raw = np.vstack(parts)
    _require(
        _sha(raw.astype("<f8")) == cfg["air_sha256"],
        "Changed median observation register",
    )
    return raw


def _surface_sources(cfg, anchor, basis, folder):
    raw = _airborne(cfg, anchor, basis)
    grid = landing_mobile.surface(folder, cfg, anchor, basis)
    return raw, grid


def _partition(points, faces, outline, locked):
    v, f, ids, stats = drainage_lining.partition(points, faces, [outline], locked)
    _require(
        np.array_equal(v[: len(points)], points)
        and np.array_equal(f[locked], faces[locked])
        and stats["max_plane_error_m"] < 0.0001,
        "Changed earlier materials or heights",
    )
    return v, f, np.asarray(ids), stats


def uv(points):
    """Stable metre-scale repeats aligned approximately to the surveyed tangent."""
    return (
        np.asarray(points)[:, [0, 2]]
        @ np.array([[0.32467, 0.945827], [0.945827, -0.32467]])
        / 1.8
    )


def _omissions(stage, cfg):
    """Index only the reviewed contiguous quads, retaining the instance ledger."""
    omitted = set(cfg["omitted_templates"])
    obj = stage["objects"]
    targets = {k: [] for k in REMOVED}
    cursor = {k: 0 for k in REMOVED}
    seen = []
    for instance in obj["instances"]:
        key = instance["template"]
        template = obj["templates"][key]
        strip = template.get("acr_strip")
        if not strip:
            continue
        stem = Path(strip["texture"]).stem
        if stem not in REMOVED:
            continue
        _require(
            template["source"] == "Touge visual plaza proposal"
            and template["decor"] is True
            and strip["texture"] == "render/" + stem + ".dds"
            and "acr_tape" not in template
            and not any(b["shapes"] for b in template["bodies"])
            and instance["id"] == key,
            "Unregistered plaza strip",
        )
        count = 4 * (len(strip["line"]) - 1)
        if key in omitted:
            seen.append([key, instance, template])
            targets[stem].extend(range(cursor[stem], cursor[stem] + count))
        cursor[stem] += count
    _require(
        len(seen) == len(omitted) == len(cfg["omitted_templates"])
        and {r[0] for r in seen} == omitted
        and len(omitted) == 26,
        "Missing or duplicate median strips",
    )
    ranges = {}
    for stem, ids in targets.items():
        _require(
            len(ids) == REMOVED[stem]
            and ids == list(range(ids[0], ids[0] + len(ids)))
            and cursor[stem]
            == stage["validation"]["plazas"]["triangles"][
                stem.removeprefix("touge_plaza_")
            ],
            "Non-contiguous or changed plaza strips",
        )
        ranges[stem] = [ids[0], cursor[stem]]
    digest = hashlib.sha256(
        json.dumps(seen, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    return ranges, digest


def _lock(ap, apron_ids, gutter_ids, white_ids, island_ids):
    groups = [
        *ap["branch_review"]["groups"].values(),
        *(
            row
            for section in ap["slip_review"]["sections"]
            for row in section["groups"].values()
        ),
    ]
    previous = np.array([i for row in groups for i in row["faces"]], int)
    return np.unique(
        np.concatenate([apron_ids, gutter_ids, white_ids, island_ids, previous])
    )


def _candidates(vertices, faces, concrete, locked, rim, offset, axes):
    uv = (vertices[:, ::2] - offset) @ axes.T
    lo, hi = np.asarray(rim.bounds).reshape(2, 2)
    near = ((uv > lo - 2) & (uv < hi + 2)).all(1)
    pool = np.setdiff1d(np.flatnonzero(near[faces].all(1)), np.r_[concrete, locked])
    t = vertices[faces[pool]].astype(float)
    tri = np.concatenate([uv[faces[pool]], t[:, :, 1:2]], axis=2)
    q = tri.mean(1)
    polygons = sh.polygons(tri[:, :, :2])
    take = (
        (q[:, 0] > -26)
        & (q[:, 0] < -4)
        & (q[:, 1] < -2.2)
        & ~sh.contains_xy(rim, *q[:, :2].T)
        & (sh.distance(polygons, rim) < 1.06)
    )
    # Do not let one large face cross a measured step, even if its centre is outside.
    take &= sh.area(sh.intersection(polygons, rim)) < 0.0002
    return pool[take], tri[take]


def _connected(faces, candidates, existing, xy, deck, role):
    """Hold detached flecks. Both paved approach and main rim may seed a component."""
    keep = np.flatnonzero(np.isin(role, ["survey", "mobile_grade", "strip_grade"]))
    eligible = candidates[keep]
    boundary = sh.boundary(sh.polygons(xy[faces[eligible]]))
    seed = sh.length(sh.intersection(boundary, deck.boundary)) > 0.005
    anchors = np.r_[existing, eligible[seed]]
    rest = keep[~seed]
    linked = branch._linked(faces, anchors, candidates[rest])
    result = role.copy()
    result[rest[~linked]] = "detached"
    return result


def _audit(stage_dir, stage, folder, points, faces, ids, cfg, deck, protected):
    """Full triangle overlap test. A valid contact sample alone is insufficient."""
    selected = points[faces[ids]].astype(float)
    region = sh.polygons(selected[:, :, ::2])
    _require(
        not np.intersect1d(ids, protected).size
        and sh.coverage_is_valid(region)
        and np.max(sh.area(sh.intersection(region, deck))) < 1e-8,
        "Median crosses pavement or a protected mask",
    )
    area = sh.coverage_union_all(region)
    scene = folder / "scenery.geojson"
    objects = stage["objects"]
    current = {
        **stage,
        "objects": {
            **objects,
            "instances": [
                o
                for o in objects["instances"]
                if o["template"] not in cfg["omitted_templates"]
            ],
        },
    }
    _require(
        project.sha(scene) == stage["validation"]["roadside"]["scenery_sha256"],
        "Stale median scenery",
    )
    hazard = apron.obstacles(current, _read(scene), points)
    supports = sh.MultiPoint(
        np.vstack(
            [
                x["supports_xz"]
                for x in stage["validation"]["island"]["supports"].values()
            ]
        )
    )
    _require(
        area.is_valid
        and area.distance(supports) >= 0.35
        and not len(hazard.query(area, predicate="dwithin", distance=0.02)),
        "Median overlaps a retained obstacle",
    )
    v, f = terrain_ir._arrays(
        *apron.glb(stage_dir / "collision.glb"), 1, terrain_ir.GRASS
    )
    lo, hi = np.asarray(area.bounds).reshape(2, 2)
    pick = ((v[f][:, :, ::2].max(1) >= lo) & (v[f][:, :, ::2].min(1) <= hi)).all(1)
    return branch._contact(selected, v[f[pick]].astype(float))


def _counts(role, ids, points, faces):
    areas = sh.area(sh.polygons(points[faces[ids]][:, :, ::2]))
    return {
        str(key): {
            "count": int((role == key).sum()),
            "m2": float(areas[role == key].sum()),
            "faces": ids[role == key].tolist(),
        }
        for key in np.unique(role)
    }


def _prior(stage_dir):
    render = stage_dir / "render"
    files = {
        "apron": "touge_apron.json",
        "gutter": "touge_gutter.json",
        "approach": "touge_approach_paint.json",
        "island": "touge_island_finish.json",
    }
    receipts = {key: _read(render / file) for key, file in files.items()}
    hashes = {
        key + "_sha256": project.sha(render / file) for key, file in files.items()
    }
    ap, g, a, i = receipts.values()
    surface = render / "touge_approach_surface.glb"
    _require(
        "turn_review" in a
        and "triangle_review" in a
        and "triangle_review" in ap
        and not any(r["collision_changed"] for r in receipts.values())
        and a["surface_sha256"] == project.sha(surface) == i["surface_sha256"]
        and a["stage_sha256"]
        == project.sha(stage_dir / "stage.json")
        == i["stage_sha256"]
        and a["collision_sha256"]
        == project.sha(stage_dir / "collision.glb")
        == i["collision_sha256"]
        and a["gutter_sha256"] == hashes["gutter_sha256"]
        and a["apron_sha256"] == hashes["apron_sha256"]
        and i["approach_sha256"] == hashes["approach_sha256"],
        "Missing or stale TurnPaint and IslandFinish controls",
    )
    v, f = terrain_ir._arrays(*apron.glb(surface), 1, terrain_ir.GRASS)
    w = np.asarray(a["faces"], int)
    p = np.setdiff1d(np.r_[ap["faces"], np.arange(a["input_faces"], len(f))], w)
    g = np.asarray(g["faces"], int)
    blocked = np.asarray(i["faces"], int)
    _require(
        len(f) == a["input_faces"] + a["added_triangles"]
        and len(p) == a["output_apron"]
        and len(w) == a["triangles"]
        and len(f) - len(np.unique(np.r_[p, g, w, blocked])) == i["ground"],
        "Invalid approach masks",
    )
    return (
        (v, f, p, g, w),
        _lock(ap, p, g, w, blocked),
        {
            **hashes,
            "input_ground": i["ground"],
            "input_apron": len(p),
            "input_faces": len(f),
            "input_paint": len(w),
            "approach_added": a["added_triangles"],
            "approach_start": a["input_faces"],
            "input_sha256": a["surface_sha256"],
            "stage_sha256": a["stage_sha256"],
            "collision_sha256": a["collision_sha256"],
        },
    )


def _settings(stage, folder=None):
    prior, _, origin, anchor, basis, *_ = apron_review._registered(stage, folder)
    path = (
        Path(__file__).resolve().parents[1]
        / "routes"
        / (stage["id"] + ".tapered-median.toml")
    )
    cfg = aprons.read(path)
    _require(
        (cfg["stage"], cfg["frame"], cfg["station_m"])
        == (stage["id"], prior["frame"], prior["station_m"])
        and cfg["credit"].strip(),
        "Stale median station or survey frame",
    )
    ranges, digest = _omissions(stage, cfg)
    _require(digest == cfg["omissions_sha256"], "Changed median placement")
    return cfg, project.sha(path), origin, anchor, basis, ranges


def _layout(cfg, offset, axes):
    rim = sh.Polygon(cfg["rim_uv"])
    cut = sh.Polygon(cfg["band_xz"])
    _require(rim.is_valid and cut.is_valid, "Invalid median envelope")
    core = rim.buffer(-0.19, join_style="mitre")
    target = rim.difference(core).intersection(sh.box(-26, -10, 1, 0))
    actual = sh.transform(cut, lambda x: (x - offset) @ axes.T)
    _require(
        20 < rim.area < 35
        and not len(actual.interiors)
        and actual.area > 7
        and actual.boundary.hausdorff_distance(target.boundary) < 0.003
        and target.symmetric_difference(actual).area < 0.035,
        "Displaced kerb or unsupported end cap",
    )
    return rim, cut


def _split(v, f, mask, locked, cfg):
    near = (
        (v[:, ::2] >= np.asarray(mask.bounds[:2]) - 2)
        & (v[:, ::2] <= np.asarray(mask.bounds[2:]) + 2)
    ).all(1)
    ids = np.flatnonzero(near[f].any(1))
    touched = ids[sh.intersects(sh.polygons(v[f[ids]][:, :, ::2]), mask)]
    xyz = v[f[touched]].astype("<f4").reshape(-1, 9)
    _require(
        _sha(xyz[np.lexsort(xyz.T[::-1])]) == cfg["source_parent_sha256"],
        "Changed median parent triangles",
    )
    out, faces, c, stats = _partition(v, f, mask, locked)
    _require(
        stats["added_triangles"] == cfg["added_triangles"]
        and _sha(out[faces[c]].astype("<f4")) == cfg["concrete_sha256"],
        "Changed concrete selection",
    )
    t = out[faces[np.r_[touched, np.arange(len(f), len(faces))]]][:, :, ::2].astype(
        float
    )
    longest = np.linalg.norm(t - np.roll(t, 1, axis=1), axis=2).max(1)
    minimum = float(np.min(abs(np.linalg.det(t[:, 1:] - t[:, :1])) / longest))
    _require(minimum > 0.002, "Needle triangle in median")
    return out, faces, c, {**stats, "parents": len(touched), "min_altitude_m": minimum}


def _plan(stage_dir, folder=None, record=None):
    stage = _read(stage_dir / "stage.json")
    cfg, digest, origin, anchor, basis, ranges = _settings(stage, folder)
    offset = (anchor - origin) * [1, -1]
    axes = basis * [1, -1]
    rim, mask = _layout(cfg, offset, axes)
    arrays, locked, source = _prior(stage_dir)
    v, f, p, g, w = arrays
    grid = apron.surface(stage_dir, stage)[2]
    road = sh.Polygon(apron.perimeter(grid)[:, ::2])
    deck = road.intersection(mask.envelope.buffer(4))
    out, faces, c, stats = _split(v, f, mask, locked, cfg)
    concrete = sh.coverage_union_all(sh.polygons(out[faces[c]][:, :, ::2]))
    gap = concrete.distance(road)
    _require(
        concrete.is_valid
        and concrete.geom_type == "Polygon"
        and gap >= 0.30
        and concrete.symmetric_difference(mask).area < 0.002,
        "Concrete overlaps a lane or missed the register",
    )
    ids, tri = _candidates(out, faces, c, locked, rim, offset, axes)
    _require(
        _sha(out[faces[ids]].astype("<f4")) == cfg["candidates_sha256"],
        "Changed shoulder candidates",
    )
    if folder is not None:
        raw, mobile = _surface_sources(cfg, anchor, basis, folder)
        sources = {}
        rgb = aprons.photos(tri.mean(1)[:, :2] @ basis + anchor, sources)
        _require(sources == cfg["ortho"], "Changed median photography")
        status, mm, low, other, count, strips = _evidence(tri, raw, rgb, mobile, rim)
        role = _labels(status, mm, low, other, count)
        role[branch._on_pavement(stage_dir, stage, out[faces[ids]])] = "rim"
        role = _connected(faces, ids, p, out[:, ::2], deck, role)
        support = {
            key: ids[val & (role == "strip_grade")].tolist()
            for key, val in strips.items()
        }
    else:
        _require(record is not None, "Missing median evidence assignments")
        role = np.full(len(ids), "", dtype="U16")
        for key, group in record["groups"].items():
            role[np.isin(ids, group["faces"])] = key
        support = record["strip_support"]
    _require(
        _sha(role.astype("S16")) == cfg["labels_sha256"], "Changed survey decisions"
    )
    chosen = ids[np.isin(role, ["survey", "mobile_grade", "strip_grade"])]
    groups = _counts(role, ids, out, faces)
    held = ids[role == "strip_grade"]
    _require(
        all(set(lst) <= set(held) for lst in support.values())
        and np.all(sum(np.isin(held, seq) for seq in support.values()) >= 2),
        "Unconfirmed independent support",
    )
    check = np.r_[c, chosen]
    if folder is not None:
        contact = _audit(stage_dir, stage, folder, out, faces, check, cfg, deck, locked)
    else:
        contact = record["max_contact_error_m"]
    _require(
        0 <= contact <= 0.1 and not np.intersect1d(check, locked).size,
        "Surface clearance failure",
    )
    shared, attach = terrain_ir._check_tin(
        grid, out, faces, stage["validation"]["terrain"]["outer_count"]
    )
    info = {
        **source,
        **stats,
        "schema": 1,
        "enabled": True,
        "stage": stage["id"],
        "settings_sha256": digest,
        "collision_changed": False,
        "warning": WARNING,
        "credit": cfg["credit"],
        "omitted_templates": cfg["omitted_templates"],
        "removed": REMOVED,
        "strip_ranges": ranges,
        "concrete_faces": c.tolist(),
        "paving_faces": chosen.tolist(),
        "concrete_triangles": len(c),
        "paving_triangles": len(chosen),
        "output_apron": len(p) + len(chosen),
        "output_ground": source["input_ground"] + stats["added_triangles"] - len(check),
        "shared_edges": int(shared),
        "attachment_edges": int(attach),
        "open_interior_edges": 0,
        "max_contact_error_m": float(contact),
        "clearance_m": float(gap),
        "groups": groups,
        "strip_support": support,
    }
    return (out, faces, np.union1d(p, chosen), g, w, c), info


def prepare(stage_dir, folder):
    stage_dir = Path(stage_dir)
    arrays, info = _plan(stage_dir, Path(folder))
    render = stage_dir / "render"
    with TemporaryDirectory(dir=render) as tmp:
        path = Path(tmp) / SURFACE
        apron.write_surface(render / "touge_approach_surface.glb", path, *arrays[:2])
        info["surface_sha256"] = project.sha(path)
        receipt = Path(tmp) / MANIFEST
        survey.write_json(receipt, info)
        path.replace(render / SURFACE)
        receipt.replace(render / MANIFEST)
    return {**info, "sha256": project.sha(render / MANIFEST)}


def _replay(stage_dir):
    stage_dir = Path(stage_dir)
    render = stage_dir / "render"
    record = _read(render / MANIFEST)
    arrays, info = _plan(stage_dir, record=record)
    surface = render / SURFACE
    info["surface_sha256"] = project.sha(surface)
    _require(record == info, "Stale median ledger")
    # Regenerate the complete GLB, including both untouched driving primitives.
    with TemporaryDirectory() as tmp:
        expected = Path(tmp) / SURFACE
        apron.write_surface(
            render / "touge_approach_surface.glb", expected, *arrays[:2]
        )
        _require(
            project.sha(expected) == info["surface_sha256"], "Stale median display"
        )
    return arrays, {**info, "sha256": project.sha(render / MANIFEST)}


def check(stage_dir):
    return _replay(stage_dir)[1]


def read_surface(stage_dir, *, report=None):
    arrays, info = _replay(stage_dir)
    if report is not None:
        _verify(report, info, arrays)
    return arrays


def _adapter_input(info):
    fields = (
        "input_apron",
        "output_apron",
        "input_ground",
        "output_ground",
        "approach_start",
        "input_faces",
        "concrete_triangles",
        "paving_triangles",
        "added_triangles",
        "approach_added",
    )
    _require(
        info["collision_changed"] is False
        and info["removed"] == REMOVED
        and all(type(info[k]) is int and 0 < info[k] < 2**28 for k in fields)
        and all(
            re.fullmatch(r"[0-9a-f]{64}", info[k])
            for k in (
                "sha256",
                "surface_sha256",
                "input_sha256",
                "approach_sha256",
                "island_sha256",
                "stage_sha256",
            )
        )
        and info["output_apron"] == info["input_apron"] + info["paving_triangles"]
        and info["input_faces"] == info["approach_start"] + info["approach_added"]
        and info["output_ground"]
        + info["paving_triangles"]
        + info["concrete_triangles"]
        == info["input_ground"] + info["added_triangles"],
        "Inconsistent tapered material counts",
    )
    for stem, count in REMOVED.items():
        first, total = info["strip_ranges"][stem]
        _require(
            type(first) is type(total) is int
            and 0 <= first <= total - count < 2**25
            and total % 4 == first % 4 == 0,
            "Invalid plaza strip range",
        )


def adapt(text, info):
    """Append only after TurnPaint and IslandFinish have produced their receipts."""
    _adapter_input(info)
    load = "var glb = new Glb(approachGround);"
    mapping = "if (islandMap != null) Array.Fill(islandMap, -1);"
    choose = "else target = pave ? apron : originalTarget;"
    normals = "new[] { terrain, road, apron, gutter, approach, islandSetback }"
    strips = 'AddStripSections(ir, objSecs, sections, mats, sectionNames, dr2, MatPath, Mat("object_materials", "concrete"), objRep);'
    guard = f"if (islandRemaining != {info['input_ground']})"
    prior_apron = (
        f"if (apronFaces.Count != 0 || apron.Idx.Count / 3 != {info['input_apron']})"
    )
    row = f'r["touge_apron_triangles"] = apron.Idx.Count / 3 + approach.Idx.Count / 3 - {info["approach_added"]};'
    pave = f"bool pave = apronFaces.Remove(t / 3) || t / 3 >= {info['approach_start']};"
    tex = "target.Uv.Add(new Vector2(u.X / 400, u.Y / 400));"
    _require(
        LAYER not in text
        and all(
            f'ApronHash({name}) != "{info[key]}"' in text
            for name, key in [
                ("approachGround", "input_sha256"),
                ("approachFile", "approach_sha256"),
                ("islandFile", "island_sha256"),
            ]
        )
        and text.find(load)
        < text.find(mapping)
        < text.find(choose)
        < text.find(normals)
        < text.find(strips),
        "Missing or stale median prerequisites",
    )
    source = f'''var taperFile = Path.Combine(ir.Dir, "render", "{MANIFEST}");
        var taperGround = Path.Combine(ir.Dir, "render", "{SURFACE}");
        if (ApronHash(taperFile) != "{info["sha256"]}" ||
            ApronHash(taperGround) != "{info["surface_sha256"]}" ||
            ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}")
            throw new InvalidDataException("Stale tapered median");
        var taperInfo = JsonNode.Parse(File.ReadAllText(taperFile))!;
        var taperPaving = taperInfo["paving_faces"]!.AsArray().Select(j => j!.GetValue<int>()).ToHashSet();
        var taperFaces = taperInfo["concrete_faces"]!.AsArray().Select(j => j!.GetValue<int>()).ToHashSet();
        var taper = new ProcMesh.Section();
        var glb = new Glb(taperGround);'''
    maps = """
            var taperMap = apronMap == null ? null : new int[nv];
            if (taperMap != null) Array.Fill(taperMap, -1);"""
    select = """else if (taperMap != null && taperFaces.Remove(t / 3))
                    {
                        if (pave || originalTarget != terrain)
                            throw new InvalidDataException("Kerb outside ground");
                        map = taperMap;
                        target = taper;
                    }
                    """
    texture = (
        """if (target == taper)
                {
                    var ex = prim.Positions[v * 3];
                    var sz = prim.Positions[v * 3 + 2];
                    target.Uv.Add(new Vector2((float)((ex * .32467 + sz * .945827) / 1.8),
                        (float)((ex * .945827 - sz * .32467) / 1.8)));
                }
                else """
        + tex
    )
    clear = """void TrimMedian(string key, int first, int count, int expected)
            {
                var seg = objSecs["strip:render/" + key + ".dds"];
                if (seg.Collision || seg.Idx.Count != expected * 3 || seg.Pos.Count != expected * 2
                    || seg.Pos.Count != seg.Nrm.Count || seg.Pos.Count != seg.Uv.Count ||
                    seg.Uv1.Count + seg.Uv2.Count + seg.Uv3.Count + seg.Tan.Count + seg.TanFlip.Count + seg.Colors.Count != 0)
                    throw new InvalidDataException("Unexpected plaza strip layout");
                // Two separate windings per quad. Refuse any shared vertices.
                for (var at = 0; at < seg.Idx.Count; ++at)
                    if (seg.Idx[at] / 4 != (uint)(at / 6))
                        throw new InvalidDataException("Non-local strip quad");
                seg.Idx.RemoveRange(first * 3, count * 3);
                seg.Pos.RemoveRange(first * 2, count * 2);
                seg.Nrm.RemoveRange(first * 2, count * 2);
                seg.Uv.RemoveRange(first * 2, count * 2);
                for (var at = first * 3; at < seg.Idx.Count; ++at)
                    seg.Idx[at] -= (uint)(count * 2);
            }
            """
    for stem, count in REMOVED.items():
        first, total = info["strip_ranges"][stem]
        clear += f'TrimMedian("{stem}", {first}, {count}, {total});\n            '
    append = f'''if (taperFaces.Count != 0 || taperPaving.Count != 0 || taper.Collision ||
                taper.Idx.Count / 3 != {info["concrete_triangles"]})
                throw new InvalidDataException("Mismatch in median material masks");
            var pooledKerb = objSecs["strip:render/touge_plaza_kerb.dds"];
            uint kerbOffset = (uint)pooledKerb.Pos.Count;
            pooledKerb.Pos.AddRange(taper.Pos);
            pooledKerb.Nrm.AddRange(taper.Nrm);
            pooledKerb.Uv.AddRange(taper.Uv);
            pooledKerb.Idx.AddRange(taper.Idx.Select(ix => checked(ix + kerbOffset)));
            objRep["triangles"] = objRep["triangles"]!.GetValue<int>() - {sum(REMOVED.values())} + taper.Idx.Count / 3;
            r["{LAYER}"] = new JsonObject
            {{
                ["sha256"] = "{info["sha256"]}", ["surface_sha256"] = "{info["surface_sha256"]}",
                ["collision_changed"] = false, ["concrete_triangles"] = taper.Idx.Count / 3,
                ["paving_triangles"] = {info["paving_triangles"]}, ["added_triangles"] = {info["added_triangles"]},
                ["input_ground"] = {info["input_ground"]}, ["output_ground"] = islandRemaining,
                ["input_apron"] = {info["input_apron"]}, ["output_apron"] = apron.Idx.Count / 3
            }};
            '''
    changes = [
        (load, source),
        (mapping, mapping + maps),
        (choose, select + choose),
        (normals, normals[:-2] + ", taper }"),
        (tex, texture),
        (
            pave,
            f"bool pave = apronFaces.Remove(t / 3) || (t / 3 >= {info['approach_start']} && t / 3 < {info['input_faces']}) || taperPaving.Remove(t / 3);",
        ),
        (guard, f"if (islandRemaining != {info['output_ground']})"),
        ('["ground"] = islandRemaining,', f'["ground"] = {info["input_ground"]},'),
        (
            prior_apron,
            f"if (apronFaces.Count != 0 || apron.Idx.Count / 3 != {info['output_apron']})",
        ),
        (
            '["output_apron"] = apron.Idx.Count / 3,',
            f'["output_apron"] = apron.Idx.Count / 3 - {info["paving_triangles"]},',
        ),
        (row, row[:-1] + f" - {info['paving_triangles']};"),
        (strips, clear + append + strips),
    ]
    for old, new in changes:
        _require(text.count(old) == 1, "Missing or repeated median hook: " + old)
        text = text.replace(old, new)
    return text


def patch(path, info):
    target = Path(path).resolve(strict=True)
    _require(
        target.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and target.stat().st_nlink == 1,
        "Expected a private median builder",
    )
    src = target.read_text(encoding="utf8")
    _require(
        'const string layer = "touge_vista";' in src, "Expected private vista adapter"
    )
    target.write_text(adapt(src, info), encoding="utf8")


def _verify(report, info, arrays):
    from integrations import flank_paint

    visual = report["cell"]["visuals"]
    row = visual.get(LAYER, {})
    objects = visual["objects"]
    _require(
        info["stage"] == report["stage"]
        and row.get("collision_changed") is False
        and all(
            row.get(k) == info[k]
            for k in (
                "sha256",
                "surface_sha256",
                "input_ground",
                "output_ground",
                "input_apron",
                "output_apron",
                "concrete_triangles",
                "paving_triangles",
                "added_triangles",
            )
        )
        and visual["touge_island_finish"]["ground"] == info["input_ground"]
        and visual["touge_approach_paint"]["output_apron"] == info["input_apron"]
        and all(
            objects["templates"].get(k) == "strip" for k in info["omitted_templates"]
        ),
        "Unregistered tapered median report",
    )
    for key, count in REMOVED.items():
        stem = f"render/{key}.dds"
        expected = (
            info["strip_ranges"][key][1]
            - count
            + (info["concrete_triangles"] if key == "touge_plaza_kerb" else 0)
        )
        section = "objects:strip:" + stem
        _require(
            visual["sections"].count(section) == 1
            and visual["materials"][visual["sections"].index(section)]
            == "MI_strip_" + key
            and objects["strip:" + stem]
            == f"{expected} triangles, {stem} through a MIC",
            "Missing or duplicated plaza texture",
        )
    return {
        **info,
        **flank_paint.check_placement(
            arrays[0],
            arrays[1][np.r_[info["concrete_faces"], info["paving_faces"]]],
            report["placement"],
        ),
    }


def verify(stage_dir, report):
    arrays, info = _replay(stage_dir)
    return _verify(report, info, arrays)
