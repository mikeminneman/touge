"""Optional muted albedo on the registered Nagao canopy. Never edit the source IR."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import trimesh
from PIL import Image
from scipy import ndimage as ndi

from integrations import grove_builder, stage_preview, valley_trial
from touge import acr, pass_preview, visual_leaves
from touge.acr import _require
from touge.project import sha

PROFILE = "muted"
SOURCE_SHA256 = "4694f471fa5e3b0041ae450df81bb648b02be1b0ba93e60d7a6c418d55fa9c89"
TEXTURE_SHA256 = "588ae2f75f5a8725c30672e971834eba49e733dd4934ca4d0ea96674ad6aba90"
_GLB = "a601c986f7764fd77dd68b8eacde81986e5f2523f47a869084934bd6ca398edc"
_VISTA = "dde4c33730d04ae4fa275372564fa1e2e080f9cb75aa0b2b786bdb97bf2488e3"
_SETTINGS = "70a6dac2b3723d8d24865d26e5a92e3c036399ffa729f5a4e806410f9939c09b"
_GUIDE = "20ebde878ac5399cf3e88a9ba89c0bdc73e2d67ce6e584a3c645d3393a7a4a1c"
_SHEETS = {
    "08MF7046": "16f7d64046aa677de83a7564491f5e13b5eeb2650d722fca766ef28d325b4c71",
    "08MF7056": "7595995d69c76f1e70e8ff9e6c6968f6e206b686aa239d3cb048816c8a8ad301",
}
_SOURCE = "render/touge_grove.dds"
_MESH = "render/touge_grove.glb"


def _register(prepared, survey):
    """Tie the colour study to its ordered guide, surface and supporting vista."""
    files = [
        prepared / name for name in ("stage.json", _MESH, _SOURCE, "render/vista.glb")
    ]
    files += [survey / name for name in ("mesh.npz", "road.npz")]
    _require(
        all(f.is_file() and f.resolve() == f for f in files),
        "Expected local grove and survey inputs",
    )
    stamps = {f: sha(f) for f in files}
    route, info = grove_builder._inputs(prepared)
    stage = json.loads(files[0].read_bytes())
    _require(
        route == "skyline"
        and stage["sources"].get("producer") == "Touge"
        and info is not None
        and info.get("enabled") is True
        and info.get("collision") is False
        and info.get("stage_sha256") == stamps[files[0]]
        and info.get("glb_sha256") == _GLB
        and info.get("dds_sha256") == SOURCE_SHA256
        and info.get("vista_sha256") == _VISTA
        and info.get("settings_sha256") == _SETTINGS
        and info.get("sheets") == _SHEETS
        and (info.get("vertices"), info.get("triangles")) == (6969, 12775)
        and info.get("leaf_detail", {}).get("layout") == "surface"
        and info["leaf_detail"].get("strength") == 0.73,
        "Expected the registered Skyline surface grove",
    )
    meta = stage["validation"]
    chords = meta.get("roadside", {}).get("chords", {})
    if "survey" in chords:
        _require(
            all(chords["survey"].get(f.name) == stamps[f] for f in files[-2:]),
            "Stale grove survey receipt",
        )
    with np.load(survey / "mesh.npz") as mesh, np.load(survey / "road.npz") as road:
        # Same ENU, gate and sampled road checks as the full-stage preview.
        pass_preview._sample(mesh, road)
        stage_preview.station_path(stage, mesh)
        path = mesh["centerline"]
        origin = mesh["origin"]
        xy = np.ascontiguousarray(road["xy"], dtype="<f8")
        _require(
            hashlib.sha256(xy).hexdigest() == _GUIDE
            and np.array_equal(
                acr._ir(path[meta["gate_rows"]], origin[2]), stage["centreline"]
            )
            and acr._position_digest(acr._ir(mesh["vertices"], origin[2]))
            == meta["position_sha256"],
            "Stale grove survey alignment",
        )
    return stamps, np.array([origin[0], origin[1], 0.0])


def _unit(vectors):
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-10)


def _fields(points, faces, uv, size):
    """Interpolate normals and local metres per texel on the existing UV chart."""
    a, b, c = points[faces].transpose(1, 0, 2)
    normal = _unit(np.cross(b - a, c - a))
    delta = (uv[faces[:, 1:]] - uv[faces[:, :1]]) * size
    basis = np.linalg.solve(delta, np.stack([b - a, c - a], axis=1))
    lengths = np.linalg.svd(basis, compute_uv=False)
    _require(np.all(lengths[:, 1] > 0), "Degenerate grove surface")
    attributes = np.column_stack([normal, lengths, np.ones(len(faces))])
    sums = np.zeros((len(points), 6))
    for corners in faces.T:
        np.add.at(sums, corners, attributes)
    average = sums[:, :5] / np.maximum(sums[:, 5:], 1)
    average[:, :3] = _unit(average[:, :3])
    valid, samples = visual_leaves._locate(average, faces, uv, size)
    up = _unit(samples[:, :3])[:, 2]
    major, minor = samples[:, 3:].T
    # Damp correction on magnified or oblique slopes. Extend only the weights
    # into the gutter, keeping the original texture's colour bleed.
    stretch = np.clip(np.maximum(major - 0.48, (major / minor - 1.65) * 0.19), 0, 1)
    nearest = ndi.distance_transform_edt(
        ~valid, return_indices=True, return_distances=False
    )

    def extend(values, sigma):
        layer = np.zeros(valid.shape)
        layer[valid] = values
        return ndi.gaussian_filter(layer[tuple(nearest)], sigma)

    return extend(up, 1.45), extend(stretch, 1.18)


def _colour(points, faces, uv, rgb):
    """Reduce pale crown bands while protecting mid-scale leaf structure."""
    up, stretch = _fields(points, faces, uv, len(rgb))
    # These coefficients are fitted in stored sRGB code values, before BC1.
    values = rgb.astype(float)
    y = values @ [0.2126, 0.7152, 0.0722]
    low = ndi.gaussian_filter(y, 5)
    fine = y - ndi.gaussian_filter(y, 0.58)
    middle = ndi.gaussian_filter(y, 0.84) - ndi.gaussian_filter(y, 1.8)
    groups = np.tanh((low - 69) / 6 + 0.055 * (ndi.gaussian_filter(y, 2.4) - low))
    crown = np.maximum(0, (up - 0.45) * 2)
    shade = np.clip((1 - stretch * 0.48) * crown, 0, 1)
    delta = -6.6 * shade - 0.35 - 0.14 * (low - 69) - 0.12 * groups * shade
    delta = delta - (0.27 + 0.12 * stretch) * fine + 0.095 * middle
    # Keep darker gaps. Mute yellow on tips in proportion to exposure.
    sun = np.clip((y - 42) / 64, 0, 1)[..., None]
    chroma = (values - y[..., None]) * (1 - 0.12 * sun)
    cool = (sun * 0.74 + 0.4) * [0.85, -0.81, 1.28]
    result = (y + delta)[..., None] + chroma + cool
    return np.clip(np.rint(result), 0, 255).astype(np.uint8)


def _pixels(prepared, origin):
    mesh = trimesh.load_scene(prepared / _MESH, process=False).geometry["grove"]
    # IR east, absolute elevation, south -> projected ENU metres. Undo the
    # trimesh V flip so row zero matches the top row stored in the DDS.
    points = np.asarray(mesh.vertices)[:, [0, 2, 1]] * [1, -1, 1] + origin
    uv = np.asarray(mesh.visual.uv) * [1, -1] + [0, 1]
    with Image.open(prepared / _SOURCE) as image:
        _require(image.size == (512, 512), "Unexpected grove size")
        rgb = np.array(image.convert("RGB"))
    return _colour(points, np.asarray(mesh.faces), uv, rgb)


def finish(prepared: Path, survey: Path, output: Path) -> None:
    """Publish a single verified new BC1 file outside both read-only input trees."""
    prepared = prepared.resolve(strict=True)
    survey = survey.resolve(strict=True)
    target = output.parent.resolve(strict=True) / output.name
    _require(
        target.suffix.lower() == ".dds"
        and not os.path.lexists(target)
        and not target.is_relative_to(prepared)
        and not target.is_relative_to(survey),
        "Expected a new DDS outside grove inputs",
    )
    stamps, origin = _register(prepared, survey)
    encode = valley_trial._encoder()
    with TemporaryDirectory(dir=target.parent) as scratch:
        tile = Path(scratch) / "candidate.dds"
        encode(tile, _pixels(prepared, origin))
        grove_builder._texture(tile)
        _require(
            tile.stat().st_size == 174904
            and tile.read_bytes()[:128] == (prepared / _SOURCE).read_bytes()[:128]
            and sha(tile) == TEXTURE_SHA256,
            "Unapproved grove DDS bytes",
        )
        _require(
            all(f.resolve() == f and sha(f) == stamp for f, stamp in stamps.items()),
            "Grove inputs changed during encoding",
        )
        # Atomic and exclusive even if a second writer won the race. Both
        # paths are on the same volume. Only the requested link survives.
        os.link(tile, target)
