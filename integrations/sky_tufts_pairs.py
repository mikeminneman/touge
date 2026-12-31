"""Measure repeatable matched local hardware captures without exporting images.

The camera study measures projected silhouettes. This companion reports actual
display RGB differences and an independent check of the dry and wet road grain.
"""

import argparse
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, maximum_filter, minimum_filter

from integrations.sky_tufts import LAB
from touge.acr import _require
from touge.project import sha

LUMA = np.array([0.2126, 0.7152, 0.0722], dtype="f")
STUDIES = {
    "faces3": (2, 3),
    "faces3r": (1, 2),
    "tuft2": (0, 1),
    "aggregate1": (0, 1, 2, 3, 4),
    "grass1": (0, 1, 2),
}


def delta(a, b):
    _require(
        a.shape == b.shape and a.ndim == 3 and a.shape[2] == 3, "Different camera sizes"
    )
    x = np.abs(b.astype(int) - a.astype(int)).max(axis=2)
    higher = x >= 8
    z = b.astype("f") @ LUMA - a.astype("f") @ LUMA
    return {
        "changed": int(np.count_nonzero(x)),
        "over8": int(higher.sum()),
        "over32": int((x >= 32).sum()),
        "p95_luma_delta": float(np.percentile(z[higher], 95)) if higher.any() else None,
        "lower": int(higher[len(x) // 2 :].sum()),
    }


def asphalt(images):
    """Same inferred interior across all variants. Omit uncertain boundaries."""
    a, b, c, _, _ = images
    mask = np.any(b != c, axis=2)
    region = minimum_filter(maximum_filter(mask.astype("u1"), size=5), size=19) > 0
    region[: len(a) // 2] = False
    interior = (
        (b.max(2) < 130) & (a.max(2) < 160) & (b.min(2) > 18) & (np.ptp(c, axis=2) < 30)
    )
    region &= minimum_filter(interior.astype("u1"), size=9) > 0
    _require(region.any(), "No confident dry road samples")
    result = []
    for image in images:
        g = image.astype("f") @ LUMA
        residual = g - gaussian_filter(g, 1.25)
        result.append(
            {
                "mean_luma": float(g[region].mean()),
                "grain_rms": float(np.sqrt(np.mean(residual[region] ** 2))),
            }
        )
    return {"samples": int(region.sum()), "variants": result}


def compare(images):
    """Compare two details on the union of affected pixels at each camera."""
    if len(images) == 5:
        return asphalt(images)
    if len(images) == 2:
        return delta(*images)
    _require(len(images) == 3, "Expected two tuft variants over a common control")
    a, b, c = images
    broad = delta(a, b)
    fine = delta(a, c)
    mask = (
        np.maximum(
            np.abs(b.astype(int) - a.astype(int)), np.abs(c.astype(int) - a.astype(int))
        ).max(axis=2)
        >= 8
    )
    _require(mask.any(), "No affected grass pixels")
    return {
        "mixed": broad,
        "fine": fine,
        "shared": int(mask.sum()),
        "luma95": [
            float(np.percentile((image.astype("f") @ LUMA)[mask], 95))
            for image in images
        ],
    }


def inspect(folder: Path, order):
    stats = folder / "stats.json"
    entries = json.loads(stats.read_bytes())
    table = {(r["i"], r["j"]): r for r in entries}
    _require(len(entries) == len(table) > 0, "Missing or ambiguous hardware capture")
    results = []
    for i in sorted({r["i"] for r in entries}):
        _require(
            type(i) is int and all((i, j) in table for j in order),
            "Missing paired frame",
        )
        frames = []
        files = []
        costs = []
        for j in order:
            name = folder / f"{j}-{i}.png"
            files.append(sha(name))
            with Image.open(name) as image:
                frames.append(np.asarray(image.convert("RGB"), dtype=np.int16))
            info = table[i, j]
            costs.append([info["t"], info["calls"], info.get("tufts", 0)])
        _require(len({im.shape for im in frames}) == 1, "Changed capture resolution")
        result = compare(frames)
        if len(order) == 3:
            _require(
                costs[1][2] == costs[2][2] and costs[1][1] == costs[2][1],
                "Changed paired root or draw count",
            )
        results.append({"station": i, "sha256": files, "costs": costs, **result})
    return {
        "stats": sha(stats),
        "order": order,
        "resolution": list(frames[0].shape[:2][::-1]),
        "frames": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair", nargs=3, metavar=("FOLDER", "CONTROL", "TRIAL"))
    args = parser.parse_args()
    studies = STUDIES
    name = "paired.json"
    if args.pair:
        folder, x, y = args.pair
        _require(
            re.fullmatch("[a-zA-Z0-9_-]+", folder)
            and x.isdigit()
            and y.isdigit()
            and int(x) != int(y),
            "Invalid study",
        )
        studies = {folder: (int(x), int(y))}
        name = f"paired-{folder}-{x}-{y}.json"
    report = {key: inspect(LAB.parent / key, order) for key, order in studies.items()}
    LAB.mkdir(exist_ok=True, parents=True)
    (LAB / name).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    print(sha(LAB / name))


if __name__ == "__main__":
    main()
