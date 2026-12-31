"""Registered, read-only CPU replay. Validate targeting before requesting GPU time.

Quantities are estimates prior to plant draws, AA, mip selection, weather and
contact shadows. The control includes skyDistance and the sector F shelf.
"""

import hashlib
import json
import zlib
from pathlib import Path

import numpy as np

from integrations import sector_f_trace as sector
from integrations import sky_distance as s
from integrations import sky_relief as relief
from integrations import sky_relief_trace as tr
from scripts.ground_survey import require
from touge.project import sha

P = relief.HOME
SCAN = "6a0ac6c874cc38b8d9bf708c8a6924f16093b02f00f85115b0f28f5106296ae2"
DEPTH = "babc35daa378dbc9bcace198f5268b30bcd6424ee7f28d31e7495e53d9b4ca5e"
CONFIG = "49b17a5f2b8dd6441432248c0dde3972b54d68be5d5825982c275651b0d7fc58"
SOURCE = "0ac95937f792558240fc7412d2ce01e03e24c8cca52779f8a426cb17443ffd76"
SHADER = "86afecba41a1973123378e3c3e379110cea450320180562b37292766724e16b2"
FINE_SHADER = "d16be12d1eafb2cb9b0a585f7ee15b10a993ab912fa6b5f06508f8e591c1aad3"
BOXES = [
    (649, 176, 754, 192),
    (744, 191, 817, 207),
    (871, 158, 971, 194),
    (859, 148, 920, 157),
]


def read(path, expected):
    require(sha(path) == expected, f"Modified input {path}")
    return json.loads(path.read_bytes())


def page_for(doc, config):
    require(
        config["mesh"] == doc["mesh"]
        and config["frame"] == doc["frame"]
        and config["origin"] == list(relief.ORIGIN)
        and config["cell"] == relief.CELL
        and config["size"] == [relief.WIDTH] * 2
        and config["vista"] + ".dds" == doc["textures"]["38"]["file"]
        and config["channels"] == ["support", "premultiplied_open_tone"],
        "Stale registration",
    )
    meta = config["packet"]
    name = meta["file"]
    require(
        len(name) == 68
        and Path(name).name == name
        and name.endswith(".bin")
        and sha(P / name) == name[:-4],
        "Stale relief page",
    )
    page = np.frombuffer(zlib.decompress((P / name).read_bytes()), "u1").reshape(
        relief.WIDTH, relief.WIDTH, 2
    )
    require(relief.packet(page)[0] == meta, "Packet metadata mismatch")
    return page


def sample(page, pt, uv, dist):
    xy = (pt[:, :2] - relief.ORIGIN) / relief.EXTENT
    inside = (
        ((xy > 0) & (xy < 1)).all(1)
        & (uv[:, 0] < 0.5)
        & (dist > 255)
        & (dist < 4150)
        & (pt[:, 2] < 390)
    )
    strength, tone = s.camera.sample(page, xy).T
    v = np.where(inside & (strength > 0.001), strength, 0.0)
    return v, np.clip(tone / np.maximum(0.001, v), 0.0, 1.0)


def grade(source, pt, norm, d, eye, sun, v, ab):
    light = np.maximum(0, norm @ sun)
    smooth = s.smooth
    noise = s.noise
    x, y, z = pt.T
    # Horizontal groups and two crossed, upright detail projections.
    delta = (pt - eye) / d[:, None]
    xx = delta[:, 0] ** 4
    yy = delta[:, 1] ** 4
    tilt = xx / np.maximum(0.001, xx + yy)
    axis = np.array([[0.8, -0.6], [0.6, 0.8]])
    q = np.stack([y + 0.075 * x, z + 0.08 * x], axis=1) @ axis
    r = np.stack([x - 0.073 * y, z - 0.09 * y], axis=1) @ axis

    def pair(size):
        a = noise(q / size) - 0.5
        b = noise(r / size) - 0.5
        return (a * tilt + (1.0 - tilt) * b) * (1.0 + 0.9 * tilt * (1.0 - tilt))

    fold = pair(36.4)
    q += fold[:, None] * [11, -15]
    r += fold[:, None] * [-16, 10]
    crown = pair(11.7)
    bud = pair(4.85)
    grazing = smooth(0.04, 0.23, np.abs((delta * norm).sum(1)))
    fine = (
        noise(
            np.stack([x - 0.55 * z, y + 0.65 * z], axis=1) / 7.35
            + np.stack([crown, fold], axis=1) * 1.19
        )
        - 0.5
    )
    fine *= 0.38 + 0.62 * grazing
    tip = noise((q + np.stack([fold, crown], axis=1) * 5.8) / 3.25) - 0.5
    tip2 = noise((r + np.stack([crown, fold], axis=1) * 5.8) / 3.25) - 0.5
    tip = tip * tilt + tip2 * (1.0 - tilt)
    # contrast and hue
    dark = 1.0 - smooth(0.15, 0.84, ab)
    cloud = (
        0.062 * fold
        + 0.079 * crown * (1.0 - smooth(1830, 3980, d))
        + (0.054 * bud + 0.132 * fine + 0.12 * tip) * (1.0 - smooth(585, 1620, d))
    )
    detail = cloud * (0.79 + 0.33 * dark)
    base = source @ s.LUMA
    haze = smooth(725, 3250, d)
    warm = 0.046 * (light - 0.8)
    level = warm + (0.275 + 0.107 * ab + 0.101 * haze - base) * 0.41
    tint = s.mix([-0.008, 0.041, 0.004], [0.045, 0.057, -0.062], ab)
    tint *= 1.0 - 0.79 * haze[:, None]
    diff = tint + level[:, None] + detail[:, None] * [0.95, 1.0, 0.83]
    weight = (
        smooth(255, 465, d)
        * (1.0 - smooth(2020, 4150, d))
        * (1.0 - smooth(235, 390, z))
    )
    weight *= np.sqrt(v) * 0.88
    diff += 0.068 * fine[:, None] * (1.0 - smooth(855, 2590, d))[:, None]
    return np.clip(source + weight[:, None] * diff, 0.0, 1.0), weight


def fine(source, pt, norm, d, eye, sun, v, ab):
    n = s.noise
    smooth = s.smooth
    x, y, z = pt.T
    delta = (pt - eye) / d[:, None]
    cos = np.abs((norm * delta).sum(1))
    face = smooth(0.045, 0.36, cos)
    direct = np.maximum(0, norm @ sun)

    def volume(point, scale):
        uv = point[:, :2] / scale
        h = point[:, 2] / scale
        stripe = np.floor(h)
        t = smooth(0.0, 1.0, h - stripe)
        q = uv + (stripe[:, None] * [123.75, 37.25]) % [991.0, 1031.0]
        p = uv + ((stripe[:, None] + 1) * [123.75, 37.25]) % [991.0, 1031.0]
        return n(q) * (1.0 - t) + n(p) * t - 0.5

    a = np.stack([0.8 * x + 0.6 * y, 0.8 * y - 0.6 * x, z * 1.36], axis=1)
    b = np.stack(
        [0.6 * a[:, 0] - 0.8 * a[:, 2], 0.8 * a[:, 0] + 0.6 * a[:, 2], a[:, 1]], axis=1
    )
    fold = volume(b, 46.0)
    group = volume(a + fold[:, None] * [-7.0, 10.0, -5.0], 9.8)
    edge = volume(b + np.stack([group, fold, -group], axis=1) * 3.2, 4.15)
    tip = volume(a[:, [2, 1, 0]] + np.stack([group, -edge, fold], axis=1) * 1.95, 2.05)
    light = source @ s.LUMA
    haze = smooth(725.0, 3250.0, d)
    meadow = smooth(0.19, 0.84, ab)
    fog = 1.0 - 0.79 * haze
    level = 0.04 * (direct - 0.8) + (0.276 + 0.107 * ab + 0.101 * haze - light) * 0.397
    tint = s.mix([0.006, 0.041, 0.001], [0.045, 0.057, -0.062], ab)
    amp = 0.85 + 0.22 * meadow
    group *= 1 - smooth(1820.0, 3720.0, d)
    ff = 1 - smooth(435.0, 995.0, d)
    fine = 1 - smooth(810.0, 1810.0, d)
    detail = (
        0.085 * fold
        + 0.099 * group
        + (0.077 + 0.027 * face) * edge * fine
        + 0.097 * tip * ff
    )
    detail += 0.018 * (smooth(-0.18, 0.35, group + 0.56 * edge * fine) - 0.36) * direct
    detail *= amp * (0.63 + 0.37 * face)
    diff = tint * fog[:, None] + level[:, None] + detail[:, None] * [0.95, 1.0, 0.83]
    weight = (
        smooth(255, 465, d)
        * (1.0 - smooth(2020, 4150, d))
        * (1.0 - smooth(235, 390, z))
    )
    weight *= np.power(v, 0.625) * 0.88
    return np.clip(source + weight[:, None] * diff, 0.0, 1.0), weight


def evaluate(f, tex, fields, page, sun=s.SUN, variant=grade):
    pt, norm, d, uv = [
        f[k].astype(float, copy=False) for k in ["xyz", "norm", "dist", "uv"]
    ]
    args = (pt, norm, d, uv)
    rgb = s.camera.sample(tex, uv)
    base = s.original(rgb, *args, fields, light=sun)
    control = s.trial(base, rgb, *args, f["eye"], fields[0], light=sun)
    before = relief.shelf.shade(control, *args, fields[1], sun)
    v, ab = sample(page, pt, uv, d)
    after, w = variant(before, pt, norm, d, f["eye"], sun, v, ab)
    require(
        np.isfinite(after).all() and np.array_equal(after[w == 0], before[w == 0]),
        "Invalid treatment or spill",
    )
    return before, after, w


def sweep(tex, fields, page, variant=grade):
    results = []
    scan = read(P / "scan.json", SCAN)
    paths = read(P / "depth.json", DEPTH)
    for (name, h), row, entry in zip(paths, scan, tr.sweep.ordered(), strict=True):
        require(
            name == f"{row['m']}-{row['side']}" == f"{entry['m']}-{entry['side']}",
            "Camera mismatch",
        )
        target = P / "depth" / (name + ".npz")
        require(sha(target) == h, "Stale camera")
        with np.load(target) as data:
            f = dict(data)
        before, after, w = evaluate(f, tex, fields, page, variant=variant)
        diff = abs((after - before) @ s.LUMA * 255)
        seen = f["matched"]
        candidate = (w > 0.15) & seen
        # A stricter score for connected, matched remnants in the same slot.
        mask = np.zeros(184 * 327, bool)
        mask[f["idx"][candidate]] = True
        groups = tr.sweep.patches(mask.reshape(184, 327)[22:113])
        results.append(
            {
                "view": name,
                "m": row["m"],
                "water": int(f["water"]),
                "scan": row["size"],
                "regional": len(w),
                "weighted": int((w > 0.1).sum()),
                "matched": int(candidate.sum()),
                "connected": sum(t["points"] for t in groups),
                "change": int((diff >= 1).sum()),
                "strong": int((diff >= 5).sum()),
                "strong_matched": int(((diff >= 5) & candidate).sum()),
            }
        )
    return results


def detail(doc, tex, fields, page, entry, data, variant=grade):
    # Compare part-culling to the independent unculled raster at survey resolution.
    full = sector.frame(doc, entry["m"], entry["side"], 982)
    other = tr.frame(doc, entry, tr.poses(doc, [entry])[0], tr.fragments(doc), 982, 552)
    require(
        np.array_equal(full["slot"], other["slot"])
        and np.array_equal(full["uv"], other["uv"]),
        "Different full-size ray hit",
    )
    y, x = np.divmod(np.arange(len(full["slot"])), 982)
    x = (x + 0.5) * 1002 / 982
    y = (y + 0.5) * 564 / 552
    results = []
    for x0, y0, x1, y1 in BOXES:
        k = (x > x0) & (x < x1) & (y > y0) & (y < y1)
        require(np.all(full["slot"][k] == 38), "Target misses landscape")
        f = {key: full[key][k] for key in ["xyz", "norm", "dist", "uv"]}
        f["eye"] = full["eye"]
        before, after, w = evaluate(f, tex, fields, page, variant=variant)
        cell = np.floor((f["xyz"][:, :2] - relief.ORIGIN) / relief.CELL).astype(int)
        ucell = np.unique(cell, axis=0)
        indices = tuple(ucell.T[::-1])
        g, h = data["ground"][indices], data["high"][indices]
        valid = g >= 6
        results.append(
            {
                "box": [x0, y0, x1, y1],
                "hits": len(w),
                "range": np.percentile(f["dist"], [5, 50, 95]).round(1).tolist(),
                "cells": len(g),
                "has_lp": int(valid.sum()),
                "high": int(h[valid].sum()),
                "observed": int(g[valid].sum()),
                "texels": len(np.unique(np.floor(f["uv"] * 4096), axis=0)),
                "weighted": int((w > 0.1).sum()),
                "rgb_median": [
                    np.median(k * 255, axis=0).round(1).tolist()
                    for k in [before, after]
                ],
                "luma_sd": [
                    round(float(np.std(k @ s.LUMA * 255)), 2) for k in [before, after]
                ],
            }
        )
    return results


def audit(variant=grade):
    source = Path("site/sky-relief.mjs")
    old = source.read_bytes().split(b"\n// Fine uses", 1)[0]
    require(
        hashlib.sha256(old).hexdigest() == SHADER and sha(source) == FINE_SHADER,
        "Different shader",
    )
    doc = tr.trace.control()
    config = read(P / "relief.json", CONFIG)
    page = page_for(doc, config)
    require(sha(relief.SOURCE) == SOURCE, "Different evidence")
    with np.load(relief.SOURCE) as source:
        data = dict(source)
    require(np.array_equal(page, relief.paint(**data)), "Different bake")
    tex = s.camera.textures(doc)[38]
    fields = s.masks(doc)
    entry = next(
        row for row in tr.sweep.ordered() if row["m"] == 13150 and row["side"] == "L"
    )
    focus = detail(doc, tex, fields, page, entry, data, variant)
    print(focus, flush=True)
    rows = sweep(tex, fields, page, variant)
    totals = []
    for lo, hi in zip(tr.sweep.BOUNDS, tr.sweep.BOUNDS[1:]):
        subset = [r for r in rows if lo <= r["m"] < hi]
        counts = {
            k: sum(r[k] > 0 for r in subset)
            for k in ["scan", "regional", "weighted", "connected"]
        }
        counts["matched"] = sum(r["matched"] >= 44 for r in subset)
        counts["views"] = len(subset)
        counts["best"] = max(subset, key=lambda r: r["connected"])["view"]
        totals.append(counts)
        print(lo, counts)
    print({k: sum(r[k] for r in rows) for k in rows[0] if k not in ("m", "view")})
    return {
        "input": [
            CONFIG,
            SOURCE,
            SHADER if variant == grade else FINE_SHADER,
            DEPTH,
            SCAN,
        ],
        "focus": focus,
        "groups": totals,
        "views": rows,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fine", action="store_true")
    args = parser.parse_args()
    result = P / ("fine.json" if args.fine else "audit.json")
    info = audit(fine if args.fine else grade)
    if result.exists():
        require(json.loads(result.read_bytes()) == info, "Archived audit mismatch")
    else:
        with result.open("x", encoding="utf8") as out:
            json.dump(info, out, indent=1, allow_nan=False)
