"""Independent V9 road cut and toe survey. Writes no material or placement masks."""

import argparse
import json
from pathlib import Path

import numpy as np
import shapely as sh
from PIL import Image

from integrations import sky_verge_camera as cam
from integrations import sky_verge_survey as src
from touge.acr import _require
from touge.project import sha

ROOT = src.HOME / "bank"
VIEWS = Path(".work/skyline/lab/compare/leaf01")
CONTROL = "a08ef34e064ef3a4d3c10cea8576ba06bad3c4883331aa6af51eef807d809c81"
SHEETS = {
    "08MF8069": "41f6ee0de907e59bee5eb63178cc6c6be2e8088e1b044b8f41d710dc5b19aa0c",
    "08MF9110": "bc1dbed2f7275df01716677b0ab5f4a04b071670f09afcd0ab41ac3f6d42758d",
    "08MF9111": "f445efae4e677b3d1c736bc4eb9f4649af313b0ac695cde286464c861cfbeca3",
}
TERRAIN = (1, 5, 12, 13, 14)
BOUNDS = (-4, 1, 46, 18)


def controls():
    rows = json.loads(src.gv.checked(VIEWS / "report.json", CONTROL))
    out = {}
    for item in rows["poses"]:
        if item["id"] not in (7, 10):
            continue
        a, b = item["reference"], item["variant"]
        _require(
            a["view"] == b["view"]
            and a["w"] == b["w"] == 982
            and a["h"] == b["h"] == 552,
            "Camera pair mismatch",
        )
        for case in (a, b):
            with Image.open(VIEWS / case["file"]) as shot:
                _require(shot.size == (case["w"], case["h"]), "Capture size changed")
        out[item["id"]] = a["view"]
    _require(set(out) == {7, 10}, "Missing bank control")
    return out


def rendered_surface(idx, bounds, xy):
    layers = []
    for slot, verts, faces in src.triangles(idx, bounds, set(TERRAIN)):
        pts = np.c_[
            verts["xyz"].astype(float),
            verts["normal"] / 127.0,
            verts["bgra"] / 255.0,
            np.full(len(verts), slot),
        ]
        layers.append(pts[faces])
    return src.interpolate(xy, np.concatenate(layers))


def view_grid(idx, pose, c, b):
    eye = np.asarray(pose["eye"])
    frame = np.array([pose[k] for k in ("right", "up", "forward")])
    tx, ty = pose["tx"], pose["ty"]
    x, y = eye[:2]
    triangles = []
    slots = []
    # Front bank and intervening barriers only. Exclude faces crossing
    # the near plane. This is a ray distribution, not a lit image.
    for k, pts, faces in src.triangles(idx, (x - 65, y - 65, x + 65, y + 65)):
        if k in (0, 15, 21, 38):
            continue
        tri = (pts["xyz"][faces] - eye) @ frame.T
        visible = (tri[:, :, 2].min(1) > 0.12) & (tri[:, :, 2].min(1) < 50)
        for j, limit in ((0, tx), (1, ty)):
            visible &= (tri[:, :, j] - limit * tri[:, :, 2] < 0).any(1) & (
                tri[:, :, j] + limit * tri[:, :, 2] > 0
            ).any(1)
        if visible.any():
            triangles.append(tri[visible])
            slots.append(np.full(visible.sum(), k))
    h, w = 276, 491
    y, x = np.indices((h, w))
    rays = np.c_[
        ((x.ravel() + 0.5) / w * 2 - 1) * tx, (1 - (y.ravel() + 0.5) / h * 2) * ty
    ]
    z, slot = cam.screen_hits(np.concatenate(triangles), np.concatenate(slots), rays)
    world = eye + np.c_[rays, np.ones(len(rays))] * z[:, None] @ frame
    uv = (world[:, :2] - c) @ b.T
    x0, y0, x1, y1 = BOUNDS
    keep = (
        (uv[:, 0] > x0)
        & (uv[:, 0] < x1)
        & (uv[:, 1] > y0)
        & (uv[:, 1] < y1)
        & np.isin(slot, TERRAIN)
        & (z > 2.0)
    )
    return world[keep], np.flatnonzero(keep), slot.reshape(h, w)


def survey_case(docs, pose):
    idx, field, pads = docs
    path = src.ac.path()
    c, b = src.parking.frame(pose["guide"], path)
    area = sh.transform(sh.box(*BOUNDS), lambda p: p @ b + c)
    op = src.parking.draw_grid(area)
    origin, grid = op
    valid = sh.contains_xy(area, grid[..., 0], grid[..., 1])
    world, rays, slots = view_grid(idx, pose, c, b)
    xy = np.concatenate([world[:, :2], grid[valid]])
    plane = rendered_surface(idx, area.bounds, xy)
    cloud, labels, codes = src.lawn.materials(area)
    files = []
    for code in codes:
        p = src.ortho_path(Path("data/processed/skyline"), code)
        _require(code in SHEETS and sha(p) == SHEETS[code], "Unexpected bank ortho")
        files.append(p)
    rgb = src.survey.orthophoto(files, (xy + src.ac.ORIGIN[:2])[:, None, :])[:, 0, :]
    soil = cloud[labels == 2]
    high = cloud[labels == 1]
    lp = np.concatenate(
        [src.support(part, soil, high) for part in np.array_split(xy, 8)]
    )
    ok = np.isfinite(plane).all(1)
    err = abs(plane[: len(world), 2] - world[:, 2])
    _require(
        np.nanmax(err) < 1e-4 and ok[: len(world)].mean() > 0.98, "Display ray mismatch"
    )
    model = src.gl.load()
    q = model.query(xy)
    distance = np.c_[q.pavement_m, q.hard_m, q.soft_m]
    names, hard = np.unique(q.hard_reason.astype(str), return_inverse=True)
    return {
        "xy": xy,
        "uv": (xy - c) @ b.T,
        "grid": valid,
        "origin": origin,
        "axis": b,
        "centre": c,
        "index": rays,
        "slots": slots,
        "terrain": plane,
        "lp": lp,
        "rgb": rgb,
        "codes": np.array(codes),
        "field": src.field_values(field, xy),
        "parking": src.rectangles(xy, pads),
        "distance": distance,
        "labels": names,
        "hard": hard,
    }


def generate(folder):
    _require(not folder.exists(), "Use a fresh bank folder")
    poses = controls()
    docs = src.registered()
    folder.mkdir(parents=True)
    for i, p in poses.items():
        proof = survey_case(docs, p)
        dest = folder / f"case{i}.npz"
        np.savez_compressed(dest, **proof)
        print(
            i,
            len(proof["xy"]),
            len(proof["index"]),
            proof["codes"],
            sha(dest),
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="bank")
    name = parser.parse_args().name
    _require(
        name.isascii() and name.replace("-", "").isalnum(), "Invalid bank directory"
    )
    generate(ROOT.parent / name)
