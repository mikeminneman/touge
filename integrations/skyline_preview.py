"""Prepare a local ENU stage view alongside a survey ride. No game data is read."""

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
import trimesh
from PIL import Image
from scipy.spatial.transform import Rotation

from touge import acr, horizon, paint_ir, pass_preview, terrain_ir, width
from touge.acr import _require

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import stage_preview as preview
from integrations.cover_preview import cover_points

MATERIALS = (
    preview.STRIPS
    | {"touge_landmark_" + role: "plaza" for role in ("clay", "slate", "siding")}
    | {"touge_fixture_" + role: "fixture" for role in ("indigo", "metal", "oxide")}
    | {"touge_island_" + role: "plaza" for role in ("kerb", "grass")}
    | {
        "touge_plaza_" + role: "plaza"
        for role in (
            "kerb",
            "steel",
            "glazing",
            "roof",
            "hazard",
            "reflector",
            "sand",
            "mist",
            "nose",
        )
    }
)


def save(
    out,
    prepared,
    meshes,
    name,
    kind,
    points,
    faces,
    uv=None,
    color=None,
    *,
    grove_png=None,
):
    """Keep the interleaved vertex layout used by stage-render.js."""
    _require(
        name in MATERIALS
        or name
        in (
            "touge_vista",
            "markers",
            "touge_delineator",
            "road",
            "paint",
            "touge_flank",
            "touge_vermilion",
            "touge_island_setback",
            "touge_approach_paint",
            "ground",
            "touge_apron",
            "touge_grove",
            "touge_gutter",
        ),
        "Unknown preview layer",
    )
    vertices, indices = preview.packed(points, faces, uv)
    file = out / (name + ".bin")
    with file.open("wb") as stream:
        vertices.tofile(stream)
        indices.tofile(stream)
    entry = {
        "name": name,
        "kind": kind,
        "file": file.name,
        "vertices": len(vertices),
        "indices": indices.size,
        "sha256": preview.sha(file),
    }
    if color:
        entry["color"] = color
    elif grove_png is not None:
        _require(name == "touge_grove", "Unexpected alternate grove texture")
        png = out / (name + ".png")
        png.write_bytes(grove_png)
        entry.update(texture=png.name, texture_sha256=preview.sha(png))
    elif name == "touge_delineator":
        from integrations import delineator

        png = out / (name + ".png")
        Image.fromarray(delineator.atlas()).convert("RGB").save(png, compress_level=2)
        entry.update(texture=png.name, texture_sha256=preview.sha(png))
    else:
        _require(
            name in MATERIALS
            or name in ("touge_vista", "touge_grove", "touge_vermilion"),
            "Unknown preview texture",
        )
        png = out / (name + ".png")
        with Image.open(prepared / "render" / (name + ".dds")) as image:
            image.convert("RGB").save(png, compress_level=2)
        entry.update(texture=png.name, texture_sha256=preview.sha(png))
    meshes.append(entry)


def surface(doc, data, grid, outer_count):
    """Prove the material partitions meet on the same sampled road and terrain."""
    road, asphalt = terrain_ir._arrays(doc, data, 0, acr.CODE)
    ground, grass = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    pv, paint = terrain_ir._arrays(doc, data, 2, paint_ir.PAINT)
    _require(
        np.array_equal(road, pv)
        and np.array_equal(road[: grid.size // 3], grid.reshape(-1, 3)),
        "Wrong road registration",
    )
    paint_ir.verify_edges(np.vstack((asphalt, paint)), grid.shape[:2])
    _, start = terrain_ir._check_tin(grid, ground, grass, outer_count)
    return road, asphalt, paint, ground, grass, ground[start : start + outer_count]


def visual_surface(prepared, hashes, grid, outer):
    """Read the optional reduced surface using the same GLB parser as collision."""
    audit = "render/touge_surface.json"
    file = "render/touge_surface.glb"
    info = json.loads((prepared / audit).read_bytes())
    hashes.update({key: preview.sha(prepared / key) for key in (file, audit)})
    _require(
        info["collision_sha256"] == hashes["collision.glb"]
        and info["visual_sha256"] == hashes[file]
        and info["open_interior_edges"] == info["max_shared_gap_m"] == 0
        and info["road"]["source_rows"] == len(grid),
        "Stale display surface",
    )
    rows = info["road"]["retained_rows"]
    _require(2 <= rows <= len(grid), "Invalid display row count")
    with TemporaryDirectory() as tmp:
        temp = Path(tmp)
        (temp / "stage.json").write_text("{}", encoding="utf8")
        copyfile(prepared / file, temp / "collision.glb")
        _, doc, data = terrain_ir._read(temp)
    v, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    display = v[: rows * grid.shape[1]].reshape(rows, -1, 3)
    # Compare the serialized rows in sequence. A nearby parallel lane cannot
    # be substituted even if its chainage and vertex counts agree.
    keep = []
    j = 0
    for i, row in enumerate(grid):
        if j < rows and np.array_equal(display[j], row):
            keep.append(i)
            j += 1
    _require(
        j == rows and keep[0] == 0 and keep[-1] == len(grid) - 1,
        "Display surface moved from survey",
    )
    result = surface(doc, data, display, len(outer))
    _require(
        np.array_equal(result[-1], outer)
        and [len(result[k]) for k in (1, 2, 4)]
        == [info["road_triangles"], info["paint_triangles"], info["terrain_triangles"]],
        "Display rim or triangle mismatch",
    )
    return result


def _panel_edges(prepared, hashes, columns, *layers):
    """Recheck the full visible road after disjoint, separately registered cuts."""
    name = "render/touge_surface.json"
    raw = (prepared / name).read_bytes()
    _require(
        hashlib.sha256(raw).hexdigest() == hashes[name], "Display register changed"
    )
    rows = json.loads(raw)["road"]["retained_rows"]
    return paint_ir.verify_edges(
        np.vstack([f for f in layers if f is not None]), (rows, columns)
    )


def backdrop(prepared, h, hashes, outer, z0, visuals):
    """Clip only the triangles within the survey rim, before game placement."""
    file = "render/vista.glb"
    _require(
        hashes[file] == h["vista_sha256"]
        and hashes["render/touge_vista.dds"] == h["albedo_sha256"]
        and hashes["render/touge_lake.dds"] == h["water_sha256"]
        and len(outer) == h["rim_vertices"],
        "Stale vista",
    )
    vista = trimesh.load_scene(prepared / file, process=False).geometry["vista"]
    if visuals is not None:
        v = visuals["vista"]
        _require(
            v["albedo_sha256"] == h["albedo_sha256"]
            and v["source_triangles"] == len(vista.faces)
            and v["uv"] == "TEXCOORD_0",
            "Vista report mismatch",
        )
    xyz = preview.local(vista.vertices, z0)
    rim = preview.local(outer, z0)
    horizon.validate_rim(xyz, vista.faces, rim)
    footprint = sh.Polygon(rim[:, :2])
    sh.prepare(footprint)
    exterior = ~sh.contains_xy(footprint, *xyz[vista.faces, :2].mean(1).T)
    uv = vista.visual.uv * [1, -1] + [0, 1]
    center = (xyz[:, :2].min(0) + xyz[:, :2].max(0)) / 2
    if h.get("relief"):
        from touge import visual_relief

        expected = visual_relief.uv(xyz[:, :2], h["relief"])
    else:
        expected = horizon.colour_uv(xyz[:, :2], center, h["span_m"] / 2)
    _require(
        len(vista.faces) == h["triangles"]
        and np.allclose(
            uv,
            expected,
            rtol=0,
            atol=1e-7,
        ),
        "Vista texture registration mismatch",
    )
    return xyz, vista.faces[exterior], uv


def strips(objects, instances, meta, z0, visuals, *, turf=None, median=None):
    expected = {"touge_lake": meta["horizon"]["water_strips"] * 4}
    for key, prefix in (
        ("roadside", "touge_side_"),
        ("plazas", "touge_plaza_"),
        ("landmarks", "touge_landmark_"),
        ("fixtures", "touge_fixture_"),
        ("island", "touge_island_"),
    ):
        expected.update(
            {prefix + k: v for k, v in meta.get(key, {}).get("triangles", {}).items()}
        )
    if "utility" in meta or "path_fence" in meta:
        from integrations.utility_spans import combined_totals

        expected.update(
            {"touge_side_" + k: v for k, v in combined_totals(meta).items()}
        )
    omitted = set()
    if median is not None:
        from integrations import median_review

        info, patch = median
        omitted = set(info["omitted_templates"])
        for stem, delta in median_review.changes(objects["templates"], info).items():
            expected[stem] += delta
        _require(
            all(k in instances and instances[k]["template"] == k for k in omitted),
            "Missing tapered median source strip",
        )
    layers = defaultdict(list)
    for inst in instances.values():
        if inst["template"] in omitted:
            _require(inst["id"] == inst["template"], "Renamed tapered median strip")
            omitted.remove(inst["template"])
            continue
        template = objects["templates"][inst["template"]]
        if "acr_strip" not in template:
            continue
        spec = template["acr_strip"]
        name = Path(spec["texture"]).stem
        _require(
            name in MATERIALS
            and name in expected
            and spec["texture"] == f"render/{name}.dds"
            and template["source"]
            in (
                "Touge visual plaza proposal",
                "Touge survey roof and inferred facade",
                "Touge survey fixture proposal",
                "Touge surveyed splitter island",
                "Touge visual roadside",
                "Touge lake surface",
            ),
            "Unknown or non-Touge strip",
        )
        layers[name].append(preview.strip_quads(spec, inst["transform"], z0))
    _require(not omitted and layers.keys() == expected.keys(), "Missing strip layers")
    for name, parts in sorted(layers.items()):
        vertices, faces, uv = preview.double_sided(parts)
        if name == "touge_island_grass" and turf is not None:
            from integrations import island_finish

            _require(
                len(faces) == turf[0]["input_grass"] == expected[name],
                "Changed island strip inventory",
            )
            vertices, faces, uv = island_finish.preview_mesh(turf[1], z0)
            expected[name] = turf[0]["grass"]
        if median is not None and name == median_review.KERB:
            vertices, faces, uv = median_review.combine((vertices, faces, uv), patch)
        asset = f"render/{name}.dds"
        _require(len(faces) == expected[name], "Incorrect strip triangle count")
        if visuals is not None:
            _require(
                visuals["objects"].get("strip:" + asset)
                == f"{len(faces)} triangles, {asset} through a MIC",
                "Strip report mismatch",
            )
        yield name, vertices, faces, uv


def marker_geometry(stage, plan, digest, z0, angle, visuals):
    """Authored white boxes centred on the approved edge marker positions."""
    posts = plan["posts"]
    w = plan["width_m"]
    _require(
        plan["stage_sha256"] == digest
        and len(posts) == plan["count"] > 0
        and 0 < w <= 0.3
        and len({(p["gate"], p["side"]) for p in posts}) == len(posts),
        "Stale marker plan",
    )
    if visuals is not None:
        _require(
            visuals["edge_posts"] == len(posts)
            and visuals.get("touge_post_width_m") == w,
            "Marker report mismatch",
        )
    for p in posts:
        _require(
            0 <= p["gate"] < len(stage["gates"])
            and p["side"] in ("left", "right")
            and p["edge"] == stage["gates"][p["gate"]][p["side"]]
            and np.isfinite(p["position"]).all(),
            "Wrong marker position",
        )
        edge = np.array(p["edge"], float)
        direction = (edge - stage["centreline"][p["gate"]])[[0, 2]]
        delta = np.array(p["position"]) - edge
        _require(
            np.linalg.norm(direction) > 0
            and w / 2 < p["offset_m"] <= 0.75
            and abs(delta[1]) <= 0.4
            and np.allclose(
                delta[[0, 2]],
                p["offset_m"] * direction / np.linalg.norm(direction),
                rtol=0,
                atol=1e-4,
            ),
            "Marker not on the registered verge",
        )
    centers = preview.local([p["position"] for p in posts], z0)
    box = trimesh.creation.box(extents=[w, w, 1.5])
    offsets = Rotation.from_euler("z", -angle, degrees=True).apply(box.vertices) + [
        0,
        0,
        0.45,
    ]
    return (centers[:, None] + offsets).reshape(-1, 3), np.vstack(
        [box.faces + i * len(offsets) for i in range(len(posts))]
    )


def partition_grass(grass, ids):
    """Select replacement faces without changing winding or drawing overlaps."""
    ids = np.asarray(ids)
    _require(
        ids.ndim == 1
        and ids.dtype.kind in "iu"
        and 0 < len(ids) < len(grass)
        and ids.min() >= 0
        and ids.max() < len(grass)
        and len(np.unique(ids)) == len(ids),
        "Invalid side paving face IDs",
    )
    keep = np.ones(len(grass), dtype=bool)
    keep[ids] = False
    return grass[keep], grass[ids]


def export(prepared, survey, output, markers=None, report=None, cost=None):
    stage, doc, data = terrain_ir._read(prepared)
    meta = stage["validation"]
    _require(
        stage["id"] == survey.name and stage["sources"]["producer"] == "Touge",
        "Wrong stage",
    )
    hashes = {
        k: preview.sha(prepared / k)
        for k in (
            "stage.json",
            "collision.glb",
            "tree-review.json",
            "render/vista.glb",
            "render/touge_vista.dds",
            "render/touge_lake.dds",
        )
    }
    hashes.update(
        {
            k: preview.sha(survey / k)
            for k in ("mesh.npz", "road.npz", "scenery.geojson")
        }
    )
    _require(
        meta["trees"]["scenery_sha256"]
        == hashes["scenery.geojson"]
        == meta["roadside"]["scenery_sha256"],
        "Stale scenery",
    )
    with np.load(survey / "mesh.npz") as mesh, np.load(survey / "road.npz") as road:
        # Enforce the same sampled axis, elevation, bank and crown as pass.html.
        pass_preview._sample(mesh, road)
        frame = width.frame_id(road)
        origin = mesh["origin"]
        z0 = origin[2]
        path, length = preview.station_path(stage, mesh)
        grid = acr._ir(mesh["vertices"], z0).astype("<f4").reshape(len(path), -1, 3)
    _require(acr._position_digest(grid) == meta["position_sha256"], "Stale survey")
    dataset = surface(doc, data, grid, meta["terrain"]["outer_count"])
    _require(
        acr._position_digest(dataset[0]) == meta["paint"]["position_sha256"]
        and acr._position_digest(dataset[3]) == meta["terrain"]["position_sha256"],
        "Stale road or terrain",
    )
    visuals = None
    angle = 0
    if report:
        hashes["report"] = preview.sha(report)
        build = json.loads(report.read_bytes())
        _require(
            build["stage"] == stage["id"]
            and build["baked"]["dr2_triangles_per_material"]
            == {
                acr.CODE: len(dataset[1]),
                paint_ir.PAINT: len(dataset[2]),
                terrain_ir.GRASS: len(dataset[4]),
            },
            "Wrong stage report",
        )
        visuals = build["cell"]["visuals"]
        angle = build["placement"]["theta_deg"]
    reduced = (prepared / "render/touge_surface.glb").exists()
    if reduced:
        dataset = visual_surface(prepared, hashes, grid, dataset[-1])
    if visuals is not None:
        _require(
            visuals.get("touge_surface_sha256")
            == hashes.get("render/touge_surface.glb"),
            "Display mesh differs from the one in the game report",
        )
    del data, grid
    road, asphalt, paint, ground, grass, outer = dataset
    fork = "render/touge_fork_paint.json"
    dashes = "render/touge_center_dashes.json"
    has_fork = (prepared / fork).is_file()
    has_dashes = (prepared / dashes).is_file()
    flank = "render/touge_flank.json"
    has_flank = (prepared / flank).is_file()
    approach = "render/touge_approach_paint.json"
    has_approach = (prepared / approach).is_file()
    from integrations import median_review

    median = median_review.registration(prepared, visuals)
    from integrations import gutter_extension

    extra = gutter_extension.registration(prepared, visuals)
    if extra:
        _require(median is not None, "Extended gutters require tapered median")
        hashes["render/" + gutter_extension.MANIFEST] = extra["sha256"]
        hashes["render/" + gutter_extension.SURFACE] = extra["surface_sha256"]
    median_layer = None
    if median is not None:
        _require(
            has_approach and (prepared / "render/touge_island_finish.json").is_file(),
            "Median needs the approach and island surfaces",
        )
        hashes[median_review.REGISTER] = median["sha256"]
        hashes[median_review.SURFACE] = median["surface_sha256"]
    _require(
        has_approach == (prepared / "render/touge_approach_surface.glb").is_file()
        and (
            not has_approach
            or (reduced and (prepared / "render/touge_gutter.json").is_file())
        ),
        "Incomplete approach paint layer",
    )
    if visuals is not None:
        _require(
            ("touge_center_dashes" in visuals) == has_dashes
            and ("touge_fork_paint" in visuals) == (has_fork and not has_dashes)
            and ("touge_flank" in visuals) == has_flank
            and ("touge_approach_paint" in visuals) == has_approach,
            "Paint registers disagree with the private renderer",
        )
    if has_fork:
        hashes[fork] = preview.sha(prepared / fork)
    if has_dashes:
        from integrations import center_dashes

        _require(reduced, "Missing compact surface for centre lines")
        if report:
            center_dashes.verify(prepared, build, include_fork=has_fork)
        hashes[dashes] = preview.sha(prepared / dashes)
        asphalt, paint = center_dashes.read_surface(prepared, road, asphalt, paint)
    elif has_fork:
        from integrations import fork_paint

        _require(reduced, "Missing compact surface for fork lines")
        if report:
            fork_paint.verify(prepared, build)
        asphalt, paint = fork_paint.read_surface(prepared, road, asphalt, paint)
    if has_flank:
        from integrations import flank_builder

        _require(reduced, "Missing compact surface for flanks")
        for file in (flank, "render/touge_flank.bin", "render/touge_flank.dds"):
            hashes[file] = preview.sha(prepared / file)
        road, asphalt, bands = flank_builder.read_surface(
            prepared, road, asphalt, paint, report=build if report else None
        )
    ink = None
    if (prepared / "render/touge_inscription.json").is_file() or (
        visuals and "touge_inscription" in visuals
    ):
        from integrations import inscription, inscription_builder

        _require(reduced and report, "Inscription needs a verified control")
        ink = inscription_builder.review(prepared, visuals)
        _require(ink, "No inscription register")
        for file in inscription_builder.FILES:
            hashes[file] = preview.sha(prepared / file)
        road, asphalt, letters = inscription.read_surface(
            prepared, road, asphalt, paint, report=build
        )
    red = None
    if (prepared / "render/touge_vermilion.json").is_file() or (
        visuals and "touge_vermilion" in visuals
    ):
        from integrations import vermilion, vermilion_control

        _require(reduced and report, "Vermilion preview requires a verified control")
        red = vermilion_control.review(prepared, visuals)
        _require(red, "No vermilion register")
        for file in vermilion_control.FILES:
            hashes[file] = preview.sha(prepared / file)
        road, asphalt, panels = vermilion.read_surface(
            prepared, road, asphalt, paint, report=build
        )
    # Every sparse replay requires the same original post-dash white stream.
    dash = None
    if (prepared / "render/touge_south_dashes.json").is_file() or (
        visuals and "touge_south_dashes" in visuals
    ):
        from integrations import south_dashes

        _require(reduced and report, "Southern dashes need a verified control")
        dash = south_dashes.review(prepared, visuals)
        _require(dash, "Missing southern dash register")
        hashes[south_dashes.REGISTER] = preview.sha(prepared / south_dashes.REGISTER)
        asphalt, paint = south_dashes.read_surface(
            prepared, road, asphalt, paint, report=build
        )
    if ink:
        paint = np.vstack((paint, letters))
    if ink or red or dash:
        paired_edges = _panel_edges(
            prepared,
            hashes,
            meta["columns"],
            asphalt,
            paint,
            panels if red else None,
            bands if has_flank else None,
        )
    meshes = []
    output.mkdir(exist_ok=True, parents=True)

    def add(*args, **kwargs):
        save(output, prepared, meshes, *args, **kwargs)

    xyz = preview.local(road, z0)
    add("road", "road", xyz, asphalt, color="#555357")
    if red:
        used, faces = np.unique(panels, return_inverse=True)
        uv = vermilion.uv(road[used], red["placement"], red["anchor"])
        add("touge_vermilion", "vermilion", xyz[used], faces.reshape(-1, 3), uv=uv)
    from integrations import white_finish

    pigment = white_finish.review(prepared, visuals or {})
    paint_color = white_finish.TINT if pigment else "#f6f4de"
    add("paint", "paint", xyz, paint, color=paint_color)
    if has_flank:
        add("touge_flank", "paint", xyz, bands, color="#af8342")
    paving = "render/touge_apron.json"
    lining = "render/touge_gutter.json"
    if (prepared / lining).exists():
        _require((prepared / paving).exists(), "Gutter has no compatible apron")
    elif visuals:
        _require(
            not any("touge_gutter" in s for s in visuals["sections"]),
            "Missing gutter preview",
        )
    if (prepared / paving).exists():
        from integrations import apron

        if report:
            apron.verify(prepared, build)
        hashes[paving] = preview.sha(prepared / paving)
        reviewed = json.loads((prepared / paving).read_bytes())
        if report and "branch_review" in reviewed:
            from integrations import branch_apron

            branch_apron.verify(prepared, build)
            if "slip_review" in reviewed:
                from integrations import slip_road

                slip_road.verify(prepared)
        elif report and "material_review" in reviewed:
            from integrations import apron_review

            apron_review.verify(prepared, build)
        if (prepared / lining).exists():
            from integrations import gutter_builder

            if report:
                gutter_builder.verify(prepared, build)
            for item in (
                lining,
                "render/touge_gutter.dds",
                "render/" + gutter_builder.SURFACE,
            ):
                hashes[item] = preview.sha(prepared / item)
            if has_approach:
                from integrations import approach_paint

                for file in (approach, "render/" + approach_paint.SURFACE):
                    hashes[file] = preview.sha(prepared / file)
                if median is not None:
                    from integrations import tapered_median

                    reader = gutter_extension if extra else tapered_median
                    ground, faces, ids, gutter, white, concrete = reader.read_surface(
                        prepared, report=build if report else None
                    )
                    concrete = np.asarray(concrete, int)
                    if extra:
                        _require(
                            len(gutter) == extra["output_gutter"],
                            "Incomplete terminal gutters",
                        )
                    _require(
                        np.array_equal(concrete, median["concrete_faces"])
                        and len(ids) == median["output_apron"]
                        and np.isin(median["paving_faces"], ids).all(),
                        "Invalid median face assignment",
                    )
                    median_layer = (
                        median,
                        median_review.concrete_mesh(ground, faces, concrete, z0),
                    )
                else:
                    ground, faces, ids, gutter, white = approach_paint.read_surface(
                        prepared, report=build if report else None
                    )
                    concrete = np.empty(0, int)
                grass, _ = partition_grass(faces, np.r_[ids, gutter, white, concrete])
                add(
                    "touge_approach_paint",
                    "paint",
                    preview.local(ground, z0),
                    faces[white],
                    color=paint_color,
                )
            else:
                ground, faces, ids, gutter = gutter_builder.read_surface(prepared)
                grass, _ = partition_grass(faces, np.r_[ids, gutter])
            side = faces[ids]
            add(
                "touge_gutter",
                "lining",
                preview.local(ground, z0),
                faces[gutter],
                color="#68635d",
            )
        else:
            ground, faces, ids = apron.read_surface(prepared)
            grass, side = partition_grass(faces, ids)
        add("touge_apron", "road", preview.local(ground, z0), side, color="#666467")
    elif visuals:
        _require("touge_apron_sha256" not in visuals, "Missing side paving")
    turf = None
    if (prepared / "render/touge_island_finish.json").is_file():
        from integrations import island_finish

        info, mesh, _ = island_finish.replay(prepared)
        if visuals:
            island_finish._balance(info, visuals)
        for filename in (island_finish.MANIFEST, island_finish.TIN):
            hashes["render/" + filename] = preview.sha(prepared / "render" / filename)
        slots = np.asarray(info["faces"], int)
        selected = (
            np.r_[ids, gutter, slots, white, concrete]
            if has_approach
            else np.r_[ids, gutter, slots]
        )
        grass, _ = partition_grass(faces, selected)
        expected = info["ground"]
        if median is not None:
            _require(expected == median["input_ground"], "Stale median ground input")
            expected = median["output_ground"]
        if extra:
            _require(expected == extra["input_ground"], "Stale terminal gutter ground")
            expected = extra["output_ground"]
        _require(len(grass) == expected, "Incorrect island setback partition")
        add(
            "touge_island_setback",
            "lining",
            preview.local(ground, z0),
            faces[slots],
            color="#948e84",
        )
        turf = info, mesh
    add("ground", "ground", preview.local(ground, z0), grass, color="#818246")
    add(
        "touge_vista",
        "vista",
        *backdrop(prepared, meta["horizon"], hashes, outer, z0, visuals),
    )
    from integrations import grove_finish

    grove_png, source_report = grove_finish.preview(
        prepared, build if report else None, cost
    )
    if "grove" in meta:
        from integrations import grove_builder

        if report:
            grove_builder.verify(prepared, source_report)
        for ext in ("glb", "dds"):
            item = "render/touge_grove." + ext
            hashes[item] = preview.sha(prepared / item)
            _require(hashes[item] == meta["grove"][ext + "_sha256"], "Stale grove file")
        trees_mesh = trimesh.load_scene(
            prepared / "render/touge_grove.glb", process=False
        ).geometry["grove"]
        _require(
            len(trees_mesh.faces) == meta["grove"]["triangles"], "Missing grove faces"
        )
        add(
            "touge_grove",
            "vista",
            preview.local(trees_mesh.vertices, z0),
            trees_mesh.faces,
            trees_mesh.visual.uv * [1, -1] + [0, 1],
            grove_png=grove_png,
        )
    elif visuals:
        _require("touge_grove_triangles" not in visuals, "Missing grove preview")
    objects = stage["objects"]
    instances = {i["id"]: i for i in objects["instances"]}
    _require(len(instances) == len(objects["instances"]), "Duplicate stage object")
    for name, vertices, faces, uv in strips(
        objects, instances, meta, z0, visuals, turf=turf, median=median_layer
    ):
        file = f"render/{name}.dds"
        hashes[file] = preview.sha(prepared / file)
        add(name, MATERIALS[name], vertices, faces, uv)
    scenery = json.loads((survey / "scenery.geojson").read_bytes())
    _require(
        all(f["properties"].get("frame", frame) == frame for f in scenery["features"]),
        "Stale scenery frame",
    )
    trees = preview.tree_points(prepared, scenery, instances, z0)
    _require(len(trees) == meta["trees"]["statuses"]["placed"], "Incorrect tree count")
    trees.extend(meta.get("native_canopy", {}).get("preview", []))
    from integrations import minami_control

    minami = minami_control.summary(stage, build if report else None)
    if minami:
        trees.extend(meta["minami_canopy"]["preview"])
        _require(len(trees) == minami["trees"], "Incorrect Minami preview total")
    boxes = None
    if markers:
        hashes["markers"] = preview.sha(markers)
        boxes = marker_geometry(
            stage,
            json.loads(markers.read_bytes()),
            hashes["stage.json"],
            z0,
            angle,
            visuals,
        )
    elif visuals and "touge_post_width_m" not in visuals:
        boxes = preview.markers(stage, visuals["edge_posts"], z0, angle)
    finish = None
    if visuals and "touge_marker_finish" in visuals:
        from integrations import delineator

        _require(markers and boxes, "Missing procedural marker plan")
        finish = delineator.verify(visuals, True)
        add(
            "touge_delineator",
            "post",
            *delineator.preview(stage, json.loads(markers.read_bytes()), z0),
        )
    elif boxes:
        add(
            "markers",
            "post",
            *boxes,
            uv=preview.marker_preview_uv(boxes[0]),
            color="#eeeeea",
        )
    index = {
        "project": stage["id"],
        "frame": frame,
        "axes": "ENU",
        "origin": origin.tolist(),
        "length": length,
        "surface": "visual" if reduced else "collision",
        "build": {
            "triangles": visuals["triangles_total"],
            "sections": len(visuals["sections"]),
            "trees": len(trees),
            "posts": visuals["edge_posts"],
            "physics": sum(build["baked"]["dr2_triangles_per_material"].values()),
            "visual_bytes": int(visuals["export_bytes"].split("->")[-1]),
        }
        if report
        else None,
        "meshes": meshes,
        "trees": trees,
        "cover": cover_points(stage, z0),
        "hashes": hashes,
        "sources": [
            s
            for s in stage["sources"]["attribution"]
            if "commons.wikimedia.org" not in s
        ],
        "notes": [
            "Use the companion ride for guide and stripe stations.",
            "Browser materials approximate asphalt, paint and grass. Canopies use survey dimensions at prepared tree positions.",
            "Marker boxes are visual proxies." if boxes else "No marker plan shown.",
        ],
    }
    if dash:
        index["south_dashes"] = {
            **south_dashes.summary(dash),
            "paired_edges": paired_edges,
        }
        index["notes"].append(dash["warning"])
        if dash["credit"] not in index["sources"]:
            index["sources"].append(dash["credit"])
    if ink:
        index["inscription"] = {
            **inscription_builder.summary(ink),
            "paired_edges": paired_edges,
        }
        index["notes"].append(ink["warning"])
        if ink["credit"] not in index["sources"]:
            index["sources"].append(ink["credit"])
    if red:
        index["vermilion"] = {
            **vermilion_control.summary(red),
            "paired_edges": paired_edges,
        }
        index["notes"].append(red["warning"])
        if red["credit"] not in index["sources"]:
            index["sources"].append(red["credit"])
    if pigment:
        hashes[white_finish.REGISTER] = pigment["sha256"]
        hashes[white_finish.TILE] = pigment["texture_sha256"]
        index["white_finish"] = pigment
        from integrations import lining_review

        index["lining_review"] = lining_review.export(
            prepared, output, build["placement"], pigment, meshes
        )
        index["notes"].append(
            "The white paint uses the generated base pigment and two-metre plan projection. The browser approximates filtering, lighting and relief."
        )
    if report and "touge_park_control_sha256" in build.get("service_park", {}):
        index["park_control_sha256"] = build["service_park"][
            "touge_park_control_sha256"
        ]
        index["notes"].append(
            "Service grading changes in the private package. This viewer uses the original survey terrain."
        )
    if finish:
        index["marker_finish"] = finish
        index["notes"][2] = (
            "Marker positions and finish are procedural driving aids. The muted insert has no verified reflector colour."
        )
    if paving in hashes and "slip_review" in reviewed:
        access = reviewed["slip_review"]
        index["slip_road"] = {
            "sha256": hashes[paving],
            "triangles": access["new_paving"],
            "area_m2": access["added_m2"],
            "mobile_disagreements": sum(
                len(row["groups"]["disagree"]["faces"]) for row in access["sections"]
            ),
        }
        index["notes"].append(access["warning"])
        if access["credit"] not in index["sources"]:
            index["sources"].append(access["credit"])
    if has_approach:
        raw = (prepared / approach).read_bytes()
        _require(
            hashlib.sha256(raw).hexdigest() == hashes[approach],
            "Approach register changed during preview",
        )
        info = json.loads(raw)
        index["approach_paint"] = {
            "sha256": hashes[approach],
            "triangles": info["triangles"],
            "added_triangles": info["added_triangles"],
            "area_m2": info["area_m2"],
            "marks": len(info["observations"]),
            "provisional": [
                m["id"]
                for m in info["observations"]
                if m["confidence"] == "provisional"
            ],
        }
        if "turn_review" in info:
            from integrations import turn_paint

            index["turn_paint"] = turn_paint.summary(info)
            if info["turn_review"]["credit"] not in index["sources"]:
                index["sources"].append(info["turn_review"]["credit"])
        index["notes"].append(info["warning"])
    if turf is not None:
        index["island_finish"] = {
            k: turf[0][k]
            for k in (
                "sha256",
                "binary_sha256",
                "input_grass",
                "grass",
                "setback",
                "exposed_setback_m2",
                "max_drop_m",
            )
        }
        index["notes"].append(turf[0]["warning"])
    if median is not None:
        index["tapered_median"] = median_review.summary(median)
        index["notes"].append(median["warning"])
        if median["credit"] not in index["sources"]:
            index["sources"].append(median["credit"])
    if extra:
        index["gutter_extension"] = gutter_extension.summary(extra)
        index["notes"].append(extra["warning"])
        if extra["credit"] not in index["sources"]:
            index["sources"].append(extra["credit"])
    if "path_fence" in meta:
        from integrations import path_fence

        verified = (
            path_fence.check_files(prepared, report, markers)
            if report
            else meta["path_fence"]
        )
        index["path_fence"] = fence_summary(verified)
        if verified["inferred_posts"]:
            index["notes"].append(
                "Kojiri path fence includes inferred southern posts and lower rail. "
                "An unsupported interval remains open."
            )
        if verified["ground"]["outside_display_tolerance"]:
            index["notes"].append(
                "Collision terrain at northern fence posts drops below the displayed grass."
            )
    if "utility" in meta:
        from integrations import utility_spans

        verified = (
            utility_spans.check_files(prepared, report, markers)
            if report
            else meta["utility"]
        )
        index["utility_spans"] = utility_summary(verified)
    if has_dashes and report:
        # Publish the evidence with the geometry it produced. Never expose
        # local input paths, point records or private renderer reports.
        raw = (prepared / dashes).read_bytes()
        _require(
            hashlib.sha256(raw).hexdigest() == hashes[dashes],
            "Centre register changed during preview",
        )
        dash_review = json.loads(raw)
        index["center_dashes"] = {
            "windows": [
                {k: w[k] for k in ("limits_m", "caps_m", "flagged_samples", "evidence")}
                for w in dash_review["windows"]
            ],
            "metres": dash_review["dash_length_m"],
            "triangles": dash_review["dash_triangles"],
            "sha256": hashes[dashes],
        }
    if (prepared / "render/touge_sign_finish.json").is_file():
        from integrations import sign_finish

        review = sign_finish.verify(prepared, visuals=visuals)
        _require(
            all(
                hashes["render/" + k] == v["after"] for k, v in sign_finish.PINS.items()
            ),
            "Sign textures changed during preview",
        )
        hashes[sign_finish.FILE] = review["sha256"]
        index["sign_finish"] = review
        index["notes"].append(
            "Kojiri signs use a measured header and estimated enamel colours. No letters or arrows."
        )
        if sign_finish.CREDIT not in index["sources"]:
            index["sources"].append(sign_finish.CREDIT)
    if has_flank:
        raw = (prepared / flank).read_bytes()
        _require(
            hashlib.sha256(raw).hexdigest() == hashes[flank],
            "Flank register changed during preview",
        )
        record = json.loads(raw)
        index["flank_paint"] = {
            k: record[k]
            for k in (
                "trial",
                "guide_m",
                "confidence",
                "warning",
                "samples",
                "flagged_samples",
                "added_triangles",
                "flank_triangles",
                "area_m2",
            )
        }
        index["flank_paint"]["sha256"] = hashes[flank]
        index["notes"].append(
            "The warm centre bands use an estimated colour. " + record["confidence"]
        )
        if record["credit"] not in index["sources"]:
            index["sources"].append(record["credit"])
    if minami:
        index["minami"] = minami
        if report:
            index["build"]["minami_trees"] = minami["count"]
        index["notes"].append(
            "The Minami canopy uses estimated tree shapes and survey-supported positions. "
            "The preview does not simulate wind or distant detail changes."
        )
    if report and "native_cover" in meta:
        index["build"]["ground_cover"] = meta["native_cover"]["instances"]
        index["build"]["infill"] = meta.get("native_canopy", {}).get("instances", 0)
        index["notes"].append(
            "Extra tree crowns and low plants use approximate shapes at the prepared locations."
        )
    if "grove" in meta:
        index["notes"].append(
            "The distant forest uses grouped upper returns. Its shape is an estimate."
        )
    if lining in hashes:
        index["notes"].append(
            "Drainage lining uses a flat preview colour on the checked display triangles."
        )
    if cost is not None:
        _require(
            report
            and cost["stage"] == stage["id"]
            and cost["collision_sha256"] == hashes["collision.glb"]
            and cost["builder"]["merged_triangles"] == index["build"]["triangles"],
            "Unmatched package audit",
        )
        index["build"].update(
            package_bytes=cost["package_bytes"],
            decor_triangles=cost["builder"]["decor_triangles"],
        )
        minami_control.archive(index, cost)
        if grove_png is not None:
            proof = cost["grove_finish"]
            hashes[grove_finish.TILE] = proof["texture_sha256"]
            hashes[grove_finish.REGISTER] = proof["sha256"]
            index["grove_finish"] = proof
            index["notes"].append(
                "Distant canopy colour is an artistic trial. Tree placement and UVs are unchanged."
            )
        grove_finish.archive(index, cost)
    (output / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
        encoding="utf8",
    )
    return index


def publish(prepared, survey, output, markers=None, report=None, cost=None):
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        out = Path(tmp)
        index = export(prepared, survey, out, markers, report, cost)
        output.mkdir(exist_ok=True)
        for file in sorted(out.iterdir(), key=lambda f: f.name == "index.json"):
            file.replace(output / file.name)
    return index


def review_checks(report, *, reference):
    """A historical comparison can exceed budget. Neither side can drop physics."""
    _require(
        re.fullmatch(r"[a-zA-Z0-9_-]+", report["stage"])
        and report["checks"].get("done") is True
        and report["checks"].get("failures") == 0
        and report["baked"].get("dr2_cropped") == 0,
        "Unverified package or cropped ground",
    )
    visual = report["cell"]["visuals"]
    if not reference:
        _require(0 < visual["triangles_total"] <= 3_000_000, "Over visual budget")


def review_plants(base, paths, validation):
    """Link the package to its own snapshot, even after a planting rerun."""
    plan = validation.get("native_cover")
    _require(
        ("plant_plan" in paths) == ("plant_sha256" in paths) == (plan is not None),
        "Expected matching plant plan",
    )
    if plan is None:
        return
    path = base / paths["plant_plan"]
    _require(preview.sha(path) == paths["plant_sha256"], "Changed plant snapshot")
    snapshot = json.loads(path.read_bytes())
    raw = json.dumps(
        snapshot["plan"], sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    _require(
        hashlib.sha256(raw.encode()).hexdigest()
        == snapshot["plan_sha256"]
        == plan["plan_sha256"],
        "Plant plan and stage disagree",
    )


def review_flanks(prepared, paths, visuals):
    """Bind an archived trial to its own register, independent of the dry job."""
    file = prepared / "render/touge_flank.json"
    _require(
        ("flank_trial" in paths)
        == ("flank_sha256" in paths)
        == ("touge_flank" in visuals)
        == file.is_file(),
        "Expected matching flank selection",
    )
    if file.is_file():
        info = json.loads(file.read_bytes())
        _require(
            paths["flank_trial"] == info["trial"]
            and paths["flank_trial"] in ("core", "extended")
            and paths["flank_sha256"]
            == preview.sha(file)
            == visuals["touge_flank"]["sha256"],
            "Changed flank trial or register",
        )


def review_island_finish(prepared, paths, visuals):
    from integrations import island_finish

    active = (prepared / "render" / island_finish.MANIFEST).is_file()
    _require(
        paths.get("island_finish", False) is active
        and active
        == ("island_finish_sha256" in paths)
        == (prepared / "render" / island_finish.TIN).is_file()
        == (island_finish.LAYER in visuals),
        "Wrong island finish selection",
    )
    if active:
        info = island_finish.registration(prepared, visuals)
        _require(
            info["sha256"] == paths["island_finish_sha256"], "Different island finish"
        )
        return info
    return None


def review_approach(prepared, paths, visuals):
    """Require matching package, surface and metadata even for an opt-out."""
    file = prepared / "render/touge_approach_paint.json"
    surface = prepared / "render/touge_approach_surface.glb"
    _require(
        paths.get("approach_paint", False) is file.is_file()
        and file.is_file()
        == surface.is_file()
        == ("approach_sha256" in paths)
        == ("touge_approach_paint" in visuals),
        "Expected matching approach paint selection",
    )
    if file.is_file():
        row = visuals["touge_approach_paint"]
        _require(
            paths["approach_sha256"] == preview.sha(file) == row["sha256"]
            and preview.sha(surface) == row["surface_sha256"],
            "Changed approach paint register or surface",
        )
    from integrations import turn_paint

    pavement = prepared / "render/touge_apron.json"
    turn_paint.review(
        paths,
        json.loads(file.read_bytes()) if file.is_file() else {},
        json.loads(pavement.read_bytes()) if pavement.is_file() else {},
    )


def fence_summary(info):
    mode = info["mode"]
    _require(
        info["enabled"] is True
        and info["collision"] is False
        and re.fullmatch("[0-9a-f]{64}", info["strip_sha256"])
        and mode in ("measured", "survey")
        and type(info["measured_posts"]) is int
        and info["measured_posts"] > 0
        and type(info["inferred_posts"]) is int
        and info["inferred_posts"] >= 0
        and (info["inferred_posts"] > 0) == (mode == "survey")
        and type(info["triangles"]["cable"]) is int
        and info["triangles"]["cable"] > 0,
        "Invalid path fence inventory",
    )
    return {
        "mode": mode,
        "sha256": info["strip_sha256"],
        "measured_posts": info["measured_posts"],
        "inferred_posts": info["inferred_posts"],
        "triangles": info["triangles"]["cable"],
    }


def review_fence(paths, meta):
    if "path_fence" in paths or "path_fence_sha256" in paths or "path_fence" in meta:
        _require(
            "path_fence" in meta
            and paths.get("path_fence") == meta["path_fence"]["mode"]
            and paths.get("path_fence_sha256")
            == fence_summary(meta["path_fence"])["sha256"],
            "Different path fence selection",
        )


def utility_summary(info):
    """Archive placement provenance and counts only, without private paths."""
    _require(
        info["enabled"] is True
        and info["collision"] is False
        and re.fullmatch("[0-9a-f]{64}", info["strip_sha256"]),
        "Invalid utility span inventory",
    )
    result = {
        "sha256": info["strip_sha256"],
        "poles": len(info["roots"]),
        "wires": info["drawn_wires"],
        "triangles": sum(info["triangles"].values()),
    }
    if "camera" in info:
        result["camera_sha256"] = info["camera"]["plan_sha256"]
        if "camera_review" in info:
            check = info["camera_review"]
            result["replay_rays"] = check["rays"]
            result["replay_margin_m"] = check["min_pole_margin_m"]
            result["existing_obstructions"] = check["existing_obstructions"]
    return result


def review_utility(paths, meta):
    camera = meta.get("utility", {}).get("camera")
    if camera or "utility_camera_sha256" in paths:
        _require(
            camera
            and paths.get("utility_camera_sha256") == camera["plan_sha256"]
            and paths.get("utility_camera_control_sha256") == camera["control_sha256"],
            "Different utility camera plan",
        )
    requested = "utility_spans" in paths or "utility_sha256" in paths
    if requested or "utility" in meta:
        _require(
            paths.get("utility_spans") is True
            and "utility" in meta
            and paths.get("utility_sha256")
            == utility_summary(meta["utility"])["sha256"],
            "Different utility span selection",
        )


def review(manifest, *, reference=False):
    """Rebuild the matched web view from a private, verified package manifest."""
    from integrations import drive_clearance, sign_finish, visual_cost

    paths = json.loads(manifest.read_bytes())
    prepared = manifest.parent / paths["prepared"]
    report = manifest.parent / paths["report"]
    markers = manifest.parent / paths["markers"] if paths.get("markers") else None
    data = json.loads(report.read_bytes())
    review_checks(data, reference=reference)
    review_flanks(prepared, paths, data["cell"]["visuals"])
    review_island_finish(prepared, paths, data["cell"]["visuals"])
    review_approach(prepared, paths, data["cell"]["visuals"])
    from integrations import median_review

    median_review.registration(prepared, data["cell"]["visuals"], paths)
    from integrations import gutter_extension

    gutter_extension.registration(prepared, data["cell"]["visuals"], paths)
    sign_finish.check_manifest(prepared, paths, data["cell"]["visuals"])
    from integrations import delineator

    delineator.manifest(paths, data["cell"]["visuals"])
    meta = json.loads((prepared / "stage.json").read_bytes())["validation"]
    review_fence(paths, meta)
    review_utility(paths, meta)
    from integrations import park_control

    park_control.review(manifest, paths, data)
    review_plants(manifest.parent, paths, meta)
    _require(
        ("touge_post_width_m" in data["cell"]["visuals"]) == bool(markers),
        "Expected matching marker plan",
    )
    project = data["stage"]
    root = Path(__file__).resolve().parents[1]
    survey = root / "data/processed" / project
    folder = root / "site/generated/projects" / project
    ride = json.loads((folder / "ride/index.json").read_bytes())
    cost = visual_cost.audit(manifest)
    clearances = drive_clearance.check(prepared, ride, data)
    for key, result in (("cost", cost), ("clearance", clearances)):
        manifest.with_suffix(f".{key}.json").write_text(
            json.dumps(result, indent=2, allow_nan=False), encoding="utf8"
        )
    return publish(
        prepared,
        survey,
        folder / ("reference" if reference else "stage"),
        markers,
        report,
        cost,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path, nargs="?")
    parser.add_argument("survey", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--markers", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--reference", action="store_true")
    args = parser.parse_args()
    if args.manifest:
        if any([args.prepared, args.survey, args.output, args.markers, args.report]):
            parser.error("Use --manifest alone or with --reference")
        index = review(args.manifest, reference=args.reference)
    else:
        if not all([args.prepared, args.survey, args.output]) or args.reference:
            parser.error(
                "Supply a package manifest or prepared, survey and output folders"
            )
        index = publish(
            args.prepared, args.survey, args.output, args.markers, args.report
        )
    print(
        index["frame"],
        index["surface"],
        len(index["meshes"]),
        "meshes,",
        len(index["trees"]),
        "trees",
    )
