"""A small registered mobile surface for independent junction checks.

Read user-local MMS archives only. The cropped, derived 4 cm grid stays local.
The wheel surface is never an input to the observed height calculation.
"""

import re
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.spatial import cKDTree

from integrations import apron, apron_review
from scripts.extract_mms import records
from touge import project
from touge.acr import _require

STEP = 0.04


def _grid(chunks, window):
    """Mean of returns within 45 mm of each occupied cell's lowest hit."""
    lo = np.array(window[:2], float)
    dims = np.rint((np.array(window[2:]) - lo) / STEP).astype(int)
    w, h = dims
    _require(w > 0 and h > 0 and int(w) * int(h) <= 2_000_000, "Invalid mobile grid")
    low = np.full(w * h, np.inf)
    rows = []
    for pts in chunks:
        xy = pts[:, :2].astype(float)
        ij = np.floor((xy - lo) / STEP).astype(int)
        mask = ((ij >= 0) & (ij < dims)).all(1)
        ix, iy = ij[mask].T
        k = iy * w + ix
        z = pts[mask, 2]
        np.minimum.at(low, k, z)
        rows.append((k, z))
    count = np.zeros_like(low)
    total = np.zeros_like(low)
    for k, z in rows:
        use = z - low[k] < 0.045
        count += np.bincount(k[use], minlength=len(total))
        total += np.bincount(k[use], weights=z[use], minlength=len(total))
    k = np.flatnonzero(count >= 2)
    return np.column_stack(
        (
            lo[0] + STEP * (k % w + 0.5),
            lo[1] + STEP * (k // w + 0.5),
            total[k] / count[k],
        )
    )


def _crop(cfg, anchor, axes):
    window = cfg["window_uv"]
    lo = np.array(window[:2])
    hi = np.array(window[2:])
    corners = (
        np.array([[x, y] for x in [lo[0], hi[0]] for y in [lo[1], hi[1]]]) @ axes
        + anchor
    )
    for tile, digest in cfg["mms"].items():
        _require(re.fullmatch(r"\d\d[A-Z]{2}\d{4}", tile), "Invalid MMS tile")
        archive = (
            apron.ROOT
            / "data/raw/2019/MMS/Ground"
            / tile[:2]
            / tile[2:4]
            / tile[4:6]
            / (tile + ".zip")
        )
        _require(project.sha(archive) == digest, "MMS changed since landing review")
        for header, b in records(archive, archive.stat().st_size, False):
            box = (
                np.array([corners.min(0), corners.max(0)]) - header.offsets[:2]
            ) / header.scales[:2]
            keep = (
                (b["X"] >= box[0, 0])
                & (b["X"] <= box[1, 0])
                & (b["Y"] >= box[0, 1])
                & (b["Y"] <= box[1, 1])
            )
            if not keep.any():
                continue
            xyz = (
                np.column_stack([b[key][keep] for key in "XYZ"]) * header.scales
                + header.offsets
            )
            local = (xyz[:, :2] - anchor) @ axes.T
            # Use only records above the registered lower bound.
            ok = ((local > lo) & (local < hi)).all(1) & (xyz[:, 2] > cfg["min_z_m"])
            if ok.any():
                yield np.column_stack((local[ok], xyz[ok, 2])).astype("<f4")


def _validate(data, cfg):
    _require(
        data.ndim == 2
        and data.shape[1] == 3
        and len(data) >= 3
        and np.isfinite(data).all()
        and apron_review._hash(data.astype("<f8")) == cfg["grid_sha256"],
        "Unregistered mobile grid",
    )
    return data


def surface(folder, cfg, anchor, axes, *, refresh=False):
    """Rebuild on a cold cache. Replay only a byte-verified derived control."""
    root = Path(folder) / "junctions"
    name = root / ("mms-" + cfg["grid_sha256"] + ".npy")
    _require(re.fullmatch("[0-9a-f]{64}", cfg["grid_sha256"]), "Invalid grid key")
    if not refresh and name.is_file():
        return _validate(np.load(name, allow_pickle=False), cfg)
    result = _validate(_grid(_crop(cfg, anchor, axes), cfg["window_uv"]), cfg)
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        path = Path(tmp) / "grid.npy"
        np.save(path, result)
        path.replace(name)
    return result


def check(xyz, grid):
    """Return coverage codes, largest third-neighbour distance and maximum residual."""
    mean = xyz.mean(1)[:, None, :]
    samples = np.concatenate([mean, 0.6 * xyz + 0.4 * mean], axis=1)
    tree = cKDTree(grid[:, :2])
    _require(len(grid) >= 3, "Insufficient mobile grid")
    d, i = tree.query(samples[:, :, :2], k=3)
    reach = d[:, :, 2].max(1)
    error = abs(np.median(grid[i, 2], axis=2) - samples[:, :, 2]).max(1)
    return (
        np.where(reach <= 0.07, np.where(error <= 0.10, 1, 2), 0).astype("u1"),
        reach,
        error,
    )
