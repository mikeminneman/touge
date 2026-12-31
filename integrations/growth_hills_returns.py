"""Optional one-reader, low-memory measurement of upper edges on low vegetation.

The previous 1 m census separates high returns (>=4 m) but does not tell
us whether the top of a thicket is 0.9 or 3 m. Keep the third highest class
1 height above the same observed class 2 mean. Only sample repeated 0.8–4 m
cells with no repeated high returns. Do not download or modify source data.
"""

import hashlib
import zipfile
from pathlib import Path

import laspy
import numpy as np

from integrations import growth_hills_data as g
from scripts import art_hills
from scripts.ground_survey import require
from touge.project import sha


def third(idx, levels, total, upper):
    """Merge the largest three heights per cell from a new chunk."""
    # Sort by cell, then height. At most three observations per cell
    # survive a chunk. The merge below is independent of chunk order.
    if not len(idx):
        return
    order = np.lexsort((levels, idx))
    sorted_ids = idx[order]
    end = np.flatnonzero(np.r_[sorted_ids[:-1] != sorted_ids[1:], True])
    ids = sorted_ids[end]
    exact = np.full((len(ids), 3), -np.inf)
    for i in range(3):
        valid = (end >= i) & (sorted_ids[(end - i).clip(min=0)] == ids)
        exact[valid, i] = levels[order[end[valid] - i]]
    upper[ids] = np.partition(np.hstack((upper[ids], exact)), 3, axis=1)[:, 3:]
    total += np.bincount(idx, minlength=len(total))


def measure(code, source, obs):
    lower = art_hills.origin(code)
    n = art_hills.N
    count = np.zeros(n, "i8")
    z = np.zeros(n)
    total = np.zeros(n, "i8")
    upper = np.full((n, 3), -np.inf)
    target = obs[:, :, 2].ravel().astype(bool) & ~obs[:, :, 3].ravel().astype(bool)
    with (
        zipfile.ZipFile(source) as f,
        f.open(code + ".las") as raw,
        laspy.open(raw) as las,
    ):
        for p in las.chunk_iterator(180000):
            x, y = (
                np.floor(np.asarray(a) - b).astype("i4")
                for a, b in zip((p.x, p.y), lower, strict=True)
            )
            owned = art_hills.owned(x, y)
            ids = x * 300 + y
            valid = owned & target[ids.clip(0, n - 1)]
            label = np.asarray(p.classification)
            soil = valid & (label == 2)
            other = valid & (label == 1)
            altitude = np.asarray(p.z)
            count += np.bincount(ids[soil], minlength=n)
            z += np.bincount(ids[soil], weights=altitude[soil], minlength=n)
            third(ids[other], altitude[other], total, upper)
    require(
        ((count[target] >= 3) & (total[target] >= 3)).all(), "Missing repeated returns"
    )
    rise = upper[target].min(axis=1) - z[target] / count[target]
    require((rise >= 0.7999).all(), "Inconsistent support heights")
    result = np.zeros(n, "<u2")
    # Tall outliers or unknown returns do not grant a 4 m thicket.
    result[target] = np.where(rise < 4, np.floor(rise * 1000), 0).astype("u2")
    return result.reshape(art_hills.GRID)


def generate(folder):
    registry = g.ar.pinned(g.av.HOME / "sheets.json", g.av.SHEETS)
    folder.mkdir(exist_ok=True, parents=True)
    digest = hashlib.sha256()
    for code, rec in sorted(registry.items()):
        dest = folder / (code + ".npy")
        if not dest.exists():
            source = (
                Path("data/raw/2019/LP/Ground/08")
                / code[2:4]
                / code[4:6]
                / (code + ".zip")
            )
            file = g.av.HOME / (code + ".npz")
            require(
                sha(source) == rec["raw"] and sha(file) == rec["cache"],
                "Unexpected survey input",
            )
            with np.load(file) as f:
                a = measure(code, source, f["data"])
            with dest.open("xb") as out:
                np.save(out, a, allow_pickle=False)
            print(code, np.count_nonzero(a), flush=True)
        digest.update((code + sha(dest)).encode())
    print(digest.hexdigest())


if __name__ == "__main__":
    generate(g.ROOT / "strata")
