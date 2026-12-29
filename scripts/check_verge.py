"""Measure the regional surface visible through a selected forest opening.

Run with python -m scripts.check_verge from the repository root. The image
coordinate system comes from the fitted camera. No game image is required.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

from scripts.check_grove import project_screen
from touge import grove, project
from touge.acr import _require


def accumulate(buf, pixels, cam, p, tri, layer):
    """Keep the closest hit with perspective-correct world positions and UVs."""
    screen = project_screen(p[:, :3], cam)
    yaw, pitch = np.radians(cam["orientation_deg"][:2])
    forward = np.array([np.sin(yaw), np.cos(yaw), 0]) * np.cos(pitch)
    forward[2] = np.sin(pitch)
    delta = p[:, :3] - cam["eye_enh_m"]
    depth = delta @ forward
    target = np.c_[pixels, np.ones(len(pixels))]
    lo, hi = pixels.min(0), pixels.max(0)
    for start in range(0, len(tri), 30000):
        faces = tri[start : start + 30000]
        pt = screen[faces]
        keep = ((pt.max(1) >= lo) & (pt.min(1) <= hi)).all(1)
        for f, uv in zip(faces[keep], pt[keep], strict=True):
            ids = np.flatnonzero(((pixels >= uv.min(0)) & (pixels <= uv.max(0))).all(1))
            if not len(ids):
                continue
            system = np.vstack((uv.T, np.ones(3)))
            if abs(np.linalg.det(system)) < 1e-10:
                continue
            w = np.linalg.solve(system, target[ids].T).T
            inside = w.min(1) >= -1e-6
            if not inside.any():
                continue
            ids = ids[inside]
            w = w[inside] / depth[f]
            w /= w.sum(1, keepdims=True)
            d = np.linalg.norm(w @ delta[f], axis=1)
            take = d < buf[ids, 0]
            buf[ids[take], :2] = np.column_stack([d[take], np.full(take.sum(), layer)])
            buf[ids[take], 2:] = w[take] @ p[f]


def mesh(folder, spec, z0):
    file = folder / spec["file"]
    n = spec["vertices"]
    _require(
        n > 0
        and spec["indices"] % 3 == 0
        and file.stat().st_size == 32 * n + 4 * spec["indices"]
        and project.sha(file) == spec["sha256"],
        "Mismatched preview mesh",
    )
    p = np.fromfile(file, dtype="<f4", count=n * 8).reshape(n, 8).astype(float)
    tri = np.fromfile(file, dtype="<u4", offset=32 * n).reshape(-1, 3)
    _require(tri.max() < n and np.isfinite(p).all(), "Invalid preview geometry")
    p[:, 2] += z0
    return p, tri


def check(archive, prepared, camera, settings, box, stride):
    index = json.loads((archive / "index.json").read_bytes())
    meta_path = prepared / "stage.json"
    _require(index["hashes"]["stage.json"] == project.sha(meta_path), "Wrong stage")
    stage = json.loads(meta_path.read_bytes())
    info = stage["validation"]
    cam = json.loads(camera.read_bytes())
    cfg = grove.read_config(settings)
    origin = np.asarray(index["origin"])
    _require(
        index["axes"] == "ENU"
        and stage["id"] == index["project"]
        and project.sha(settings) == info["grove"]["settings_sha256"]
        and np.allclose(cam["origin_en_m"], origin[:2], atol=0.001, rtol=0),
        "Mismatched camera, survey or stage",
    )
    x, y, X, Y = box
    w, h = cam["frame_px"]
    _require(0 <= x < X <= w and 0 <= y < Y <= h and stride > 0, "Invalid image crop")
    pixels = np.stack(
        np.meshgrid(np.arange(x, X, stride), np.arange(y, Y)), axis=2
    ).reshape(-1, 2)
    _require(len(pixels) <= 60000, "Use a smaller review window or wider stride")
    buf = np.full((len(pixels), 10), np.inf)
    layers = {s["name"]: s for s in index["meshes"]}
    for i, key in enumerate(("ground", "touge_vista", "touge_grove")):
        p, t = mesh(archive, layers[key], origin[2])
        accumulate(buf, pixels, cam, p, t, i)
        if i == 1:
            rim = cKDTree(p[: info["horizon"]["rim_vertices"], :2])
    hits = buf[buf[:, 1] == 1]
    _require(len(hits) > 0, "No visible regional terrain")
    _, crown, valid, _ = grove._sample(grove.read_grid(cfg), hits[:, 2:4] + origin[:2])
    tex = layers["touge_vista"]
    image = archive / tex["texture"]
    _require(project.sha(image) == tex["texture_sha256"], "Stale diffuse texture")
    with Image.open(image) as im:
        rgb = np.asarray(im.convert("RGB"))
    coords = (hits[:, [9, 8]] * rgb.shape[:2] - 0.5).T
    colors = np.column_stack(
        [
            map_coordinates(a, coords, order=1, mode="nearest")
            for a in rgb.transpose(2, 0, 1)
        ]
    )

    def dist(values):
        return (
            np.percentile(values, [5, 50, 95], axis=0).round(2).tolist()
            if len(values)
            else []
        )

    return {
        "review_box_px": list(box),
        "stride_x": stride,
        "rays": len(pixels),
        "exposed_surface": len(hits),
        "with_canopy": int(valid.sum()),
        "canopy_m_p05_p50_p95": dist(crown[valid]),
        "distance_m_p05_p50_p95": dist(hits[:, 0]),
        "nearest_rim_vertex_m_p05_p50_p95": dist(rim.query(hits[:, 2:4])[0]),
        "unlit_rgb_p05_p50_p95": dist(colors),
        "warning": "Fitted view of ground, regional surface and forest only. No native trees, shading or driving result.",
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "prepared", "camera", "settings"):
        cli.add_argument(name, type=Path)
    cli.add_argument(
        "--box", nargs=4, required=True, type=int, metavar=("X0", "Y0", "X1", "Y1")
    )
    cli.add_argument("--stride", type=int, default=2)
    print(json.dumps(check(**vars(cli.parse_args())), indent=2))
