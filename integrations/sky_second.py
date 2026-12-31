"""Second wooded hillside study, registered to the 7.4–9.15 km camera survey.

Only prepares an independent local RG8 preview. No changes to the road,
existing stand, camera receipts, planting, packaged materials or caller.
"""

import hashlib
import json
import zlib

import numpy as np
from scipy.spatial import cKDTree

from integrations import sky_stand as first
from scripts.ground_survey import require

OUT = first.P.parent / "second"
ORIGIN = (832, -6704)
SIZE = (288, 384)
STEP = first.STEP
EXTENT = np.array(SIZE) * STEP
DRIVE = "f649ccc00ae4b7348f3d0b987c082e4d558259fccae302b920a3300675f4a409"
MESH = "6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"
MANIFEST = "9d9860ffdca6ee4ad0644f90407e579d623b04ba766c70d31dff8a1ff6642842"
# Centres of 64 m squares in local EN with at least six supported crossings
# from at least three distinct stations. They limit the extent, never grant
# support. Every output texel must independently pass the original ground tests.
FOCUS = (
    (1120, -5984),
    (1120, -5920),
    (1120, -5792),
    (1184, -5792),
    (1184, -5728),
    (1184, -5664),
    (1184, -5600),
    (1184, -5536),
    (1184, -5408),
    (1248, -6240),
    (1248, -5536),
    (1312, -6112),
    (1312, -6048),
    (1312, -5984),
    (1312, -5920),
    (1376, -6432),
    (1376, -6368),
    (1376, -6112),
    (1376, -6048),
    (1376, -5216),
    (1440, -6368),
    (1504, -6368),
    (1568, -6432),
    (1632, -6496),
    (1696, -6560),
    (1696, -6496),
    (1760, -6624),
    (1760, -6560),
)
BAND = (60, 170)
DATA = first.data


def grid():
    y, x = np.indices(SIZE[::-1])
    return np.dstack((x, y)) * STEP + np.array(ORIGIN) + STEP / 2


def screen_focus(rows):
    """Summarise local east, north and timed station in m. Pool both shoulders."""
    a = np.asarray(rows, dtype=float)
    require(
        a.ndim == 2 and a.shape[1] == 3 and len(a) > 0 and np.isfinite(a).all(),
        "Invalid crossing evidence",
    )
    require(
        np.all((a[:, 2] >= 7400) & (a[:, 2] < 9150) & (a[:, 2] % 50 == 0)),
        "Unregistered camera",
    )
    cells, group, counts = np.unique(
        np.floor(a[:, :2] / 64).astype(int),
        axis=0,
        return_inverse=True,
        return_counts=True,
    )
    return tuple(
        tuple(map(int, cell * 64 + 32))
        for j, cell in enumerate(cells)
        if counts[j] >= 6 and len(np.unique(a[group == j, 2])) >= 3
    )


def observations():
    """Sample the captured one-metre cells at their actual LAS centres across sheets."""
    xy = grid().reshape(-1, 2)
    en = xy + DATA.ORIGIN[:2]
    good = np.ones(len(xy), bool)
    cols = []
    for dx in (-2, 2):
        for dy in (-2, 2):
            rgb, scl = first.ridge.sensor(*(en + [dx, dy]).T)
            r, g, b = rgb.astype(float).T
            good &= (
                (scl == 4) & (g >= r + 3) & (g >= b + 7) & ((rgb @ first.s.LUMA) < 145)
            )
            cols.append(rgb @ first.s.LUMA)
    sums = np.zeros((len(xy), 4), "f8")
    samples = first.centres(DATA.ORIGIN[:2])
    for ll, (_, _, cells, tops) in DATA.sheets().items():
        k = np.flatnonzero(((en - ll >= -2) & (en - ll < [402, 302])).all(1))
        if not len(k):
            continue
        ij = np.floor(en[k, None, :] - ll + samples).astype(int)
        a, b = np.nonzero(((ij >= 0) & (ij < [400, 300])).all(2))
        i, j = ij[a, b].T
        valid, mid, high = cells[i, j][:, [0, 2, 3]].T
        np.add.at(sums, k[a], np.column_stack([valid, mid, high, high * tops[i, j]]))
    count, mid, high, top = sums.T
    # Keep the full interpolation footprint away from the entire guide, not just its samples.
    guide = DATA.ac.path()[:, 1:3].astype("<f8")
    require(
        hashlib.sha256(guide.tobytes()).hexdigest() == first.GUIDE, "Road guide changed"
    )
    _, obstacles = DATA.obstacles(None, None, None)
    blocked = first.blocked_cells(xy, guide, obstacles)
    rows = {
        "valid": count,
        "mid": mid,
        "high": high,
        "top": top / np.maximum(1, high),
        "blocked": blocked,
        "green": good,
        "lum": np.mean(cols, 0),
    }
    return {key: val.reshape(SIZE[::-1]) for key, val in rows.items()}


def mask(data):
    """Apply the registered first recipe unchanged and taper inside this second area."""
    xy = grid()
    require(np.all(xy[:, :, 1] + STEP < first.ORIGIN[1]), "Original stand overlaps")
    require(
        set(data) == {"valid", "mid", "high", "top", "blocked", "green", "lum"}
        and all(v.shape == SIZE[::-1] for v in data.values()),
        "Incorrect support layout",
    )
    margin = np.minimum(xy - ORIGIN, np.array(ORIGIN) + EXTENT - xy).min(2)
    # Reuse the original exact kernel and its validation on a zero-support border.
    pad = tuple((0, m - n) for m, n in zip(first.SHAPE, SIZE[::-1], strict=True))
    arr = {key: np.pad(a, pad) for key, a in dict(data, margin=margin).items()}
    base = first.paint(**arr)[: SIZE[1], : SIZE[0]]
    distance = cKDTree(FOCUS).query(xy)[0]
    gain = 1 - first.smooth(*BAND, distance)
    image = np.rint(base * gain[:, :, None]).astype("u1")
    require(
        not image[(distance >= BAND[1]) | data["blocked"] | (margin <= STEP)].any(),
        "Outside focus area",
    )
    require((image[:, :, 1] <= image[:, :, 0]).all(), "Bad relief mask")
    return image


def describe(image):
    require(
        image.shape == (*SIZE[::-1], 2) and image.dtype == np.uint8, "Wrong RG8 layout"
    )
    buf = zlib.compress(image.tobytes(), 9)
    receipt = {
        "version": 1,
        "frame": first.FRAME,
        "mesh": MESH,
        "origin": list(ORIGIN),
        "size": list(SIZE),
        "cell": STEP,
        "extent": EXTENT.tolist(),
        "source": first.ridge.SOURCE,
        "sentinel": first.ridge.SENTINEL,
        "sheets": DATA.av.SHEETS,
        "heights": DATA.HEIGHTS,
        "guide": first.GUIDE,
        "cameras": DRIVE,
        "windows": len(FOCUS),
        "taper_m": list(BAND),
        "channels": ["upper_cover", "premultiplied_relief"],
        "credit": first.ridge.CREDIT,
        "cells": int((image[:, :, 0] > 0).sum()),
        "packet": {
            "file": hashlib.sha256(buf).hexdigest() + ".bin",
            "size": image.nbytes,
            "bytes": len(buf),
            "compressed": True,
        },
    }
    return receipt, buf


def checked(receipt, buf):
    raw = json.dumps(receipt, indent=2, ensure_ascii=False, allow_nan=False).encode(
        "utf-8"
    )
    require(
        hashlib.sha256(raw).hexdigest() == MANIFEST, "Second stand registration drift"
    )
    require(
        receipt["packet"]["file"] == hashlib.sha256(buf).hexdigest() + ".bin"
        and len(buf) == receipt["packet"]["bytes"],
        "Second packet drift",
    )
    return raw


def save():
    control = first.s.camera.trace.control()
    require(
        control["frame"] == first.FRAME and control["mesh"] == MESH, "Changed terrain"
    )
    require(
        first.sha(OUT.parent.parent / "drive01" / "report.json") == DRIVE,
        "Changed camera set",
    )
    receipt, buf = describe(mask(observations()))
    raw = checked(receipt, buf)
    OUT.mkdir(parents=True, exist_ok=True)
    files = [(OUT / receipt["packet"]["file"], buf), (OUT / "second.json", raw)]
    for path, blob in files:
        require(
            not path.exists() or path.read_bytes() == blob, "Conflicting local data"
        )
    for path, blob in files:
        if not path.exists():
            with path.open("xb") as out:
                out.write(blob)
    print("Second", MANIFEST, receipt["cells"], receipt["packet"])


if __name__ == "__main__":
    save()
