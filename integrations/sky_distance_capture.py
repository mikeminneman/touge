"""Verify four-way PNG captures without copying or changing the images."""

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.ground_survey import require
from touge.project import sha

ROOT = Path(".work/skyline/lab/lake1")
STATS = "f09b5b3076c8073755e5e3791ac203dc2213f4f8f95cdd9df01f50335bb72526"
FRAMES = "7f1df2f4a9f6c8954320820a294347f178aefcbab4aeb32b99e7774dde2604e4"
SITES = (6, 9, 10, 12, 13, 15)
BOXES = {
    6: {"snow": (518, 187, 538, 199), "sky": (518, 162, 538, 175)},
    15: {
        "front": (645, 202, 776, 230),
        "back": (84, 147, 191, 188),
        "water": (25, 247, 166, 268),
    },
}


def verify(pixels):
    require(
        pixels.dtype == np.uint8 and pixels.shape == (4, 564, 1002, 3),
        "Expected same four RGB8 panels",
    )
    old, water, hills, both = pixels.astype("i2")
    require(np.all(pixels[:, 400:] == old[400:]), "Foreground changed")
    residual = np.abs(old + both - water - hills)
    require(residual.max() <= 1, "Unexpected material interaction")
    return {
        "residual": int(residual.max()),
        "rounded_pixels": int((residual > 0).any(2).sum()),
    }


def audit(stats):
    file = ROOT / "stats.json"
    require(sha(file) == STATS, "Changed WebGL report")
    rows = json.loads(file.read_bytes())
    require(len(rows) == len(SITES) * 4, "Missing camera")
    combined = hashlib.sha256()
    records = {}
    for i in SITES:
        group = sorted((r for r in rows if r["i"] == i), key=lambda r: r["j"])
        require(
            [r["j"] for r in group] == [0, 1, 2, 3]
            and all(r == {**group[0], "j": r["j"]} for r in group),
            "Changed geometry or cost",
        )
        frames = []
        for j in range(4):
            path = ROOT / f"{j}-{i}.png"
            combined.update(path.read_bytes())
            with Image.open(path) as im:
                frames.append(np.asarray(im.convert("RGB")))
        pixels = np.stack(frames)
        result = verify(pixels)
        result["draw"] = group[0]
        for layer in (1, 2):
            changed = (pixels[0] != pixels[layer]).any(2)
            key = "water" if layer == 1 else "hills"
            result[key] = {"changed_pixels": int(changed.sum())}
            if changed.any():
                result[key]["control"] = stats(pixels[0][changed])
                result[key]["study"] = stats(pixels[layer][changed])
        result["regions"] = {
            k: [stats(p[y:y1, x:x1].reshape(-1, 3)) for p in frames]
            for k, (x, y, x1, y1) in BOXES.get(i, {}).items()
        }
        records[i] = result
    require(combined.hexdigest() == FRAMES, "Changed capture set")
    return records
