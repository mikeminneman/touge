"""Synthetic additive report, no game, exporter or private assets needed."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrations.visual_native_check import verify_cover
finally:
    sys.path.pop(0)

GRASS = "acrmg_decor_grasstall_01"
WILLOW = "acrmg_decor_willow_01"
HIGH = "acrmg_decor_highgrass_01"
HIGH_MESH = "/Game/Foliage/GroundCover/Greece/HighGrass/SM_HighGrass_01"
MESH = "/Game/Foliage/GroundCover/Greece/GrassTall/SM_GrassTall_01"
HISM = "HierarchicalInstancedStaticMeshComponent"


@pytest.fixture
def build(request):
    templates = {"rail": {"acr_strip": {}}, "tree": {"decor": True}}
    plants, components, assets, summaries, decor = [], [], {}, {}, {}
    specs = [
        (GRASS, MESH, 2, 97),
        (WILLOW, "/Game/Foliage/GroundCover/Willow/SM_Willow_01", 1, 54),
    ]
    if getattr(request, "param", None) == "tall":
        specs.append((HIGH, HIGH_MESH, 1, 27))
    counts = {key: n for key, _, n, _ in specs}
    for key, mesh, n, tris in specs:
        templates[key] = {
            "decor": True,
            "acr_render": {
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
            "bodies": [
                {"sub_entity": key, "renderable": key, "static": True, "shapes": []}
            ],
        }
        ids = []
        for _ in range(n):
            ids.append(f"verge_{len(plants):016x}")
            plants.append(
                {
                    "id": ids[-1],
                    "template": key,
                    "kind": "basic",
                    "tag": None,
                    "transform": {
                        "position": [len(plants), 960, 1],
                        "rotation": [0, 0.707107, 0, 0.707107],
                        "scale": [0.83] * 3,
                        "matrix": None,
                    },
                }
            )
        components.append(
            {
                "mesh": mesh,
                "class": HISM,
                "material": None,
                "instances": n,
                "bytes": 512,
                "ids": ids[::-1],
                "templates": [key],
            }
        )
        summaries[mesh] = (
            f"{n} instances, 512 bytes ({512 // n} per instance) in one {HISM} "
            f"(LOD0 100 vertices / {tris} triangles, 1 LODs), fading out 100-150 m away"
        )
        assets[key] = (
            f"{mesh} ({tris} triangles, 0.7 x 0.31 x 0.7 m in the template frame) "
            f"with its own materials: /Game/Example ({tris} triangles); LOD0 of 1"
        )
        decor[key] = (
            f"{tris} triangles each: {n} instances, {n} drawn ({n} by reference) "
            f"({n * tris} triangles, 0 export bytes, 0 per instance)"
        )
    components.extend(
        [
            {"templates": ["tree"], "ids": ["tree_0"], "instances": 1, "bytes": 512},
            {
                "templates": ["gate"],
                "ids": ["gate:start", "gate:finish"],
                "instances": 2,
                "bytes": 512,
            },
        ]
    )
    raw = json.dumps(plants, sort_keys=True, separators=(",", ":")).encode()
    plan = {
        "instances": len(plants),
        "templates": counts,
        "lod0_triangles": sum(n * tris for _, _, n, tris in specs),
        "plan_sha256": "a" * 64,
        "surface_sha256": "b" * 64,
        "apron_sha256": "c" * 64,
        "instances_sha256": hashlib.sha256(raw).hexdigest(),
    }
    stage = {
        "id": "test",
        "validation": {"native_cover": plan},
        "objects": {
            "templates": templates,
            "instances": plants
            + [
                {"id": "rail_0", "template": "rail"},
                {"id": "tree_0", "template": "tree"},
            ],
        },
    }
    refs = {
        "components": len(components),
        "instances": len(plants) + 3,
        "bytes": 512 * len(components),
        "component_list": components,
        "meshes": summaries,
        "templates": {**counts, "tree": 1},
        "gates": {"gate:start": {}, "gate:finish": {}},
        "copied_lod0_on_road": 0,
        "placed": {
            "instances": len(plants) + 3,
            "refused_kept_in_visuals_mesh": {},
            "max_vertex_deviation_cm": 0.485,
        },
        "service_park_pad": [195],
    }
    objects = {
        "by_reference": refs,
        "instances": len(plants) + 2,
        "decor_instances": len(plants) + 1,
        "game_meshes": assets,
        "decor_templates": decor,
        "decor_ignored_with_shapes": [],
        "decor_export_bytes": 0,
        "decor_dropped_budget": 0,
        "decor_dropped_road": 0,
        "decor_dropped_too_heavy": 0,
        "decor_not_drawn_off": 0,
        "decor_without_game_mesh": 0,
        "shape_proxy_instances": 0,
        "solid_instances_total": 0,
        "outside_physics_bounds": 0,
        "render_mesh_road_fallback": {},
        "service_park": "0 instances left out on the pad, 0 moved",
    }
    visuals = {
        "objects": objects,
        "touge_surface_sha256": "b" * 64,
        "touge_apron_surface_sha256": "c" * 64,
    }
    report = {
        "stage": "test",
        "cell": {"visuals": visuals},
        "checks": {"done": True, "failures": 0, "fail": []},
        "baked": {
            "object_mesh_colliders": 0,
            "objects": {
                "instances": len(plants) + 2,
                "shapes_seen": 0,
                "kept_total": 0,
                "outside_physics_bounds": 0,
                "dropped_on_road_total": 0,
            },
        },
    }
    return stage, report


def test_cover_verifies_gutter_surface_on_both_sides(build):
    stage, report = build
    cover = stage["validation"]["native_cover"]
    visuals = report["cell"]["visuals"]
    visuals["touge_gutter_surface_sha256"] = "a" * 64
    with pytest.raises(ValueError, match="surface"):
        verify_cover(*build)
    cover["gutter_sha256"] = "a" * 64
    assert verify_cover(*build)["by_reference"] == 3
    visuals["touge_gutter_surface_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="surface"):
        verify_cover(*build)
    del visuals["touge_gutter_surface_sha256"]
    with pytest.raises(ValueError, match="surface"):
        verify_cover(*build)


def test_cover_allows_cluster_order_and_keeps_tree_gate_and_strip_counts_separate(
    build,
):
    assert verify_cover(*build) == {
        "by_reference": 3,
        "templates": 2,
        "lod0_triangles": 248,
        "component_bytes": 1024,
        "copied_bytes": 0,
    }


@pytest.mark.parametrize("build", ["tall"], indirect=True)
def test_tall_cover_is_one_more_fading_component(build):
    assert verify_cover(*build) == {
        "by_reference": 4,
        "templates": 3,
        "lod0_triangles": 275,
        "component_bytes": 1536,
        "copied_bytes": 0,
    }


@pytest.mark.parametrize("build", ["tall"], indirect=True)
@pytest.mark.parametrize("missing", ["template", "mesh", "material", "checks"])
def test_tall_cover_needs_registered_mesh_and_checked_stage(build, missing):
    stage, report = build
    objects = report["cell"]["visuals"]["objects"]
    if missing == "template":
        del stage["objects"]["templates"][HIGH]
    elif missing == "mesh":
        del objects["by_reference"]["meshes"][HIGH_MESH]
    elif missing == "material":
        del objects["game_meshes"][HIGH]
    else:
        del report["checks"]
    with pytest.raises(ValueError):
        verify_cover(*build)


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "verge_no"),
        ("id", "verge_0000000000000001"),
        ("kind", "tree"),
        ("tag", "solid"),
        ("custom_data", [1]),
        ("scale", [-1] * 3),
        ("scale", [0.4] * 3),
        ("scale", [1, 1, 1.01]),
        ("matrix", []),
        ("position", [1, 950, 2]),
        ("position", [0, float("inf"), 1]),
        ("rotation", [0, 0, 1, 0]),
        ("rotation", [0, 0.5, 0, 0]),
    ],
)
def test_reject_changed_placements(build, field, value):
    plant = build[0]["objects"]["instances"][0]
    target = plant["transform"] if field in plant["transform"] else plant
    target[field] = value
    with pytest.raises(ValueError):
        verify_cover(*build)


@pytest.mark.parametrize(
    "field,value",
    [
        ("mesh", "wrong"),
        ("material", "override"),
        ("materials", ["override"]),
        ("lod", 1),
        ("decor", False),
        ("knock_over", True),
        ("acr_strip", {}),
        ("bodies", []),
    ],
)
def test_reject_wrong_asset_or_body(build, field, value):
    tpl = build[0]["objects"]["templates"][GRASS]
    target = (
        tpl["acr_render"] if field in ("mesh", "material", "materials", "lod") else tpl
    )
    target[field] = value
    with pytest.raises(ValueError):
        verify_cover(*build)


@pytest.mark.parametrize(
    "path,value",
    [
        ("report.stage", "other"),
        ("report.checks.done", False),
        ("report.baked.objects.shapes_seen", 1),
        ("report.baked.object_mesh_colliders", 1),
        ("plan.apron_sha256", "b" * 64),
        ("plan.instances_sha256", None),
        ("plan.plan_sha256", "stale"),
        ("plan.lod0_triangles", 249),
        ("visuals.touge_surface_sha256", "c" * 64),
        ("objects.decor_dropped_budget", 1),
        ("objects.decor_dropped_road", 1),
        ("objects.decor_export_bytes", 64),
        ("objects.shape_proxy_instances", 1),
        ("objects.service_park", "1 instances left out on the pad, 0 moved"),
        (f"objects.game_meshes.{GRASS}", "mesh not used"),
        (f"objects.decor_templates.{GRASS}", "2 drawn (1 by reference)"),
        ("refs.placed.refused_kept_in_visuals_mesh", {GRASS: 1}),
        ("refs.placed.max_vertex_deviation_cm", 1.2),
        ("refs.copied_lod0_on_road", 1),
        ("refs.placed.instances", 5),
        ("refs.templates.tree", 0),
        ("refs.components", 5),
        ("refs.bytes", 2047),
        (f"refs.meshes.{MESH}", "no cull"),
        ("row.templates", [GRASS, WILLOW]),
        ("row.class", "StaticMeshComponent"),
        ("row.material", "override"),
        ("row.mesh", "other"),
        ("row.ids", ["verge_0000000000000000"] * 2),
        ("row.instances", 1),
    ],
)
def test_reject_incomplete_or_inconsistent_report(build, path, value):
    stage, report = build
    visuals = report["cell"]["visuals"]
    objects = visuals["objects"]
    refs = objects["by_reference"]
    target = {
        "report": report,
        "plan": stage["validation"]["native_cover"],
        "visuals": visuals,
        "objects": objects,
        "refs": refs,
        "row": refs["component_list"][0],
    }
    *parts, field = path.split(".")
    for key in parts:
        target = target[key]
    target[field] = value
    with pytest.raises(ValueError):
        verify_cover(*build)
