"""Remove reviewed false continuous white stripes using existing visual faces.

The native builder treats paint specially during its worn-edge pass. Keep it
there until that pass finishes, then reuse the existing tarmac material. The
simulation GLB and even the original display GLB remain unchanged.
"""

import argparse
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

from touge import acr, aprons, paint_ir, project, survey, terrain_ir, width
from touge.acr import _require

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import apron, gutter_builder

LAYER = "touge_fork_paint"
HELPER = Path(__file__).with_name("TougeForkPaint.cs")
WARNING = "Visual edge interruptions only. Keep all original flags. No inferred dashed runs or changes to wheel contact."


def _edges(triangles):
    pairs = np.column_stack((triangles.ravel(), np.roll(triangles, -1, axis=1).ravel()))
    return {tuple(map(int, e)) for e in np.sort(pairs, axis=1)}


def select(uv, paint, gap):
    """Snap inward to two complete transverse edges, never to face centroids."""
    lo, hi = gap["u_m"]
    a, b = gap["v_m"]
    side = gap["side"]
    _require(
        0 < hi - lo <= 12
        and 0 < b - a <= 2
        and ((side == "left" and a > 0) or (side == "right" and b < 0))
        and gap["visible_cells"] > 0
        and gap["faint_cells"] == 0,
        "Unreviewed paint bounds or conflicting evidence",
    )
    u, v = uv.T
    inside = (u >= lo) & (u <= hi) & (v >= a) & (v <= b)
    ids = np.flatnonzero(inside[paint].all(1))
    caps = []
    for edge in _edges(paint[ids]):
        p, q = uv[list(edge)]
        du, dv = abs(q - p)
        if 0.13 <= dv <= 0.17 and du < 0.025:
            caps.append(((p[0] + q[0]) / 2, edge))
    _require(len(caps) >= 2, "Missing complete transverse stripe edges")
    start, first = min(caps)
    end, last = max(caps)
    _require(
        0 < end - start and max(start - lo, hi - end) <= 1.30, "Incomplete fork span"
    )

    def ahead(edge):
        p, q = uv[list(edge)]
        return u - p[0] - (v - p[1]) * (q[0] - p[0]) / (q[1] - p[1])

    keep = (ahead(first) >= -1e-8) & (ahead(last) <= 1e-8)
    ids = ids[keep[paint[ids]].all(1)]
    _require(len(ids), "Empty fork span")
    faces = paint[ids]
    selected = np.zeros(len(paint), bool)
    selected[ids] = True
    local = paint[~selected & np.isin(paint, np.unique(faces)).any(1)]
    _require(
        _edges(local) & _edges(faces) == {first, last},
        "Fork would break another marking or leave a partial cap",
    )
    region = sh.coverage_union_all(sh.polygons(uv[faces]))
    _require(
        region.geom_type == "Polygon"
        and not region.interiors
        and region.is_valid
        and sh.box(lo, a, hi, b).covers(region)
        and 0.13 <= region.area / (end - start) <= 0.17,
        "Fork mask left its continuous stripe",
    )
    return ids, {
        "side": side,
        "triangles": len(ids),
        "cap_u_m": [float(start), float(end)],
        "cap_edges": [list(first), list(last)],
        "area_m2": region.area,
        "visible_cells": gap["visible_cells"],
        "faint_cells": gap["faint_cells"],
    }


def partition(road, paint, ids):
    """Reassign whole triangles without altering any ordered corner triplet."""
    ids = np.asarray(ids)
    _require(
        ids.ndim == 1
        and ids.dtype.kind in "iu"
        and 0 < len(ids) < len(paint)
        and ids[0] >= 0
        and ids[-1] < len(paint)
        and np.all(ids[1:] > ids[:-1]),
        "Invalid or duplicate paint indices",
    )
    moved = np.zeros(len(paint), dtype=bool)
    moved[ids] = True
    return np.vstack([road, paint[moved]]), paint[~moved]


def _surface(stage_dir):
    render = stage_dir / "render"
    if (render / (gutter_builder.LAYER + ".json")).exists():
        gutter_builder.check(stage_dir)
        return render / gutter_builder.SURFACE, gutter_builder.LAYER
    return render / apron.SURFACE, apron.LAYER


def _compute(stage_dir, folder=None):
    stage_path = stage_dir / "stage.json"
    stage = json.loads(stage_path.read_bytes())
    name = stage["id"]
    _require(re.fullmatch("[a-zA-Z0-9_-]+", name), "Invalid paint stage")
    settings = apron.ROOT / "routes" / (name + ".fork-paint.toml")
    _require(settings.is_file(), "Missing reviewed fork paint register")
    config = tomllib.loads(settings.read_text(encoding="utf8"))
    guide = settings.parent / config["guide"]
    ref = stage["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    materials = {r["code"]: r["acr_physical_material"] for r in stage["surfaces"]}
    _require(
        name == config["stage"]
        and stage["direction"] == "forwards"
        and ref["crs"] == "EPSG:6676"
        and guide.parent == settings.parent
        and project.sha(guide) == config["guide_sha256"]
        and materials[acr.CODE] == materials[paint_ir.PAINT] == "PM_SurfaceTarmacSmooth"
        and {s["code"] for s in stage["surface_segments"]} == {acr.CODE},
        "Unregistered fork, unsupported direction or incompatible material",
    )
    if folder is not None:
        with np.load(folder / "road.npz") as road, np.load(folder / "mesh.npz") as mesh:
            _require(
                folder.name == name
                and width.frame_id(road) == config["frame"]
                and np.array_equal(mesh["origin"][:2], origin),
                "Stale fork survey",
            )
    render = stage_dir / "render"
    compact = json.loads((render / "touge_surface.json").read_bytes())
    approach = json.loads((render / (apron.LAYER + ".json")).read_bytes())
    stage_hash = project.sha(stage_path)
    collision_hash = project.sha(stage_dir / "collision.glb")
    path, layer = _surface(stage_dir)
    _require(
        compact["visual_sha256"]
        == project.sha(render / "touge_surface.glb")
        == approach["surface_sha256"]
        and approach["refined_sha256"] == project.sha(render / apron.SURFACE)
        and approach["stage_sha256"] == stage_hash
        and approach["collision_sha256"]
        == compact["collision_sha256"]
        == collision_hash
        and compact["open_interior_edges"] == compact["max_shared_gap_m"] == 0,
        "Stale or cracked display geometry",
    )
    doc, data = apron.glb(path)
    vertices, road = terrain_ir._arrays(doc, data, 0, acr.CODE)
    pv, paint = terrain_ir._arrays(doc, data, 2, paint_ir.PAINT)
    _require(
        np.array_equal(vertices, pv)
        and len(road) == compact["road_triangles"]
        and len(paint) == compact["paint_triangles"],
        "Changed road registration or paint primitive",
    )
    # Match the fixed plan frame used to review the mobile point cloud.
    route = survey.route(guide)
    at = aprons.frame(route)
    s = np.array([config["station_m"]])
    anchor = at(s, np.zeros(1))[0]
    left = at(s, np.ones(1))[0] - anchor
    axes = np.array([left[::-1] * [1, -1], left])
    uv = (vertices[:, [0, 2]] * [1, -1] + origin - anchor) @ axes.T
    ids, rows = [], []
    for gap in config["gap"]:
        indices, row = select(uv, paint, gap)
        digest = hashlib.sha256(vertices[paint[indices]].tobytes()).hexdigest()
        _require(
            digest == gap["positions_sha256"] and len(indices) == gap["triangles"],
            "Paint triangles changed since fork review",
        )
        rows.append(row)
        ids.extend(indices.tolist())
    ids.sort()
    r, p = partition(road, paint, ids)
    shape = compact["road"]["retained_rows"], stage["validation"]["columns"]
    paired = paint_ir.verify_edges(np.vstack([r, p]), shape)
    return {
        "stage": name,
        "stage_sha256": stage_hash,
        "settings_sha256": project.sha(settings),
        "collision_sha256": collision_hash,
        "collision_changed": False,
        "surface_sha256": project.sha(path),
        "layer": layer,
        "points_sha256": acr._position_digest(vertices),
        "faces": ids,
        "triangles": len(ids),
        "input_paint": len(paint),
        "area_m2": sum(row["area_m2"] for row in rows),
        "windows": rows,
        "paired_edges": paired,
        "open_interior_edges": 0,
        "warning": WARNING,
        "credit": config["credit"],
        "method": config["method"],
    }


def prepare(stage_dir, folder):
    """Emit a private face register only. All three original GLBs stay intact."""
    info = _compute(stage_dir, folder)
    target = stage_dir / "render" / (LAYER + ".json")
    with TemporaryDirectory(dir=target.parent) as tmp:
        out = Path(tmp) / target.name
        survey.write_json(out, info)
        out.replace(target)
    return {**info, "sha256": project.sha(target)}


def check(stage_dir):
    target = stage_dir / "render" / (LAYER + ".json")
    info = json.loads(target.read_bytes())
    _require(info == _compute(stage_dir), "Stale fork paint evidence or face mask")
    return {**info, "sha256": project.sha(target)}


def read_surface(stage_dir, vertices, road, paint):
    """Return the two WebGL material index sets against the same vertex array."""
    info = check(stage_dir)
    doc, raw = apron.glb(_surface(stage_dir)[0])
    _, a = terrain_ir._arrays(doc, raw, 0, acr.CODE)
    _, b = terrain_ir._arrays(doc, raw, 2, paint_ir.PAINT)
    _require(
        acr._position_digest(vertices) == info["points_sha256"]
        and np.array_equal(road, a)
        and np.array_equal(paint, b),
        "Wrong fork preview surface",
    )
    return partition(road, paint, info["faces"])


def adapt(source, info):
    """Hook only the prepared private GLB and the end of the edge pass."""
    layer = info["layer"]
    _require(
        layer in (apron.LAYER, gutter_builder.LAYER)
        and info["collision_changed"] is False
        and info["triangles"] > 0
        and all(
            re.fullmatch("[a-f0-9]{64}", info[k])
            for k in ("surface_sha256", "sha256", "stage_sha256")
        ),
        "Invalid fork paint metadata",
    )
    ground = "gutterGround" if layer == gutter_builder.LAYER else "apronGround"
    glb = f"var glb = new Glb({ground});"
    load = f'''var forkPath = Path.Combine(ir.Dir, "render", "touge_fork_paint.json");
        if (ApronHash(forkPath) != "{info["sha256"]}"
            || ApronHash({ground}) != "{info["surface_sha256"]}"
            || ApronHash(Path.Combine(ir.Dir, "stage.json")) != "{info["stage_sha256"]}")
            throw new InvalidDataException("Wrong Touge fork inputs");
        var forkPaint = new TougeForkPaint(forkPath, "{info["sha256"]}");
        {glb}'''
    face = "AddTri(target, Add(a0), Add(b0), Add(c0));"
    observe = (
        face
        + """
                if (prim.Material == "RoadLine") forkPaint.Observe(target, t / 3);"""
    )
    finish = 'int terrainMat = Mat(ground, "terrain"), roadMat = Mat(ground, "road");'
    transfer = (
        """if (!opt.Textured || opt.Dr2 || opt.Ground != "collision"
            || opt.NativeGround is null || styledRoads.Count != 0 || edges is null)
            throw new InvalidDataException("Unsupported Touge fork render mode");
        r["touge_fork_paint"] = forkPaint.Transfer(ir, pl, cfg, road, linings["RoadLine"]);
        """
        + finish
    )
    _require(
        source.count("var edgeStrips = edges?.Cut(") == 1
        and source.find(face)
        < source.find("var edgeStrips = edges?.Cut(")
        < source.find(finish)
        and "new TougeForkPaint(" not in source,
        "Missing or reordered fork edge pass",
    )
    for old, new in ((glb, load), (face, observe), (finish, transfer)):
        _require(source.count(old) == 1, "Missing or ambiguous fork paint hook")
        source = source.replace(old, new)
    return source


def patch(path, info):
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private Touge builder source",
    )
    source = path.read_text(encoding="utf8")
    _require(
        'const string layer = "touge_vista";' in source
        and "string ApronHash(" in source,
        "Missing private vista or apron adapter",
    )
    text = adapt(source, info)
    with path.with_name(HELPER.name).open("xb") as out:
        out.write(HELPER.read_bytes())
    path.write_text(text, encoding="utf8")


def final_road(visual, transferred):
    """Only registered panel and flank splits may change the post-transfer count."""
    if "touge_south_dashes" in visual:
        from integrations import south_dashes

        transferred = south_dashes.transition(visual, transferred)
    if "touge_inscription" in visual:
        from integrations import inscription_builder

        transferred = inscription_builder.transition(visual, transferred)
    if "touge_vermilion" in visual:
        from integrations import vermilion

        transferred = vermilion.transition(visual, transferred)
    count = re.search(r"([0-9]+) triangles", visual["road"])
    if count is None:
        return False
    if "touge_flank" not in visual:
        return int(count[1]) == transferred
    step = visual["touge_flank"]
    return (
        step.get("input_road") == transferred
        and step.get("output_road") == int(count[1])
        and step.get("checked_after_wrap") is True
        and step.get("collision_changed") is False
        and step.get("triangles", 0) > 0
        and step.get("matched_parents", 0) > 0
        and step["output_road"] + step["triangles"] - transferred
        == step.get("placed_triangles", 0) - step["matched_parents"]
        > 0
        and visual["sections"].count("terrain:lining_touge_flank") == 1
    )


def verify(stage_dir, report):
    """Check visual accounting separately from the original baked physics counts."""
    info = check(stage_dir)
    visual = report["cell"]["visuals"]
    result = visual.get(LAYER, {})
    slots = visual["sections"]
    baked = report["baked"]["dr2_triangles_per_material"]
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    _require(
        info["stage"] == report["stage"]
        and all(baked[row["code"]] == row["triangles"] for row in stage["surfaces"])
        and visual.get(info["layer"] + "_surface_sha256") == info["surface_sha256"]
        and result.get("sha256") == info["sha256"]
        and result["collision_changed"] is False
        and result["triangles"] == info["triangles"] > 0
        and result["input_paint"] == info["input_paint"]
        and result["checked_corners"] == 3 * info["input_paint"]
        and result["input_paint"] - result["output_paint"] == result["triangles"]
        and result["output_road"] - result["input_road"] == result["triangles"]
        and final_road(visual, result["output_road"])
        and 0 <= result["planar_fallbacks"] <= info["triangles"]
        and slots.count("terrain:lining_paint") == 1
        and len(slots) == len(visual["materials"])
        and visual["materials"][slots.index("terrain:lining_paint")]
        == "MI_lining_paint",
        "Missing or inconsistent fork paint transfer",
    )
    return {**result, "area_m2": info["area_m2"], "warning": info["warning"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            verify(args.prepared, json.loads(args.report.read_bytes())), indent=2
        )
    )
