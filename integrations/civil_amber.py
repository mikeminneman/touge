"""Check eight interpreted Hakone centre runs against local FY2019 evidence.

Forward guide metres in EPSG:6676. Laser intensity checks stripe presence,
never colour. The aerial comparison uses the red peak above local asphalt.
"""

import json
from pathlib import Path

import numpy as np
import shapely as sh

from integrations.dash_evidence import ortho_path
from touge import project, road, survey, width
from touge.acr import _require

# Closed inspection intervals on the half-metre guide. Short shadow and
# exposure changes within these runs are bridged only with laser support.
RUNS = (
    (902.5, 1677),
    (1951, 2027.5),
    (2373.5, 2486.5),
    (2571, 2593),
    (2637, 2858.5),
    (3252, 3560.5),
    (3786.5, 4611),
    (4668, 4920),
)


def evidence(rgb, s, hits, offset, intensity, runs=RUNS):
    # Sample the brightest red response in ±0.7 m around the fitted axis.
    # Subtract the two uncontaminated lane samples at ±1.2 m.
    contrast = rgb.astype(float) - rgb[:, [2, 26]].mean(1)[:, None]
    peak = contrast[:, 7:22, 0].argmax(1) + 7
    delta = contrast[np.arange(len(s)), peak]
    colour = delta[:, 0] - delta[:, 2]
    centre, flank = abs(offset) < 0.15, (0.7 < abs(offset)) & (abs(offset) < 1.2)
    results = []
    for lo, hi in runs:
        values = []
        for start in np.arange(lo, hi, 10):
            end = min(start + 10, hi)
            # Add the preceding rows to any short tail, keeping the window
            # within the hand-reviewed limits.
            start = max(lo, end - 10)
            sample = (s >= start) & (s < end)
            points = (hits >= start) & (hits < end)
            c, f = intensity[points & centre], intensity[points & flank]
            _require(
                sample.sum() >= 18
                and len(c) >= 20
                and len(f) >= 40
                and f.mean() > 0
                and np.all(rgb[sample].any(axis=2)),
                "Missing centre evidence",
            )
            values.append((np.median(colour[sample]), c.mean() / f.mean()))
        med = np.median(delta[(s >= lo) & (s < hi)], axis=0)
        warm, ratio = np.min(values, axis=0)
        _require(
            warm > 12
            and ratio > 1.5
            and med[0] - med[2] > 25
            and med[0] > med[1] > med[2],
            f"Uncertain amber centre near {lo} m",
        )
        results.append(
            {
                "guide_m": [lo, hi],
                "rgb_delta": med.tolist(),
                "min_red_excess": float(warm),
                "min_return_ratio": float(ratio),
                "windows": len(values),
            }
        )
    return results


def review(folder=Path("data/processed/skyline")):
    with np.load(folder / "road.npz") as r:
        _require(width.frame_id(r) == "a4d5ebe7fbf8424ccc68", "Wrong amber survey")
        line = r["xy"]
        take = (r["s"] >= 900) & (r["s"] <= 4920)
        xy = line[take]
        offsets = np.arange(-14, 15) * 0.1
        paths = [
            ortho_path(folder, k) for k in survey.tiles(sh.LineString(xy).buffer(1.5))
        ]
        rgb = survey.orthophoto(
            paths,
            xy[:, None] + road.frame(line)[1][take, None] * offsets[None, :, None],
        )
        laser = folder.parent / "koji" / "cloud.npz"
        with np.load(laser) as src:
            cls = src["cls"] == 2
            points = src["p"][cls]
            intensity = src["intensity"][cls]
        k, ds, d = road.project(line, points)
        z = r["z"][k] + r["bank"][k] * d + r["crown"][k] * d * d
        keep = (abs(points[:, 2] - z) < 0.13) & (abs(d) < 2)
        return {
            "runs": evidence(
                rgb, r["s"][take], r["s"][k[keep]] + ds[keep], d[keep], intensity[keep]
            ),
            "ortho": {p.stem: project.sha(p) for p in paths},
            "laser": project.sha(laser),
        }


if __name__ == "__main__":
    print(json.dumps(review(), indent=2))
