"""Local preview only. Read registered Skyline evidence. No changes to source packets."""

import hashlib
import json
import zlib

import numpy as np
import shapely as sh
from scipy import ndimage as nd

from integrations import growth_hills_data as data
from integrations import growth_ridge as ridge
from integrations import sky_distance as s
from scripts.ground_survey import require
from touge.project import sha

P = ridge.HOME.parent / "lab" / "relief" / "stands"
GUIDE = "e45e0003b82b6e48432d81d069834f3392f146dd047b682f53b37588b4ab8134"
MANIFEST = "17b8ead8536cc698e6401f92b3cb1b90313256337f31efb329e58d5cac87eec0"
SIZE = (320, 448)
STEP = 4
ORIGIN = (-64, -4832)
EXTENT = np.array(SIZE) * STEP
smooth = s.smooth
FRAME = "a4d5ebe7fbf8424ccc68"
SHAPE = SIZE[::-1]


def grid():
    y, x = np.indices(SHAPE)
    return np.dstack((x, y)) * STEP + np.array(ORIGIN) + STEP / 2


def blocked_cells(xy, guide, obstacles):
    """Keep every texel's bilinear footprint away from the guide and all holds."""
    require(
        xy.ndim == 2
        and xy.shape[1] == 2
        and guide.ndim == 2
        and guide.shape[1] == 2
        and len(guide) >= 2
        and np.isfinite(xy).all()
        and np.isfinite(guide).all(),
        "Malformed ground registration",
    )
    safety = sh.box(*(xy - STEP).T, *(xy + STEP).T)
    road = sh.STRtree(sh.linestrings(np.stack([guide[:-1], guide[1:]], axis=1)))
    blocked = np.zeros(len(xy), bool)
    blocked[road.query(safety, predicate="dwithin", distance=9.0)[0]] = True
    blocked[obstacles.query(safety, predicate="intersects")[0]] = True
    return blocked


def centres(origin):
    """Select 16 ground centres from the absolute LAS metre grid per output cell."""
    shift = (np.floor(origin) + 0.5) - origin
    offsets = np.arange(-2, 2) + (shift[:, None] < 0).astype(int) + shift[:, None]
    samples = np.stack(np.meshgrid(*offsets), axis=-1).reshape(16, 2)
    require(((samples >= -2) & (samples < 2)).all(), "Invalid sample centres")
    return samples


def evidence():
    xy = grid().reshape(-1, 2)
    en = xy + data.ORIGIN[:2]
    good = np.ones(len(xy), bool)
    cols = []
    for dx in (-2, 2):
        for dy in (-2, 2):
            rgb, scl = ridge.sensor(*(en + [dx, dy]).T)
            r, g, b = rgb.astype(float).T
            good &= (scl == 4) & (g >= r + 3) & (g >= b + 7) & ((rgb @ s.LUMA) < 145)
            cols.append(rgb @ s.LUMA)
    # Full bilinear square against all road segments and existing holds, including marked clearings.
    guide = data.ac.path()[:, 1:3].astype("<f8")
    require(hashlib.sha256(guide.tobytes()).hexdigest() == GUIDE, "Road guide changed")
    _, obstacles = data.obstacles(None, None, None)
    blocked = blocked_cells(xy, guide, obstacles)
    # A footprint touching the outside of the study does not qualify.
    margin = np.min(np.minimum(xy - ORIGIN, np.array(ORIGIN) + EXTENT - xy), axis=1)
    # Align the absolute 1 m LP cell centres with the stage's 4 m world lattice.
    samples = centres(data.ORIGIN[:2])
    valid = np.zeros(len(xy), np.uint8)
    high = valid.copy()
    mid = valid.copy()
    height = np.zeros(len(xy))
    for ll, (_, _, cells, tops) in data.sheets().items():
        k = np.flatnonzero(((en - ll >= -2) & (en - ll < [402, 302])).all(1))
        if not len(k):
            continue
        ij = np.floor(en[k, None, :] - ll + samples).astype(int)
        a, b = np.nonzero(((ij >= 0) & (ij < [400, 300])).all(2))
        i, j = ij[a, b].T
        idx = k[a]
        for col, array in [(0, valid), (2, mid), (3, high)]:
            np.add.at(array, idx, cells[i, j, col])
        np.add.at(height, idx, tops[i, j] * cells[i, j, 3])
    require(
        np.all(valid <= 16) and np.all(high <= valid) and np.all(mid <= valid),
        "Invalid LAS registration",
    )
    return {
        name: arr.reshape(SHAPE)
        for name, arr in {
            "valid": valid,
            "high": high,
            "mid": mid,
            "top": height / np.maximum(1, high),
            "green": good,
            "lum": np.mean(cols, 0),
            "blocked": blocked,
            "margin": margin,
        }.items()
    }


def paint(valid, high, mid, top, green, lum, blocked, margin):
    for a in [valid, high, mid, top, green, lum, blocked, margin]:
        require(a.shape == SHAPE and np.isfinite(a).all(), "Invalid source")
    require(
        green.dtype == bool
        and blocked.dtype == bool
        and np.all(valid >= 0)
        and np.all(high >= 0)
        and np.all(mid >= 0),
        "Invalid evidence",
    )
    require(
        np.all(high <= valid)
        and np.all(valid <= 16)
        and np.all(mid <= valid)
        and np.all((top >= 0) & (top <= 45)),
        "Invalid cover",
    )
    ok = (
        green
        & ~blocked
        & (valid >= 8)
        & (high >= 6)
        & (high >= 0.50 * valid)
        & (top >= 4)
        & (margin > STEP)
    )
    fill = high / np.maximum(valid, 1)

    # Soften local height variation without inventing a top in any missing cell.
    def avg(v, sigma):
        return nd.gaussian_filter(
            np.where(ok, v, 0.0), sigma, mode="constant"
        ) / np.maximum(
            0.0001, nd.gaussian_filter(ok.astype(float), sigma, mode="constant")
        )

    recent = avg(top, 0.72)
    broad = avg(top, 3.2)
    density = avg(fill, 1.55)
    coverage = (0.38 + 0.62 * smooth(0.46, 0.91, fill)) * (
        0.69 + 0.31 * smooth(0.55, 0.95, density)
    )
    intensity = ok * coverage * smooth(4, 93, margin)
    # Relative crest and neighbourhood canopy height. No cross-filling unsupported cells.
    tone = np.clip(
        0.42
        + 0.18 * (smooth(5, 16, broad) - 0.5)
        + 0.095 * (recent - broad)
        + 0.046 * (top - recent)
        + 0.10 * (smooth(45.0, 105.0, lum) - 0.5),
        0.02,
        0.98,
    )
    out = np.rint(255 * np.dstack([intensity, intensity * tone])).astype("u1")
    require((out[~ok] == 0).all() and (out[:, :, 1] <= out[:, :, 0]).all(), "Hold leak")
    return out


def propose():
    doc = s.camera.trace.control()
    require(doc["frame"] == FRAME, "Frame changed")
    d = evidence()
    values = paint(**d)
    raw = values.tobytes()
    buf = zlib.compress(raw, 9)
    file = hashlib.sha256(buf).hexdigest() + ".bin"
    info = {
        "version": 1,
        "frame": doc["frame"],
        "mesh": doc["mesh"],
        "origin": list(ORIGIN),
        "size": list(SIZE),
        "cell": STEP,
        "extent": EXTENT.tolist(),
        "source": ridge.SOURCE,
        "sentinel": ridge.SENTINEL,
        "sheets": data.av.SHEETS,
        "heights": data.HEIGHTS,
        "guide": GUIDE,
        "channels": ["upper_cover", "premultiplied_relief"],
        "credit": ridge.CREDIT,
        "cells": int((values[:, :, 0] > 0).sum()),
        "packet": {
            "file": file,
            "size": len(raw),
            "bytes": len(buf),
            "compressed": True,
        },
    }
    return info, buf, values, d


def checked(info, buf):
    raw = json.dumps(info, indent=2, ensure_ascii=False, allow_nan=False).encode(
        "utf-8"
    )
    require(hashlib.sha256(raw).hexdigest() == MANIFEST, "Stand registration drift")
    require(
        info["packet"]["file"] == hashlib.sha256(buf).hexdigest() + ".bin"
        and len(buf) == info["packet"]["bytes"],
        "Stand packet drift",
    )
    return raw


def save():
    info, buf, values, d = propose()
    raw = checked(info, buf)
    P.mkdir(parents=True, exist_ok=True)
    for path, obj in [(P / info["packet"]["file"], buf), (P / "stand.json", raw)]:
        if path.exists():
            require(path.read_bytes() == obj, "Registration drift")
        else:
            with path.open("xb") as out:
                out.write(obj)
    print("receipt", sha(P / "stand.json"), "active", info["cells"], info["packet"])
    return info, values, d


if __name__ == "__main__":
    save()
