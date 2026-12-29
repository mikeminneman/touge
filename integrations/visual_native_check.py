"""Cross-check a native ground-cover plan against the pinned additive report.

Use the prepared IR and report only. Conditions on individual source sites are
checked before placement. Neither the report nor this check measures game FPS.
"""

import hashlib
import json
import math
import re
from collections import defaultdict

from touge.acr import _require

# Own materials only. All paths use the pinned GroundCover cull range.
REFERENCES = {
    "acrmg_decor_grasstall_01": (
        "/Game/Foliage/GroundCover/Greece/GrassTall/SM_GrassTall_01",
        97,
    ),
    "acrmg_decor_willow_01": ("/Game/Foliage/GroundCover/Willow/SM_Willow_01", 54),
    "acrmg_decor_highgrass_01": (
        "/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01",
        27,
    ),
}
HISM = "HierarchicalInstancedStaticMeshComponent"


def _template(key, tpl):
    mesh, _ = REFERENCES[key]
    _require(
        tpl["decor"] is True
        and not tpl.get("knock_over")
        and not tpl.get("constraints")
        and "acr_strip" not in tpl
        and tpl["bodies"]
        == [{"sub_entity": key, "renderable": key, "static": True, "shapes": []}],
        "Expected static, collision-free native cover",
    )
    _require(
        tpl["acr_render"]
        == {
            "mesh": mesh,
            "material": None,
            "lod": 0,
            "transform": {
                "position": [0, 0, 0],
                "rotation": [0, 0, 0, 1],
                "scale": None,
                "matrix": None,
            },
        },
        "Unexpected native mesh, material, LOD or pivot",
    )


def _instance(item):
    t = item["transform"]
    x, y, z, w = t["rotation"]
    s, sy, sz = t["scale"]
    _require(
        re.fullmatch("verge_[0-9a-f]{16}", item["id"])
        and item["kind"] == "basic"
        and item.get("tag") is None
        and item.get("custom_data") is None
        and t.get("matrix") is None
        and len(t["position"]) == 3
        and all(math.isfinite(p) for p in t["position"])
        and x == z == 0
        and abs(math.hypot(y, w) - 1) < 1e-6
        and 0.55 <= s <= 1.6
        and s == sy == sz,
        "Invalid native cover ID, orientation or scale",
    )


def _component(key, row, ids, actual):
    """The builder spatially reorders IDs when constructing each cluster tree."""
    n = len(ids)
    mesh, tris = REFERENCES[key]
    _require(
        row["class"] == HISM
        and row["mesh"] == mesh
        and row["material"] is None
        and row["bytes"] >= 128 * n,
        "Native cover needs one instanced component with its own materials",
    )
    summary = actual["by_reference"]["meshes"][mesh]
    _require(
        summary.startswith(f"{n} instances, {row['bytes']} bytes (")
        and f" in one {HISM} (LOD0 " in summary
        and f" vertices / {tris} triangles, " in summary
        and summary.endswith(", fading out 100-150 m away"),
        "Unconfirmed native cover geometry or culling",
    )
    drawn = actual["decor_templates"][key]
    asset = actual["game_meshes"][key]
    _require(
        drawn.startswith(
            f"{tris} triangles each: {n} instances, {n} drawn ({n} by reference) "
            f"({n * tris} triangles, 0 export bytes,"
        )
        and asset.startswith(f"{mesh} ({tris} triangles, ")
        and "with its own materials: /Game/" in asset
        and "; not drawn:" not in asset
        and "; LOD0 of " in asset,
        "Missing native cover references or material slots",
    )


def _approach(plan, visuals):
    """The plant pass precedes paint creation. Require the final display hash."""
    key = "touge_approach_paint"
    _require(
        ("approach_sha256" in plan) == (key in visuals)
        and (
            key not in visuals
            or (
                "gutter_sha256" in plan
                and re.fullmatch("[0-9a-f]{64}", plan["approach_sha256"])
                and plan["approach_sha256"] == visuals[key]["surface_sha256"]
            )
        ),
        "Stale native cover approach paint",
    )
    median = "touge_tapered_median"
    pin = plan.get("tapered_surface_sha256")
    _require(
        ("tapered_surface_sha256" in plan) == (median in visuals)
        and (
            median not in visuals
            or (
                key in visuals
                and "touge_island_finish" in visuals
                and isinstance(pin, str)
                and re.fullmatch("[0-9a-f]{64}", pin)
                and pin == visuals[median]["surface_sha256"]
            )
        ),
        "Stale native cover median",
    )


def _verify(stage, report):
    plan = stage["validation"]["native_cover"]
    visuals = report["cell"]["visuals"]
    _approach(plan, visuals)
    _require(
        stage["id"] == report["stage"]
        and report["checks"]["done"] is True
        and report["checks"]["failures"] == 0
        and report["checks"]["fail"] == [],
        "Wrong stage or failed additive checks",
    )
    _require(
        all(
            re.fullmatch("[0-9a-f]{64}", plan[k + "_sha256"])
            for k in ("plan", "surface", "apron")
        )
        and plan["surface_sha256"] == visuals["touge_surface_sha256"]
        and plan["apron_sha256"] == visuals["touge_apron_surface_sha256"]
        and ("gutter_sha256" in plan) == ("touge_gutter_surface_sha256" in visuals)
        and (
            "gutter_sha256" not in plan
            or (
                re.fullmatch("[0-9a-f]{64}", plan["gutter_sha256"])
                and plan["gutter_sha256"] == visuals["touge_gutter_surface_sha256"]
            )
        ),
        "Stale native cover surface or plan",
    )
    templates = stage["objects"]["templates"]
    keys = templates.keys() & REFERENCES.keys()
    _require(
        keys and keys == plan["templates"].keys(), "Unexpected native cover templates"
    )
    for key in keys:
        _template(key, templates[key])
    items = stage["objects"]["instances"]
    grouped = defaultdict(set)
    plants = []
    for item in items:
        key = item["template"]
        if key in keys:
            _instance(item)
            plants.append(item)
        else:
            _require(not item["id"].startswith("verge_"), "Unregistered cover ID")
        if "acr_strip" not in templates[key]:
            grouped[key].add(item["id"])
    counts = {key: len(grouped[key]) for key in keys}
    triangles = sum(count * REFERENCES[key][1] for key, count in counts.items())
    _require(
        len({i["id"] for i in items}) == len(items)
        and min(counts.values()) > 0
        and counts == plan["templates"]
        and len(plants) == plan["instances"]
        and triangles == plan["lod0_triangles"],
        "Duplicate IDs or native cover count mismatch",
    )
    raw = json.dumps(plants, sort_keys=True, separators=(",", ":"), allow_nan=False)
    _require(
        hashlib.sha256(raw.encode()).hexdigest() == plan["instances_sha256"],
        "Changed native cover placements",
    )

    actual = visuals["objects"]
    ref = actual["by_reference"]
    baked = report["baked"]["objects"]
    _require(
        actual["instances"] == baked["instances"] == len(items)
        and report["baked"]["object_mesh_colliders"] == 0
        and baked["shapes_seen"] == baked["kept_total"] == 0
        and baked["outside_physics_bounds"] == baked["dropped_on_road_total"] == 0
        and actual["decor_ignored_with_shapes"] == []
        and actual["render_mesh_road_fallback"] == {}
        and (
            not ref.get("service_park_pad")
            or actual["service_park"].startswith(
                "0 instances left out on the pad, 0 moved"
            )
        )
        and all(
            actual[k] == 0
            for k in (
                "decor_export_bytes",
                "decor_dropped_budget",
                "decor_dropped_road",
                "decor_dropped_too_heavy",
                "decor_not_drawn_off",
                "decor_without_game_mesh",
                "shape_proxy_instances",
                "solid_instances_total",
                "outside_physics_bounds",
            )
        ),
        "Cover build contains a collider, fallback or dropped object",
    )
    placed = ref["placed"]
    _require(
        ref["templates"] == {k: len(ids) for k, ids in grouped.items()}
        and actual["decor_instances"] == sum(ref["templates"].values())
        and ref["copied_lod0_on_road"] == 0
        and placed["refused_kept_in_visuals_mesh"] == {}
        and 0 <= placed["max_vertex_deviation_cm"] <= 1,
        "Incorrect by-reference template counts or placement",
    )
    if ref.get("gates"):
        _require(
            set(ref["gates"]) == {"gate:start", "gate:finish"}, "Incorrect gate IDs"
        )
        grouped["gate"].update(ref["gates"])
    rows = ref["component_list"]
    _require(
        ref["components"] == len(rows) == len(grouped)
        and ref["bytes"] == sum(r["bytes"] for r in rows)
        and ref["instances"] == placed["instances"] == sum(map(len, grouped.values())),
        "Inconsistent component totals",
    )
    cover_bytes = 0
    for row in rows:
        (key,) = row["templates"]
        ids = grouped.pop(key)
        _require(
            set(row["ids"]) == ids and len(ids) == len(row["ids"]) == row["instances"],
            "Incorrect instance IDs in " + key,
        )
        if key in keys:
            _component(key, row, ids, actual)
            cover_bytes += row["bytes"]
        if key == stage["validation"].get("native_canopy", {}).get("template"):
            _require(
                row["class"] == HISM
                and row["mesh"] == templates[key]["acr_render"]["mesh"]
                and row["material"] is None
                and actual["decor_templates"][key].startswith("1280 triangles each: "),
                "Unexpected canopy component",
            )
    if "native_canopy" in stage["validation"]:
        total = sum(
            int(actual["decor_templates"][k].split()[0]) * n
            for k, n in ref["templates"].items()
        )
        _require(
            total == actual["decor_triangles"], "Wrong nominal decor triangle total"
        )
    return {
        "by_reference": len(plants),
        "templates": len(keys),
        "lod0_triangles": triangles,
        "component_bytes": cover_bytes,
        "copied_bytes": 0,
    }


def verify_stand(stage):
    """Only reuse the existing broadleaf reference, with separate IDs."""
    obj = stage["objects"]
    extra = [i for i in obj["instances"] if i["id"].startswith("stand_")]
    info = stage["validation"].get("native_canopy")
    if info is None:
        _require(not extra, "Unregistered stand placements")
        return 0
    tpl = info["template"]
    desc = obj["templates"][tpl]
    raw = json.dumps(extra, sort_keys=True, separators=(",", ":"), allow_nan=False)
    _require(
        tpl == "acrmg_decor_silverbirch11"
        and desc["acr_render"]["mesh"]
        == "/Game/Foliage/Trees/Silverbirch/SM_Silverbirch11"
        and "native_cover" in stage["validation"]
        and 0 < len(extra) == len(info["preview"]) == info["instances"] <= 100
        and hashlib.sha256(raw.encode()).hexdigest() == info["instances_sha256"],
        "Unregistered canopy positions or template",
    )
    for item, point in zip(extra, info["preview"], strict=True):
        t = item["transform"]
        scale = t["scale"][0]
        _require(
            item["template"] == tpl
            and re.fullmatch("stand_[a-f0-9]{16}", item["id"])
            and 0.55 <= scale <= 1.30
            and t["scale"] == [scale] * 3
            and point[0] == t["position"][0]
            and point[1] == -t["position"][2]
            and abs(point[2] + stage["gates"][0]["crossing"][1] - t["position"][1])
            < 1e-6
            and point[3] == scale * 10.2
            and 0 < point[4] <= 2.75,
            "Inconsistent stand preview",
        )
    return len(extra)


def verify_cover(stage, report):
    """Require complete HISM placement for the registered, decor-only Touge stage."""
    try:
        return _verify(stage, report)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"Incomplete native cover evidence ({error})") from error
