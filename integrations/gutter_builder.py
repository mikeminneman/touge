"""Optional flush shoulder lining on a registered visual terrain.

Runs after marker and apron preparation, with no new collision or road faces.
The output is a new TIN and a disjoint material mask, never an overlay.
"""

import json
import re
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from scipy.spatial.transform import Rotation

from integrations import apron, drainage_lining, gutter_evidence, marker_builder
from touge import acr, project, survey, terrain, terrain_ir
from touge.acr import _require

LAYER = "touge_gutter"
SURFACE = LAYER + "_surface.glb"
SECTION = "terrain:lining_" + LAYER


def obstacles(stage, origin, markers, plant_plan):
    """Footprints of surveyed and decorative ground objects in IR east, south."""
    from touge.aprons import outlines

    blocks = list(marker_builder.obstacles(stage, {"features": []}))
    cfg = apron.ROOT / "routes" / (stage["id"] + ".aprons.toml")
    for region in outlines(cfg)[2]:
        blocks.append(
            sh.transform(region["bounds"], lambda xy: (xy - origin) * [1, -1])
        )
    for post in markers["posts"]:
        x, _, z = post["position"]
        blocks.append(sh.Point(x, z).buffer(markers["width_m"] / np.sqrt(2)))
    objects = stage["objects"]
    for item in objects["instances"]:
        pose = item["transform"]
        if item["id"].startswith(("tree_", "stand_")):
            x, _, z = pose["position"]
            blocks.append(sh.Point(x, z).buffer(0.35))
        strip = objects["templates"][item["template"]].get("acr_strip")
        if not strip or strip["texture"].startswith(
            ("render/touge_side_", "render/touge_plaza_")
        ):
            continue
        # Include fixtures and landmarks beyond the marker adapter's strip set.
        _require(
            pose["matrix"] is None and pose["scale"] == [1] * 3,
            "Unknown gutter obstacle transform",
        )
        rot = Rotation.from_quat(pose["rotation"])
        a = (rot.apply(strip["line"]) + pose["position"])[:, [0, 2]]
        b = a + rot.apply([0, -strip["height_m"], 0])[[0, 2]]
        blocks.extend(
            sh.convex_hull(
                sh.multipoints(np.stack([a[:-1], a[1:], b[1:], b[:-1]], axis=1))
            )
        )
    cover = stage["validation"].get("native_cover")
    if cover:
        from integrations.visual_native import digest

        _require(plant_plan is not None, "Missing native cover plan for gutters")
        plan = json.loads(plant_plan.read_bytes())["plan"]
        _require(
            digest(plan) == cover["plan_sha256"]
            and plan["axes"] == "ENU"
            and np.array_equal(plan["origin"][:2], origin),
            "Unregistered gutter planting plan",
        )
        for x, y, _, radius, *_ in plan["sites"]:
            blocks.append(sh.Point(x, -y).buffer(radius))
    if "minami_canopy" in stage["validation"]:
        from integrations import minami_control

        blocks.extend(minami_control.envelopes(stage))
    return sh.STRtree(blocks)


def partition(points, faces, apron_ids, rows, rims, blocks, collision):
    """Split the same displayed triangles, then check the actual rounded mask."""
    areas = [row[0] for row in rows]
    _require(
        areas
        and all(
            not sh.dwithin(area, other, 0.025)
            for i, area in enumerate(areas)
            for other in areas[:i]
        ),
        "Missing or overlapping gutters",
    )
    v, f, ids, stats = drainage_lining.partition(points, faces, areas, apron_ids)
    _require(
        np.array_equal(v[: len(points)], points)
        and np.array_equal(f[apron_ids], faces[apron_ids])
        and not np.intersect1d(apron_ids, ids).size,
        "Gutter displaced terrain or paving",
    )
    material = sh.polygons(v[f[ids]][:, :, [0, 2]])
    centroids = sh.centroid(material)
    used = np.zeros(len(material), int)
    for shape, centres, floor, record in rows:
        mask = sh.contains(shape, centroids)
        used += mask
        actual = sh.coverage_union_all(material[mask])
        _require(
            actual.is_valid
            and actual.geom_type == "Polygon"
            and shape.symmetric_difference(actual).area < 0.005,
            "Gutter mask left reviewed footprint",
        )
        record.update(
            gutter_evidence.validate(
                actual, centres, floor, rims, blocks, v, f, *collision
            )
        )
        record.update(area_m2=actual.area, triangles=int(mask.sum()))
    _require(np.all(used == 1), "Unregistered gutter triangles")
    return v, f, ids, stats


def prepare(stage_dir, folder, markers=None, plant_plan=None):
    """Prepare one opt-in private material after a verified compact apron pass."""
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    render = stage_dir / "render"
    source = apron.ROOT / "routes" / (folder.name + ".gutters.toml")
    _require(
        source.is_file() and markers is not None,
        "Missing gutter register or marker plan",
    )
    plan = json.loads(markers.read_bytes())
    stage_sha = project.sha(stage_dir / "stage.json")
    _require(
        plan["stage_sha256"] == stage_sha
        and plan["count"] == len(plan["posts"])
        and plan["width_m"] == marker_builder.WIDTH,
        "Stale gutter markers",
    )
    ref = stage["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    _, _, grid, base = apron.surface(stage_dir, stage)
    _require(
        ref["crs"] == "EPSG:6676" and base["surface"] == "touge_surface.glb",
        "Gutters need registered compact terrain",
    )
    points, faces, paving = apron.read_surface(stage_dir)
    rows = gutter_evidence.approved(folder, source, stage, origin)
    blocks = obstacles(stage, origin, plan, plant_plan)
    _, doc, data = terrain_ir._read(stage_dir)
    road, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    collision = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    meta = stage["validation"]
    full = road[: (meta["gate_rows"][-1] + 1) * meta["columns"]].reshape(
        -1, meta["columns"], 3
    )
    rims = [sh.Polygon(terrain.perimeter(g)[:, [0, 2]]) for g in (grid, full)]
    _require(all(r.is_valid for r in rims), "Invalid gutter pavement exclusion")
    v, f, ids, stats = partition(points, faces, paving, rows, rims, blocks, collision)
    from acr_map_generator.export import dds

    with TemporaryDirectory(dir=render) as work:
        out = Path(work)
        path = out / SURFACE
        apron.write_surface(render / apron.SURFACE, path, v, f)
        test, indices = terrain_ir._arrays(*apron.glb(path), 1, terrain_ir.GRASS)
        _require(
            np.array_equal(v, test) and np.array_equal(f, indices),
            "Gutter surface mismatch",
        )
        shared, attached = terrain_ir._check_tin(
            grid, test, indices, meta["terrain"]["outer_count"]
        )
        texture = out / (LAYER + ".dds")
        dds.write_bc1_dds(texture, drainage_lining.texture())
        info = {
            **stats,
            "stage": stage["id"],
            "stage_sha256": stage_sha,
            "settings_sha256": project.sha(source),
            "collision_sha256": base["collision_sha256"],
            "apron_sha256": project.sha(render / (apron.LAYER + ".json")),
            "input_sha256": project.sha(render / apron.SURFACE),
            "surface_sha256": project.sha(path),
            "texture_sha256": project.sha(texture),
            "marker_sha256": project.sha(markers),
            "collision_changed": False,
            "shared_edges": shared,
            "attachment_edges": attached,
            "open_interior_edges": 0,
            "max_shared_gap_m": 0,
            "traces": [row[-1] for row in rows],
            "triangles": len(ids),
            "faces": ids,
            "credit": "Shizuoka Prefecture, Virtual Shizuoka FY2019 LP Ground via AIGID, CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ (processed by Touge).",
            "warning": "Visual cue only. Trough depths are underrepresented. Cover and construction unknown. Retain the road-edge review flags.",
        }
        register = out / (LAYER + ".json")
        check_traces(info, source)
        survey.write_json(register, info)
        for item in (path, texture, register):
            item.replace(render / item.name)
    return {**info, "sha256": project.sha(render / register.name)}


def check_traces(info, source):
    """Do not allow a dropped run, a removed warning or invented cover."""
    runs = tomllib.loads(source.read_text(encoding="utf8"))["run"]
    approved = {r["id"]: r for r in runs}
    rows = info["traces"]
    _require(
        info["warning"]
        and len(approved) == len(runs) == len(rows) > 0
        and set(approved) == {r["id"] for r in rows}
        and sum(r["triangles"] for r in rows) == info["triangles"] == len(info["faces"])
        and abs(sum(r["area_m2"] for r in rows) - info["area_m2"]) < 1e-6,
        "Incomplete gutter evidence",
    )
    for row in rows:
        run = approved[row["id"]]
        _require(
            row["section"] == run["section"]
            and row["bins"] == run["bins"]
            and np.allclose(
                [row["start_m"], row["end_m"]], run["extent_m"], atol=0.0001, rtol=0
            )
            and abs(row["width_m"] + 0.04 - np.diff(run["half_depth_m"])[0]) <= 2e-5
            and row["cover"] == "unknown"
            and row["material"] == "procedural"
            and row["trace_edge_review_samples"] >= 0
            and min(row["training_dip_m"], row["held_dip_m"]) >= 0.04
            and row["median_abs_floor_error_m"] <= 0.10
            and row["max_abs_floor_error_m"] <= 0.15
            and max(map(abs, row["visual_minus_collision_m"])) <= 0.025
            and row["pavement_clearance_m"] >= 0.05,
            "Gutter trace no longer matches reviewed limits",
        )


def check(stage_dir):
    render = stage_dir / "render"
    path = render / (LAYER + ".json")
    info = json.loads(path.read_bytes())
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    _require(
        stage["id"] == info["stage"] and stage["direction"] == "forwards",
        "Unregistered gutter stage",
    )
    source = apron.ROOT / "routes" / (info["stage"] + ".gutters.toml")
    _require(
        info["collision_changed"] is False
        and info["open_interior_edges"] == 0
        and info["max_shared_gap_m"] == 0
        and info["stage_sha256"] == project.sha(stage_dir / "stage.json")
        and info["settings_sha256"] == project.sha(source)
        and info["collision_sha256"] == project.sha(stage_dir / "collision.glb")
        and info["input_sha256"] == project.sha(render / apron.SURFACE)
        and info["apron_sha256"] == project.sha(render / (apron.LAYER + ".json"))
        and info["surface_sha256"] == project.sha(render / SURFACE)
        and info["texture_sha256"] == project.sha(render / (LAYER + ".dds")),
        "Stale or detached gutter surface",
    )
    check_traces(info, source)
    return {**info, "sha256": project.sha(path)}


def read_surface(stage_dir):
    """Display TIN with the original apron IDs and a separate gutter mask."""
    info = check(stage_dir)
    old, old_faces, paving = apron.read_surface(stage_dir)
    v, f = terrain_ir._arrays(
        *apron.glb(stage_dir / "render" / SURFACE), 1, terrain_ir.GRASS
    )
    ids = np.asarray(info["faces"])
    _require(
        ids.ndim == 1
        and ids.dtype.kind in "iu"
        and len(ids) == info["triangles"] > 0
        and 0 <= ids[0]
        and ids[-1] < len(f)
        and np.all(np.diff(ids) > 0)
        and not np.intersect1d(paving, ids).size
        and np.array_equal(v[: len(old)], old)
        and np.array_equal(f[paving], old_faces[paving])
        and len(f) - len(old_faces)
        == info["added_triangles"]
        == 2 * (len(v) - len(old)),
        "Invalid gutter or apron mask",
    )
    return v, f, paving, ids


def adapt(text, info):
    """Repartition GRS+ exactly once inside the disposable apron adapter."""
    _require(
        info["collision_changed"] is False
        and type(info["triangles"]) is int
        and info["triangles"] > 0
        and all(
            re.fullmatch("[0-9a-f]{64}", info[key])
            for key in (
                "sha256",
                "surface_sha256",
                "texture_sha256",
                "input_sha256",
                "apron_sha256",
            )
        ),
        "Invalid gutter adapter metadata",
    )
    load = f'''var gutterFile = Path.Combine(ir.Dir, "render", "touge_gutter.json");
        var gutterTex = Path.Combine(ir.Dir, "render", "touge_gutter.dds");
        var gutterGround = Path.Combine(ir.Dir, "render", "touge_gutter_surface.glb");
        if (ApronHash(apronGround) != "{info["input_sha256"]}"
            || ApronHash(apronFile) != "{info["apron_sha256"]}"
            || ApronHash(gutterFile) != "{info["sha256"]}"
            || ApronHash(gutterTex) != "{info["texture_sha256"]}"
            || ApronHash(gutterGround) != "{info["surface_sha256"]}")
            throw new InvalidDataException("Unverified Touge gutter inputs");
        var glb = new Glb(gutterGround);
        var gutter = new ProcMesh.Section();
        var gutterFaces = JsonNode.Parse(File.ReadAllText(gutterFile))!["faces"]!
            .AsArray().Select(item => item!.GetValue<int>()).ToHashSet();'''
    hook = "if (apronMap != null) Array.Fill(apronMap, -1);"
    mapping = (
        hook
        + """
            var gutterMap = apronMap == null ? null : new int[nv];
            if (gutterMap != null) Array.Fill(gutterMap, -1);"""
    )
    select = """if (gutterMap != null && gutterFaces.Remove(t / 3))
                    {
                        if (pave) throw new InvalidDataException("Overlapping Touge materials");
                        map = gutterMap;
                        target = gutter;
                    }
                    else target = pave ? apron : originalTarget;"""
    material = f'''r["touge_apron_triangles"] = apron.Idx.Count / 3;
        if (gutterFaces.Count != 0 || gutter.Idx.Count / 3 != {info["triangles"]})
            throw new InvalidDataException("Missing Touge gutter faces");
        bakeSections.Add((GroundLooks.SectionPrefix + "touge_gutter", gutter,
            MatPath(dr2.Mic("touge_gutter", dr2.TextureFromFile(gutterTex, "touge_gutter")))));
        r["touge_gutter_sha256"] = "{info["sha256"]}";
        r["touge_gutter_surface_sha256"] = "{info["surface_sha256"]}";
        r["touge_gutter_triangles"] = gutter.Idx.Count / 3;'''
    for old, new in [
        ("var glb = new Glb(apronGround);", load),
        (hook, mapping),
        ("target = pave ? apron : originalTarget;", select),
        ("new[] { terrain, road, apron }", "new[] { terrain, road, apron, gutter }"),
        ('r["touge_apron_triangles"] = apron.Idx.Count / 3;', material),
    ]:
        _require(text.count(old) == 1, "Missing or ambiguous gutter adapter hook")
        text = text.replace(old, new)
    return text


def patch(path, info):
    path = path.resolve(strict=True)
    _require(
        path.parts[-4:] == ("touge-vista-src", "tools", "acr-ref", "Visuals.cs")
        and path.stat().st_nlink == 1,
        "Expected private Touge builder source",
    )
    src = path.read_text(encoding="utf8")
    _require(
        'const string layer = "touge_vista";' in src,
        "Missing private vista adapter",
    )
    path.write_text(adapt(src, info), encoding="utf8")


def verify(stage_dir, report):
    info = check(stage_dir)
    visuals = report["cell"]["visuals"]
    sections = visuals["sections"]
    _require(
        info["stage"] == report["stage"]
        and visuals.get("touge_gutter_sha256") == info["sha256"]
        and visuals.get("touge_gutter_surface_sha256") == info["surface_sha256"]
        and visuals.get("touge_gutter_triangles")
        == info["triangles"]
        == len(info["faces"])
        > 0
        and sections.count(SECTION) == 1
        and visuals["materials"][sections.index(SECTION)] == "MI_touge_gutter",
        "Missing or stale gutter material",
    )
    return {k: info[k] for k in ("triangles", "added_triangles", "area_m2", "warning")}
