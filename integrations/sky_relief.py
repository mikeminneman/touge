"""Evidence map for the optional regional landscape response.

Survey XY in EPSG:6676 metres. Output row zero is the southernmost row.
No change to the native atlas, road, mesh, UVs or existing coverage masks.
"""

import hashlib
import json
import zlib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy import ndimage as nd
from scipy.spatial import cKDTree

from integrations import growth_ridge as ridge
from integrations import sector_f_shelf as shelf
from integrations import sky_distance as sky
from integrations import sky_relief_sweep as sweep
from scripts.ground_survey import require
from touge.project import sha

HOME = sweep.HOME
WIDTH = 768
CELL = 20
ORIGIN = (-5760, -11920)
EXTENT = WIDTH * CELL
SOURCE = HOME / "sources.npz"
g = ridge.g


def grid():
    y, x = np.indices((WIDTH, WIDTH))
    return np.stack([x, y], axis=-1) * CELL + np.array(ORIGIN) + CELL * 0.5


def sensor(en):
    """Read the four 10 m subcells on the projected 20 m page."""
    valid = np.ones(len(en), bool)
    albedo = np.zeros((len(en), 4), dtype="f4")
    for i, off in enumerate([[-5, -5], [-5, 5], [5, -5], [5, 5]]):
        rgb, scl = ridge.sensor(*(en + off).T)
        r, green, b = rgb.astype(float).T
        albedo[:, i] = rgb @ sky.LUMA
        valid &= (scl == 4) & (green >= r + 3) & (green >= b + 7) & (albedo[:, i] < 143)
    return valid, albedo.mean(1)


def sources():
    xy = grid().reshape(-1, 2)
    en = xy + g.ORIGIN[:2]
    valid, y = sensor(en)
    _, info, lake, _, _ = g.av.register()
    sheets = g.ar.pinned(g.av.HOME / "sheets.json", g.av.SHEETS)
    mosaic = g.av.coverage(sheets, info["foothills"]["sheets"])
    guide = g.ac.path()[:, 1:3]
    require(np.linalg.norm(np.diff(guide, axis=0), axis=1).max() < 2.0, "Sparse guide")
    # A path sampled to 4 m is adequate after a conservative 5 m penalty.
    step = 2
    road = cKDTree(guide[::step]).query(xy)[0] - 5
    counts = np.zeros((len(en), 2), dtype="u1")
    for i in range(-8, 9, 4):
        for j in range(-8, 9, 4):
            counts += mosaic.lookup(en + [i, j])[:, [0, 3]]
    # Hold every blocked sample plus the full diagonal of a bilinear footprint.
    _, objects = g.obstacles(None, None, None)
    shore = lake.buffer(70.0)
    sh.prepare(shore)
    blocked = sh.contains_xy(shore, *en.T)
    indices = np.flatnonzero(valid & (road < 4750))
    for start in range(0, len(indices), 32768):
        ix = indices[start : start + 32768]
        ids = objects.query(sh.points(xy[ix]), predicate="dwithin", distance=36.0)[0]
        blocked[ix[ids]] = True
    # Keep the registered Fuji and Lake Ashi studies as their own controls.
    fuji = np.linalg.norm((xy - [-280, -2070]) / [290, 210], axis=1)
    blocked |= fuji < 1.15
    for window in shelf.WINDOWS.values():
        blocked |= shelf.radius(xy, window) < 1 + 45 / min(window[2:4])
    fields = sky.masks(sky.camera.trace.control())
    woods = sky.camera.sample(fields[0], (xy - [1600, -8000]) / [6720, 6080])[:, 0]
    near = sky.camera.sample(fields[1], (xy - [2144, -8664]) / [2016, 1824])[:, 0]
    out = {
        "valid": valid,
        "y": y,
        "high": counts[:, 1],
        "ground": counts[:, 0],
        "blocked": blocked,
        "road": road,
        "prior": np.maximum(woods, near),
    }
    return {k: v.reshape(WIDTH, WIDTH) for k, v in out.items()}


def paint(valid, y, high, ground, blocked, road, prior):
    require(
        valid.dtype == bool
        and blocked.dtype == bool
        and y.ndim == 2
        and min(y.shape) >= 3
        and np.issubdtype(ground.dtype, np.integer)
        and np.issubdtype(high.dtype, np.integer)
        and all(
            arr.shape == y.shape for arr in (valid, high, ground, blocked, road, prior)
        )
        and np.all(high <= ground)
        and np.all((ground <= 25) & (high >= 0))
        and np.all(np.isfinite(y))
        and np.all(np.isfinite(road))
        and np.all((prior >= 0) & (prior <= 1)),
        "Unregistered relief fields",
    )
    allowed = valid & ~blocked & (road >= 110) & (road < 4750)
    allowed[[0, -1], :] = False
    allowed[:, [0, -1]] = False
    inner = sky.smooth(1.42, 3.2, nd.distance_transform_edt(allowed))
    confidence = sky.smooth(6, 20, ground.astype(float))
    # A dark satellite cell suggests shadow and vegetated cover. Only repeated
    # upper returns can put a site in the strongest woody class.
    tone = sky.smooth(55, 124, y.astype(float, copy=False))
    forest = high / np.maximum(ground, 1)
    inferred = 0.15 + 0.85 * tone
    measured = 0.86 * (1 - forest) + 0.14 * tone
    material = confidence * measured + (1 - confidence) * inferred
    weight = inner * (0.79 + 0.21 * confidence) * (1 - 0.87 * prior)
    weight *= sky.smooth(110, 225, road) * (1 - sky.smooth(3500, 4750, road))
    weight = np.clip(weight, 0, 1)
    # Premultiplication avoids dark colouring at a sparse page boundary.
    page = np.rint(255 * np.stack([weight, weight * material], axis=-1)).astype("u1")
    require(not page[~allowed].any(), "Surface leaks into a hold")
    return page


def packet(page):
    require(
        page.shape == (WIDTH, WIDTH, 2)
        and page.dtype == np.uint8
        and not page[[0, -1]].any()
        and not page[:, [0, -1]].any()
        and np.all(page[:, :, 1] <= page[:, :, 0]),
        "Bad footprint or format",
    )
    raw = page.tobytes()
    compressed = zlib.compress(raw, 6)
    name = hashlib.sha256(compressed).hexdigest() + ".bin"
    return {
        "file": name,
        "bytes": len(compressed),
        "size": len(raw),
        "compressed": True,
    }, compressed


def generate(root, inputs):
    root = Path(root)
    root.mkdir(exist_ok=True, parents=True)
    doc = sky.camera.trace.control()
    page = paint(**inputs)
    meta, compressed = packet(page)
    active = page[:, :, 0] > 0
    cfg = {
        "version": 1,
        "frame": doc["frame"],
        "mesh": doc["mesh"],
        "vista": doc["textures"]["38"]["file"].split(".")[0],
        "origin": list(ORIGIN),
        "size": [WIDTH, WIDTH],
        "cell": CELL,
        "source": ridge.SOURCE,
        "sentinel": ridge.SENTINEL,
        "sheets": g.av.SHEETS,
        "shore": g.av.SHORE,
        "channels": ["support", "premultiplied_open_tone"],
        "credit": ridge.CREDIT,
        "cells": int(active.sum()),
        "with_ground": int((active & (inputs["ground"] >= 6)).sum()),
        "road_min_m": float(inputs["road"][active].min()),
        "packet": meta,
    }
    require(
        not (root / meta["file"]).exists() and not (root / "relief.json").exists(),
        "Existing packet",
    )
    with (root / meta["file"]).open("xb") as out:
        out.write(compressed)
    with (root / "relief.json").open("x", encoding="utf8") as out:
        json.dump(cfg, out, ensure_ascii=False, indent=2, allow_nan=False)
    return cfg


if __name__ == "__main__":
    HOME.mkdir(exist_ok=True, parents=True)
    data = sources()
    with SOURCE.open("xb") as out:
        np.savez_compressed(out, **data)
    print(sha(SOURCE))
    print(generate(HOME, data))
