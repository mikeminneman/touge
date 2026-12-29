"""Recompute the rock-edge trial from the untouched Build 43 display archive."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix, csgraph, diags
from scipy.spatial import cKDTree

from integrations import verge_sites
from touge import cutbank
from touge.acr import _require

COLLISION = "eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56"
GROUND = "4aacbbcc8928047a94174da7c64c8e4242b85fc868cb228adaf99c469c76e03f"


def unit(v):
    return v / np.maximum(1.0e-12, np.linalg.norm(v, axis=1, keepdims=True))


def slopes(v, f):
    """Estimate the two-pass native slope field before cover and terrain cutting.

    Use local ENU display positions. Separate native lining welds and single
    precision transforms can differ. This is an offline prediction only.
    """
    n = len(v)
    normal = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    normal[normal[:, 2] < 0] *= -1
    area = np.bincount(
        f.ravel(), np.repeat(np.linalg.norm(normal, axis=1) / 6, 3), minlength=n
    )
    sums = np.zeros((n, 3))
    np.add.at(sums, f.ravel(), np.repeat(normal, 3, axis=0))
    links = coo_matrix(
        (np.ones(f.size), (f.ravel(), np.roll(f, 1, axis=1).ravel())), shape=(n, n)
    ).tocsr()
    adjacent = (links + links.T).astype(bool).astype(float)
    mean = diags(1 / np.maximum(1, np.asarray(adjacent.sum(axis=1)).ravel())) @ adjacent
    direction = unit(sums)
    for _ in range(2):
        direction = unit(direction + mean @ direction)
    degrees = np.degrees(np.arccos(np.minimum(1, abs(direction[:, 2]))))
    for step in (35, 55):
        for high in (True, False):
            ix = np.flatnonzero((degrees >= step) == high)
            count, labels = csgraph.connected_components(
                adjacent[ix][:, ix], directed=False
            )
            sizes = np.bincount(labels, area[ix], count)
            degrees[ix[sizes[labels] < 6]] = step + (-0.8 if high else 0.8)
        degrees[abs(degrees - step) < 0.4] = step
    return degrees


def measure(root):
    archive = root / "history/b43"
    scene = json.loads((archive / "index.json").read_bytes())
    ride = json.loads((root / "ride/index.json").read_bytes())
    _require(
        scene["project"] == "skyline"
        and scene["archive"] == 43
        and scene["surface"] == "visual"
        and scene["axes"] == "ENU"
        and scene["frame"] == ride["frame"] == "a4d5ebe7fbf8424ccc68"
        and scene["hashes"]["collision.glb"] == COLLISION
        and [r["sha256"] for r in scene["meshes"] if r["name"] == "ground"] == [GROUND],
        "Unexpected Skyline ground, road or archive",
    )
    positions, tri = verge_sites._mesh(archive, scene, "ground")
    v, ix = np.unique(positions[:, :3], axis=0, return_inverse=True)
    v = v.astype(float)
    f = ix.ravel()[tri]
    d = slopes(v, f)
    trial = cutbank.relax(v, f, d)
    reverse = cutbank.relax(v, f[::-1, ::-1], d)
    fixed = ~trial["movable"]
    _require(
        np.array_equal(reverse["edges"], trial["edges"])
        and np.allclose(reverse["t"], trial["t"], atol=1e-10, rtol=0)
        and np.array_equal(trial["t"][fixed], trial["t0"][fixed]),
        "Reversed, open or shared crossing moved inconsistently",
    )
    path = np.asarray(ride["path"], float)
    _, ip = cKDTree(path[:, 1:3]).query(v[:, :2])
    forward = unit(
        path[np.minimum(ip + 2, len(path) - 1), 1:3] - path[np.maximum(0, ip - 2), 1:3]
    )
    left = np.sum((v[:, :2] - path[ip, 1:3]) * forward[:, ::-1] * [-1, 1], axis=1)
    station = path[ip, 7]
    regions = {"stage": np.ones(len(v), bool)}
    for low, high in ((1194, 1250), (6653, 6683)):
        regions[f"{low}-{high}"] = (
            (station >= low) & (station <= high) & (left > 0) & (left < 14)
        )
    stats = {k: cutbank.measure(v, f, d, trial, mask) for k, mask in regions.items()}
    _require(
        sum(stats[k]["t"]["cuts"] for k in regions if k != "stage") == 505
        and all(
            record["max_m"] <= 0.25
            and record["t"]["cuts"] == record["t0"]["cuts"]
            and record["t"]["over60"] < record["t0"]["over60"]
            for record in stats.values()
        ),
        "Lost cuts, unsupported movement or extra sharp corners",
    )
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root", type=Path, nargs="?", default=Path("site/generated/projects/skyline")
    )
    print(json.dumps(measure(parser.parse_args().root), indent=2))
