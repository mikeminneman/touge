"""Compare an existing prepared regional ring with offline relief in a fresh directory.

Reads the pinned source meshes. Writes only visual GLB, DDS and inspection metadata.
Does not call the builder, modify a stage, touch the game or create a package.
"""

import argparse
import hashlib
import importlib.util
import json
import time
from pathlib import Path

import numpy as np
import trimesh
from horizon import boundary, uv_error
from PIL import Image
from scipy.spatial import cKDTree
from valley_trial import ROOT, _encoder

from touge import horizon, project, satellite, terrain_ir, visual, visual_relief
from touge.acr import _require

GLTF_SHA256 = "cc221d857b32ea0226068d17b00a68b89edefd4658fbf398e5550446a89cc89d"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def writer():
    p = ROOT / ".work/acr/ACRMapGenerator/src/acr_map_generator/export/gltf.py"
    _require(
        hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        == GLTF_SHA256,
        "Expected pinned GLB writer",
    )
    spec = importlib.util.spec_from_file_location("gltf", p)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.write_glb


def load(prepared):
    stage, doc, data = terrain_ir._read(prepared)
    info = stage["validation"]["horizon"]
    coord = stage["coordinates"]["origin"]
    route = ROOT / "routes" / stage["id"].removesuffix("Reverse")
    water = project.region_path(route, ".lake.geojson")
    mesh = prepared / "render/vista.glb"
    _require(
        coord["crs"] == "EPSG:6676"
        and info["lake_sha256"] == sha(water)
        and info["vista_sha256"] == sha(mesh)
        and info["albedo_sha256"] == sha(prepared / "render/touge_vista.dds"),
        "Expected registered terrain",
    )
    origin = np.array([coord["easting"], coord["northing"]])
    m = trimesh.load_scene(mesh, process=False).geometry["vista"]
    v = (m.vertices[:, [0, 2, 1]] * [1, -1, 1]).astype("<f4")
    f = m.faces.astype("<u4")
    if extra := info.get("relief"):
        # Recover the original ground, then close its square edge. Verify
        # the active extended variant byte for byte before using the study.
        f = f[: extra["core_faces"]]
        v = v[: int(f.max()) + 1]
        v, f = horizon._skirts(
            v.astype(float),
            f,
            np.asarray(extra["center_en_m"]),
            extra["core_span_m"] / 2,
        )
        v, f = v.astype("<f4"), f.astype("<u4")
        visual_relief._strip(v, f)
    rim = boundary(stage, doc, data)
    _require(len(rim) == info["rim_vertices"], "Survey rim length mismatch")
    horizon.validate_rim(v, f, rim)
    lake = horizon.read_lake(water, origin)[0]
    sampler = satellite.Satellite(info["satellite"], ROOT / "data/raw/sentinel")
    spec = json.loads(route.with_suffix(".relief.json").read_bytes())
    return stage, info, origin, v, f, rim, lake, sampler, spec


def export(prepared, out):
    glb = writer()
    dds = _encoder()
    started = time.monotonic()
    stage, info, origin, v, f, rim, lake, sampler, spec = load(prepared)
    road = cKDTree(np.array(stage["road_line"])[:, [0, 2]] * [1, -1])
    out.mkdir(parents=True, exist_ok=False)
    report = {
        "stage": stage["id"],
        "stage_sha256": sha(prepared / "stage.json"),
        "collision_sha256": sha(prepared / "collision.glb"),
        "lake_sha256": info["lake_sha256"],
        "credit": [sampler.credit, horizon.CREDIT],
        "profiles": {},
    }
    profile = info.get("ridge_profile", "source")
    for grade in dict.fromkeys([profile, "balanced"]):
        source = sampler if grade == "source" else lambda xy: visual.ridge(sampler(xy))
        uv, rgb = horizon.colour_layer(
            v,
            f,
            rim,
            lake,
            sampler=source,
            origin=origin,
            narrow_edge="foothills" in info,
        )
        modes = list(visual_relief.PROFILES) if grade == "balanced" else ["off"]
        for mode in modes:
            name = (
                "control"
                if mode == "off" and grade == profile
                else "muted"
                if mode == "off"
                else mode
            )
            p = out / name
            p.mkdir()
            if mode == "off":
                a, b, map_uv, texture, extra = v, f, uv, rgb, None
            else:
                a, b, map_uv, texture, extra = visual_relief.prepare(
                    v,
                    f,
                    origin,
                    rgb,
                    sampler,
                    mode,
                    spec,
                    ROOT / ".work/relief",
                    ROOT / "data/raw/sentinel",
                    graded=True,
                    core_tiles=info["source_tiles"],
                )
            horizon.validate_rim(a, b, rim)
            centre = (
                np.r_[extra["center_en_m"]]
                if extra
                else (a[:, :2].max(0) + a[:, :2].min(0)) / 2
            )
            nearest = road.query(a[:, :2])[0].min()
            _require(nearest >= 50, "Unexpected near-mesh change")
            ir = (a[:, [0, 2, 1]] * [1, 1, -1]).astype("<f4")
            glb(p / "vista.glb", ir, None, map_uv, {"vista": b}, mesh_name="vista")
            dds(p / "touge_vista.dds", visual.atlas(texture, grade))
            gm = trimesh.load_scene(p / "vista.glb", process=False).geometry["vista"]
            _require(
                np.array_equal(ir, gm.vertices)
                and np.array_equal(b, gm.faces)
                and np.allclose(
                    map_uv, gm.visual.uv * [1, -1] + [0, 1], atol=1e-7, rtol=0
                ),
                "Round-trip mismatch",
            )
            with Image.open(p / "touge_vista.dds") as im:
                decoded = np.asarray(im.convert("RGB"))
            if name == info.get("relief", {}).get("profile", "control"):
                _require(
                    sha(p / "vista.glb") == info["vista_sha256"]
                    and sha(p / "touge_vista.dds") == info["albedo_sha256"],
                    "Unreproduced control",
                )
            cost = {
                "ridge": grade,
                "relief": extra,
                "triangles": len(b),
                "vertices": len(a),
                "delta_visual_bytes_estimate": 98 * (len(a) - len(v))
                + 12 * (len(b) - len(f)),
                "nearest_m": float(nearest),
                "uv_error_p95_m": uv_error(
                    a[:, :2].astype(float), map_uv, b, centre, info["span_m"] / 2, extra
                ),
                "mesh_sha256": sha(p / "vista.glb"),
                "albedo_sha256": sha(p / "touge_vista.dds"),
                "glb_bytes": (p / "vista.glb").stat().st_size,
                "dds_bytes": (p / "touge_vista.dds").stat().st_size,
                "resolution": len(decoded),
            }
            report["profiles"][name] = cost
            (out / "report.json").write_text(
                json.dumps(report, indent=2, allow_nan=False), encoding="utf8"
            )
            print(
                name,
                len(b),
                cost["delta_visual_bytes_estimate"],
                cost["uv_error_p95_m"],
                round(time.monotonic() - started, 1),
                flush=True,
            )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("out", type=Path)
    export(**vars(parser.parse_args()))
