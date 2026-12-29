"""Review candidate amber 40 markings against FY2019 LP ground and ortho evidence.

Run from the checkout with the original survey. Only the compact review register
is needed for subsequent preview builds. Coordinates use EPSG:6676 E,N metres.
"""

import argparse
from itertools import permutations
from pathlib import Path

import numpy as np
import shapely as sh
from scipy import ndimage
from scipy.optimize import least_squares

from touge import pavement_text, project, road, survey, width

FRAME = "a4d5ebe7fbf8424ccc68"
# Manually screened orange patches in the original ortho. Positive is forward,
# negative is reverse. Magnitudes are guide stations, never timed distances.
WINDOWS = (
    5076.5,
    -5381,
    5903,
    -5943,
    -6666,
    7055.5,
    -7310,
    7751,
    -7791,
    8217,
    -8457,
    8816,
    -8894.5,
    -9274,
    9299,
    9923.5,
    -11099,
    11184,
    11444,
    11824,
    -12156.5,
    12777,
    -12874,
    -13237,
)


def stencil():
    """Original metric lettering, x right and y ahead as seen by the driver."""
    four = sh.Polygon(
        [
            (-0.65, -0.70),
            (-0.30, 2.50),
            (-0.13, 2.50),
            (-0.13, -0.70),
            (-0.03, -0.70),
            (-0.03, -1.27),
            (-0.13, -1.27),
            (-0.13, -2.50),
            (-0.28, -2.50),
            (-0.28, -1.27),
            (-0.65, -1.27),
        ],
        [[(-0.49, -0.70), (-0.28, -0.70), (-0.28, 1.07)]],
    )

    def ring(w, h):
        a = np.arange(24) * (np.pi / 12)
        xy = np.column_stack((np.cos(a), np.sin(a)))
        return np.round(np.sign(xy) * abs(xy) ** 0.60 * [w, h] + [0.36, 0], 6)

    zero = sh.Polygon(ring(0.29, 2.50), [ring(0.14, 1.94)])
    return sh.MultiPolygon([four, zero])


def response():
    """Smooth the stencil to score sparse points, never to measure paint width."""
    y, x = np.mgrid[-300:301, -120:121] / 100
    mask = sh.contains_xy(stencil(), x, y).astype(float)
    data = ndimage.gaussian_filter(mask, 8.5)

    def sample(pose, x, y):
        dx, dy, w, h, skew = pose
        v = (y - dy) / h
        u = (x - dx - v * skew) / w
        return ndimage.map_coordinates(data, [300 + 100 * v, 120 + 100 * u], order=1)

    return sample


def _fit(sample, points):
    x, y, intensity, _ = points.T
    bg, high = np.percentile(intensity, [20, 95])
    if len(points) < 100 or high <= bg:
        raise ValueError("Weak flight coverage")
    val = np.clip((intensity - bg) / (high - bg), 0, 1.12)

    def loss(t):
        a = sample(t, x, y)
        return a * (a @ val) / (a @ a + 1e-6) - val

    _, u, v = min(
        (np.sum(loss([a, b, 1, 1, 0]) ** 2), a, b)
        for a in np.arange(-1.90, -1.05, 0.05)
        for b in np.arange(-0.60, 0.80, 0.10)
    )
    fit = least_squares(
        loss,
        [u, v, 1, 1, 0],
        bounds=([-2.2, -1, 0.75, 0.82, -0.15], [-0.8, 1, 1.32, 1.22, 0.15]),
    )
    if not fit.success or fit.active_mask.any():
        raise ValueError("Fit reached a boundary")
    return fit.x, (x, y, val)


def _check(sample, pose, data):
    x, y, signal = data

    def corr(u, v):
        test = sample(pose, u, v)
        if np.std(test) < 1e-6 or np.std(signal) < 1e-6:
            raise ValueError("No stroke contrast")
        return np.corrcoef(test, signal)[0, 1]

    match = corr(x, y)
    if match <= corr(x, 2 * pose[1] - y):
        raise ValueError("Upside-down stencil")
    shift = max(corr(x + 0.36, y), corr(x - 0.36, y))
    mirror = 2 * pose[0] - x
    wrong = max(corr(mirror, y), corr(mirror, 2 * pose[1] - y))
    return match, match - shift, match - wrong


def measure(sample, points, xy, rgb):
    """Each flight's independent fit has to predict the others and their direction."""
    x, y, _, code = points.T
    keep = (x > -2.6) & (x < -0.5) & (abs(y) < 3.55)
    ids = np.unique(code[keep])
    if len(ids) < 2:
        raise ValueError("Single flight")
    fits = [_fit(sample, points[keep & (code == k)]) for k in ids]
    checks = [_check(sample, a[0], b[1]) for a, b in permutations(fits, 2)]
    scores = np.min(checks, axis=0)
    if np.any(scores < [0.68, 0.15, 0.06]):
        raise ValueError("Unclear numeral or orientation")
    poses = [fit[0] for fit in fits]
    if np.any(np.ptp(poses, axis=0) > [0.12, 0.17, 0.15, 0.08, 0.04]):
        raise ValueError("Flight disagreement")
    pose = np.mean(poses, axis=0)
    # Compare to the adjacent surface, without correcting the ortho registration.
    tone = rgb[:, 0].astype(float) - rgb[:, 2]
    stencil_score = sample(pose, *xy.T)
    inside = tone[stencil_score > 0.3]
    outside = tone[stencil_score < 0.06]
    if min(len(inside), len(outside)) < 30 or np.any(rgb.max(1) == 0):
        raise ValueError("Insufficient ortho coverage")
    contrast = float(np.median(inside) - np.median(outside))
    if np.median(inside) < 20 or contrast < 15:
        raise ValueError("Ambiguous aerial colour")
    return {
        "pose": np.round(pose, 4).tolist(),
        "flights": ids.astype(int).tolist(),
        "returns": [len(data[0]) for _, data in fits],
        "min_checks": scores.round(4).tolist(),
        "red_blue_contrast": contrast,
    }


def register():
    """Regenerate from the original archives. Markings remain proposals."""
    sample = response()
    with np.load("data/processed/skyline/road.npz") as r:
        guide = {k: r[k] for k in ("s", "arc", "xy", "z", "bank", "crown", "flags")}
    if width.frame_id(guide) != FRAME:
        raise ValueError("Stale Skyline survey")
    t, n = road.frame(guide["xy"])
    inputs, accepted, held = {}, [], []
    for station in WINDOWS:
        (i,) = np.flatnonzero(guide["s"] == abs(station))
        anchor = guide["xy"][i]
        axes = np.vstack([-n[i], t[i]]) * np.sign(station)
        window = np.array([[-2.9, -4], [-2.9, 4], [-0.3, 4], [-0.3, -4]])
        region = sh.Polygon(window @ axes + anchor)
        sheets = list(survey.tiles(region))
        if len(sheets) != 1:
            held.append([station, "Sheet boundary requires separate review"])
            continue
        (tile,) = sheets
        paths = [
            survey.RAW
            / "2019"
            / "LP"
            / k
            / tile[:2]
            / tile[2:4]
            / tile[4:6]
            / (tile + ".zip")
            for k in ("Ground", "Ortho")
        ]
        inputs[tile] = [project.sha(p) for p in paths]
        p = pavement_text._samples(paths[0], region, guide)
        points = np.c_[(p[:, :2] - anchor) @ axes.T, p[:, 3:]]
        xy = np.mgrid[-2.9:-0.3:0.1, -4:4:0.1].reshape(2, -1).T
        rgb = survey.orthophoto(paths[1:], xy @ axes + anchor)
        row = {
            "guide_m": abs(station),
            "direction": int(np.sign(station)),
            "sheet": tile,
            "anchor": anchor.round(6).tolist(),
            "axes": axes.round(9).tolist(),
            "flags": int(guide["flags"][i - 6 : i + 7].sum()),
        }
        try:
            accepted.append({**row, **measure(sample, points, xy, rgb)})
        except ValueError as error:
            held.append([station, str(error)])
    return {
        "frame": FRAME,
        "credit": "Virtual Shizuoka FY2019 LP Ground and Ortho, Shizuoka Prefecture via AIGID, CC BY 4.0. Guide © OpenStreetMap contributors.",
        "ground_ortho_sha256": inputs,
        "estimated": accepted,
        "held": held,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new review file")
    survey.write_json(args.output, register())
