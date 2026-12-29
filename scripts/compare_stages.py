"""Compare two completed private Touge package manifests without building or installing."""

import argparse
import hashlib
import json
import math
import re
import struct
import sys
from pathlib import Path

import numpy as np

from touge import acr, paint_ir, terrain_ir
from touge.acr import _require
from touge.project import sha

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from integrations import render_builder, sign_finish, skyline_preview, visual_cost
    from scripts import check_delineators
finally:
    sys.path.pop(0)


def _read(path):
    return json.loads(path.read_bytes())


def _hash(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def _local(parent, value):
    _require(
        isinstance(value, str) and not value.startswith(("//", "\\\\")),
        "Expected local input",
    )
    return (parent / value).resolve(strict=True)


def _physics(folder, stage, report):
    """Validate the actual collision vertices, triangle split and builder totals."""
    _, doc, raw = terrain_ir._read(folder)
    meta = stage["validation"]
    codes = (acr.CODE, terrain_ir.GRASS, paint_ir.PAINT)
    layers = [terrain_ir._arrays(doc, raw, i, name) for i, name in enumerate(codes)]
    counts = {k: len(data[1]) for k, data in zip(codes, layers, strict=True)}
    baked = report["baked"]
    _require(
        len(doc["meshes"][0]["primitives"]) == len(stage["surfaces"]) == len(codes)
        and counts
        == {s["code"]: s["triangles"] for s in stage["surfaces"]}
        == baked["dr2_triangles_per_material"]
        and sum(counts.values())
        == stage["collision"]["triangles"]
        == baked["dr2_triangles"],
        "Physical material or triangle mismatch",
    )
    road, ground, paint = [v for v, _ in layers]
    size = (meta["gate_rows"][-1] + 1) * meta["columns"]
    _require(
        0 < size <= len(road)
        and np.array_equal(road, paint)
        and np.array_equal(stage["centreline"], [g["crossing"] for g in stage["gates"]])
        and acr._position_digest(road[:size]) == meta["position_sha256"]
        and acr._position_digest(road) == meta["paint"]["position_sha256"]
        and acr._position_digest(ground) == meta["terrain"]["position_sha256"],
        "Stale driving mesh or gates",
    )
    return {
        "survey_grid": meta["position_sha256"],
        "road_vertices": meta["paint"]["position_sha256"],
        "terrain_vertices": meta["terrain"]["position_sha256"],
        "road_indices": hashlib.sha256(layers[0][1]).hexdigest(),
        "paint_indices": hashlib.sha256(layers[2][1]).hexdigest(),
        "physical_materials": _hash([stage["surfaces"], stage.get("surface_segments")]),
        "route": _hash(
            [
                stage.get(k)
                for k in (
                    "direction",
                    "coordinates",
                    "centreline",
                    "gates",
                    "road_line",
                    "triggers",
                    "respawn",
                )
            ]
        ),
    }


def _render(folder, stage, v, hashes):
    """Check the chain from collision to the final displayed layer, without live route files."""
    base = hashes["collision.glb"]
    final = base
    stage_hash = hashes["stage.json"]
    meta = stage["validation"]
    render = folder / "render"
    values, masks, counts = {}, {}, {}
    active = dict.fromkeys(
        ("terrain_guard", "apron_edges", "apron_review", "branch_apron", "slip_road"),
        False,
    )
    if "touge_surface_sha256" in v:
        grid = render_builder.surface_info(folder)
        final = grid["visual_sha256"]
        _require(
            final == v["touge_surface_sha256"]
            and grid["source_triangles"] == stage["collision"]["triangles"],
            "Wrong compact render",
        )
        values["compact_surface"] = final
        counts["display_rows"] = grid["road"]["retained_rows"]
        active["terrain_guard"] = bool(grid["terrain"].get("guard"))
    active["compact"] = final != base
    for layer in ("apron", "gutter", "fork_paint", "center_dashes", "approach_paint"):
        name = "touge_" + layer
        path = render / (name + ".json")
        active[{"apron": "aprons", "gutter": "gutters"}.get(layer, layer)] = (
            path.exists()
        )
        if not path.exists():
            _require(
                name not in v and name + "_sha256" not in v, "Missing display register"
            )
            continue
        info = _read(path)
        key = "render/" + path.name
        digest = hashes[key]
        n = info["triangles"]
        _require(
            info["stage"] == stage["id"]
            and info["stage_sha256"] == stage_hash
            and info["collision_sha256"] == base
            and info["collision_changed"] is False
            and n == len(info["faces"]) > 0
            and len(set(info["faces"])) == n,
            "Unregistered layer or changed collision",
        )
        masks[layer] = info["faces"]
        counts[layer + "_faces"] = n
        if layer == "approach_paint":
            from integrations import approach_paint

            _require(
                active["compact"]
                and active["branch_apron"]
                and active["gutters"]
                and info["input_sha256"] == final
                and info["surface_sha256"] == hashes["render/" + approach_paint.SURFACE]
                and info["open_interior_edges"] == info["max_shared_gap_m"] == 0,
                "Stale approach surface",
            )
            approach_paint._balance(
                {**info, "sha256": digest}, v, grid["paint_triangles"]
            )
            if "turn_review" in info:
                from integrations import turn_paint

                turns = turn_paint.summary(info)
                active["turn_paint"] = True
                counts["turn_paint_faces"] = turns["triangles"]
            final = info["surface_sha256"]
        elif layer in ("apron", "gutter"):
            if layer == "apron":
                _require(
                    info["surface_sha256"] == final
                    and all(
                        hashes["render/" + name + ext] == info["outputs"][ext]
                        for ext in (".dds", ".glb", ".geojson")
                    ),
                    "Stale apron",
                )
                active.update(
                    apron_edges="edge_alignment" in info,
                    apron_review="material_review" in info,
                    branch_apron="branch_review" in info,
                    slip_road="slip_review" in info,
                )
                if active["slip_road"]:
                    from integrations import slip_road

                    receipt = slip_road.verify(folder)
                    counts["access_paving_faces"] = receipt["new_paving"]
                refined = info["refined_sha256"]
                seams = info["refinement"]
            else:
                _require(
                    info["input_sha256"] == final
                    and info["apron_sha256"] == hashes["render/touge_apron.json"]
                    and info["marker_sha256"] == hashes["markers"],
                    "Stale gutter",
                )
                refined, seams = info["surface_sha256"], info
            final = hashes["render/" + name + "_surface.glb"]
            _require(
                refined == final == v[name + "_surface_sha256"]
                and v[name + "_sha256"] == digest
                and v[name + "_triangles"] == n
                and seams["open_interior_edges"] == seams["max_shared_gap_m"] == 0,
                "Unverified paving surface",
            )
        else:
            _require(
                info["surface_sha256"] == final and info["open_interior_edges"] == 0,
                "Stale paint",
            )
            if layer == "center_dashes":
                _require(
                    info.get("fork_sha256")
                    == hashes.get("render/touge_fork_paint.json"),
                    "Wrong fork mask",
                )
            # The combined mask incorporates the earlier fork decisions.
            if layer != "fork_paint" or "touge_center_dashes" not in v:
                record = v[name]
                _require(
                    record["sha256"] == digest
                    and record["triangles"] == n
                    and record["collision_changed"] is False,
                    "Wrong paint mask",
                )
    active["grove"] = "touge_grove_glb_sha256" in v
    if active["grove"]:
        _require(
            hashes["render/touge_grove.glb"]
            == v["touge_grove_glb_sha256"]
            == meta["grove"]["glb_sha256"]
            and v["touge_grove_stage_sha256"] == stage_hash
            and meta["grove"]["triangles"] == v["touge_grove_triangles"],
            "Stale forest",
        )
    _require(
        hashes["render/vista.glb"] == meta["horizon"]["vista_sha256"],
        "Stale vista geometry",
    )
    values.update(
        display_surface=final,
        display_masks=_hash(masks),
        vista=hashes["render/vista.glb"],
        forest=hashes.get("render/touge_grove.glb"),
        object_mesh=hashes.get("render/objects.glb"),
    )
    return values, counts, active


def _recipe(run, report, meta, active):
    """Allow only known options and values. Older omissions use actual layer presence."""
    h = meta["horizon"]
    active.update(
        fixtures=meta.get("fixtures", {}).get("enabled", False),
        island=meta.get("island", {}).get("enabled", False),
        slim_markers="markers" in run,
        foothills=bool(h.get("foothills")),
        canopy_shade=bool(h.get("canopy_shade")),
        planting="plant_plan" in run,
        coping="coping" in meta.get("roadside", {}),
        chords="chords" in meta.get("roadside", {}),
        utility_spans="utility" in meta,
    )
    values = {}
    from integrations import minami_control

    if minami_control.selected(run, "minami_canopy" in meta):
        values["minami_stand"] = True
    if "gutter_extension" in run or "gutter_extension_sha256" in run:
        _require(
            run.get("gutter_extension") in ("section", "both")
            and active.get("tapered_median") is True
            and re.fullmatch("[0-9a-f]{64}", run.get("gutter_extension_sha256", "")),
            "Unknown gutter extension or missing tapered median",
        )
        values["gutter_extension"] = run["gutter_extension"]
    if "park_control" in run:
        values["park_trial"] = True
    if (
        "marker_finish" in run
        or "marker_finish_sha256" in run
        or "touge_marker_finish" in report.get("cell", {}).get("visuals", {})
    ):
        from integrations import delineator

        values["marker_finish"] = bool(
            delineator.manifest(run, report["cell"]["visuals"])
        )
    for key, value in active.items():
        _require(
            type(value) is bool and run.get(key, value) is value,
            "Recipe conflicts with prepared layers",
        )
        values[key] = value
    if "path_fence" in run or "path_fence_sha256" in run or "path_fence" in meta:
        choice = run.get("path_fence")
        review = meta.get("path_fence", {})
        _require(
            choice in ("measured", "survey")
            and choice == review.get("mode")
            and review.get("collision") is False
            and review.get("strip_sha256") == run.get("path_fence_sha256")
            and re.fullmatch("[0-9a-f]{64}", review.get("strip_sha256", "")),
            "Path fence differs from prepared layers",
        )
        values["path_fence"] = choice
    if "grove_detail" in run:
        _require(type(run["grove_detail"]) is bool, "Invalid texture detail")
        values["grove_detail"] = run["grove_detail"]
    strength = run.get("leaf_strength")
    _require(
        strength is None
        or (strength in ("0.73", "0.93") and run.get("grove_detail") is True),
        "Unknown foliage strength",
    )
    values["leaf_strength"] = strength
    values["flank_trial"] = run.get("flank_trial")
    for key, choices, actual in (
        (
            "walls",
            ("source", "lean", "balanced", "weathered", "compact"),
            meta.get("roadside", {}).get("wall_profile"),
        ),
        ("ridge", ("source", "lean", "balanced"), h.get("ridge_profile")),
        (
            "relief",
            ("off", "lean", "balanced", "refined"),
            (h.get("relief") or {}).get("profile"),
        ),
    ):
        value = run.get(key, actual)
        _require(
            value in (*choices, None) and (actual is None or value == actual),
            "Unknown material profile",
        )
        values[key] = value
    margin = report["options"].get("bounds_margin_m")
    _require(run.get("margin_m", margin) == margin, "Wrong world margin")
    values.update(margin_m=margin, maximum_m=run.get("maximum_m"))
    _require(
        all(n is None or type(n) is int for n in (margin, values["maximum_m"])),
        "Invalid distance options",
    )
    upstream = run.get("upstream")
    _require(
        upstream is None or re.fullmatch("[a-f0-9]{40}", upstream),
        "Invalid upstream revision",
    )
    return {**values, "upstream": upstream}


def _archive(stage, hashes, cost):
    """Match report content, never build timestamps or last modified times."""
    folder = ROOT / "site/generated/projects" / stage / "history"
    for file in sorted(folder.glob("b*/index.json")):
        data = _read(file)
        records = data["hashes"]
        if records.get("report") != hashes["report"]:
            continue
        number = data["archive"]
        _require(
            data["project"] == stage
            and type(number) is int
            and file.parent.name == f"b{number}"
            and data["build"]["package_bytes"] == cost["package_bytes"]
            and data["build"]["triangles"] == cost["builder"]["merged_triangles"]
            and all(records[k] == hashes[k] for k in ("collision.glb", "stage.json"))
            and all(
                records[k] == hashes.get(k)
                for k in records
                if k.startswith("render/") or k == "markers"
            ),
            "Archive differs from package",
        )
        from integrations import minami_control

        minami_control.archive(data, cost)
        from integrations import grove_finish

        grove_finish.archive(data, cost)
        sources = {}
        for key in ("mesh", "road"):
            value = records.get(key + ".npz")
            if value is not None:
                _require(
                    re.fullmatch("[0-9a-f]{64}", value),
                    "Invalid archived survey digest",
                )
                sources["source_" + key] = value
        return number, sources
    return None, {}


def _textures(cost):
    known = set(skyline_preview.MATERIALS) | {
        "touge_vista",
        "touge_apron",
        "touge_gutter",
        "touge_flank",
        "touge_white",
        "touge_vermilion",
        "touge_grove",
    }
    result = {}
    for key, layer in cost["textures"].items():
        name = Path(key).stem
        if key == "render/touge_grove_finish.dds" and "grove_finish" in cost:
            name = "touge_grove"
        label = (
            name.removeprefix("touge_") if name in known else "other_" + _hash(key)[:12]
        )
        _require(
            label not in result
            and layer["packed_match"] is True
            and re.fullmatch("[0-9a-f]{64}", layer["sha256"]),
            "Unexpected DDS entry",
        )
        result[label] = {
            k: layer[k] for k in ("sha256", "width", "mips", "payload_bytes")
        }
    return result


def inspect(manifest):
    manifest = _local(Path.cwd(), str(manifest))
    run = _read(manifest)
    root = manifest.parent
    files = {
        k: _local(root, run[k])
        for k in (
            "prepared",
            "report",
            "source",
            "markers",
            "plant_plan",
            "minami_stand",
        )
        if k in run
    }
    folder, dist = files["prepared"], files["source"]
    report = _read(files["report"])
    stage = _read(folder / "stage.json")
    options = report["options"]
    skyline_preview.review_checks(report, reference=True)
    _require(
        stage["id"] == report["stage"]
        and re.fullmatch("[A-Za-z][A-Za-z0-9]*", run["id"])
        and options["package_root"].split("/")[-1] == run["id"]
        and files["report"].parent == dist.parent
        and options.get("additive") is True
        and not report["checks"].get("fail"),
        "Inconsistent package, stage or report",
    )
    meta = stage["validation"]
    skyline_preview.review_plants(root, run, meta)
    # Re-read the packed BC1 chains and package digest. Never trust cached costs alone.
    cost = visual_cost.audit(manifest)
    receipt = manifest.with_suffix(".cost.json")
    _require(not receipt.exists() or _read(receipt) == cost, "Cost receipt mismatch")
    hashes = {
        name: sha(folder / name)
        for name in cost["prepared_files"]
        if name != "collision.glb" and name.endswith((".glb", ".json", ".geojson"))
    }
    hashes.update({name: info["sha256"] for name, info in cost["textures"].items()})
    if "grove_finish" in cost:
        from integrations import grove_finish

        hashes[grove_finish.SOURCE] = cost["grove_finish"]["source_sha256"]
        hashes[grove_finish.REGISTER] = cost["grove_finish"]["sha256"]
    hashes["report"] = sha(files["report"])
    hashes["collision.glb"] = cost["collision_sha256"]
    cell = report["cell"]
    v = cell["visuals"]
    skyline_preview.review_flanks(folder, run, v)
    skyline_preview.review_approach(folder, run, v)
    island_review = skyline_preview.review_island_finish(folder, run, v)
    if island_review:
        hashes["render/touge_island_finish.bin"] = island_review["binary_sha256"]
    skyline_preview.review_utility(run, meta)
    from integrations import park_control

    park_control.review(manifest, run, report)
    finish = sign_finish.check_manifest(folder, run, v)
    if finish:
        _require(
            hashes.get(sign_finish.FILE) == finish["sha256"]
            and all(
                hashes.get("render/" + k) == p["after"]
                for k, p in sign_finish.PINS.items()
            ),
            "Sign finish differs from package cost review",
        )
    if "touge_flank" in v:
        from integrations import flank_builder

        flank = flank_builder.verify(folder, report)
        hashes["render/touge_flank.bin"] = sha(folder / "render/touge_flank.bin")
    _require(
        ("markers" in files) == ("touge_post_width_m" in v),
        "Missing marker registration",
    )
    markers = None
    if "markers" in files:
        markers = _read(files["markers"])
        hashes["markers"] = sha(files["markers"])
        _require(markers.pop("stage_sha256") == hashes["stage.json"], "Stale markers")
        check_delineators._boxes(
            stage, markers, v, check_delineators._placement(report["placement"])
        )
    if "touge_south_dashes" in v:
        from integrations import south_dashes

        south_dashes.verify(folder, report)
        dash = south_dashes.review(folder, v)
    if "touge_inscription" in v:
        from integrations import inscription_builder

        ink = inscription_builder.verify(folder, report)
        hashes[inscription_builder.BINARY] = ink["binary_sha256"]
    if "touge_vermilion" in v:
        from integrations import vermilion, vermilion_control

        red = vermilion_control.review(folder, v)
        vermilion.verify(folder, report)
        hashes[vermilion_control.BINARY] = red["binary_sha256"]
    number, sources = _archive(stage["id"], hashes, cost)
    physics = _physics(folder, stage, report)
    geometry, masks, active = _render(folder, stage, v, hashes)
    if "minami" in cost:
        stand = cost["minami"]["group"]
        geometry["minami_stand"] = stand["instances_sha256"]
        masks["minami_trees"] = stand["count"]
        masks["minami_lod0_triangles"] = stand["lod0_triangles"]
    from integrations import median_review

    median = median_review.registration(folder, v, run)
    from integrations import gutter_extension

    extra = gutter_extension.registration(folder, v, run)
    if median is not None:
        from integrations import plaza, tapered_median

        verified = tapered_median.verify(folder, report)
        _require(verified["sha256"] == median["sha256"], "Wrong median register")
        plaza.verify_plazas(stage, report, median=median)
        active["tapered_median"] = True
        geometry["tapered_surface"] = median["surface_sha256"]
        geometry["tapered_median"] = _hash(
            [median[k] for k in ("omitted_templates", "concrete_faces", "paving_faces")]
        )
        masks["median_concrete"] = median["concrete_triangles"]
        masks["median_paving"] = median["paving_triangles"]
    if extra:
        replayed = gutter_extension.verify(folder, report)
        _require(
            median is not None and replayed["sha256"] == extra["sha256"],
            "Wrong terminal gutter register",
        )
        geometry["gutter_extension_surface"] = extra["surface_sha256"]
        geometry["gutter_extension"] = _hash(extra["faces"])
        masks["gutter_extension_faces"] = extra["extra_gutter"]
        masks["gutter_extension_added"] = extra["added_triangles"]
    if island_review:
        active["island_finish"] = True
        geometry["island_turf"] = island_review["binary_sha256"]
        geometry["island_setback"] = _hash(island_review["faces"])
        masks["island_setback"] = island_review["setback"]
    if finish:
        active["sign_finish"] = True
    if "touge_flank" in v:
        geometry["flank_geometry"] = hashes["render/touge_flank.bin"]
        masks["flank_faces"] = flank["triangles"]
    if "touge_south_dashes" in v:
        active["south_dashes"] = True
        geometry["south_dashes_geometry"] = _hash(
            [dash["previous_sha256"], dash["source_faces"], dash["faces"]]
        )
        masks["south_dashes_faces"] = dash["triangles"]
        masks["south_dashes_added"] = dash["added_triangles"]
    if "touge_inscription" in v:
        active["inscription"] = True
        geometry["inscription_geometry"] = ink["binary_sha256"]
        masks["inscription_faces"] = ink["triangles"]
        masks["inscription_added"] = ink["added_triangles"]
    if "touge_vermilion" in v:
        active["vermilion"] = True
        geometry["vermilion_geometry"] = red["binary_sha256"]
        masks["vermilion_faces"] = red["triangles"]
        masks["vermilion_added"] = red["added_triangles"]
    if "touge_white" in v:
        active["white_finish"] = True
    if "grove_finish" in cost:
        active["grove_finish"] = True
    recipe = _recipe(run, report, meta, active)
    instances = stage["objects"]["instances"]
    notes = report["tables"]["pacenotes"]
    payload = stage["pacenotes"]["tokens"]
    _require(
        len(instances) == v["objects"]["instances"]
        and len(payload) == notes["dr2_tokens"]
        and len(v["sections"]) == len(v["materials"])
        and 0 < v["triangles_total"],
        "Incorrect placement, notes or render totals",
    )
    # Only stable semantic fields belong in the equality tests. The report also
    # contains machine-specific paths and regenerated stage bindings.
    controls = {
        **physics,
        "collision": hashes["collision.glb"],
        **geometry,
        "world_placement": _hash(
            [report["placement"], report.get("service_park", {}).get("placement")]
        ),
        "objects": _hash(instances),
        "templates": _hash(stage["objects"]["templates"]),
        "references": _hash(v["objects"]["by_reference"].get("component_list")),
        "markers": _hash(markers),
        "marker_shape": _hash(v.get("touge_marker_finish")),
        "cameras": _hash(cell.get("replay_cameras")),
        "respawn": _hash(cell.get("respawn")),
        "pace_notes": _hash(stage["pacenotes"]),
        "pace_rows": _hash(
            [
                notes.get(k)
                for k in (
                    "rows_preview",
                    "corner_placement",
                    "distance_calls",
                    "rows",
                    "dr2_tokens_mapped",
                )
            ]
        ),
        "timing": _hash([stage["timing"], stage["length_m"], notes.get("spline_m")]),
        "builder_geometry": _hash(
            [v.get(k) for k in ("road", "terrain", "triangles_total", "edge_posts")]
        ),
    }
    material = {
        "slots": _hash([v["materials"], v["sections"]]),
        "uv_and_color": _hash([v.get("textured"), v.get("uv_wrap")]),
        "terrain_sections": _hash(v.get("native_ground", {}).get("sections")),
        "render_options": _hash(
            [
                options.get(k)
                for k in (
                    "visuals_style",
                    "visuals_terrain_uv",
                    "visuals_textured",
                    "visuals_vegetation",
                )
            ]
        ),
    }
    totals = cost["builder"]
    textures = _textures(cost)
    if markers is not None and v["edge_posts"]:
        from integrations import marker_cost

        textures["embedded_posts"] = marker_cost.measure(
            dist, run["id"], finished=bool(run.get("marker_finish"))
        )
    metrics = {
        "package_bytes": cost["package_bytes"],
        "prepared_bytes": cost["prepared_bytes"],
        "merged_triangles": totals["merged_triangles"],
        "collision_triangles": stage["collision"]["triangles"],
        "gate_count": len(stage["gates"]),
        "distance_m": stage["total_distance_m"],
        "timed_m": stage["length_m"],
        "timing_gates": len(stage["timing"]),
        "pace_tokens": len(payload),
        "pace_rows": notes["rows"],
        "corners": notes["corner_tokens"],
        "unmapped_tokens": len(payload) - notes["dr2_tokens_mapped"],
        "objects": len(instances),
        "posts": v["edge_posts"],
        "textures": len(textures),
        "texture_payload_bytes": sum(t["payload_bytes"] for t in textures.values()),
        **{
            k: totals[k]
            for k in (
                "vista_triangles",
                "decor_triangles",
                "reference_instances",
                "material_slots",
                "unique_materials",
                "visual_export_bytes",
                "baked_export_bytes",
            )
        },
        **masks,
    }
    _require(
        all(
            type(n) in (int, float) and math.isfinite(n) and n >= 0
            for n in metrics.values()
        ),
        "Invalid build totals",
    )
    package = {}
    for name in cost["package_files"]:
        is_stage = name.startswith("zz_touge_s_")
        ext = Path(name).suffix
        package[("stage" if is_stage else "registry") + ext] = (
            cost["stage_ucas_sha256"]
            if is_stage and ext == ".ucas"
            else sha(dist / name)
        )
    return {
        "archive": number,
        **({"grove_finish": cost["grove_finish"]} if "grove_finish" in cost else {}),
        "cost_receipt": receipt.is_file(),
        "recipe": recipe,
        "metrics": metrics,
        "controls": controls,
        "material": material,
        "textures": textures,
        "files": package,
        "registration": {
            "stage_ir": hashes["stage.json"],
            "report": hashes["report"],
            **sources,
        },
    }


def _pairs(a, b, changed_only=False):
    return {
        k: [a.get(k), b.get(k)]
        for k in sorted(a.keys() | b.keys())
        if not changed_only or a.get(k) != b.get(k)
    }


def compare(before, after, *, max_triangles=3_000_000, max_mib=None):
    a, b = inspect(before), inspect(after)
    controls = _pairs(a["controls"], b["controls"])
    unexpected = [k for k, (first, second) in controls.items() if first != second]
    registration = _pairs(a["registration"], b["registration"])
    for key in ("source_mesh", "source_road"):
        pair = registration.get(key)
        if pair and all(pair) and pair[0] != pair[1]:
            unexpected.append(key)
    metrics = _pairs(a["metrics"], b["metrics"])
    limits = {"merged_triangles": max_triangles}
    if max_mib is not None:
        limits["package_bytes"] = int(max_mib * (1 << 20))
    _require(all(type(n) is int and n > 0 for n in limits.values()), "Invalid budget")
    return {
        "schema": "touge/compare-stages/1",
        **({"grove_finish": b["grove_finish"]} if "grove_finish" in b else {}),
        "archive": [a["archive"], b["archive"]],
        "cost_receipt": [a["cost_receipt"], b["cost_receipt"]],
        "material_only_compatible": not unexpected,
        "unexpected_for_material_only": unexpected,
        "budget_remaining": {
            k: [limit - value for value in metrics[k]] for k, limit in limits.items()
        },
        "metrics": metrics,
        "recipe": _pairs(a["recipe"], b["recipe"]),
        "texture_changes": _pairs(a["textures"], b["textures"], True),
        "material_changes": _pairs(a["material"], b["material"], True),
        "controls": controls,
        "containers": _pairs(a["files"], b["files"]),
        "registration": registration,
    }


def _gutter_totals(v):
    """Extract final triangle totals independently for the native ground and edge bands."""
    match = re.fullmatch(
        r"(\d+) vertices, (\d+) triangles in (\d+) sections", v["terrain"]
    )
    _require(match is not None, "Unknown native terrain counts")
    rows = v["native_ground"]["sections"]
    strips = v["road_edges"]["strips"]
    _require(
        rows
        and strips
        and all(
            type(r["triangles"]) is int and r["triangles"] > 0 for r in rows + strips
        ),
        "Missing native surface totals",
    )
    return (
        int(match[2]),
        sum(r["triangles"] for r in rows),
        sum(r["triangles"] for r in strips),
        v["triangles_total"],
    )


def _gutter_delta(a, b, added, extra):
    """Only the residual grass enters native re-cutting. The lining keeps one section."""
    t0, n0, e0, f0 = _gutter_totals(a)
    t1, n1, e1, f1 = _gutter_totals(b)
    fixed = (
        "road",
        "materials",
        "sections",
        "service_park_pad",
        "touge_gutter_sha256",
        "touge_gutter_triangles",
        "touge_approach_paint",
        "touge_tapered_median",
    )

    def edge(v):
        d = v["road_edges"]
        return {
            **d,
            "strips": [
                {k: x for k, x in row.items() if k not in ("triangles", "vertices")}
                for row in d["strips"]
            ],
        }

    _require(
        all(a[k] == b[k] for k in fixed)
        and edge(a) == edge(b)
        and 0 < extra < added <= 400
        and t1 - t0 == n1 - n0 + extra
        and f1 - f0 == (t1 - t0) + (e1 - e0)
        and abs(t1 - t0) + abs(e1 - e0) <= 4 * added,
        "Changed road or unaccounted terrain and verge totals",
    )


def check_gutter_extension(data, before, after):
    """Optional direct comparison of the unplanted, pre-flank controls."""
    from integrations import gutter_extension as extra

    metrics = data["metrics"]
    variants = data["recipe"]
    changed = {k for k, (a, b) in metrics.items() if a != b}
    _require(
        set(data["unexpected_for_material_only"])
        == {"builder_geometry", "gutter_extension", "gutter_extension_surface"}
        and data["registration"]["stage_ir"][0] == data["registration"]["stage_ir"][1]
        and {k for k, (a, b) in variants.items() if a != b} == {"gutter_extension"}
        and variants["gutter_extension"][0] is None
        and variants["gutter_extension"][1] in ("section", "both")
        and all(
            not any(variants.get(k, []))
            for k in (
                "planting",
                "flank_trial",
                "white_finish",
                "south_dashes",
                "vermilion",
                "inscription",
            )
        )
        and not data["texture_changes"]
        and set(data["material_changes"]) <= {"uv_and_color", "terrain_sections"}
        and changed
        <= {
            "merged_triangles",
            "package_bytes",
            "prepared_bytes",
            "visual_export_bytes",
            "gutter_extension_added",
            "gutter_extension_faces",
        },
        "Unexpected difference in dry terminal gutter trial",
    )
    logs = []
    for i, manifest in enumerate((before, after)):
        path = _local(manifest.parent, _read(manifest)["report"])
        _require(
            sha(path) == data["registration"]["report"][i], "Gutter report changed"
        )
        logs.append(_read(path)["cell"]["visuals"])
    receipt = logs[1][extra.LAYER]
    _require(
        extra.LAYER not in logs[0]
        and receipt["checked_after_wrap"] is True
        and receipt["mode"] == variants["gutter_extension"][1]
        and metrics["gutter_extension_added"] == [None, receipt["added_triangles"]]
        and metrics["gutter_extension_faces"] == [None, receipt["extra_gutter"]],
        "Unexpected extra gutter counts",
    )
    _gutter_delta(*logs, receipt["added_triangles"], receipt["extra_gutter"])


def check_vermilion(data, before, after):
    check_cuts(data, before, after, red=True, ink=False)


def check_cuts(data, before, after, *, red, ink, south=False):
    """Compare the exact selected sparse cuts, with no extra colour or slot for letters."""
    run = _read(after)
    m = data["metrics"]
    selected = {
        name
        for name, on in (
            ("inscription", ink),
            ("vermilion", red),
            ("south_dashes", south),
        )
        if on
    }
    counts = ("textures", "material_slots", "unique_materials")
    materials = {"uv_and_color"}
    allowed = {
        "package_bytes",
        "prepared_bytes",
        "merged_triangles",
        "visual_export_bytes",
    }
    changes = data["texture_changes"]
    if ink or south:
        materials.add("terrain_sections")
    if red:
        materials.add("slots")
        allowed.update((*counts, "texture_payload_bytes"))
    for name in selected:
        allowed.update((name + "_faces", name + "_added"))
    _require(
        selected
        and all(
            run.get(k + "_reference_sha256") == sha(before) and run.get(k) is True
            for k in selected
        )
        and set(data["unexpected_for_material_only"])
        == {"builder_geometry", *(k + "_geometry" for k in selected)}
        and data["registration"]["stage_ir"][0] == data["registration"]["stage_ir"][1]
        and {k for k, (a, b) in data["recipe"].items() if a != b} == selected
        and all(data["recipe"][k] == [None, True] for k in selected)
        and {k for k, (a, b) in m.items() if a != b} <= allowed
        and all(
            m[k + "_faces"][1] > 0
            and (
                m[k + "_added"][1] == 0
                if k == "south_dashes"
                else m[k + "_added"][1] > 0
            )
            for k in selected
        )
        and m["merged_triangles"][1] - m["merged_triangles"][0]
        == sum(m[k + "_added"][1] for k in selected)
        and all(m[k][1] == m[k][0] + int(red) for k in counts)
        and set(data["material_changes"]) == materials
        and (
            (not red and not changes)
            or (
                red
                and set(changes) == {"vermilion"}
                and changes["vermilion"][0] is None
                and m["texture_payload_bytes"][1] - m["texture_payload_bytes"][0]
                == changes["vermilion"][1]["payload_bytes"]
                > 0
            )
        ),
        "Unexpected difference in registered road cuts",
    )


def check_grove(data, before, after):
    """Only a single active DDS may change. Both packages already passed the packed audit."""
    trial = _read(after)
    variants = data["recipe"]
    changes = data["texture_changes"]
    original, active = changes.get("grove", (None, None))
    _require(
        trial.get("grove_finish") is True
        and trial.get("grove_finish_reference_sha256") == sha(before)
        and _local(after.parent, trial["grove_finish_reference"])
        == before.resolve(strict=True)
        and data["grove_finish"]["outside_identical"] is True
        and data["grove_finish"]["sha256"] == trial["grove_finish_sha256"]
        and all(
            data["containers"][key][0] == data["containers"][key][1]
            for key in ("stage.pak", "registry.pak")
        )
        and data["material_only_compatible"]
        and data["registration"]["stage_ir"][0] == data["registration"]["stage_ir"][1]
        and {k for k, (a, b) in variants.items() if a != b} == {"grove_finish"}
        and variants["grove_finish"] == [None, True]
        and all(a == b for a, b in data["metrics"].values())
        and not data["material_changes"]
        and set(changes) == {"grove"}
        and original
        and active
        and original["sha256"] != active["sha256"]
        and all(original[k] == active[k] for k in ("width", "mips", "payload_bytes")),
        "Unexpected difference in grove colour trial",
    )


def check_white(data, before, after):
    """Exact matched build, with one new BC1 and one base-colour reference."""
    from integrations import white_finish

    new = _read(after)
    m = data["metrics"]
    changed = {k for k, (a, b) in m.items() if a != b}
    changes = data["texture_changes"]
    _require(
        new.get("white_reference_sha256") == sha(before)
        and new.get("white_finish") is True
        and data["material_only_compatible"]
        and data["registration"]["stage_ir"][0] == data["registration"]["stage_ir"][1]
        and {k for k, (a, b) in data["recipe"].items() if a != b} == {"white_finish"}
        and data["recipe"]["white_finish"] == [None, True]
        and changed
        <= {"package_bytes", "prepared_bytes", "textures", "texture_payload_bytes"}
        and m["textures"][1] == m["textures"][0] + 1
        and m["texture_payload_bytes"][1] == m["texture_payload_bytes"][0] + 10936
        and set(data["material_changes"]) == {"terrain_sections"}
        and set(changes) == {"white"}
        and changes["white"][0] is None
        and changes["white"][1]["sha256"] == white_finish.TEXTURE,
        "Unexpected difference in white paint trial",
    )


def markdown(data):
    def label(value):
        if value is None:
            return "unknown"
        if isinstance(value, bool):
            return "on" if value else "off"
        if isinstance(value, float):
            return f"{value:,.2f}"
        if isinstance(value, int):
            return f"{value:,}"
        return value[:12]

    def changes(items):
        return ", ".join(k for k, (a, b) in items.items() if a != b) or "none"

    a, b = [f"B{n}" if n else "unindexed" for n in data["archive"]]
    alerts = ", ".join(data["unexpected_for_material_only"]) or "none"
    lines = [
        f"# Stage comparison from {a} to {b}",
        "",
        f"- **Changes beyond materials** | {alerts}",
        f"- **Changed textures** | {changes(data['texture_changes'])}",
        f"- **Changed material settings** | {changes(data['material_changes'])}",
        f"- **Changed package files** | {changes(data['containers'])}",
        "",
        "| Measure | Before | After | Change |",
        "|---|---:|---:|---:|",
    ]
    for group, suffix in (("metrics", ""), ("budget_remaining", " remaining")):
        for key, (first, second) in data[group].items():
            delta = (
                label(second - first)
                if first is not None and second is not None
                else "-"
            )
            lines.append(
                f"| {key}{suffix} | {label(first)} | {label(second)} | {delta} |"
            )
    lines += ["", "## Recipe", "", "| Setting | Before | After |", "|---|---|---|"]
    for key, (first, second) in data["recipe"].items():
        if first != second or first:
            lines.append(f"| {key} | {label(first)} | {label(second)} |")
    lines += [
        "",
        "## Input and package checks",
        "",
        "| SHA-256 prefix | Before | After |",
        "|---|---|---|",
    ]
    for key, pair in (data["registration"] | data["controls"]).items():
        if (
            key in ("collision", "survey_grid", "source_mesh", "source_road", "report")
            or pair[0] != pair[1]
        ):
            lines.append(f"| {key} | {label(pair[0])} | {label(pair[1])} |")
    if "grove_finish" in data:
        for key, pair in data["containers"].items():
            lines.append(f"| {key} | {label(pair[0])} | {label(pair[1])} |")
        proof = data["grove_finish"]
        lines += [
            "",
            (
                f"Against its registered control, the grove texture occupies {proof['chain_bytes']:,} bytes at offset {proof['chunk_offset']:,} inside its original chunk. "
                f"Physical offsets were {proof['control_offset']:,} and {proof['offset']:,} bytes. "
                f"{proof['order_changes']} stage chunks and {proof['registry']['order_changes']} registry chunks changed order. "
                "Every other payload byte matched within the same chunk ID."
            ),
        ]
    if not all(data["cost_receipt"]):
        lines += [
            "",
            "At least one build has no saved cost receipt. Its costs were recomputed only.",
        ]
    lines += [
        "",
        "Counts and hashes describe offline inputs and reports. Runtime behaviour requires a drive.",
    ]
    return "\n".join(lines)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Avoid echoing a path accidentally supplied as an option or extra argument.
        self.exit(2, "Invalid comparison arguments. Run compare_stages.py --help.\n")


def main(argv=None):
    parser = _Parser(prog="compare_stages.py", description=__doc__)
    parser.add_argument("before", type=Path, help="First paths.json")
    parser.add_argument("after", type=Path, help="Second paths.json")
    parser.add_argument(
        "--json", action="store_true", help="Show full digests and metric pairs"
    )
    parser.add_argument(
        "--material-only",
        action="store_true",
        help="Fail on changed geometry, placements, notes or timing",
    )
    parser.add_argument(
        "--gutter-extension-only",
        action="store_true",
        help="Require only the terminal gutter change in two dry pre-flank controls",
    )
    parser.add_argument(
        "--south-dashes-only",
        action="store_true",
        help="Require the southern dash transfer, optionally with other registered cuts",
    )
    parser.add_argument(
        "--inscription-only",
        action="store_true",
        help="Require the registered white inscription cut, optionally with --vermilion-only",
    )
    parser.add_argument(
        "--vermilion-only",
        action="store_true",
        help="Require only the registered vermilion cut",
    )
    parser.add_argument(
        "--grove-only",
        action="store_true",
        help="Require only the matching terminal grove colour change",
    )
    parser.add_argument(
        "--white-only",
        action="store_true",
        help="Require the exact registered white paint change",
    )
    parser.add_argument("--max-mib", type=float, help="Optional package budget in MiB")
    parser.add_argument(
        "--max-triangles",
        type=int,
        default=3_000_000,
        help="Merged visual triangle limit",
    )
    args = parser.parse_args(argv)
    try:
        data = compare(
            args.before,
            args.after,
            max_triangles=args.max_triangles,
            max_mib=args.max_mib,
        )
        if args.gutter_extension_only:
            check_gutter_extension(data, args.before, args.after)
        if args.vermilion_only or args.inscription_only or args.south_dashes_only:
            check_cuts(
                data,
                args.before,
                args.after,
                red=args.vermilion_only,
                ink=args.inscription_only,
                south=args.south_dashes_only,
            )
        if args.white_only:
            check_white(data, args.before, args.after)
        if args.grove_only:
            check_grove(data, args.before, args.after)
        print(
            json.dumps(data, indent=2, allow_nan=False) if args.json else markdown(data)
        )
        exceeded = any(new < 0 for _, new in data["budget_remaining"].values())
        return int(
            exceeded or (args.material_only and not data["material_only_compatible"])
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OverflowError,
        struct.error,
    ):
        # Local paths, process names and builder output must never reach shared logs.
        print(
            "Comparison stopped. Check the two package reports, costs, registered surfaces and budget options.",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
