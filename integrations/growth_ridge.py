"""Optional local coverage and crown support for two Skyline foreground ridges.

All coordinates in the lookup are local east, north metres. Source rasters
are read-only. Only the caller's private preview study receives new files.
"""

import argparse
import hashlib
import json
import zlib
from pathlib import Path

import numpy as np
import shapely as sh
from pyproj import Transformer
from scipy import ndimage as nd
from scipy.spatial import cKDTree

from integrations import growth_hills_data as g
from scripts import growth_view
from scripts.ground_survey import require
from touge import satellite
from touge.project import sha

HOME = Path(".work/skyline/growth-hills")
ORIGIN = (2144, -8664)
WIDTH, HEIGHT = 672, 608
CELL = 3
SOURCE = "S2A_T54SUE_20230517T013459_L2A"
SENTINEL = "865ae72e63acf2cf539f81a348d9d606913bd073b9a48fa7b72f752c6b8bf0c7"
# Smooth outer bounds of the two identified regional atlas faces.
# A window is a spending limit. Only registered support can fill a cell.
WINDOWS = ((2495, -7765, 294, 286), (3790, -7960, 439, 710))
CREDIT = (
    "Contains modified Copernicus Sentinel data 2023. "
    "出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）, processed by Touge, "
    "Shizuoka Prefecture via AIGID, CC BY 4.0. Lake and exclusions © OpenStreetMap contributors."
)


def grid():
    y, x = np.mgrid[:HEIGHT, :WIDTH]
    return (x + 0.5) * CELL + ORIGIN[0], (y + 0.5) * CELL + ORIGIN[1]


def smooth(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def envelope(x, y):
    return np.maximum.reduce(
        [
            1 - smooth(0.57, 1.0, np.hypot((x - ex) / w, (y - ny) / h))
            for ex, ny, w, h in WINDOWS
        ]
    )


def sensor(e, n):
    path = Path("data/raw/sentinel") / (
        SOURCE + "_32654_302000_3887600_329000_3914400.npz"
    )
    with np.load(path) as src:
        rgb = src["rgb"]
        scl = src["scl"]
    require(satellite._digest(rgb, scl) == SENTINEL, "Changed scene or cloud mask")
    x, y = Transformer.from_crs(6676, 32654, always_xy=True).transform(
        e, n, errcheck=True
    )
    i = ((3914400 - y) // 10).astype(int)
    j = ((x - 302000) // 10).astype(int)
    require(
        i.min() >= 0 and j.min() >= 0 and i.max() < len(rgb) and j.max() < rgb.shape[1],
        "Outside colour crop",
    )
    return rgb[i, j], scl[i // 2, j // 2]


def observations(e, n):
    _, info, lake, _, _ = g.av.register()
    register = g.ar.pinned(g.av.HOME / "sheets.json", g.av.SHEETS)
    mosaic = g.av.coverage(register, info["foothills"]["sheets"])
    # Ground validity and high returns are independent of the colour sample.
    # Keep the repeated return fraction for a 3 x 3 metre patch. No gap fill.
    centres = np.column_stack([e.ravel(), n.ravel()])
    support = np.zeros((len(centres), 2), dtype="u1")
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            support += mosaic.lookup(centres + [dx, dy])[:, [0, 3]]
    return support.reshape(*e.shape, 2), lake


def setbacks(x, y, lake):
    xy = np.column_stack([x.ravel(), y.ravel()])
    guide = g.ac.path()[:, 1:3]
    require(np.linalg.norm(np.diff(guide, axis=0), axis=1).max() < 2.0, "Sparse guide")
    road = cKDTree(guide).query(xy)[0].reshape(x.shape) - 1.0
    # Keep a shoreline buffer even where the SCL water footprint is narrower.
    coast = lake.buffer(40.0)
    sh.prepare(coast)
    shore = sh.contains_xy(coast, x + g.ORIGIN[0], y + g.ORIGIN[1])
    # Hold all recorded event, built, facility, power and road footprints.
    _, blocked = g.obstacles(None, None, None)
    inside = np.flatnonzero((envelope(x, y) > 0).ravel())
    i, _ = blocked.query(sh.points(xy[inside]), predicate="dwithin", distance=6.0)
    hidden = shore.copy()
    hidden.ravel()[inside[i]] = True
    return road, hidden


def paint(rgb, scl, obs, road, exclude, window):
    """Return independent R8 coverage and vegetation structure, facing north."""
    require(
        scl.ndim == 2
        and rgb.shape == scl.shape + (3,)
        and obs.shape == scl.shape + (2,)
        and road.shape == exclude.shape == window.shape == scl.shape
        and np.all(np.isfinite(rgb))
        and np.all(np.isfinite(road))
        and np.all((window >= 0) & (window <= 1))
        and np.all(obs[..., 0] >= obs[..., 1])
        and np.all((obs >= 0) & (obs <= 9)),
        "Unregistered source fields",
    )
    r, g0, b = np.moveaxis(rgb.astype("f4"), -1, 0)
    valid, high = np.moveaxis(obs.astype("f4"), -1, 0)
    lum = 0.21 * r + 0.72 * g0 + 0.07 * b
    # A hard retreat from any nonvegetation, cloud, water or excluded cell
    # keeps the bilinear footprint wholly inside the eligible region.
    ok = (
        (scl == 4)
        & (g0 >= r + 4)
        & (g0 >= b + 7)
        & (lum <= 112.0)
        & ~exclude
        & (window > 0)
        & (road >= 72)
    )
    ok[[0, -1], :] = False
    ok[:, [0, -1]] = False
    inward = smooth(1.45, 4.6, nd.distance_transform_edt(ok))

    def blur(a):
        return nd.gaussian_filter(a.astype("f4"), 1.65, mode="constant")

    ground = blur(valid * ok)
    forest = blur(high * ok) / np.maximum(ground, 0.001)
    weight = smooth(0.7, 5.0, ground)
    # Beyond the airborne survey the satellite can justify a broad tonal
    # difference only. It never supplies a measured canopy or a 3D placement.
    local = blur(lum * ok) / np.maximum(blur(ok), 0.001)
    inferred = 0.59 * (1 - smooth(47.0, 86.0, local))
    canopy = weight * forest + (1 - weight) * inferred
    cover = inward * window * smooth(72.0, 107.0, road)
    result = np.rint(
        np.stack([cover, np.where(ok, canopy, 0.0)], axis=-1).clip(0, 1) * 255
    ).astype("u1")
    require(not result[~ok].any(), "Non-vegetation support")
    return result


def measure():
    x, y = grid()
    e = x + g.ORIGIN[0]
    n = y + g.ORIGIN[1]
    rgb, scl = sensor(e, n)
    obs, lake = observations(e, n)
    road, exclude = setbacks(x, y, lake)
    field = paint(rgb, scl, obs, road, exclude, envelope(x, y))
    active = field[..., 0] > 0
    require(
        active.any() and np.all(scl[active] == 4) and not exclude[active].any(),
        "Unsafe ridge map",
    )
    return field, {
        "cells": int(active.sum()),
        "with_ground": int((active & (obs[..., 0] >= 3)).sum()),
        "high_majority": int((active & (obs[..., 1] >= 5)).sum()),
        "road_min_m": float(road[active].min()),
    }


def packet(field):
    require(
        field.shape == (HEIGHT, WIDTH, 2)
        and field.dtype == np.uint8
        and not field[[0, -1], :, :].any()
        and not field[:, [0, -1], :].any(),
        "Bad grid border or format",
    )
    raw = field.tobytes()
    compressed = zlib.compress(raw, 6)
    name = hashlib.sha256(compressed).hexdigest() + ".bin"
    return {
        "file": name,
        "bytes": len(compressed),
        "size": len(raw),
        "compressed": True,
    }, compressed


def generate(dest):
    dest = Path(dest).resolve()
    require(
        dest.is_relative_to(HOME.resolve()) and not dest.exists(),
        "New private study needed",
    )
    receipt = g.ar.pinned(g.DETAILED / "summary.json", g.RECEIPT)
    require(
        receipt["mesh_sha256"] == growth_view.MESH
        and g.ac.FRAME == "a4d5ebe7fbf8424ccc68"
        and sha(g.SURVEY / "road.npz")
        == g.ar.pinned(g.ar.B43 / "index.json", g.PREVIEW)["hashes"]["road.npz"],
        "Wrong registered landscape",
    )
    field, stats = measure()
    rec, data = packet(field)
    doc = {
        "version": 1,
        "frame": g.ac.FRAME,
        "mesh": growth_view.MESH,
        "vista": growth_view.VISTA,
        "origin": list(ORIGIN),
        "size": [WIDTH, HEIGHT],
        "cell": CELL,
        "source": SOURCE,
        "sentinel": SENTINEL,
        "sheets": g.av.SHEETS,
        "shore": g.av.SHORE,
        "channels": ["support", "woody"],
        "credit": CREDIT,
        **stats,
        "packet": rec,
    }
    dest.mkdir(parents=True)
    with (dest / rec["file"]).open("xb") as out:
        out.write(data)
    with (dest / "ridge.json").open("x", encoding="utf8") as out:
        json.dump(doc, out, indent=2, allow_nan=False, ensure_ascii=False)
    return doc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    print(generate(parser.parse_args().out))
