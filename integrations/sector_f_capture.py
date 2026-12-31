"""Analyse the lead's matched soil2 captures offline. No renderer or game."""

import hashlib
import json

import numpy as np
from PIL import Image

from integrations import sector_f as sector
from integrations import sector_f_shelf as shelf
from scripts.ground_survey import require
from touge.project import sha

ROOT = sector.HOME.parents[1] / "soil2"
VIEWS = (0, 3, 7, 10, 13, 15, 17, 11550, 12400, 13500)
STATS = "04ca3931af78cf9afb84883dd2e2f2f6e7f3be182bca506bc4d2f1458fc432f8"
IMAGES = "0f1e3c30e5b2475d94d0a75635e395dd55c2186896559fd1fd9979b69ae87ec1"
SHADER = "e559bdbd6a4d44446124931116182a92c6a52972e510f305fd80697c30bf17af"


def stats(rows, m):
    group = sorted([r for r in rows if r["i"] == m], key=lambda v: v["j"])
    require([r["j"] for r in group] == [0, 1, 2], "Invalid trial order")
    detail = [(r["t"], r["plants"], r["calls"]) for r in group]
    require(detail[1:] == [detail[0]] * 2, "Draw or placement change")
    return detail[0]


def contrast(y, box):
    x0, y0, x1, y1 = box
    values = y[y0:y1, x0:x1]
    require(values.size > 0 and values.shape[1] > 1, "Invalid window")
    return {
        "luma": float(values.mean()),
        "horizontal_mean_abs": float(np.abs(np.diff(values)).mean()),
    }


def replay():
    require(sha(shelf.SHADER) == SHADER, "Changed trial shader")
    report = sector.read(ROOT / "stats.json", STATS)
    images = {str(m): [sha(ROOT / f"{j}-{m}.png") for j in range(3)] for m in VIEWS}
    require(
        hashlib.sha256(json.dumps(images, sort_keys=True).encode()).hexdigest()
        == IMAGES,
        "New captures require paired review",
    )
    checks = {}
    for m in VIEWS:
        groups = stats(report, m)
        controls = []
        for j in (0, 1):
            with Image.open(ROOT / f"{j}-{m}.png") as im:
                require(im.size == (1002, 564), "Changed render size")
                controls.append(np.array(im)[:, :, :3])
        a, b = controls
        y0, y1 = [v @ shelf.sky.LUMA for v in controls]
        diff = abs(y1 - y0)
        item = {
            "counters": groups,
            "changed": int((diff >= 1.0).sum()),
            "over_five": int((diff > 5.0).sum()),
        }
        if m == 15:
            for x, y, w, h in [(136, 250, 55, 7), (450, 35, 500, 70)]:
                require(
                    np.array_equal(a[y : y + h, x : x + w], b[y : y + h, x : x + w]),
                    "Sky or water control moved",
                )
            item["woods"] = [contrast(y, (375, 288, 483, 307)) for y in (y0, y1)]
        checks[m] = item
    return {"shader": SHADER, "stats": STATS, "captures": IMAGES, "results": checks}


if __name__ == "__main__":
    sector.write(sector.HOME / "capture.json", replay())
