"""Find smooth grey-violet band candidates on the two recorded shoulder series.
Colour is a screening heuristic only. Confirm material and range separately.
"""

import json
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

from integrations import sector_f as survey
from scripts.ground_survey import require

HOME = Path(".work/skyline/lab/relief")
SWEEP = HOME.parent / "sweep"
BOUNDS = (0, 2200, 4500, 6800, 9050, 11300, 13600)


def screening(rgb):
    """Three-pixel decimation with area filtering. Reject white sky and cool shadows."""
    r, g, b = rgb.astype(float).transpose(2, 0, 1)
    y = 0.21 * r + 0.72 * g + 0.07 * b
    contrast = np.maximum(0, nd.uniform_filter(y * y, 3) - nd.uniform_filter(y, 3) ** 2)
    return (
        (y > 48)
        & (y < 153)
        & (g - r >= -4)
        & (g - r <= 17)
        & (b - r >= 5)
        & (b - r <= 39)
        & (b - g >= 2)
        & (contrast < 42)
    )


def patches(mask):
    labels, total = nd.label(mask)
    out = []
    counts = np.bincount(labels.ravel())
    for j, (rows, cols) in enumerate(nd.find_objects(labels, total), 1):
        n = int(counts[j])
        w, h = cols.stop - cols.start, rows.stop - rows.start
        if w < 13 or h < 3 or n < 44:
            continue
        out.append(
            {
                "points": n,
                "box": [
                    cols.start * 3,
                    (rows.start + 22) * 3,
                    min(982, cols.stop * 3),
                    (rows.stop + 22) * 3,
                ],
            }
        )
    return sorted(out, key=lambda q: -q["points"])


def ordered():
    doc = survey.read(SWEEP / "report.json", survey.REPORT)
    frames = doc["frames"]
    require(
        doc["id"] == survey.CONTROL
        and len(frames) == 544
        and {(r["m"], r["side"]) for r in frames}
        == {(m, s) for m in range(0, 13600, 50) for s in "LR"},
        "Incomplete or duplicate sweep",
    )
    return frames


def scan():
    rows = []
    for entry in ordered():
        survey.verify_frame(entry, SWEEP)
        masks = []
        for name in ("v9", "lab"):
            with Image.open(SWEEP / name / entry["file"]) as image:
                reduced = np.array(image.resize((327, 184), Image.Resampling.BOX))
            masks.append(screening(reduced[22:113]))
        # Require support from both exposures nearby without assuming identical leaf coverage.
        match = masks[1] & nd.maximum_filter(masks[0], size=3)
        areas = patches(match)
        rows.append(
            {
                "m": entry["m"],
                "side": entry["side"],
                "size": sum(r["points"] for r in areas),
                "areas": areas,
            }
        )
    return rows


if __name__ == "__main__":
    HOME.mkdir(parents=True, exist_ok=True)
    rows = scan()
    receipt = HOME / "scan.json"
    if receipt.exists():
        require(json.loads(receipt.read_bytes()) == rows, "Different colour screen")
    else:
        with receipt.open("x", encoding="utf8") as out:
            json.dump(rows, out, indent=2)
    print("Matched", sum(r["size"] > 0 for r in rows), len(rows))
    for lo, hi in pairwise(BOUNDS):
        group = sorted((r for r in rows if lo <= r["m"] < hi), key=lambda r: -r["size"])
        print(
            lo,
            len(group),
            sum(r["size"] > 0 for r in group),
            [(r["m"], r["side"], r["size"]) for r in group[:5]],
        )
