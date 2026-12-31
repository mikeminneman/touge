"""Read-only V9 and FY2019 survey at both shoulders of the first 2,200 timed metres."""

from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_field as field
from integrations import growth_limits as gl
from integrations import growth_surface_tone as tone
from integrations import sky_verge_material as bank
from integrations import sky_verge_route as route
from integrations import sky_verge_survey as src
from touge.acr import _require
from touge.project import sha

HOME = Path(".work/skyline/lab/sectors/a")
END = 2200
BIN = 50
OVERLAP = 100
PATH = HOME / "survey.npz"
PIN = "3451c591c2aa2e6eebf72365fcdbbcd78a397ada5bef31d48b22e300f0b83eff"
BINS = tuple((m, side) for m in range(0, END, BIN) for side in ("L", "R"))


def owner(times, left, m, side):
    _require((m, side) in BINS, "Outside Section A")
    return (times >= m) & (times < m + BIN) & (left == (side == "L"))


def sites():
    idx, surface, parking = src.registered()
    source = field.read_sites()
    i = (source["timed"] >= -OVERLAP) & (source["timed"] < END + OVERLAP)
    d = {key: v[i] for key, v in source.items()}
    d["site"] = np.flatnonzero(i)
    path = field.HOME / "limits.npz"
    _require(sha(path) == tone.CLEARANCES, "Changed civil cache")
    with np.load(path) as data:
        _require(
            data["version"].item() == gl.VERSION
            and data["sites"].item() == field.SITE_PIN,
            "Stale clearance order",
        )
        for k in ("hard_m", "soft_m", "pavement_m", "hard_reason", "soft_reason"):
            d[k] = data[k][i]
    xy = d["xy"]
    d["screen"] = route.sample_cells(idx, xy)
    d["parking"] = src.rectangles(xy, parking)
    d["field"] = np.vstack(
        [src.field_values(surface, block) for block in np.array_split(xy, 12)]
    )
    d["reserve"] = route.reserve_fade(xy)
    d["control"] = np.array(idx["id"])
    return d, bank.roots(idx, xy)


def distances(xy, prior):
    """A near trunk is different from the same distance to a blade or shrub.

    Use all three layers including optional plants. Add the sampling tolerance
    to envelopes for packed dimensions and float32 offsets.
    """
    out = {}
    for name, mask in (
        ("any", np.ones(len(prior), bool)),
        ("shrub", prior[:, 4] == 1),
        ("tree", prior[:, 4] == 2),
        ("grass", prior[:, 4] == 0),
        ("strict", prior[:, 5] != 2),
        ("option", prior[:, 5] == 2),
    ):
        rows = prior[mask]
        out[name] = cKDTree(rows[:, :2]).query(xy)[0]
    # Distance to a bounding disc, used for diagnostics only. Accelerate
    # the capped result without assuming the nearest centre is the largest.
    for name, mask in (("canopy", prior[:, 4] == 1), ("low", prior[:, 4] == 0)):
        rows = prior[mask]
        delta = np.full(len(xy), 1.5)
        tree = cKDTree(rows[:, :2])
        reach = delta[0] + np.max(rows[:, 2]) + 0.01
        for ids in np.array_split(np.arange(len(xy)), 15):
            pairs = cKDTree(xy[ids]).sparse_distance_matrix(
                tree, reach, output_type="ndarray"
            )
            np.minimum.at(
                delta, ids[pairs["i"]], pairs["v"] - rows[pairs["j"], 2] - 0.005
            )
        out[name] = delta
    return out


def read():
    _require(sha(PATH) == PIN, "Changed Section A register")
    with np.load(PATH) as raw:
        return dict(raw)


def prepare():
    _require(not PATH.exists(), "Protected Section A survey")
    d, prior = sites()
    print(len(prior), len(d["xy"]), flush=True)
    d.update(distances(d["xy"], prior))
    HOME.mkdir(parents=True, exist_ok=True)
    with PATH.open("xb") as f:
        np.savez_compressed(f, **d, prior=prior)
    print(sha(PATH), flush=True)


if __name__ == "__main__":
    prepare()
