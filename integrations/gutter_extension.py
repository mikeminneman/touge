"""Optional terminal terrain partition. Existing gutter, apron and taper receipts keep their original counts."""

import json
import re
import tomllib
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from integrations import (
    apron,
    flank_paint,
    gutter_builder,
    gutter_evidence,
    gutter_source,
    marker_builder,
)
from integrations import tapered_median as taper
from scripts.check_gutters import heights
from touge import acr, project, survey, terrain, terrain_ir
from touge.acr import _require

LAYER = "touge_gutter_extension"
MANIFEST = LAYER + ".json"
SURFACE = "touge_extended_surface.glb"
WARNING = (
    "Flush material cue only. Measured depressions are deeper than the displayed "
    "ground. Section and connector retain edge warnings and search sensitivity. "
    "Same-survey flightlines, no independent mobile checks. Construction unknown."
)
COUNTS = (
    "input_ground",
    "output_ground",
    "input_gutter",
    "output_gutter",
    "added_triangles",
    "extra_gutter",
)


def _read(path):
    return json.loads(path.read_bytes())


def _pin(triangles):
    """Retain exact positions and winding if another layer renumbers the mesh."""
    rows = np.asarray(triangles, "<f4").reshape(-1, 9)
    return sha256(rows[np.lexsort(rows.T[::-1])].tobytes()).hexdigest()


def _canopy(stage, data):
    """Use the whole registered crown envelope, including the imputed trees."""
    stand = data.get("stand")
    cover = stage["validation"].get("native_canopy")
    models = [o for o in stage["objects"]["instances"] if o["id"].startswith("stand_")]
    _require(
        bool(cover) == bool(stand) == bool(models),
        "Missing or unexpected gutter canopy",
    )
    if not stand:
        return []
    _require(
        gutter_source.fingerprint(models) == cover["instances_sha256"]
        and cover["source_sha256"] == stand["source_sha256"]
        and len(models) == cover["instances"] == len(stand["stems"]),
        "Gutter canopy differs from planted instances",
    )
    envelopes = []
    for tree, stem in zip(models, stand["stems"], strict=True):
        x, y, _ = stem["position"]
        radius = stem["envelope_m"]
        _require(
            radius >= stem["radius_m"] > 0
            and tree["transform"]["position"][::2] == [x, -y],
            "Unregistered canopy envelope",
        )
        envelopes.append(sh.Point(x, -y).buffer(radius))
    return envelopes


def _obstacles(stage, origin, original, meta, stamp, plants):
    _require(
        sha256(stamp.encode()).hexdigest() == original["marker_sha256"],
        "Changed extension posts",
    )
    plan = json.loads(stamp)
    _require(
        plan["stage_sha256"] == original["stage_sha256"]
        and plan["count"] == len(plan["posts"])
        and plan["width_m"] == marker_builder.WIDTH,
        "Mismatched extension markers",
    )
    cover = stage["validation"].get("native_cover")
    _require(bool(cover) == (plants is not None), "Expected the original planting plan")
    if not cover:
        return gutter_builder.obstacles(stage, origin, plan, None)
    data = plants["plan"]
    _require(
        plants["plan_sha256"] == cover["plan_sha256"] == gutter_source.fingerprint(data)
        and len(data["sites"]) == cover["instances"]
        and gutter_source.fingerprint(
            [o for o in stage["objects"]["instances"] if o["id"].startswith("verge_")]
        )
        == cover["instances_sha256"]
        and data["gutter_sha256"] == original["surface_sha256"]
        and data["approach_sha256"] == meta["input_sha256"]
        and data["tapered_surface_sha256"] == meta["surface_sha256"],
        "Changed vegetation or terrain under terminal gutters",
    )
    # The existing obstacle gate checks the actual undergrowth radii and all IR roots.
    with TemporaryDirectory() as temp:
        path = Path(temp) / "plant-plan.json"
        survey.write_json(path, plants)
        tree = gutter_builder.obstacles(stage, origin, plan, path)
    return sh.STRtree([*tree.geometries, *_canopy(stage, data)])


def _held(receipt, v, f, cv, cf):
    # At the absolute XZ of the held returns. Do not substitute the center of the bin.
    p = np.asarray(receipt["held_xzy"])
    _require(
        p.ndim == 2 and p.shape[1] == 3 and len(p) >= 8 and np.isfinite(p).all(),
        "Invalid held gutter points",
    )
    out = {"n": len(p)}
    for key, vv, ff in (("display", v, f), ("collision", cv, cf)):
        local = gutter_evidence.local_faces(vv, ff, p[:, :2])
        delta = heights(p[:, :2], vv, local) - p[:, 2]
        _require(
            np.isfinite(delta).all()
            and np.median(abs(delta)) <= 0.10
            and max(abs(delta)) <= 0.15,
            "Held gutter outside floor limits",
        )
        out[key + "_median_abs_m"] = float(np.median(abs(delta)))
        out[key + "_p90_abs_m"] = float(np.quantile(abs(delta), 0.9))
        out[key + "_max_abs_m"] = float(max(abs(delta)))
    return out


def _protected(render, parent, p, g, w, c):
    prior = _read(render / "touge_apron.json")
    island = np.asarray(_read(render / "touge_island_finish.json")["faces"], int)
    approach = _read(render / "touge_approach_paint.json")
    first = taper._lock(prior, p, g, w, island)
    old = np.asarray(
        [i for row in parent["groups"].values() for i in row["faces"]], int
    )
    return np.unique(np.r_[first, c, old, approach["affected"]])


def _plan(stage_dir, mode, *, folder=None, markers=None, plant_plan=None, record=None):
    render = stage_dir / "render"
    stage = _read(stage_dir / "stage.json")
    cfg, settings, runs = gutter_source.settings(stage, mode)
    original = gutter_builder.check(stage_dir)
    (v, f, p, g, w, c), parent = taper._replay(stage_dir)
    control = apron.ROOT / "routes" / (stage["id"] + ".gutters.toml")
    _require(
        cfg["original_register"]
        == gutter_source.fingerprint(tomllib.loads(control.read_text(encoding="utf8")))
        and cfg["original_faces"] == len(g) == original["triangles"]
        and np.array_equal(g, original["faces"])
        and original["sha256"] == parent["gutter_sha256"]
        and cfg["collision_sha256"]
        == original["collision_sha256"]
        == parent["collision_sha256"]
        and not {r["id"] for r in runs}.intersection(
            r["id"] for r in original["traces"]
        ),
        "Original gutter controls or collision changed",
    )
    coord = stage["coordinates"]["origin"]
    origin = np.array([coord["easting"], coord["northing"]])
    if record is None:
        _require(
            folder is not None and markers is not None,
            "Missing extension source inputs",
        )
        payload = gutter_source.measure(folder, stage, cfg, runs)
        stamp = Path(markers).read_bytes().decode("utf8")
        plants = _read(Path(plant_plan)) if plant_plan else None
    else:
        payload = record["sources"]
        stamp = record["marker_plan"]
        plants = record["plant_plan"]
    masks = gutter_source.restore(payload, runs)
    blocks = _obstacles(stage, origin, original, parent, stamp, plants)
    grid = apron.surface(stage_dir, stage)[2]
    physical = apron.glb(stage_dir / "collision.glb")
    cv, cf = terrain_ir._arrays(*physical, 1, terrain_ir.GRASS)
    rv, _ = terrain_ir._arrays(*physical, 0, acr.CODE)
    meta = stage["validation"]
    rows = meta["gate_rows"][-1] + 1
    full = rv[: rows * meta["columns"]].reshape(rows, meta["columns"], 3)
    rims = [sh.Polygon(terrain.perimeter(q)[:, ::2]) for q in (grid, full)]
    _require(all(r.is_valid for r in rims), "Invalid gutter road surface")
    locked = _protected(render, parent, p, g, w, c)
    prior = sh.union_all(sh.polygons(v[f[g]][:, :, ::2]))
    for shape, *_ in masks:
        _require(shape.distance(prior) >= 0.025, "Extra gutter touches original lining")
    out, faces, ids, stats = gutter_builder.partition(
        v, f, locked, masks, rims, blocks, (cv, cf)
    )
    changed = np.flatnonzero((faces[: len(f)] != f).any(1))
    affected = np.r_[changed, np.arange(len(f), len(faces))]
    _require(
        len(changed) > 0
        and len(faces) - len(f) == stats["added_triangles"] == 2 * (len(out) - len(v))
        and 0 < stats["added_triangles"] <= 400
        and stats["max_plane_error_m"] <= 0.0001
        and np.isin(ids, affected).all()
        and not np.intersect1d(locked, affected).size
        and np.array_equal(f[locked], faces[locked])
        and np.array_equal(out[: len(v)], v),
        "Extension changed protected faces or displaced a parent plane",
    )
    old = sh.coverage_union_all(sh.polygons(v[f[changed]][:, :, ::2]))
    new = sh.coverage_union_all(sh.polygons(out[faces[affected]][:, :, ::2]))
    _require(
        old.is_valid and new.is_valid and old.equals(new),
        "Extra gutter changed terrain boundary",
    )
    _require(
        not blocks.query(old, predicate="dwithin", distance=0.025).size,
        "Gutter split beneath a registered obstacle",
    )
    actual = sh.coverage_union_all(sh.polygons(out[faces[ids]][:, :, ::2]))
    _require(
        actual.is_valid and actual.distance(prior) >= 0.025,
        "Extra gutter masks overlap",
    )
    proof = {
        "parents_sha256": _pin(v[f[changed]]),
        "children_sha256": _pin(out[faces[affected]]),
        "lining_sha256": _pin(out[faces[ids]]),
        "added_triangles": stats["added_triangles"],
        "extra_gutter": len(ids),
    }
    _require(
        proof == cfg["controls"][mode], "Changed terminal gutter cut or assignment"
    )
    for row in payload:
        samples = np.asarray(row["held_xzy"])
        _require(
            sh.contains_xy(actual, samples[:, 0], samples[:, 1]).all(),
            "Held gutter return left the rounded material",
        )
    checks = [_held(src, out, faces, cv, cf) for src in payload]
    shared, attached = terrain_ir._check_tin(
        grid, out, faces, meta["terrain"]["outer_count"]
    )
    result = {
        **stats,
        "proof": proof,
        "schema": 1,
        "mode": mode,
        "stage": stage["id"],
        "stage_sha256": parent["stage_sha256"],
        "collision_sha256": parent["collision_sha256"],
        "settings_sha256": settings,
        "gutter_sha256": original["sha256"],
        "median_sha256": parent["sha256"],
        "input_sha256": parent["surface_sha256"],
        "collision_changed": False,
        "input_ground": parent["output_ground"],
        "output_ground": parent["output_ground"] + stats["added_triangles"] - len(ids),
        "input_gutter": len(g),
        "output_gutter": len(g) + len(ids),
        "extra_gutter": len(ids),
        "faces": list(map(int, ids)),
        "affected": affected.tolist(),
        "shared_edges": int(shared),
        "attachment_edges": int(attached),
        "open_interior_edges": 0,
        "max_shared_gap_m": 0,
        "sources": payload,
        "held": checks,
        "traces": [m[-1] for m in masks],
        "marker_plan": stamp,
        "plant_plan": plants,
        "warning": WARNING,
        "credit": original["credit"],
    }
    return (out, faces, p, np.union1d(g, ids), w, c), result


def prepare(stage_dir, folder, markers, plant_plan=None, *, mode="both"):
    stage_dir = Path(stage_dir)
    render = stage_dir / "render"
    arrays, info = _plan(
        stage_dir, mode, folder=folder, markers=markers, plant_plan=plant_plan
    )
    with TemporaryDirectory(dir=render) as tmp:
        path = Path(tmp) / SURFACE
        apron.write_surface(render / taper.SURFACE, path, *arrays[:2])
        info["surface_sha256"] = project.sha(path)
        ledger = Path(tmp) / MANIFEST
        survey.write_json(ledger, info)
        path.replace(render / SURFACE)
        ledger.replace(render / MANIFEST)
    return {**info, "sha256": project.sha(render / MANIFEST)}


def _replay(stage_dir):
    folder = Path(stage_dir)
    render = folder / "render"
    record = _read(render / MANIFEST)
    arrays, info = _plan(folder, record["mode"], record=record)
    info["surface_sha256"] = project.sha(render / SURFACE)
    _require(record == info, "Stale extra gutter ledger")
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / SURFACE
        apron.write_surface(render / taper.SURFACE, path, *arrays[:2])
        _require(
            info["surface_sha256"] == project.sha(path), "Stale terminal gutter mesh"
        )
    return arrays, {**info, "sha256": project.sha(render / MANIFEST)}


def check(stage_dir):
    return _replay(stage_dir)[1]


def _counts(info):
    """Separate previous approved masks from the actual final material totals."""
    _require(
        info["schema"] == 1
        and info["mode"] in ("section", "both")
        and info["collision_changed"] is False
        and all(
            re.fullmatch("[0-9a-f]{64}", info[key])
            for key in (
                "stage_sha256",
                "sha256",
                "median_sha256",
                "gutter_sha256",
                "surface_sha256",
                "collision_sha256",
                "settings_sha256",
                "input_sha256",
            )
        )
        and all(
            type(info[key]) is int and info[key] > 0
            for key in (*COUNTS, "added_vertices")
        )
        and info["output_ground"] + info["extra_gutter"]
        == info["input_ground"] + info["added_triangles"]
        and info["output_gutter"] == info["input_gutter"] + info["extra_gutter"]
        and info["added_triangles"] == 2 * info["added_vertices"] <= 400
        and len(info["faces"]) == len(set(info["faces"])) == info["extra_gutter"]
        and set(info["faces"]) <= set(info["affected"])
        and all(type(x) is int and x >= 0 for x in info["affected"])
        and info["open_interior_edges"] == info["max_shared_gap_m"] == 0
        and info["warning"] == WARNING
        and info["credit"],
        "Invalid terminal gutter counts or registration",
    )


def adapt(text, info):
    """Apply only after TurnPaint, IslandFinish and TaperedMedian in the disposable builder."""
    _counts(info)
    load = "var glb = new Glb(taperGround);"
    plates = "if (gutterMap != null && gutterFaces.Remove(t / 3))"
    guard = (
        f"if (gutterFaces.Count != 0 || gutter.Idx.Count / 3 != {info['input_gutter']})"
    )
    prior = 'r["touge_gutter_triangles"] = gutter.Idx.Count / 3;'
    ground = f"if (islandRemaining != {info['input_ground']})"
    median = '["output_ground"] = islandRemaining,'
    wrap = "if (UvWrap.Apply("
    final = 'r["sections"] = sectionNames;'
    _require(
        LAYER not in text
        and f'ApronHash(taperFile) != "{info["median_sha256"]}"' in text
        and f'ApronHash(taperGround) != "{info["input_sha256"]}"' in text
        and f'r["touge_gutter_sha256"] = "{info["gutter_sha256"]}";' in text
        and text.find(load)
        < text.find(plates)
        < text.find(ground)
        < text.find(guard)
        < text.find(prior)
        < text.find(median)
        < text.find(wrap)
        < text.find(final)
        and text.count(wrap) == 1,
        "Missing or mismatched terminal gutter prerequisites",
    )
    start = f'''var extraFile = Path.Combine(ir.Dir, "render", "{MANIFEST}");
        var extraGround = Path.Combine(ir.Dir, "render", "{SURFACE}");
        if (ApronHash(extraFile) != "{info["sha256"]}" ||
            ApronHash(extraGround) != "{info["surface_sha256"]}" ||
            ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}" ||
            ApronHash(Path.Combine(ir.Dir, "collision.glb")) != "{info["collision_sha256"]}")
            throw new InvalidDataException("Stale terminal gutter inputs");
        var extraFaces = JsonNode.Parse(File.ReadAllText(extraFile))!["faces"]!
            .AsArray().Select(item => item!.GetValue<int>()).ToHashSet();
        if (extraFaces.Count != {info["extra_gutter"]})
            throw new InvalidDataException("Missing terminal gutter IDs");
        var glb = new Glb(extraGround);'''
    choose = (
        """if (gutterMap != null && extraFaces.Remove(t / 3))
                    {
                        if (pave || originalTarget != terrain || gutterFaces.Contains(t / 3))
                            throw new InvalidDataException("Terminal gutter outside bare ground");
                        map = gutterMap;
                        target = gutter;
                    }
                    else """
        + plates
    )
    end = f'''if (opt.NativeGround is null || opt.Ground != "collision" || opt.GroundLod || gutter.Collision)
            throw new InvalidDataException("Unexpected terminal gutter ground");
        var gutterCorners = gutter.Idx.Select(q => gutter.Pos[(int)q]).ToArray();
        r["{LAYER}"] = new JsonObject
        {{
            ["mode"] = "{info["mode"]}", ["collision_changed"] = false,
            ["sha256"] = "{info["sha256"]}", ["surface_sha256"] = "{info["surface_sha256"]}",
            ["input_gutter"] = {info["input_gutter"]}, ["output_gutter"] = gutter.Idx.Count / 3,
            ["input_ground"] = {info["input_ground"]}, ["output_ground"] = islandRemaining,
            ["added_triangles"] = {info["added_triangles"]}, ["extra_gutter"] = {info["extra_gutter"]}
        }};
        if (islandRemaining != {info["output_ground"]})'''
    finish = f'''int gutterSlot = sections.IndexOf(gutter);
        if (gutterSlot < 0 || sections.LastIndexOf(gutter) != gutterSlot ||
            sectionNames[gutterSlot]!.GetValue<string>() != "{gutter_builder.SECTION}" ||
            gutter.Collision || gutterCorners.Length != {3 * info["output_gutter"]} ||
            !gutterCorners.SequenceEqual(gutter.Idx.Select(q => gutter.Pos[(int)q])))
            throw new InvalidDataException("Terminal gutter moved after native cutting or wrap");
        r["{LAYER}"]!["checked_after_wrap"] = true;
        '''
    for old, new in [
        (load, start),
        (plates, choose),
        (
            guard,
            f"if (gutterFaces.Count != 0 || extraFaces.Count != 0 || gutter.Idx.Count / 3 != {info['output_gutter']})",
        ),
        (prior, prior[:-1] + f" - {info['extra_gutter']};"),
        (
            median,
            f'["output_ground"] = islandRemaining - {info["added_triangles"]} + {info["extra_gutter"]},',
        ),
        (ground, end),
        (final, finish + final),
    ]:
        _require(text.count(old) == 1, "Missing or ambiguous terminal gutter hook")
        text = text.replace(old, new)
    return text


def patch(path, info):
    file = Path(path).resolve(strict=True)
    _require(
        file.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and file.stat().st_nlink == 1,
        "Expected disposable terminal gutter builder",
    )
    text = file.read_text(encoding="utf8")
    _require(
        'const string layer = "touge_vista";' in text, "Expected private vista adapter"
    )
    file.write_text(adapt(text, info), encoding="utf8")


def _report(info, visual):
    _counts(info)
    row = visual.get(LAYER, {})
    parent = visual[taper.LAYER]
    sections = visual["sections"]
    _require(
        row.get("collision_changed") is False
        and row.get("checked_after_wrap") is True
        and all(
            row.get(k) == info[k] for k in ("mode", "sha256", "surface_sha256", *COUNTS)
        )
        and parent["sha256"] == info["median_sha256"]
        and parent["surface_sha256"] == info["input_sha256"]
        and parent["output_ground"] == info["input_ground"]
        and visual["touge_gutter_sha256"] == info["gutter_sha256"]
        and visual["touge_gutter_triangles"] == info["input_gutter"]
        and len(visual["materials"]) == len(sections)
        and sections.count(gutter_builder.SECTION) == 1
        and visual["materials"][sections.index(gutter_builder.SECTION)]
        == "MI_touge_gutter",
        "Unconfirmed terminal gutter section, inputs or added triangles",
    )


def registration(stage_dir, visuals=None, paths=None):
    """Bind optional selection, receipts and hashes. Full replay is separate."""
    root = Path(stage_dir)
    render = root / "render"
    file = render / MANIFEST
    enabled = file.is_file()
    _require(
        enabled == (render / SURFACE).is_file()
        and (visuals is None or enabled == (LAYER in visuals))
        and (
            paths is None
            or (
                enabled == ("gutter_extension" in paths)
                and enabled == ("gutter_extension_sha256" in paths)
            )
        ),
        "Incomplete extra gutter artifacts",
    )
    if not enabled:
        return None
    info = {**_read(file), "sha256": project.sha(file)}
    _counts(info)
    if visuals is not None:
        _report(info, visuals)
    if paths is not None:
        _require(
            paths["gutter_extension"] == info["mode"]
            and paths["gutter_extension_sha256"] == info["sha256"]
            and paths.get("tapered_median") is True
            and paths.get("tapered_median_sha256") == info["median_sha256"],
            "Wrong extra gutter selection or parent",
        )
    stage = _read(root / "stage.json")
    cfg, digest, runs = gutter_source.settings(stage, info["mode"])
    _require(
        stage["id"] == info["stage"]
        and project.sha(root / "stage.json") == info["stage_sha256"]
        and project.sha(root / "collision.glb")
        == info["collision_sha256"]
        == cfg["collision_sha256"]
        and info["settings_sha256"] == digest
        and info["proof"] == cfg["controls"][info["mode"]]
        and info["added_triangles"] == info["proof"]["added_triangles"]
        and info["extra_gutter"] == info["proof"]["extra_gutter"]
        and info["input_sha256"] == project.sha(render / taper.SURFACE)
        and info["median_sha256"] == project.sha(render / taper.MANIFEST)
        and info["gutter_sha256"]
        == project.sha(render / (gutter_builder.LAYER + ".json"))
        and info["surface_sha256"] == project.sha(render / SURFACE),
        "Detached terminal gutter registration",
    )
    gutter_source.restore(info["sources"], runs)
    return info


def summary(info):
    """Prepared viewer metadata excludes all source point positions and planting plans."""
    return {
        k: info[k]
        for k in (
            "mode",
            "sha256",
            "surface_sha256",
            "input_sha256",
            "collision_changed",
            "area_m2",
            "warning",
            "credit",
            *COUNTS,
        )
    }


def signature(info):
    """Dry and planted controls must have identical terminal cuts."""
    return {
        k: info[k]
        for k in (
            "mode",
            "settings_sha256",
            "surface_sha256",
            "input_sha256",
            "collision_sha256",
            *COUNTS,
        )
    }


def _overlap(points, faces, lining):
    """Check the entire material footprint against every other triangle in plan."""
    cover = sh.coverage_union_all(sh.polygons(points[faces[lining]]))
    _require(cover.is_valid and cover.area > 0, "Folded or overlapping gutters")
    keep = np.ones(len(faces), bool)
    keep[lining] = False
    overlap = 0.0
    # An edge can cross a patch even when all triangle vertices lie outside.
    # Reject a triangle only if all three are beyond the same box edge.
    for part in sh.get_parts(cover):
        low, high = np.asarray(part.bounds).reshape(2, 2)
        flags = np.zeros(len(points), dtype=np.uint8)
        for axis in range(2):
            flags |= (points[:, axis] < low[axis]).astype(np.uint8) << (2 * axis)
            flags |= (points[:, axis] > high[axis]).astype(np.uint8) << (2 * axis + 1)
        candidate = keep & (np.bitwise_and.reduce(flags[faces], axis=1) == 0)
        nearby = sh.polygons(points[faces[candidate]])
        overlap += float(sh.area(sh.intersection(nearby, part)).sum())
    _require(overlap <= 1e-9, "Projected ground overlaps the terminal gutter slot")
    return overlap


def _verify(stage_dir, info, arrays, report):
    from scripts.check_delineators import _placement

    gutter_builder.verify(Path(stage_dir), report)
    parent = Path(stage_dir) / "render" / taper.MANIFEST
    taper._verify(report, {**_read(parent), "sha256": project.sha(parent)}, arrays)
    _report(info, report["cell"]["visuals"])
    _require(
        info["stage"] == report["stage"] and len(arrays[3]) == info["output_gutter"],
        "Wrong final gutter stage or mask",
    )
    vertices, faces, _, lining = arrays[:4]
    placed = _placement(report["placement"])(vertices)
    return {
        **info,
        "local_overlap_m2": _overlap(vertices[:, ::2], faces, lining),
        "placed_overlap_m2": _overlap(placed[:, :2].astype(float) / 100, faces, lining),
        **flank_paint.check_placement(
            arrays[0], arrays[1][info["affected"]], report["placement"]
        ),
    }


def verify(stage_dir, report):
    arrays, info = _replay(stage_dir)
    return _verify(stage_dir, info, arrays, report)


def read_surface(stage_dir, report=None):
    """Return vertices, full GRS+ faces, paving IDs, combined gutters, white and concrete."""
    arrays, info = _replay(stage_dir)
    if report is not None:
        _verify(stage_dir, info, arrays, report)
    return arrays
