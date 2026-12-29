"""Add the registered forest-material pair to a new local trackside snapshot.

Replay the control's survey and decoded BC1. Match every existing mesh position
and face before replacing only the texture coordinates and colour in a copy.
The input must be an unplanted stage without the new forest treatment.
"""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import trimesh
from PIL import Image

from touge import grove, satellite, visual_grove, visual_leaves
from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import skyline_study, trackside_study, valley_trial, visual_planting

ROOT = Path(__file__).resolve().parents[1]


def _control(prepared, survey, work):
    stage = json.loads((prepared / "stage.json").read_bytes())
    h = stage["validation"]["horizon"]
    info = stage["validation"]["grove"]
    cfgfile = ROOT / "routes" / (survey.name + ".grove.toml")
    cfg = grove.read_config(cfgfile)
    vista = prepared / "render/vista.glb"
    _require(
        stage["id"] == survey.name
        and cfg.get("transition") == "crown"
        and info["settings_sha256"] == sha(cfgfile)
        and info["vista_sha256"] == h["vista_sha256"] == sha(vista),
        "Different grove source or vista",
    )
    origin = stage["coordinates"]["origin"]
    offset = np.array([origin["easting"], origin["northing"], 0.0])
    mesh = trimesh.load_scene(vista, process=False).geometry["vista"]
    absolute = np.asarray(mesh.vertices)[:, [0, 2, 1]] * [1, -1, 1] + offset
    terrain = grove.surface(
        absolute, mesh.faces, absolute[: h["rim_vertices"]], cfg["box"]
    )
    grid = grove.read_grid(cfg)
    with np.load(survey / "road.npz") as road:
        guide = road["xy"]
    p, t, _ = grove.envelope(cfg, grid, guide, terrain)
    uv = grove.uv(p[:, :2], cfg["box"])
    sampler = satellite.load(survey.name, ROOT)
    _require(sampler is not None, "Missing licensed satellite data")
    base = visual_grove.albedo(grid, cfg["box"], sampler)
    standard = work / "standard.dds"
    codec = valley_trial._encoder()
    codec(standard, base)
    _require(
        sha(standard) == info["dds_sha256"] == sha(prepared / "render/touge_grove.dds"),
        "Could not reproduce original forest texture",
    )
    coords, colour = visual_leaves.finish(p, t, cfg, guide, base)
    trial = work / "trial.dds"
    codec(trial, colour)
    _require(
        trial.stat().st_size == standard.stat().st_size and sha(trial) != sha(standard),
        "Unexpected replacement budget",
    )
    return p, t, uv, coords, trial


def _replace(x, indices, origin, points, faces, old_uv, new_uv):
    _require(
        x.shape == (len(points), 8)
        and np.array_equal(indices.reshape(-1, 3), faces)
        and np.allclose(x[:, :3] + origin, points, rtol=0, atol=0.0001)
        and np.allclose(x[:, 6:], old_uv, rtol=0, atol=1e-7)
        and new_uv.shape == old_uv.shape
        and np.all((new_uv > 0) & (new_uv < 1)),
        "Grove position, topology or UV mismatch",
    )
    result = x.copy()
    result[:, 6:] = new_uv
    return result


def export(manifest, preview, survey, plans, destination, *, earlier=None, fringe=None):
    _require(not destination.exists(), "Choose a fresh review version")
    prepared, pins = visual_planting._control(manifest, preview, survey)
    original = json.loads((preview / "index.json").read_bytes())
    (mesh,) = [m for m in original["meshes"] if m["name"] == "touge_grove"]
    destination.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        root = Path(tmp)
        scene = root / "scene"
        trackside_study.export(
            manifest, preview, survey, plans, scene, earlier=earlier, fringe=fringe
        )
        index = scene / "index.json"
        data = json.loads(index.read_bytes())
        p, t, uv, coords, trial = _control(prepared, survey, root)
        (before,) = [m for m in data["meshes"] if m["name"] == "touge_grove"]
        source = preview / mesh["file"]
        _require(sha(source) == mesh["sha256"], "Stale original mesh")
        with source.open("rb") as file:
            x = np.fromfile(file, dtype="<f4", count=mesh["vertices"] * 8).reshape(
                -1, 8
            )
            indices = np.fromfile(file, dtype="<u4")
        vertices = _replace(x, indices, data["origin"], p, t, uv, coords)
        tex = scene / "grove_leaf.png"
        with Image.open(trial) as im:
            im.convert("RGB").save(tex)
        spec = {
            **before,
            "file": "grove_leaf.bin",
            "texture": tex.name,
            "texture_sha256": sha(tex),
        }
        after = skyline_study.write_mesh(scene, spec, vertices, indices)
        before["name"] = "previous_grove"
        data["meshes"].append(after)
        data["previous"] = True
        data["groveFinish"] = {
            "ddsSha256": sha(trial),
            "bytes": trial.stat().st_size,
            "size": 512,
        }
        _require(
            visual_planting._control(manifest, preview, survey) == (prepared, pins),
            "Control changed during grove comparison",
        )
        index.write_text(
            json.dumps(
                data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ),
            encoding="utf8",
        )
        info = {
            "index": sha(index),
            "bytes": sum(p.stat().st_size for p in scene.iterdir()),
            "texture": data["groveFinish"],
            "faces": len(t),
        }
        visual_planting._finish(scene, destination)
    return info


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "preview", "survey", "plans", "destination"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--earlier", type=Path)
    cli.add_argument("--fringe", type=Path)
    print(export(**vars(cli.parse_args())))
