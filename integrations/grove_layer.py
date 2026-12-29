"""Optional distant trees. Keep the survey, driving mesh and vista unchanged."""

import json
from pathlib import Path

import numpy as np
import trimesh

from touge import grove, project, satellite, survey
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]


def add_grove(target, folder, *, detail=False, strength=0.93):
    from acr_map_generator.export import dds, gltf

    cfgfile = ROOT / "routes" / (folder.name + ".grove.toml")
    cfg = grove.read_config(cfgfile)
    file = target / "stage.json"
    stage = json.loads(file.read_bytes())
    meta = stage["validation"]
    ref = stage["coordinates"]["origin"]
    origin = np.array([ref["easting"], ref["northing"]])
    h = meta["horizon"]
    glb = target / "render" / "touge_grove.glb"
    tex = glb.with_suffix(".dds")
    vista = target / "render" / "vista.glb"
    _require(
        stage["id"] == folder.name
        and ref["crs"] == cfg["crs"]
        and h.get("ridge_profile") == "balanced"
        and h.get("foothills")
        and h["vista_sha256"] == project.sha(vista)
        and "grove" not in meta
        and not glb.exists()
        and not tex.exists(),
        "Grove needs a registered, unmodified balanced foothill scene",
    )
    mesh = trimesh.load_scene(vista, process=False).geometry["vista"]
    absolute = np.asarray(mesh.vertices)[:, [0, 2, 1]] * [1, -1, 1] + np.r_[origin, 0]
    terrain = grove.surface(
        absolute, mesh.faces, absolute[: h["rim_vertices"]], cfg["box"]
    )
    with np.load(folder / "road.npz") as road:
        guide = road["xy"]
    # Verify the road and IR origins before applying any terrain-relative placement.
    _require(np.linalg.norm(guide[0] - origin) < 2, "Unexpected grove guide origin")
    grid = grove.read_grid(cfg)
    points, faces, stats = grove.envelope(cfg, grid, guide, terrain)
    sampler = satellite.load(folder.name, ROOT)
    _require(sampler is not None, "No approved grove imagery")
    if cfg.get("transition") == "crown":
        from touge.visual_grove import albedo
    else:
        albedo = grove.albedo
    rgb = albedo(grid, cfg["box"], sampler)
    uv = grove.uv(points[:, :2], cfg["box"])
    if detail:
        from touge import visual_leaves

        _require(cfg.get("transition") == "crown", "Leaf detail requires crown shading")
        uv, rgb = visual_leaves.finish(
            points, faces, cfg, guide, rgb, strength=strength
        )
        stats["leaf_detail"] = {
            "strength": strength,
            "layout": "surface",
            "source": "Surveyed crowns and original procedural sprays",
            "warning": "Leaf detail is inferred. Check mip transitions and motion.",
        }
    ir = ((points - np.r_[origin, 0])[:, [0, 2, 1]] * [1, 1, -1]).astype("<f4")
    gltf.write_glb(glb, ir, None, uv, {"grove": faces.astype("<u4")}, mesh_name="grove")
    dds.write_bc1_dds(tex, rgb)
    stats.update(
        enabled=True,
        collision=False,
        source=cfg["source"],
        texture_credit="Contains modified Copernicus Sentinel data 2023",
        settings_sha256=project.sha(cfgfile),
        sheets=cfg["sheets"],
        box=cfg["box"],
        step_m=cfg["step_m"],
        glb_sha256=project.sha(glb),
        dds_sha256=project.sha(tex),
        vista_sha256=h["vista_sha256"],
    )
    meta["grove"] = stats
    survey.write_json(file, stage)
    return stats
