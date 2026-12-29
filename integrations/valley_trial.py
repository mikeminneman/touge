"""Offline WebGL material trial, based on the verified Lean vista export.

Recreate the original BC1 chain first. Only apply the trial to satellite colour
before the normal contact blend and water mask. No new geometry, shader or fog.
"""

import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import trimesh
from PIL import Image
from scipy.spatial import cKDTree

from touge import horizon, project, satellite, visual
from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]
# ACRMapGenerator a956e485, normalized LF.
DDS_SHA256 = "69fffb51c83274a45ecdef9e9027b679467f101360045db6204afa76ea87b4eb"
Y = np.array([0.2126, 0.7152, 0.0722], np.float32)
RAMP_M = (30, 65, 180, 375)


def _ease(x):
    u = np.clip(x, 0, 1)
    return u * u * (3 - 2 * u)


def relief(samples, distance):
    """Restore part of the original warm chroma and shaded value on near slopes."""
    lean = visual.ridge(samples)
    d = np.asarray(distance, dtype=np.float32)
    _require(d.shape == (len(samples),) and np.all(d >= 0), "Invalid rim distances")
    start, full, taper, end = RAMP_M
    envelope = _ease((d - start) / (full - start)) * _ease((end - d) / (end - taper))
    src = samples.astype(np.float32)
    loss = (src - lean) @ Y
    # Only lift green-biased samples darkened by Lean. Leave highlights and
    # already neutral rocks alone. Use encoded luma as an art control only.
    w = envelope * _ease(loss / 6) * _ease((127 - src @ Y) / 40)
    chroma = src - lean - loss[:, None]
    # A stronger green recovery produced a bright shelf in the side view.
    adjust = np.minimum(loss * 1.08, 12)[:, None] + 0.17 * chroma + [1, 0, -1]
    return np.rint(lean + w[:, None] * adjust).clip(0, 255).astype("u1")


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _encoder():
    file = ROOT / ".work/acr/ACRMapGenerator/src/acr_map_generator/export/dds.py"
    _require(
        _digest(file.read_bytes().replace(b"\r\n", b"\n")) == DDS_SHA256,
        "Expected pinned BC1 encoder",
    )
    spec = importlib.util.spec_from_file_location("dds", file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.write_bc1_dds


def _survey(prepared):
    stage = json.loads((prepared / "stage.json").read_bytes())
    info = stage["validation"]["horizon"]
    coord = stage["coordinates"]["origin"]
    origin = np.array([coord["easting"], coord["northing"]])
    path = prepared / "render/vista.glb"
    route = ROOT / "routes" / stage["id"]
    water = (
        project.region_path(route, ".lake.geojson")
        if hasattr(project, "region_path")
        else route.with_suffix(".lake.geojson")
    )
    _require(
        coord["crs"] == "EPSG:6676"
        and info.get("ridge_profile") == "lean"
        and info["vista_sha256"] == _digest(path.read_bytes())
        and info["lake_sha256"] == _digest(water.read_bytes()),
        "Expected registered Lean vista and matching lake",
    )
    mesh = trimesh.load_scene(path, process=False).geometry["vista"]
    # Stage east, raw survey height, south -> local east, north, raw height.
    vertices = (mesh.vertices[:, [0, 2, 1]] * [1, -1, 1]).astype("<f4")
    faces = mesh.faces.astype("<u4")
    rim = vertices[: info["rim_vertices"]]
    horizon.validate_rim(vertices, faces, rim)
    lake = horizon.read_lake(water, origin)[0]
    inputs = info["satellite"]
    cache = ROOT / "data/raw/sentinel"
    suffix = "_".join(map(str, [inputs["epsg"], *inputs["bounds"]]))
    for scene in inputs["scenes"]:
        file = cache / f"{scene['id']}_{suffix}.npz"
        if not file.is_file():
            raise FileNotFoundError("Offline trial needs both pinned Sentinel crops")
    sampler = satellite.Satellite(inputs, cache)
    return info, origin, vertices, faces, rim, lake, sampler


def _inspect(control, trial, vertices, rim):
    """Test the decoded top mip, including BC1 bleed across each 4×4 block."""
    center = (vertices[:, :2].min(axis=0) + vertices[:, :2].max(axis=0)) / 2
    axis = horizon.atlas_offset(
        (np.arange(len(trial)) + 0.5) / len(trial), np.ptp(vertices[:, 0]) / 2
    )
    grid = np.stack(np.meshgrid(center[0] + axis, center[1] - axis), axis=-1)
    distance = cKDTree(rim[:, :2]).query(grid, distance_upper_bound=480)[0]
    changed = (control != trial).any(axis=2)
    _require(
        changed.any() and not changed[(distance < 8) | (distance > 430)].any(),
        "No material change or BC1 change outside the review band",
    )
    mask = (distance >= 65) & (distance < 180)
    return {
        "changed_pixels": int(changed.sum()),
        "changed_min_m": round(float(distance[changed].min()), 2),
        "changed_max_m": round(float(distance[changed].max()), 2),
        "band_m": [65, 180],
        "encoded_y_p10_p50_p90": [
            np.percentile(a[mask] @ Y, [10, 50, 90]).round(2).tolist()
            for a in (control, trial)
        ],
    }


def export(manifest, preview, out):
    png = out / "relief.png"
    receipt = out / "relief.json"
    if png.exists() or receipt.exists():
        raise FileExistsError("Use a new trial output directory")
    prepared = Path(json.loads(manifest.read_bytes())["prepared"])
    info, origin, vertices, faces, rim, lake, sampler = _survey(prepared)
    tree = cKDTree(rim[:, :2])
    encoder = _encoder()
    costs = json.loads((preview / "comparison.json").read_bytes())["lean"]
    expected = costs["textures"]["render/touge_vista.dds"]
    original = (preview / costs["overrides"]["touge_vista"]).read_bytes()

    def adjusted(xy):
        d = tree.query(xy - origin, distance_upper_bound=RAMP_M[-1])[0]
        return relief(sampler(xy), d)

    def bake(fn):
        _, rgb = horizon.colour_layer(
            vertices, faces, rim, lake, sampler=fn, origin=origin
        )
        small = visual.atlas(rgb, "lean")
        with TemporaryDirectory(dir=out) as folder:
            dds = Path(folder) / "vista.dds"
            encoder(dds, small)
            data = dds.read_bytes()
            with Image.open(dds) as texture:
                image = texture.convert("RGB")
            stream = io.BytesIO()
            image.save(stream, "PNG", compress_level=2)
            return data, stream.getvalue(), np.asarray(image)

    out.mkdir(parents=True, exist_ok=True)
    control, baseline, pixels = bake(lambda xy: visual.ridge(sampler(xy)))
    _require(
        _digest(control) == expected["sha256"] == info["albedo_sha256"]
        and baseline == original
        and len(pixels) == 1024,
        "Lean DDS or decoded PNG did not reproduce",
    )
    trial, result, decoded = bake(adjusted)
    _require(trial[:128] == control[:128] and len(trial) == len(control), "DDS layout")
    report = {
        "control_match": True,
        "control_png_sha256": _digest(original),
        "control_dds_sha256": _digest(control),
        "control_png_bytes": len(original),
        "png_sha256": _digest(result),
        "dds_sha256": _digest(trial),
        "png_bytes": len(result),
        "dds_bytes": len(trial),
        "format": "1024 square BC1 with 11 levels",
        "vista_sha256": info["vista_sha256"],
        "credit": sampler.credit,
        "rim_ramp_m": list(RAMP_M),
        "decoded_control_then_trial": _inspect(pixels, decoded, vertices, rim),
    }
    with png.open("xb") as f:
        f.write(result)
    with receipt.open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--preview", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    print(json.dumps(export(**vars(parser.parse_args())), indent=2))
