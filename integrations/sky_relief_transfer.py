"""Dry run a second guide on the same surveyed metre lattice.

Read-only. No viewer page exported. Other regions need their own registered
sensor, upper-return and exclusion grids. Missing evidence never enables cells.
"""

import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import sky_relief as relief
from integrations import sky_relief_review as review
from scripts.ground_survey import require
from touge.project import sha

ROUTES = ("hakone", "hakonepass", "minami", "shakushi", "nagao", "ashinoko")
# The distance field tapers out after 3.2 cells. Edge samples are deliberately zero.
HALO = 4
REACH = 1250


def window(xy, anchor, shape, reach):
    """Enclose a dense projected guide on a common 20 m source lattice, rows northwards."""
    require(
        xy.ndim == 2
        and xy.shape[1] == 2
        and len(xy) > 1
        and np.isfinite(xy).all()
        and np.max(np.linalg.norm(np.diff(xy, axis=0), axis=1)) < 2.0,
        "Sparse or non-metric guide",
    )
    require(
        len(shape) == 2
        and np.asarray(anchor).shape == (2,)
        and np.isfinite(anchor).all()
        and 255 <= reach <= 4150,
        "Bad projected grid",
    )
    cell = relief.CELL
    low = np.floor((xy.min(0) - reach - anchor) / cell).astype(int) - HALO
    high = np.ceil((xy.max(0) + reach - anchor) / cell).astype(int) + HALO
    require(
        np.all(low >= 0) and np.all(high <= shape[::-1]), "Unregistered source extent"
    )
    return (slice(low[1], high[1]), slice(low[0], high[0]))


def centres(bounds, anchor):
    x, y = [np.arange(b.start, b.stop) for b in bounds[::-1]]
    return (np.stack(np.meshgrid(x, y), axis=-1) + 0.5) * relief.CELL + anchor


def tiled(data, width, halo=HALO):
    require(width >= 8 and halo >= HALO, "Insufficient neighbour context")
    height, across = data["valid"].shape
    require(all(v.shape == (height, across) for v in data.values()), "Inputs differ")
    result = np.zeros((height, across, 2), "u1")
    for row in range(0, height, width):
        for col in range(0, across, width):
            y = max(0, row - halo)
            x = max(0, col - halo)
            view = np.s_[y : row + width + halo, x : col + width + halo]
            page = relief.paint(**{k: v[view] for k, v in data.items()})
            dest = result[row : row + width, col : col + width]
            dest[:] = page[
                row - y : row - y + dest.shape[0], col - x : col - x + dest.shape[1]
            ]
    return result


def recheck(data, xy, anchor, reach=REACH):
    bounds = window(xy, anchor, data["valid"].shape, reach)
    en = centres(bounds, anchor)
    # Restrict the second registration to the new guide. Keep the old no-go
    # envelopes and distance setbacks, even when a branch crosses the crop.
    inputs = {k: v[bounds].copy() for k, v in data.items()}
    dt = cKDTree(xy[::2]).query(en.reshape(-1, 2))[0].reshape(en.shape[:2])
    inputs["road"] = np.minimum(inputs["road"], dt - 5.0)
    inputs["blocked"] |= dt > reach
    result = relief.paint(**inputs)
    active = result[:, :, 0] > 0
    require(
        not np.any(active & ((dt < 115) | (dt > reach)))
        and not np.any(active & (data["blocked"][bounds] | ~data["valid"][bounds])),
        "Secondary envelope leaked",
    )
    require(np.array_equal(result, tiled(inputs, 32)), "Internal seam")
    return {
        "shape_en": list(active.shape[::-1]),
        "first_centre_en_m": en[0, 0].tolist(),
        "qualified_cells": int(active.sum()),
        "with_at_least_6_ground_samples": int((active & (inputs["ground"] >= 6)).sum()),
        "closest_m": round(float(dt[active].min()), 2) if active.any() else None,
        "page_sha256": hashlib.sha256(result.tobytes()).hexdigest(),
    }


def proof():
    require(sha(relief.SOURCE) == review.SOURCE, "Different registered input cache")
    with np.load(relief.SOURCE) as raw:
        data = dict(raw)
    # Byte identity on the actual primary page before using a subwindow.
    page = tiled(data, 96)
    require(
        relief.packet(page)[0]
        == review.read(relief.HOME / "relief.json", review.CONFIG)["packet"],
        "Tiled master differs",
    )
    anchor = relief.g.ORIGIN[:2] + relief.ORIGIN
    trials = {}
    for name in ROUTES:
        folder = Path("data/processed") / name
        require(
            json.loads((folder / "generation.json").read_bytes())["project"] == name,
            "Wrong route",
        )
        with np.load(folder / "road.npz") as road:
            result = recheck(data, road["xy"], anchor)
        trials[name] = {"road_sha256": sha(folder / "road.npz"), **result}
    return {
        "scope": "guide fit and registered overlap only",
        "reach_m": REACH,
        "source": review.SOURCE,
        "cell_m": relief.CELL,
        "projected_crs": "EPSG:6676, east/north",
        "trials": trials,
    }


if __name__ == "__main__":
    result = proof()
    path = relief.HOME / "transfer.json"
    if path.exists():
        require(json.loads(path.read_bytes()) == result, "Different route replay")
    else:
        with path.open("x", encoding="utf8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
    for key, row in result["trials"].items():
        print(key, row["shape_en"], row["qualified_cells"], row["closest_m"])
