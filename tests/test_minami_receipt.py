"""Independent synthetic receipts. No stage exports or installed-game access."""

import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path.cwd())]
try:
    from integrations import minami_native
    from integrations import minami_receipt as receipt
    from integrations.visual_native import digest
finally:
    del sys.path[:2]

SHORT = "acrmg_decor_blackpine03"
TALL = "acrmg_decor_blackpine06"
BIRCH = "acrmg_decor_silverbirch11"
GRASS = "acrmg_decor_grasstall_01"
HISM = "HierarchicalInstancedStaticMeshComponent"
ROOT = "/Game/Foliage/Trees/Blackpine/"
PILOT = {
    SHORT: ("Blackpine03", 5, 955, 2672, 1858, "9.12 x 15.48 x 9.37", 636, 1222, 996),
    TALL: ("Blackpine06", 11, 2027, 4312, 3366, "7.14 x 18.58 x 7.53", 1200, 2166, 808),
}


def _item(uid, k):
    return {
        "id": uid,
        "template": k,
        "kind": "basic",
        "tag": None,
        "transform": {
            "position": [0, 0, 0],
            "rotation": [0, 0, 0, 1],
            "scale": [1.0] * 3,
            "matrix": None,
        },
    }


def _row(key, mesh, size, ids):
    return {
        "export": "AcrMgHISM_" + mesh.split("/")[-1],
        "templates": [key],
        "mesh": mesh,
        "class": HISM,
        "material": None,
        "instances": len(ids),
        "bytes": size,
        "ids": ids[::-1],
    }


@pytest.fixture
def build(monkeypatch):
    # The companion validator has its own registration tests. Use one parent
    # stand and one low plant here, retaining real generic additive checks.
    monkeypatch.setattr(minami_native, "verify_group", lambda _: 16)
    grass = "/Game/Foliage/GroundCover/Greece/GrassTall/SM_GrassTall_01"
    tree = "/Game/Foliage/Trees/Silverbirch/SM_Silverbirch11"
    plant = _item("verge_" + "a" * 16, GRASS)
    stand = _item("stand_" + "b" * 16, BIRCH)
    items = [plant, stand, _item("tree_original", BIRCH)]
    templates = {
        GRASS: {
            "decor": True,
            "acr_render": {
                "mesh": grass,
                "material": None,
                "lod": 0,
                "transform": {**plant["transform"], "scale": None},
            },
            "bodies": [
                {"sub_entity": GRASS, "renderable": GRASS, "static": True, "shapes": []}
            ],
        },
        BIRCH: {"acr_render": {"mesh": tree}},
    }
    gate_ids = ["gate:start", "gate:finish"]
    rows = [
        _row(GRASS, grass, 421, [plant["id"]]),
        _row(BIRCH, tree, 547, [stand["id"], "tree_original"]),
        _row("gate", "/Game/Gate", 555, gate_ids),
    ]
    descriptions = {
        grass: f"1 instances, 421 bytes (421 per instance) in one {HISM} (LOD0 127 vertices / 97 triangles, 4 LODs), fading out 100-150 m away",
        tree: "Tree",
        "/Game/Gate": "Gate",
    }
    assets = {
        GRASS: f"{grass} (97 triangles, small) with its own materials: /Game/Grass; LOD0 of 4",
        BIRCH: f"{tree} (1280 triangles)",
    }
    decor = {
        GRASS: "97 triangles each: 1 instances, 1 drawn (1 by reference) (97 triangles, 0 export bytes, 0 per instance)",
        BIRCH: "1280 triangles each: 2 instances, 2 drawn (2 by reference)",
    }
    for key, (
        name,
        n,
        size,
        vertices,
        tri,
        extent,
        bark,
        leaf,
        inverted,
    ) in PILOT.items():
        mesh = ROOT + "SM_" + name
        ids = [f"minami_{len(items) + i:016x}" for i in range(n)]
        templates[key] = {"decor": True, "acr_render": {"mesh": mesh}}
        items.extend(_item(uid, key) for uid in ids)
        rows.append(_row(key, mesh, size, ids))
        descriptions[mesh] = (
            f"{n} instances, {size} bytes ({size // n} per instance) in one {HISM} (LOD0 {vertices} vertices / {tri} triangles, 4 LODs)"
        )
        assets[key] = (
            f"{mesh} ({tri} triangles, {extent} m in the template frame) with its own materials: "
            f"{ROOT}MI_{name}BarkMat ({bark} triangles), {ROOT}MI_{name}LeafMat ({leaf} triangles); "
            f"LOD0 of 4, 4 UV channels (UV0..UV3 kept), vertex colours, binormal sign -1 on {inverted} of {vertices} vertices"
        )
        decor[key] = (
            f"{tri} triangles each: {n} instances, {n} drawn ({n} by reference) "
            f"({n * tri} triangles, 0 export bytes, 0 per instance), 0 dropped on the road, 0 over the decor budget"
        )
    plan = {
        "plan_sha256": "a" * 64,
        "surface_sha256": "b" * 64,
        "apron_sha256": "c" * 64,
        "templates": {GRASS: 1},
        "instances": 1,
        "lod0_triangles": 97,
        "instances_sha256": digest([plant]),
    }
    field = {
        "trees": {"statuses": {"placed": 1}},
        "native_cover": plan,
        "native_canopy": {
            "template": BIRCH,
            "instances": 1,
            "instances_sha256": digest([stand]),
            "preview": [[0, 0, 0, 10.2, 2]],
        },
        "minami_canopy": {
            "parent_sha256": "a" * 64,
            "instances": 16,
            "lod0_triangles": 46316,
            "templates": {SHORT: 5, TALL: 11},
        },
    }
    scenery = {"trees": 1, "ground_cover": 1, "procedural_trees": 1, "minami_trees": 16}
    stage = {
        "id": "skyline",
        "gates": [{"crossing": [0, 0, 0]}],
        "objects": {"templates": templates, "instances": items, "scenery": scenery},
        "validation": field,
    }
    ref = {
        "component_list": rows,
        "components": 5,
        "instances": 21,
        "templates": {GRASS: 1, BIRCH: 2, SHORT: 5, TALL: 11},
        "placed": {
            "instances": 21,
            "refused_kept_in_visuals_mesh": {},
            "max_vertex_deviation_cm": 0.485,
        },
        "copied_lod0_on_road": 0,
        "meshes": descriptions,
        "bytes": sum(r["bytes"] for r in rows),
        "gates": dict.fromkeys(gate_ids),
        "service_park_pad": [195],
    }
    obj = {
        "instances": 19,
        "decor_instances": 19,
        "decor_triangles": 48973,
        "decor_templates": decor,
        "game_meshes": assets,
        "game_mesh_sections": {},
        "by_reference": ref,
        "over_bounds": 0,
        "service_park": "0 instances left out on the pad, 0 moved with the ground around it (up to 0 m)",
        "decor_ignored_with_shapes": [],
        "render_mesh_road_fallback": {},
    }
    obj.update(
        dict.fromkeys(
            [
                "decor_export_bytes",
                "decor_dropped_budget",
                "decor_dropped_road",
                "decor_dropped_too_heavy",
                "decor_not_drawn_off",
                "decor_without_game_mesh",
                "shape_proxy_instances",
                "solid_instances_total",
                "outside_physics_bounds",
            ],
            0,
        )
    )
    visuals = {
        "objects": obj,
        "touge_surface_sha256": "b" * 64,
        "touge_apron_surface_sha256": "c" * 64,
    }
    baked = {
        "instances": 19,
        "shapes_seen": 0,
        "outside_physics_bounds": 0,
        "kept_total": 0,
        "dropped_on_road_total": 0,
    }
    report = {
        "stage": "skyline",
        "options": {"additive": True},
        "cell": {"visuals": visuals},
        "baked": {"objects": baked, "object_mesh_colliders": 0, "dr2_cropped": 0},
        "checks": {"done": True, "failures": 0, "fail": []},
    }
    return stage, report, obj, ref


def test_reordered_receipt_and_immutable_inputs(build):
    stage, report, _, ref = build
    before = deepcopy((stage, report))
    assert receipt.verify_group(stage, report) == 16
    assert (stage, report) == before
    assert sum(row["bytes"] for row in ref["component_list"][-2:]) == 2982
    ref["component_list"].reverse()
    assert receipt.verify_group(stage, report) == 16


@pytest.mark.parametrize("key", [SHORT, TALL])
@pytest.mark.parametrize(
    "change",
    [
        "ids",
        "prefix",
        "mesh",
        "class",
        "material",
        "export",
        "slot",
        "bark",
        "leaf",
        "lod",
        "cull",
        "nominal",
        "bytes",
        "drop",
        "vertices",
        "extent",
        "copy",
    ],
)
def test_each_pin_required(build, key, change):
    stage, report, obj, ref = build
    row = next(r for r in ref["component_list"] if r["templates"] == [key])
    mesh = row["mesh"]
    if change == "ids":
        row["ids"][0] = row["ids"][1]
    elif change == "prefix":
        old = row["ids"][0]
        next(i for i in stage["objects"]["instances"] if i["id"] == old)["id"] = row[
            "ids"
        ][0] = "tree_renamed"
    elif change in ("class", "mesh", "material", "export"):
        row[change] = "unapproved"
    elif change == "bytes":
        row["bytes"] += 1
        ref["bytes"] += 1
        ref["meshes"][mesh] = ref["meshes"][mesh].replace(
            f"{row['bytes'] - 1} bytes", f"{row['bytes']} bytes"
        )
    elif change == "slot":
        del obj["game_meshes"][key]
    elif change in ("bark", "leaf", "extent", "vertices"):
        word = {
            "bark": "BarkMat",
            "leaf": "LeafMat",
            "extent": " m in the template frame",
            "vertices": "vertices",
        }[change]
        obj["game_meshes"][key] = obj["game_meshes"][key].replace(word, "changed")
    elif change == "lod":
        ref["meshes"][mesh] = ref["meshes"][mesh].replace("4 LODs", "3 LODs")
    elif change == "cull":
        ref["meshes"][mesh] += ", fading out 100-150 m away"
    elif change == "nominal":
        obj["decor_triangles"] += 1
    elif change == "drop":
        obj["decor_templates"][key] = obj["decor_templates"][key].replace(
            "0 dropped", "1 dropped"
        )
    elif change == "copy":
        obj["decor_templates"][key] = obj["decor_templates"][key].replace(
            "0 export bytes", "1 export bytes"
        )
    with pytest.raises(ValueError):
        receipt.verify_group(stage, report)


@pytest.mark.parametrize(
    "change",
    [
        "stage",
        "collision",
        "checks",
        "surface",
        "park",
        "placement",
        "gates",
        "parent",
        "stand",
        "parent_count",
        "component",
        "duplicate",
        "missing",
        "copied",
        "crop",
        "over_bounds",
        "orphan_asset",
        "alias",
        "baked_mesh",
        "wrong_mode",
        "triangles",
        "cross_group",
    ],
)
def test_global_evidence(build, change):
    stage, report, obj, ref = build
    if change == "stage":
        report["stage"] = "other"
    elif change == "collision":
        report["baked"]["object_mesh_colliders"] = 1
    elif change == "checks":
        report["checks"]["done"] = False
    elif change == "surface":
        stage["validation"]["native_cover"]["surface_sha256"] = "d" * 64
    elif change == "park":
        ref["service_park_pad"] = []
    elif change == "placement":
        ref["placed"]["max_vertex_deviation_cm"] = 1.01
    elif change == "gates":
        ref["gates"].clear()
    elif change == "parent":
        stage["validation"]["minami_canopy"]["parent_sha256"] = "f" * 64
    elif change == "stand":
        stage["validation"]["native_canopy"]["preview"][0][0] = 10
    elif change == "parent_count":
        stage["objects"]["scenery"]["trees"] = 2
    elif change == "component":
        ref["bytes"] += 1
    elif change == "duplicate":
        ref["component_list"][1]["export"] = ref["component_list"][-1]["export"]
    elif change == "missing":
        ref["component_list"].pop()
    elif change == "copied":
        obj["decor_export_bytes"] = 1
    elif change == "crop":
        report["baked"]["dr2_cropped"] = 1
    elif change == "over_bounds":
        obj["over_bounds"] = 1
    elif change == "orphan_asset":
        obj["game_meshes"]["other"] = obj["game_meshes"][SHORT]
    elif change == "alias":
        obj["game_meshes"][BIRCH] = obj["game_meshes"][SHORT]
    elif change == "baked_mesh":
        obj["game_mesh_sections"] = {SHORT: 1}
    elif change == "wrong_mode":
        report["options"]["additive"] = False
    elif change == "triangles":
        stage["validation"]["minami_canopy"]["lod0_triangles"] += 1
    elif change == "cross_group":
        a, b = (r["ids"] for r in ref["component_list"][-2:])
        a[0], b[0] = b[0], a[0]
    with pytest.raises(ValueError):
        receipt.verify_group(stage, report)


@pytest.mark.parametrize(
    "marker",
    [
        {"game_meshes": {SHORT: "mesh"}},
        {"by_reference": {"component_list": [{"ids": ["minami_" + "1" * 16]}]}},
        {"by_reference": {"meshes": {ROOT + "SM_Blackpine06": "mesh"}}},
    ],
)
def test_absent_group_distinguishes_other_routes(marker):
    report = {"cell": {"visuals": {"objects": marker}}}
    assert receipt.verify_group({"id": "hakone"}, report) == 0
    assert receipt.verify_group({"id": "skyline"}, {}) == 0
    with pytest.raises(ValueError, match="Orphan"):
        receipt.verify_group({"id": "skyline"}, report)


def test_invalid_stage_rejected_before_receipt(monkeypatch):
    def reject(stage):
        raise ValueError("Invalid source registration")

    monkeypatch.setattr(minami_native, "verify_group", reject)
    with pytest.raises(ValueError, match="Invalid source registration"):
        receipt.verify_group({}, None)
