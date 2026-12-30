"""Offline, single-owner forest evidence over registered regional survey sheets.

No network reads. Inputs remain in the survey store. Class 1 may include
structures. Store support for a surface treatment only, never geometry.
"""

import argparse
import json
import zipfile
from pathlib import Path

import laspy
import numpy as np

from scripts.ground_survey import require
from touge import survey
from touge.project import sha

GRID = (400, 300)
N = GRID[0] * GRID[1]


def origin(code):
    """Lower left of a 400 by 300 m FY2019 sheet in EPSG:6676 east, north."""
    if not (len(code) == 8 and code[:2] == "08" and code[4:].isdigit()):
        raise ValueError("Unexpected survey sheet name")
    i = (ord(code[3]) - ord("A") - 4) * 100 + int(code[5]) * 10 + int(code[7])
    j = (ord(code[2]) - ord("A") - 10) * 100 + int(code[4]) * 10 + int(code[6])
    require(survey.sheet(i, j) == code, "Invalid grid address")
    return np.array([i * 400, -(j + 1) * 300])


def classify(count, z, z2, ids, upper, tops=None):
    """A 1 m cell cannot borrow ground or repeated returns from its neighbour.

    Reject steep/uncertain ground in this coarser visual pass. Require several
    repeatedly high cells for the neighbourhood treatment downstream.
    """
    mean = z / np.maximum(1, count)
    var = z2 / np.maximum(1, count) - mean**2
    valid = (count >= 3) & (var <= 0.36)
    rising = np.zeros((3, len(count)), dtype="u4")
    for start in range(0, len(ids), 500000):
        part = slice(start, start + 500000)
        ii = ids[part]
        dh = upper[part] - mean[ii]
        if tops is not None:
            canopy = (dh >= 4.0) & (dh < 45.0)
            np.maximum.at(tops, ii[canopy], dh[canopy])
        for layer, lo, hi in zip(
            rising, (0.20, 0.8, 4.0), (0.8, 4.0, 45.0), strict=True
        ):
            layer += np.bincount(
                ii[(dh >= lo) & (dh < hi)], minlength=len(count)
            ).astype("u4")
    return np.column_stack(
        [
            valid,
            valid & (rising[0] >= 3),
            valid & (rising[1] >= 3),
            valid & (rising[2] >= 3),
        ]
    ).astype("u1")


def owned(x, y):
    """Small edge overlaps stay with their owning sheet. Do not clamp or shift."""
    return (x >= 0) & (y >= 0) & (x < GRID[0]) & (y < GRID[1])


def field(code, file, tops=None):
    lower = origin(code)
    count = np.zeros(N, dtype="u4")
    z, z2 = np.zeros((2, N))
    first = 0
    outside = 0
    with (
        zipfile.ZipFile(file) as src,
        src.open(code + ".las") as raw,
        laspy.open(raw) as r,
    ):
        h = r.header
        size = h.point_count
        require(
            0 < size < 80000000
            and np.all(h.mins[:2] >= lower - 0.10)
            and np.all(h.maxs[:2] <= lower + GRID + 0.10),
            "Sheet extent or units do not match",
        )
        ids = np.empty(size, dtype="i4")
        upper = np.empty(size, dtype="f4")
        for points in r.chunk_iterator(500000):
            x, y = (
                np.floor(np.asarray(points.x) - lower[0]).astype(int),
                np.floor(np.asarray(points.y) - lower[1]).astype(int),
            )
            local = owned(x, y)
            outside += int((~local).sum())
            k = x * 300 + y
            height = np.asarray(points.z)
            labels = np.asarray(points.classification)
            ground = (labels == 2) & local
            idx = k[ground]
            count += np.bincount(idx, minlength=N).astype("u4")
            z += np.bincount(idx, weights=height[ground], minlength=N)
            z2 += np.bincount(idx, weights=height[ground] ** 2, minlength=N)
            other = (labels == 1) & local
            end = first + int(other.sum())
            ids[first:end] = k[other]
            upper[first:end] = height[other]
            first = end
    coverage = classify(count, z, z2, ids[:first], upper[:first], tops)
    return coverage.reshape(*GRID, 4), size, outside


def prepare(codes, output):
    output.mkdir(exist_ok=True, parents=True)
    meta = {}
    for code in sorted(codes):
        origin(code)
        path = (
            survey.RAW
            / "2019/LP/Ground"
            / code[:2]
            / code[2:4]
            / code[4:6]
            / (code + ".zip")
        )
        digest = sha(path)
        dest = output / (code + ".npz")
        if dest.is_file():
            with np.load(dest) as f:
                require(
                    f["sha"].item() == digest and f["schema"].item() == 1,
                    "Outdated forest sheet",
                )
                coverage = f["data"]
                n = int(f["returns"].item())
                outside = int(f["outside"].item()) if "outside" in f.files else 0
        else:
            coverage, n, outside = field(code, path)
            require(sha(path) == digest, "Raw sheet changed during processing")
            extra = {"outside": outside} if outside else {}
            np.savez_compressed(
                dest, sha=digest, data=coverage, returns=n, schema=1, **extra
            )
        require(
            coverage.shape == (*GRID, 4) and coverage.dtype == np.uint8,
            "Wrong registered survey cell size",
        )
        meta[code] = {
            "raw": digest,
            "cache": sha(dest),
            "returns": n,
            "outside": outside,
            "samples": coverage.sum(axis=(0, 1)).tolist(),
        }
        print(code, n, meta[code]["samples"], flush=True)
    require(len(meta) == len(codes) > 0, "Empty or repeated tile set")
    (output / "sheets.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8"
    )
    return meta


def heights(folder, registry):
    """Optional above-ground top returns, verified against the existing binary census."""
    dest = folder / "heights"
    dest.mkdir(exist_ok=True)
    summary = {}
    for code, record in sorted(registry.items()):
        origin(code)
        target = dest / (code + ".npz")
        if target.exists():
            with np.load(target) as item:
                require(
                    item["cache"].item() == record["cache"]
                    and item["schema"].item() == 1,
                    "Old canopy register",
                )
                h = item["tops"]
        else:
            raw = (
                survey.RAW
                / "2019/LP/Ground"
                / code[:2]
                / code[2:4]
                / code[4:6]
                / (code + ".zip")
            )
            require(sha(raw) == record["raw"], "Source archive changed")
            tops = np.zeros(N, dtype="f4")
            c, n, k = field(code, raw, tops)
            with np.load(folder / (code + ".npz")) as prev:
                require(
                    n == record["returns"]
                    and k == record["outside"]
                    and np.array_equal(c, prev["data"])
                    and sha(raw) == record["raw"],
                    "Different ground returns",
                )
            h = np.where(c[:, :, 3], tops.reshape(GRID), 0)
            np.savez_compressed(target, schema=1, cache=record["cache"], tops=h)
        require(
            h.shape == GRID
            and h.dtype == np.float32
            and np.isfinite(h).all()
            and np.all((h == 0) | ((h >= 4) & (h <= 45)))
            and (h > 0).sum() == record["samples"][3],
            "Changed crown evidence",
        )
        summary[code] = sha(target)
        print("Top returns", code, int((h > 0).sum()), flush=True)
    (dest / "index.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def skyline():
    from integrations.art_control import RECORDS, RELEASE, _json

    job, stamp, _ = RECORDS[RELEASE]
    stage = Path(_json(job, stamp)["stage"])
    file = _json(
        stage / "stage.json",
        "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
    )
    return file["validation"]["horizon"]["foothills"]["sheets"]


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--sheet", nargs="+")
    args.add_argument(
        "--heights",
        action="store_true",
        help="Recheck and save supported top elevations relative to ground",
    )
    settings = args.parse_args()
    sources = settings.sheet or skyline()
    folder = Path(".work/reviews/art-pass") / (
        "sample-hills" if settings.sheet else "skyline/hills"
    )
    registry = prepare(sources, folder)
    if settings.heights:
        heights(folder, registry)
