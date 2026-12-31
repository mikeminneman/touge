"""Replay the search for visible woodland boundaries in registered shoulder pairs.

The screening stage ranks views for inspection. The generator independently
rechecks the measured ground. No new surveying, live writes or game assets.
"""

import argparse
import hashlib
import json
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image

from integrations import sky_relief_trace as trace
from integrations import sky_return_rank
from integrations import sky_second as second
from scripts.ground_survey import require
from touge.project import sha

ROOT = second.OUT
DRIVE = ROOT.parent.parent / "drive01"
GEOMETRY = "842215a3d456733b827ddc32e30cbf485310edcad05924b7abb977a7d8856867"
FIELD = "50e0b6d925a125316dab5f12896608c5a252beede251b30bc8eab1560d09c321"
SIZE = (327, 184)
WINDOWS = (0, 1200, 2900, 3850, 6200, 7400, 9150, 11000, 13600)


def addresses(xyz):
    xy = np.floor(xyz[..., :2] / 4).astype("i8")
    require((np.abs(xy) < 32768).all(), "Coordinates outside bounded review grid")
    return xy[..., 0] * 65536 + xy[..., 1] + 32768


def centres(keys):
    return np.column_stack([keys // 65536, keys % 65536 - 32768]) * 4 + 2


def lookup(src, xyz):
    key = addresses(xyz)
    idx = np.searchsorted(src["key"], key).clip(0, len(src["key"]) - 1)
    return idx, src["key"][idx] == key


def crown_reach(src, doc):
    """Estimate coverage at 50 percent fade, before leaf transparency."""
    trees = sky_return_rank.roots(doc)
    out = np.zeros(len(src["key"]))
    xy = trees[:, :2]
    radius = int(np.ceil(trees[:, 3].max() / 4))
    for ix in range(-radius, radius + 1):
        for iy in range(-radius, radius + 1):
            k, v = lookup(src, xy + [ix * 4, iy * 4])
            v &= np.linalg.norm(src["xy"][k] - xy, axis=1) <= trees[:, 3]
            np.maximum.at(out, k[v], np.mean(trees[v, 8:10], 1))
    return out


def crossings(indices, slot, d, eligible, hue, size=SIZE):
    """Adjacent measured ground and backdrop at similar range, both images."""
    w, h = size
    require(
        len(indices) == len(set(indices))
        and np.all((indices >= 0) & (indices < w * h))
        and np.isfinite(d).all()
        and (d > 0).all(),
        "Invalid depth samples",
    )
    ids = np.full(w * h, -1, "i4")
    ids[indices] = np.arange(len(indices))
    pair = np.zeros(len(indices), bool)
    strong = pair.copy()
    for step in (1, -1, w, -w):
        dst = indices + step
        j = ids[dst.clip(0, len(ids) - 1)]
        near = (
            (j >= 0)
            & (dst >= 0)
            & (dst < len(ids))
            & (abs(indices % w - indices[j] % w) < 2)
        )
        match = eligible & eligible[j] & near & np.isin(slot, [1, 12]) & (slot[j] == 38)
        match &= abs(d - d[j]) < 0.035 * np.minimum(d, d[j])
        pair |= match
        strong |= match & ((hue - hue[j]) > 1).all(1)
    return pair, strong


def rate(data, rgb, src):
    xy = data["xyz"][:, :2]
    indices = data["idx"].astype(int)
    d = data["dist"]
    rows, observed = lookup(src, xy)
    lo = np.array(second.first.ORIGIN) - 8
    hi = lo + second.first.EXTENT + 16
    inside = np.all((xy > lo) & (xy < hi), axis=1)
    ok = observed & ~src["blocked"][rows] & ~inside & (d > 275) & (d < 2350)
    red, green, blue = rgb[indices].astype(float).transpose(2, 0, 1)
    ok &= (
        (green - red < 29)
        & (green - red >= -18)
        & (red - blue > -48)
        & (green < 164)
        & (green > 31)
    ).all(1)
    hue = red - blue
    pair, both = crossings(indices, data["slot"], d, ok, hue)
    warm = (hue > 8).all(1)
    cool = (-hue > 8).all(1) & (green - blue < 3).all(1)
    uncovered = ok & (src["reach"][rows] <= d)
    # Review weights are a prioritisation heuristic. Require a real material
    # crossing for focus cells regardless of the score of the surrounding area.
    rough = uncovered * (0.24 + 0.60 * warm + 0.24 * cool) + 1.7 * pair + 3 * both
    score = (
        rough
        * second.first.smooth(255.0, 365.0, d)
        * (1 - second.first.smooth(1910.0, 2600.0, d))
    )
    return round(score.sum()), xy[pair], int(both.sum())


def shoulders():
    require(sha(DRIVE / "report.json") == second.DRIVE, "Changed shoulder set")
    report = json.loads((DRIVE / "report.json").read_bytes())
    frames = report["frames"]
    doc = trace.trace.control()
    expected = {(m, side) for m in range(0, 13600, 50) for side in ("L", "R")}
    require(
        report["id"] == doc["id"]
        and doc["mesh"] == second.MESH
        and report["sources"]["index.json"]
        == sha(Path("site/generated/projects/skyline/growth/index.json")),
        "Changed viewer control",
    )
    require(
        len(frames) == len(expected)
        and {(r["m"], r["side"]) for r in frames} == expected,
        "Incomplete shoulder sweep",
    )
    return frames, doc


def images(row):
    pair = []
    for j, name in enumerate(("v9", "lab")):
        file = DRIVE / name / row["file"]
        require(sha(file) == row["views"][j]["sha256"], "Unregistered shoulder frame")
        with Image.open(file) as im:
            require(
                im.size == (982, 552) and im.mode == "RGB", "Unexpected frame source"
            )
            pair.append(
                np.asarray(im.resize(SIZE, Image.Resampling.BOX)).reshape(-1, 3)
            )
    return np.stack(pair, axis=1)


def height_field():
    """Bin observed one-metre LAS centres into four-metre EN squares across the route."""
    st = second.first
    sheets = second.DATA.sheets()
    origin = second.DATA.ORIGIN[:2]
    halo = np.stack(
        np.meshgrid(np.arange(-2, 405, 4), np.arange(-2, 305, 4)), axis=-1
    ).reshape(-1, 2)
    keys = np.unique(np.concatenate([addresses(halo + ll - origin) for ll in sheets]))
    xy = centres(keys)
    counts = np.zeros((len(xy), 2), dtype=int)
    lattice = np.indices((400, 300)).reshape(2, -1).T + 0.5
    for ll, (_, _, obs, _) in sheets.items():
        local = addresses(lattice + ll - origin)
        indices = np.searchsorted(keys, local)
        require((keys[indices] == local).all(), "Shifted observation grid")
        np.add.at(counts, indices, obs[:, :, [0, 3]].reshape(-1, 2))
    valid, high = counts.T
    require(np.all((high <= valid) & (valid <= 16)), "Ambiguous sheet ownership")
    good = (valid >= 8) & (high >= 6) & (high >= 0.5 * valid)
    for dx in (-2, 2):
        for dy in (-2, 2):
            rgb, scl = st.ridge.sensor(*(xy + origin + [dx, dy]).T)
            r, g, b = rgb.astype(float).T
            good &= (scl == 4) & (g >= r + 3) & (g >= b + 7) & ((rgb @ st.s.LUMA) < 145)
    guide = second.DATA.ac.path()[:, 1:3].astype("<f8")
    require(hashlib.sha256(guide.tobytes()).hexdigest() == st.GUIDE, "Changed route")
    _, holds = second.DATA.obstacles(None, None, None)
    blocked = np.ones(len(xy), bool)
    for batch in np.array_split(np.flatnonzero(good), 12):
        blocked[batch] = st.blocked_cells(xy[batch], guide, holds)
    return keys, blocked


def projected(frames, doc, fresh):
    """Use each recorded camera and the same horizontal streaming bound as the viewer."""
    poses = trace.poses(doc, frames)
    # The terrain reader clips against the 3D box. Extending only the culling
    # box in Z makes its 1220 m test horizontal, without moving any vertex.
    terrain = [
        {**t, "box": [*t["box"][:2], -1e5, *t["box"][3:5], 1e5]} for t in doc["terrain"]
    ]
    scene = {**doc, "terrain": terrain}
    boxes = trace.fragments(scene)
    for row, pose in zip(frames, poses, strict=True):
        require(
            abs(row["views"][1]["guide"] - pose["guide"]) < 0.0001,
            "Camera guide changed",
        )
        file = ROOT / "geometry" / Path(row["file"]).with_suffix(".npz")
        if not fresh and file.exists():
            with np.load(file) as f:
                yield row, dict(f)
            continue
        sample = trace.frame(scene, row, pose, boxes, *SIZE)
        z = ((sample["xyz"] - sample["eye"]) @ np.asarray(pose["forward"])).astype(
            "<f4"
        )
        ids = np.flatnonzero(
            np.isin(sample["slot"], [1, 12, 38]) & (z > 155) & (z < 2600)
        )
        yield (
            row,
            {
                "idx": ids.astype("<u2"),
                "xyz": sample["xyz"][ids].astype("<f4"),
                "slot": sample["slot"][ids].astype("u1"),
                "dist": sample["dist"][ids].astype("<f4"),
            },
        )


def run(fresh=False):
    # These caches are private derived terrain samples. Coverage is measured
    # independently from the worksheet used to build the final texture.
    frames, doc = shoulders()
    if fresh or not (ROOT / "source.npz").exists():
        keys, blocked = height_field()
    else:
        with np.load(ROOT / "source.npz") as file:
            keys, blocked = file["key"], file["blocked"]
    require(
        hashlib.sha256(keys.tobytes() + blocked.tobytes()).hexdigest() == FIELD,
        "Changed route evidence",
    )
    src = {"key": keys, "xy": centres(keys), "blocked": blocked}
    src["reach"] = crown_reach(src, doc)
    digest = hashlib.sha256()
    table = []
    focus = []
    for row, data in projected(frames, doc, fresh):
        for key in ("slot", "xyz", "idx", "dist"):
            digest.update(data[key].tobytes())
        score, cross, strong = rate(data, images(row), src)
        table.append((row["m"], row["side"], score, len(cross), strong))
        if 7400 <= row["m"] < 9150 and len(cross):
            focus.append(np.column_stack([cross, np.full(len(cross), row["m"])]))
    require(digest.hexdigest() == GEOMETRY, "Changed shoulder geometry")
    require(
        bool(focus) and second.screen_focus(np.vstack(focus)) == second.FOCUS,
        "Shifted woodland boundary",
    )
    return sorted(table, key=lambda row: -row[2])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Project both shoulders again without cached samples",
    )
    result = run(parser.parse_args().fresh)
    for lo, hi in pairwise(WINDOWS):
        region = [r for r in result if lo <= r[0] < hi]
        print(
            lo,
            hi,
            len(region),
            sum(r[3] for r in region),
            sum(r[4] for r in region),
            region[0],
        )
