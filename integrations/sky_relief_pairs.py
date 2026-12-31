"""Read-only audit of the coordinating renderer's ablation comparisons."""

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

from integrations import sky_relief_review as review
from scripts.ground_survey import require
from touge.project import sha


def measure(a, b):
    values = np.stack([a, b]).astype(float)
    y = values @ review.s.LUMA
    err = np.abs(values[1] - values[0])
    changed = err.max(axis=2) > 0
    delta = np.abs(y[1] - y[0])
    ys, xs = np.nonzero(changed)
    # Isolate detail from the overall lift. Neighbourhood sigma 1.5 display pixels.
    residual = y - gaussian_filter(y, (0, 1.5, 1.5))
    return {
        "count": len(ys),
        "strong": int((delta >= 5).sum()),
        "range": [int(q) for q in (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)]
        if len(xs)
        else [],
        "mean_dy": round(float((y[1] - y[0])[changed].mean()), 3) if len(xs) else 0,
        "p95_dy": round(float(np.percentile(delta[changed], 95)), 2) if len(xs) else 0,
        "median_rgb": np.median(values.reshape(2, -1, 3), axis=1).tolist(),
        "detail": np.std(residual, axis=(1, 2)).round(3).tolist(),
    }


def report(folder, one=0, two=1):
    data = json.loads((folder / "stats.json").read_bytes())
    stats = {(r["i"], r["j"]): r for r in data}
    views = [i for i, j in stats if j == one]
    require(
        len(stats) == len(data) and set(views) == {i for i, j in stats if j == two},
        "Missing pair",
    )
    sheet = Image.new("RGB", (1336, 184 * len(views)))
    rows = []
    for line, i in enumerate(views):
        frames = []
        pins = []
        for side, j in enumerate((one, two)):
            path = folder / f"{j}-{i}.png"
            pins.append(sha(path))
            with Image.open(path) as im:
                require(im.size == (1002, 564), "Camera resolution changed")
                frames.append(np.array(im.convert("RGB")))
                strip = im.crop((0, 82, 1002, 358)).resize(
                    (668, 184), Image.Resampling.LANCZOS
                )
                ImageDraw.Draw(strip).text(
                    (4, 3),
                    f"{i} | {j}",
                    fill="white",
                    stroke_width=1,
                    stroke_fill="#132330",
                    font_size=14,
                )
                sheet.paste(strip, (side * 668, line * 184))
        same = {
            key: stats[i, one][key] == stats[i, two][key]
            for key in ["t", "calls", "plants"]
        }
        obs = measure(*frames)
        if i == 13150 and not folder.name.endswith("r"):
            obs["boxes"] = [
                measure(*[f[y0:y1, x0:x1] for f in frames])
                for x0, y0, x1, y1 in review.BOXES
            ]
        print(
            i,
            obs["count"],
            obs["strong"],
            obs["range"],
            obs["mean_dy"],
            obs["p95_dy"],
            all(same.values()),
        )
        rows.append({"view": i, "pins": pins, "equal": same, **obs})
    label = folder.name + f"-{one}-{two}"
    with (review.P / f"{label}.json").open("x", encoding="utf8") as f:
        json.dump(rows, f, allow_nan=False, indent=2)
    with (review.P / f"{label}.jpg").open("xb") as f:
        sheet.save(f, "JPEG", quality=96)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--pair", type=int, nargs=2, default=(0, 1))
    args = p.parse_args()
    report(args.folder, *args.pair)
