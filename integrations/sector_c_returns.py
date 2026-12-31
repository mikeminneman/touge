"""Private, sequential check below the upper canopy using the registered LP sheets.

Class 1 can include structures. Use repeated returns in distinct quarter-metre
subcells and require matching class 2 soil. The heights constrain an optional
visual shape. They cannot establish species or individual stem locations.
"""

import json
import zipfile
from pathlib import Path

import laspy
import numpy as np

from integrations import sector_c_sites as sites
from scripts import art_hills
from touge.acr import _require
from touge.project import sha

SOURCE = "ab23a1e37f97f38ce0f548ebb02945dd35cbe9afd637360492f68d4fb88ff1d0"
BANDS = ("low", "understory", "middle", "upper")


def support(ids, alt, cell, n):
    """Require three spatially different hits. One beam cannot define a height."""
    result = {}
    for name, minimum, maximum in zip(
        BANDS, (0.15, 0.8, 0.8, 4), (0.8, 2.25, 4, 45), strict=True
    ):
        take = (alt >= minimum) & (alt < maximum)
        columns = np.zeros((n, 16), dtype=float)
        np.maximum.at(columns, (ids[take], cell[take]), alt[take])
        result[name] = np.count_nonzero(columns, axis=1)
        result[name + "_m"] = np.partition(columns, -3, axis=1)[:, -3]
    return result


def measure(source, code, keys, planes):
    """Read a single 400 x 300 m sheet in bounded chunks and discard points."""
    origin = art_hills.origin(code)
    index = np.full(art_hills.GRID, -1, dtype=int)
    index[tuple((keys - origin).T)] = np.arange(len(keys))
    centre = keys + 0.5
    ids = []
    height = []
    piece = []
    ground = np.zeros(len(keys), "i8")
    error = np.zeros(len(keys))
    ss = np.zeros(len(keys))
    with (
        zipfile.ZipFile(source) as archive,
        archive.open(code + ".las") as file,
        laspy.open(file) as reader,
    ):
        for points in reader.chunk_iterator(240000):
            p = np.column_stack([points.x, points.y])
            x, y = np.floor(p - origin).astype(int).T
            row = index[x.clip(0, 399), y.clip(0, 299)]
            present = art_hills.owned(x, y) & (row >= 0)
            if not np.any(present):
                continue
            root = row[present]
            delta = p[present] - centre[root]
            dz = (
                np.asarray(points.z)[present]
                - planes[root, 0]
                - (planes[root, 1:] * delta).sum(1)
            )
            labels = np.asarray(points.classification)[present]
            soil = labels == 2
            ground += np.bincount(root[soil], minlength=len(keys))
            error += np.bincount(root[soil], dz[soil], minlength=len(keys))
            ss += np.bincount(root[soil], dz[soil] ** 2, minlength=len(keys))
            cover = labels == 1
            ids.append(root[cover])
            height.append(dz[cover])
            bucket = np.floor((delta[cover] + 0.5) * 4).astype(int)
            piece.append(bucket[:, 0] * 4 + bucket[:, 1])
    _require(len(ids) > 0, "Missing survey samples")
    result = support(
        np.concatenate(ids), np.concatenate(height), np.concatenate(piece), len(keys)
    )
    return {
        **result,
        "soil": ground,
        "bias": error / np.maximum(1, ground),
        "rms": np.sqrt(ss / np.maximum(1, ground)),
    }


def main():
    folder = sites.HOME
    _require(
        sha(folder / "prospects.npz") == SOURCE, "Unexpected candidate registration"
    )
    with np.load(folder / "prospects.npz") as initial:
        xy = initial["xy"] + sites.ORIGIN[:2]
    keys, inverse = np.unique(np.floor(xy).astype(int), axis=0, return_inverse=True)
    grid, field = sites.sites.read_evidence()
    layers = grid.index(keys + 0.5)
    _require(
        np.all(layers >= 0) and np.all(field[layers]["ok"]),
        "Missing registered soil plane",
    )
    planes = np.column_stack([field[name][layers] for name in ("height", "u", "v")])
    g = sites.banks.hills.g
    registry = g.ar.pinned(g.av.HOME / "sheets.json", g.av.SHEETS)
    samples = {}
    digests = {}
    owners = np.zeros(len(keys), int)
    for code, record in sorted(registry.items()):
        here = art_hills.owned(*(keys - art_hills.origin(code)).T)
        if not here.any():
            continue
        path = (
            Path("data/raw/2019/LP/Ground/08") / code[2:4] / code[4:6] / (code + ".zip")
        )
        _require(sha(path) == record["raw"], "Unrecognized survey sheet")
        digests[code] = record["raw"]
        owners += here
        data = measure(path, code, keys[here], planes[here])
        for key, values in data.items():
            if key not in samples:
                samples[key] = np.zeros(len(keys), dtype=values.dtype)
            samples[key][here] = values
        print(code, int(here.sum()), flush=True)
    _require(np.all(owners == 1), "Unresolved ALS sheet ownership")
    target = folder / "returns.npz"
    np.savez_compressed(target, **{k: v[inverse] for k, v in samples.items()})
    records = {
        "prospects": SOURCE,
        "ground": sites.sites.EVIDENCE,
        "sha256": sha(target),
        "sheets": digests,
        "cells": len(keys),
        "supported": {k: int((samples[k] >= 3).sum()) for k in BANDS},
    }
    (folder / "returns.json").write_text(
        json.dumps(records, indent=2) + "\n", encoding="utf8"
    )
    print(records["supported"], records["sha256"])


if __name__ == "__main__":
    main()
