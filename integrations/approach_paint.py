"""Opt-in surveyed markings. Subdivide only the final paved approach faces."""

import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import (
    apron,
    apron_review,
    branch_apron,
    drainage_lining,
    flank_paint,
    gutter_builder,
)
from touge import aprons, project, survey, terrain_ir
from touge.acr import _require

LAYER = "touge_approach_paint"
SURFACE = "touge_approach_surface.glb"
WARNING = (
    "Reviewed display markings only. Arrows retain observed wear. Hatch widths and ends "
    "are estimates. Provisional hatches have weak photographic support. No physics changes."
)


def _read(path):
    return json.loads(path.read_bytes())


def _evidence(mark):
    """The register stores observations, not a template for filling gaps."""
    count, bright = mark["lp_ground"], mark["lp_bright"]
    _require(0 < bright <= count, "Missing LP support for approach paint")
    if mark["kind"] == "arrow":
        cells, white = mark["mobile_cells"]
        _require(
            cells >= 400
            and 0.6 * cells <= white <= cells
            and mark["confidence"] == "high",
            "Insufficient mobile evidence for arrow",
        )
    else:
        flights = mark["flights_bright"]
        tested, white = mark["ortho_cells"]
        _require(
            mark["kind"] == "hatch"
            and len(flights) == 2
            and min(flights) >= 3
            and sum(flights) == bright
            and 0 < white <= tested
            and mark["confidence"] == ("provisional" if white < 5 else "medium"),
            "Uncorroborated hatch or overstated photo confidence",
        )


def _lp_check(folder, origin, records, masks):
    with np.load(folder / "junctions/cloud.npz") as cloud:
        ground = cloud["cls"] == 2
        xz = (cloud["p"][ground, :2] - origin) * [1, -1]
        intensity = cloud["intensity"][ground]
    tree = cKDTree(xz)
    for mark, mask in zip(records, masks, strict=True):
        box = np.array(mask.bounds).reshape(2, 2)
        ids = np.array(
            tree.query_ball_point(box.mean(0), np.linalg.norm(box[1] - box[0])), int
        )
        selected = ids[sh.contains_xy(mask, *xz[ids].T)]
        _require(
            len(selected) == mark["lp_ground"]
            and int((intensity[selected] > 1300).sum()) == mark["lp_bright"],
            f"LP evidence changed for {mark['id']}",
        )


def _outlines(cfg, guide, origin):
    line, at, _ = aprons.outlines(guide)
    masks = []
    tiles = set()
    for mark in cfg["mark"]:
        _evidence(mark)
        s = np.array([mark["station_m"]], float)
        _require(0 < s[0] < line.length, "Unregistered approach station")
        anchor = at(s, np.zeros(1))[0]
        left = at(s, np.ones(1))[0] - anchor
        axes = np.array([left[::-1] * [1, -1], left])
        parts = [sh.Polygon(p[0], p[1:]) for p in mark["outline_uv"]]
        local = sh.MultiPolygon(parts)
        _require(
            local.is_valid and not local.has_z and 0 < local.area < 10,
            "Invalid paint outline",
        )
        world = sh.transform(local, lambda xy, a=axes, b=anchor: xy @ a + b)
        tiles.update(survey.tiles(world))
        masks.append(sh.transform(world, lambda xy: (xy - origin) * [1, -1]))
    _require(tiles == set(cfg["ortho"]), "Unregistered approach tiles")
    return masks


def _lf_hash(path):
    """The cross-recipe link uses Git LF. Build receipts still pin the exact bytes."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def _registered(stage_dir, stage, folder):
    branch, digest, origin, *_ = branch_apron._registered(stage, folder)
    root = apron.ROOT / "routes"
    guide = root / (stage["id"] + ".aprons.toml")
    path = root / (stage["id"] + ".approach-paint.toml")
    cfg = aprons.read(path)
    saved = _read(stage_dir / "render" / (apron.LAYER + ".json"))
    _require(
        cfg["stage"] == stage["id"]
        and cfg["frame"] == branch["frame"]
        and cfg["branch_lf_sha256"] == _lf_hash(root / (stage["id"] + ".branch.toml"))
        and digest == saved["branch_review"]["settings_sha256"]
        and cfg["aprons_sha256"] == project.sha(guide) == saved["settings_sha256"]
        and cfg["cloud_sha256"] == saved["ground_sha256"]
        and cfg["credit"] == branch["credit"]
        and all(saved["tiles"].get(k) == v for k, v in cfg["ortho"].items())
        and len({m["id"] for m in cfg["mark"]}) == len(cfg["mark"]) > 0
        and cfg["clearance_m"] >= 0.05,
        "Stale approach review or survey registration",
    )
    masks = _outlines(cfg, guide, origin)
    if folder is not None:
        _require(
            project.sha(folder / "junctions/cloud.npz") == cfg["cloud_sha256"],
            "Stale approach LP crop",
        )
        _lp_check(folder, origin, cfg["mark"], masks)
    return cfg, project.sha(path), masks


def _shape_check(outline, cfg):
    parts = sh.get_parts(outline)
    _require(
        outline.is_valid
        and len(parts) == cfg["parts"]
        and sum(len(part.interiors) for part in parts) == cfg["holes"],
        "Lost paint break or void",
    )


def _partition(v, f, paving, gutter, masks, cfg):
    """Preserve the original GRS+ numbering and append only new apron children."""
    _require(not np.intersect1d(paving, gutter).size, "Gutter overlaps paving")
    for i, mask in enumerate(masks):
        _require(
            mask.is_valid and not any(mask.intersects(m) for m in masks[:i]),
            "Overlapping or invalid markings",
        )
    # Cut the union at once. Different marks can share the same parent triangle.
    outline = sh.union_all(masks)
    _shape_check(outline, cfg)
    before = f[paving]
    regions = sh.polygons(v[before][:, :, [0, 2]])
    region = sh.coverage_union_all(regions)
    gap = float(region.boundary.distance(outline))
    _require(
        region.covers(outline) and gap >= cfg["clearance_m"],
        "Paint leaves supported apron",
    )
    touched = np.flatnonzero(sh.intersects(regions, outline))
    xyz = v[before[touched]].astype("<f4")
    order = np.lexsort(xyz.reshape(-1, 9).T[::-1])
    _require(
        len(touched) == cfg["parents"]
        and apron_review._hash(xyz[order]) == cfg["parents_sha256"],
        "Changed approach parent faces",
    )
    out, split, white, stats = drainage_lining.partition(v, before, [outline])
    _require(
        stats["added_triangles"] == cfg["added_triangles"]
        and stats["max_plane_error_m"] < 0.0001
        and len(white) == cfg["paint_faces"]
        and np.array_equal(v, out[: len(v)]),
        "Unexpected approach cuts or displacement",
    )
    faces = np.vstack((f, split[len(paving) :]))
    faces[paving] = split[: len(paving)]
    tail = np.arange(len(f), len(faces))
    pool = np.r_[paving, tail]
    paint = np.sort(pool[white])
    asphalt = np.setdiff1d(pool, paint)
    _require(
        len(paint) + len(asphalt) == len(pool)
        and np.array_equal(faces[gutter], f[gutter]),
        "Approach material imbalance",
    )
    polygons = sh.polygons(out[faces[paint]][:, :, [0, 2]])
    _require(sh.coverage_is_valid(polygons), "Overlapping paint cuts")
    actual = sh.coverage_union_all(polygons)
    _shape_check(actual, cfg)
    mismatch = actual.symmetric_difference(outline).area
    _require(mismatch < 0.002 and region.covers(actual), "Truncated or displaced paint")
    stats.update(
        input_faces=len(f),
        input_apron=len(paving),
        output_apron=len(asphalt),
        triangles=len(paint),
        faces=paint.tolist(),
        affected=np.r_[paving[touched], tail].tolist(),
        parents=len(touched),
        clearance_m=gap,
        mask_error_m2=mismatch,
    )
    return (out, faces, asphalt, gutter, paint), stats


def _plan(stage_dir, folder=None, *, turn=False):
    stage = _read(stage_dir / "stage.json")
    cfg, digest, masks = _registered(stage_dir, stage, folder)
    source = gutter_builder.check(stage_dir)
    arrays, stats = _partition(*gutter_builder.read_surface(stage_dir), masks, cfg)
    info = dict(
        stage=stage["id"],
        settings_sha256=digest,
        stage_sha256=source["stage_sha256"],
        collision_sha256=source["collision_sha256"],
        gutter_sha256=source["sha256"],
        apron_sha256=source["apron_sha256"],
        input_sha256=source["surface_sha256"],
        shared_edges=0,
        attachment_edges=0,
        open_interior_edges=0,
        max_shared_gap_m=0.0,
        collision_changed=False,
        warning=WARNING,
        credit=cfg["credit"],
        observations=[
            {k: v for k, v in m.items() if k != "outline_uv"} for m in cfg["mark"]
        ],
        **stats,
    )
    if turn:
        from integrations import triangle_rim, turn_paint

        arrays, info = turn_paint.extend(stage_dir, folder, arrays, info)
        arrays, info = triangle_rim.extend(stage_dir, folder, arrays, info)
    grid = apron.surface(stage_dir, stage)[2]
    info["shared_edges"], info["attachment_edges"] = terrain_ir._check_tin(
        grid, arrays[0], arrays[1], stage["validation"]["terrain"]["outer_count"]
    )
    return arrays, info


def prepare(stage_dir: Path, folder: Path, *, turn=False):
    """Require the finished branch and gutter. Leave earlier products intact."""
    render = stage_dir / "render"
    arrays, info = _plan(stage_dir, folder, turn=turn)
    with TemporaryDirectory(dir=render) as tmp:
        surface = Path(tmp) / SURFACE
        path = Path(tmp) / (LAYER + ".json")
        apron.write_surface(render / gutter_builder.SURFACE, surface, *arrays[:2])
        info["surface_sha256"] = project.sha(surface)
        survey.write_json(path, info)
        surface.replace(render / surface.name)
        path.replace(render / path.name)
    return {**info, "sha256": project.sha(render / path.name)}


def _replay(stage_dir):
    """Derive both new buffers again. Also check the untouched road and paint bytes."""
    render = stage_dir / "render"
    path = render / (LAYER + ".json")
    saved = _read(path)
    _require(
        ("turn_review" in saved) == ("triangle_review" in saved),
        "Incomplete turn paint pair",
    )
    arrays, info = (
        _plan(stage_dir, turn=True) if "turn_review" in saved else _plan(stage_dir)
    )
    with TemporaryDirectory() as tmp:
        surface = Path(tmp) / SURFACE
        apron.write_surface(render / gutter_builder.SURFACE, surface, *arrays[:2])
        info["surface_sha256"] = project.sha(surface)
    _require(
        info == saved and project.sha(render / SURFACE) == info["surface_sha256"],
        "Stale approach paint or altered surface",
    )
    return arrays, {**info, "sha256": project.sha(path)}


def read_surface(stage_dir, *, report=None):
    """Final display TIN, followed by disjoint paving, gutter and white IDs."""
    stage_dir = Path(stage_dir)
    arrays, info = _replay(stage_dir)
    if report is not None:
        _verify_report(stage_dir, report, arrays, info)
    return arrays


def adapt(text, info):
    """Patch last, after any fork/dash transfer and flank split."""
    _require(
        info["collision_changed"] is False
        and all(
            type(info[k]) is int and 0 < info[k] < 2**30
            for k in (
                "triangles",
                "input_faces",
                "input_apron",
                "output_apron",
                "added_triangles",
            )
        )
        and info["input_apron"] + info["added_triangles"]
        == info["output_apron"] + info["triangles"]
        and info["input_apron"] <= info["input_faces"]
        and all(
            re.fullmatch("[0-9a-f]{64}", info[k])
            for k in (
                "sha256",
                "surface_sha256",
                "input_sha256",
                "gutter_sha256",
                "stage_sha256",
            )
        ),
        "Invalid approach adapter metadata",
    )
    hook = "var glb = new Glb(gutterGround);"
    finish = 'int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");'
    # The C# flank constructor snapshots all white corners for its final check.
    # Append after the road transfer but before that snapshot, when present.
    if "new TougeFlank(" in text:
        flank = 'var flankFile = Path.Combine(ir.Dir, "render", "touge_flank.bin");'
        _require(
            text.count("new TougeFlank(") == 1
            and text.find(flank) < text.find("new TougeFlank(") < text.find(finish)
            and text.find("flank.Finish();") > text.find(finish),
            "Unexpected flank snapshot order",
        )
        finish = flank
    mapped = "if (gutterMap != null) Array.Fill(gutterMap, -1);"
    normals = "new[] { terrain, road, apron, gutter }"
    source_check = (
        f"if (apronFaces.Count != 0 || apron.Idx.Count / 3 != {info['input_apron']})"
    )
    _require(
        f'r["touge_gutter_sha256"] = "{info["gutter_sha256"]}";' in text
        and f'r["touge_gutter_surface_sha256"] = "{info["input_sha256"]}";' in text
        and text.find(hook)
        < text.find(normals)
        < text.find(finish)
        < text.find(source_check)
        and text.rfind("forkPaint.Transfer(") < text.find(finish),
        "Missing or reordered approach prerequisites",
    )
    load = f'''var approachFile = Path.Combine(ir.Dir, "render", "touge_approach_paint.json");
        var approachGround = Path.Combine(ir.Dir, "render", "touge_approach_surface.glb");
        if (ApronHash(approachFile) != "{info["sha256"]}"
            || ApronHash(approachGround) != "{info["surface_sha256"]}"
            || ApronHash(gutterFile) != "{info["gutter_sha256"]}"
            || ApronHash(gutterGround) != "{info["input_sha256"]}"
            || ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}")
            throw new InvalidDataException("Unverified approach paint");
        var approach = new ProcMesh.Section();
        var approachFaces = JsonNode.Parse(File.ReadAllText(approachFile))!["faces"]!
            .AsArray().Select(item => item!.GetValue<int>()).ToHashSet();
        var glb = new Glb(approachGround);'''
    mapping = (
        mapped
        + """
            var approachMap = apronMap == null ? null : new int[nv];
            if (approachMap != null) Array.Fill(approachMap, -1);"""
    )
    choose = """else if (approachMap != null && approachFaces.Remove(t / 3))
                    {
                        if (!pave) throw new InvalidDataException("Approach paint outside apron");
                        map = approachMap;
                        target = approach;
                    }
                    else target = pave ? apron : originalTarget;"""
    # Wait until all road-only edits have consumed the original paint stream.
    # NativeGroundSections will box-map the combined paint once.
    append = f'''var approachLining = linings["RoadLine"];
        var approachWhite = approachLining.Section;
        if (opt.NativeGround is null || approachLining.Name != "paint"
            || approachFaces.Count != 0 || approach.Idx.Count != 3 * {info["triangles"]}
            || approachWhite.Idx.Count == 0 || approachWhite.Idx.Count % 3 != 0
            || approachWhite.Color != approach.Color
            || new[] {{ approach, approachWhite }}.Any(s => s.Collision
                || s.Uv.Count != s.Pos.Count || s.Nrm.Count != s.Pos.Count
                || s.Uv1.Count + s.Uv2.Count + s.Uv3.Count + s.Tan.Count
                 + s.TanFlip.Count + s.Colors.Count != 0))
            throw new InvalidDataException("Incompatible approach paint");
        int approachPrior = approachWhite.Idx.Count / 3;
        uint approachStart = (uint)approachWhite.Pos.Count;
        approachWhite.Pos.AddRange(approach.Pos);
        approachWhite.Nrm.AddRange(approach.Nrm);
        approachWhite.Uv.AddRange(approach.Uv);
        approachWhite.Idx.AddRange(approach.Idx.Select(i => checked(i + approachStart)));
        r["touge_approach_paint"] = new JsonObject {{
            ["sha256"] = "{info["sha256"]}", ["surface_sha256"] = "{info["surface_sha256"]}",
            ["input_paint"] = approachPrior, ["output_paint"] = approachWhite.Idx.Count / 3,
            ["input_apron"] = {info["input_apron"]}, ["output_apron"] = apron.Idx.Count / 3,
            ["triangles"] = approach.Idx.Count / 3, ["added_triangles"] = {info["added_triangles"]},
            ["collision_changed"] = false
        }};
        '''
    for old, new in [
        (hook, load),
        (mapped, mapping),
        (
            "bool pave = apronFaces.Remove(t / 3);",
            f"bool pave = apronFaces.Remove(t / 3) || t / 3 >= {info['input_faces']};",
        ),
        ("else target = pave ? apron : originalTarget;", choose),
        (normals, "new[] { terrain, road, apron, gutter, approach }"),
        (finish, append + finish),
        (
            source_check,
            f"if (apronFaces.Count != 0 || apron.Idx.Count / 3 != {info['output_apron']})",
        ),
        (
            'r["touge_apron_triangles"] = apron.Idx.Count / 3;',
            f'r["touge_apron_triangles"] = apron.Idx.Count / 3 + approach.Idx.Count / 3 - {info["added_triangles"]};',
        ),
    ]:
        _require(text.count(old) == 1, "Missing or ambiguous approach adapter hook")
        text = text.replace(old, new)
    return text


def patch(path, info):
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private Touge builder source",
    )
    text = path.read_text(encoding="utf8")
    _require(
        'const string layer = "touge_vista";' in text, "Missing private vista adapter"
    )
    path.write_text(adapt(text, info), encoding="utf8")


def _balance(info, visual, original_white):
    """Both transfer and subdivision reports keep their own input/output counts."""
    white = "terrain:lining_paint"
    slots = visual["sections"]
    native = [
        s["triangles"]
        for s in visual["native_ground"]["sections"]
        if s["name"] == white
    ]
    row = visual.get(LAYER, {})
    expected = row.get("output_paint")
    if "touge_south_dashes" in visual:
        from integrations import south_dashes

        expected = south_dashes.paint(visual, expected)
    if "touge_inscription" in visual:
        from integrations import inscription_builder

        expected = inscription_builder.paint(visual, expected)
    transfer = visual.get("touge_center_dashes", visual.get("touge_fork_paint"))
    before = original_white
    if transfer is not None:
        before = transfer["output_paint"]
        _require(
            transfer["input_paint"] == original_white
            and original_white - before == transfer["triangles"] > 0
            and transfer["collision_changed"] is False,
            "Stale road marking transfer",
        )
    _require(
        all(
            row.get(k) == info[k]
            for k in (
                "sha256",
                "surface_sha256",
                "triangles",
                "added_triangles",
                "input_apron",
                "output_apron",
            )
        )
        and row.get("collision_changed") is False
        and visual["touge_apron_triangles"] == row["input_apron"]
        and visual["touge_apron_sha256"] == info["apron_sha256"]
        and visual["touge_gutter_sha256"] == info["gutter_sha256"]
        and visual["touge_gutter_surface_sha256"] == info["input_sha256"]
        and row["input_paint"] == before > 0
        and row["output_paint"] - before == row["triangles"]
        and row["output_apron"] + row["triangles"]
        == row["input_apron"] + row["added_triangles"]
        and native == [expected]
        and slots.count(white) == 1
        and len(slots) == len(visual["materials"])
        and visual["materials"][slots.index(white)] == "MI_lining_paint",
        "Missing or inconsistent approach material",
    )
    return row


def verify(stage_dir, report):
    """Run after the previous product checks. Also audit the placed child triangles."""
    stage_dir = Path(stage_dir)
    return _verify_report(stage_dir, report, *_replay(stage_dir))


def _verify_report(stage_dir, report, arrays, info):
    gutter_builder.verify(stage_dir, report)
    v, f, *_ = arrays
    stage = _read(stage_dir / "stage.json")
    baked = report["baked"]["dr2_triangles_per_material"]
    _require(
        info["stage"] == report["stage"]
        and all(baked[row["code"]] == row["triangles"] for row in stage["surfaces"]),
        "Approach stage or baked surface mismatch",
    )
    compact = _read(stage_dir / "render/touge_surface.json")
    row = _balance(info, report["cell"]["visuals"], compact["paint_triangles"])
    placed = flank_paint.check_placement(v, f[info["affected"]], report["placement"])
    keys = (
        "parents",
        "area_m2",
        "mask_error_m2",
        "clearance_m",
        "max_plane_error_m",
        "open_interior_edges",
        "max_shared_gap_m",
        "warning",
    )
    return {
        **row,
        **placed,
        **({"turn_paint": True} if "turn_review" in info else {}),
        **{k: info[k] for k in keys},
        "marks": len(info["observations"]),
        "provisional": [
            m["id"] for m in info["observations"] if m["confidence"] == "provisional"
        ],
    }
