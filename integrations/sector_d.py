"""Optional low and middle layer for the surveyed bends on Skyline.

Never seed from the screenshot or occupy an old reserve. A real audit miss
can propose a location for review, then the nearest metre of ground support,
repeated laser returns, living habitat and the actual plant decide the fit.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_banks as banks
from integrations import growth_bend_review as bend
from integrations import growth_field as field
from integrations import growth_hills_views as views
from integrations import growth_limits as limits
from integrations import growth_openings as viewshed
from integrations import growth_sites as sites
from integrations import growth_weave as weave
from integrations import sector_d_review as review
from integrations.growth_sites import require
from integrations.growth_surface import open_surface
from touge import art_boundary
from touge.project import sha

REGISTER = {
    "v7/declared.bin": (
        1216033,
        "a96005be0d62cfd954c209abe28379fc24c996494ff34f24e575ffbefd2e1800",
    ),
    "v9-supplement/declared.bin": (
        24459,
        "fd96035be58895137492f8d8fed57c49b1e4ded0964c04a3505d818a06d40782",
    ),
    "before/bounds.bin": (
        21782,
        "864f1c5b857eb3bf2668a3d0e4e157f6e58d14e6c7150ab269830d04966624a1",
    ),
}
MIN_ROOT = 0.32
ORIGIN = np.asarray(field.control.ORIGIN)


def registered(box):
    """Read every old stem in the sector and overlap, including withheld V9."""
    parts = []
    low, high = box

    def keep(points):
        # Every tested envelope is much smaller than this collar.
        return ((points >= low - 16) & (points <= high + 16)).all(axis=1)

    for name, (n, digest) in REGISTER.items():
        f = review.ROOT / name
        require(
            sha(f) == digest and f.stat().st_size == n * 40,
            "Unexpected plant register " + name,
        )
        raw = np.memmap(f, mode="r", dtype="<f8", shape=(n, 5))
        rows = raw[keep(raw[:, :2])]
        if name == "before/bounds.bin":
            rows = np.c_[rows[:, :3], rows[:, 4], rows[:, 3] - rows[:, 2]]
        parts.append(rows)
    for rows in field.existing()[:2]:
        parts.append(rows[keep(rows[:, :2])])
    return np.vstack(parts)


def seeds(audit):
    """Look for visible low cover with either a missing mask or no upper mass.

    The old sample lattice only chooses survey cells. One deterministic
    jitter per quarter-metre square avoids diagonal bands and
    duplicate probes where the road returns near itself.
    """
    offsets = 0.25 + np.arange(64) * 0.5
    source = audit["ev"]
    old = audit["pair"]
    yes = (audit["trial"] == 5) & (source["reason"] == 0) & (audit["view"]["seen"] != 0)
    yes &= (source["signals"] & 12 != 0) & (offsets <= 24)
    yes &= (old["top"] < 0.39) & (old["brush"] < 0.54)
    centres = audit["xy"][yes] + ORIGIN[:2]
    addresses = np.unique(np.floor(centres * 2).astype(int), axis=0)
    quadrants = np.indices((2, 2)).reshape(2, -1).T
    addresses = (2 * addresses[:, None] + quadrants).reshape(-1, 2)
    noise = banks.hills.noise
    random = np.c_[noise(addresses, 397), noise(addresses, 641)]
    return ((addresses + 0.105 + 0.79 * random) / 4 - ORIGIN[:2]).round(5)


def prior_radius(rows):
    # The supporting trunk, not the overhead crown, limits a ground plant.
    return np.where(rows[:, 4] > 4, 1.36, rows[:, 3])


def available(points, old):
    """Largest new radius consistent with half the sum of plant radii."""
    radii = prior_radius(old)
    require(
        len(old) > 0 and np.all((radii > 0) & (radii < 12)), "Missing spacing controls"
    )
    tree = cKDTree(old[:, :2])
    nearest = tree.query(points)[0]
    possible = np.full(len(points), 1.5)
    # Every possible conflict lies within half the largest sum of radii.
    bound = (float(radii.max()) + 1.5) * 0.5 + 0.002
    for i in range(0, len(points), 4096):
        s = slice(i, i + 4096)
        pairs = cKDTree(points[s]).sparse_distance_matrix(
            tree, bound, output_type="ndarray"
        )
        np.minimum.at(
            possible[s], pairs["i"], pairs["v"] * 2 - radii[pairs["j"]] - 0.002
        )
    possible[nearest <= MIN_ROOT + 0.002] = -1.0
    return possible


LEVELS = "9cade7768748ca01a9713b269764a2d41c8104adc9609f100e53902e6960576b"


def levels_at(metre):
    """Repeated low cover and the lower part of the middle band only."""
    path = review.OUT / "levels.npz"
    require(sha(path) == LEVELS, "Unknown sector returns")
    with np.load(path, allow_pickle=False) as source:
        ids = source["ids"]
        heights = source["heights"]
    pos = np.searchsorted(ids, metre)
    require(
        (pos < len(ids)).all() and np.array_equal(metre, ids[pos]),
        "No registered survey metre",
    )
    return heights[pos, 0], heights[pos, 2]


def survey(query, xy, space):
    """Read the real display surface first, then fit direct survey evidence."""
    terrain = query(xy, full=True)
    slope = np.linalg.norm(terrain[:, 1:3], axis=1)
    base = np.isfinite(terrain).all(1) & (terrain[:, 3] <= 2) & (slope < 1.30)
    grid, observed = sites.read_evidence()
    en = xy + ORIGIN[:2]
    residual, obs = sites.observations(en, terrain[:, 0] + ORIGIN[2], grid, observed)
    metre = grid.index(en)
    own = observed[metre]
    low = np.maximum(own["low"], own["middle"])
    evidence = base & (metre >= 0) & (abs(residual) < 0.24) & (obs[:, 0] >= 5)
    evidence &= (low >= 3) & (obs[:, 1:3].max(1) >= 3)
    ids = np.flatnonzero(evidence)
    low_hi, mid_hi = levels_at(metre[ids])
    flat = own["rms"][ids] < 0.2
    del grid, observed, own
    p = xy[ids]
    t = terrain[ids]
    line = field.control.path()
    marks = art_boundary.station(np.c_[p, t[:, 0]], line)
    ref = field.control.WEB / "timing.json"
    require(
        sha(ref) == sites.TIMING and sha(field.gf.ZONES) == sites.brush_survey.MOE,
        "Route or habitat changed",
    )
    times = np.interp(marks.guide, *np.array(json.loads(ref.read_bytes())["samples"]).T)
    names = sites.brush_survey.labels(json.loads(field.gf.ZONES.read_bytes()), en[ids])
    habitat = field.palette.habitat_groups(names)
    q = limits.load().query(p)
    data = {
        "xy": p,
        "terrain": t,
        "timed": times,
        "guide": marks.guide,
        "left": marks.left > 0,
        "hard_m": q.hard_m,
        "soft_m": q.soft_m,
        "pavement_m": q.pavement_m,
        "space": space[ids],
        "habitat": habitat,
        "obs": obs[ids],
        "residual": residual[ids],
        "slope": slope[ids],
        "direct": low[ids],
        "leaf": low_hi,
        "mid": mid_hi,
        "elevated": np.maximum(low_hi, mid_hi),
    }
    ok = field.eligible(data, q.hard_m)[0] == 0
    ok &= flat & (data["elevated"] > 0)
    ok &= (
        review.interval(times)
        & (marks.distance < 30)
        & (q.pavement_m > 1.07)
        & (q.pavement_m < 24.5)
    )
    ok &= ~np.isin(habitat, ["managed", "unknown"])
    data = {k: v[ok] for k, v in data.items()}
    return data


def clumps(data, folder):
    """Small thickets where direct metre and neighbouring returns agree."""
    idx, names, width, height, yaw = banks.groups(data, data, data["elevated"])
    gap = data["pavement_m"][idx]
    limit = data["space"][idx]
    keep = (gap >= 2.6) & (limit > 0.55) & (data["elevated"][idx] >= 1.2)
    # No new wall next to a bend. The half-height margin helps retain
    # a legible shoulder even when a full stand would fit the metre.
    height = np.minimum(height, np.clip(0.66 + 0.064 * gap, 0.88, 1.65))
    width = np.minimum(0.79 * width, np.maximum(0.48, 0.86 * limit))
    rows, _ = banks.fit_banks(
        data,
        data,
        idx[keep],
        names[keep],
        width[keep],
        height[keep],
        yaw[keep],
        folder / "sampler",
    )
    return rows


def bank_leaf(data, idx, step):
    """Upslope forms taper through a shorter litter fringe.

    Keep the measured thirds as an independent height guard after fitting.
    No long lance of stretched low grass on a near-vertical bank.
    """
    xy = data["xy"][idx]
    d = data["pavement_m"][idx]
    limit = data["space"][idx]
    p = banks.hills.noise(xy * 21, 11)
    yaw = banks.hills.noise(xy * 37, 44) * 2 * np.pi
    slope = data["slope"][idx]
    roomy = (d > 1.52) & (limit > 0.33) & (data["soft_m"][idx] > 0.50)
    shaded = data["obs"][idx, 3] > 2
    leaf = (
        roomy & ((data["obs"][idx, 2] >= 3) | shaded) & (data["elevated"][idx] > 0.36)
    )
    dry = ~shaded & (slope < 0.43) & (p < 0.22)
    names = np.where(leaf, "Leaf", np.where(dry, "Straw", "Skirt"))
    w = np.where(leaf, 0.47 + 0.24 * p, 0.52 + 0.23 * p)
    w = np.minimum(w, np.where(leaf, limit * 0.74, limit * 0.95))
    h = np.where(leaf, 0.66 + 0.40 * p, 0.86 + 0.56 * p)
    if step:
        w *= 0.76
        h *= 0.81
    return names, w, h, yaw


def edge_clearance(rows, data):
    k = rows["site"]
    reach = rows["radius"]
    # Leave room for a locally wider silhouette, service margins, and the
    # retained previous sector at the transition. Unit tests guard ownership.
    crown = rows["high"] - data["terrain"][k, 0]
    minimum = np.where(crown > 0.74, 1.75, np.where(crown > 0.36, 1.21, 0.73))
    return (
        (reach <= data["space"][k])
        & (reach < 1.49)
        & (data["pavement_m"][k] > minimum + reach)
        & (crown > 0.085)
        & (crown <= np.minimum(1.78, data["elevated"][k]))
    )


def fit(data, folder):
    hedge = clumps(data, folder)
    hedge = hedge[edge_clearance(hedge, data)]
    choices = np.ones(len(data["xy"]), bool)
    choices[hedge["site"]] = False
    idx = np.flatnonzero(choices)
    kit = weave.models()
    with open_surface(directory=folder / "sampler") as query:
        batches = [
            weave.fit_group(query, kit, data, idx[i : i + 5000], distribution=bank_leaf)
            for i in range(0, len(idx), 5000)
        ]
    mats = np.concatenate(batches)
    mats = mats[edge_clearance(mats, data)]
    return np.concatenate([hedge, mats])


def road_clear(data, rows):
    path = bend.view.checked(
        bend.view.control.WEB / "art-pass/7171951259e27c59/drive.bin", bend.DRIVE
    )
    path = np.frombuffer(path, "<f8").reshape(17491, 6)
    # A half-metre sweep at the known inner bend plus independent targets
    # along the entire section. The lower target catches crest intrusions.
    stations = np.arange(review.START - 65, review.END + 5, 1.0)
    blocked = np.zeros(len(rows), bool)
    count = 0
    ids = rows["site"]
    for strip in np.array_split(stations, 14):
        m, offset, h, look = np.array(
            np.meshgrid(strip, [-1.45, 0, 1.45], [0.4, 1.2], np.arange(10.0, 55.1, 1.0))
        ).reshape(4, -1)
        rays = np.stack(
            [bend.eye(path, m, -1.45, 1.4), bend.eye(path, m + look, offset, h)], axis=1
        )
        if strip[0] <= 8000 <= strip[-1]:
            rays = np.vstack([rays, bend.rays(path, [7999.63])])
        held, _ = views.cylinders(
            rays,
            data["xy"][ids],
            rows["low"] + ORIGIN[2] - 0.055,
            rows["high"] + ORIGIN[2] + 0.055,
            rows["radius"] + 0.055,
        )
        blocked |= held
        count += len(rays)
    return ~blocked, count


def save(rows, data, folder):
    dest = folder / "plants.jsonl"
    with dest.open("x", encoding="utf8", newline="\n") as out:
        for entry in rows:
            i = entry["site"]
            item = field.fit.pack_row(entry, data["xy"][i], ORIGIN[2])
            shrub = entry["role"] in ("Bamboo", "Coppice")
            item[0] = "sector-d-" + item[0][7:]
            item[1] = ("touge_hedge_" if shrub else "touge_mat_") + str(
                entry["role"]
            ).lower()
            item[14:] = ["shrub" if shrub else "grass", "sector-d"]
            out.write(json.dumps(item, separators=(",", ":"), allow_nan=False) + "\n")
    return sha(dest)


def generate(folder):
    require(
        folder.resolve().is_relative_to(review.OUT.resolve()),
        "Private section output only",
    )
    folder.mkdir(exist_ok=True, parents=True)
    require(not (folder / "plants.jsonl").exists(), "Choose a new result folder")
    audit = review.source()
    xy = seeds(audit)
    observed = registered((xy.min(axis=0), xy.max(axis=0)))
    space = available(xy, observed)
    mask = space > 0.235
    print("Review and available", len(xy), int(mask.sum()), flush=True)
    stats = {"candidates": len(xy), "spaced": int(mask.sum())}
    with open_surface(directory=folder / "sampler") as query:
        data = survey(query, xy[mask], space[mask])
    print("Direct and aligned", len(data["xy"]), flush=True)
    stats["supported"] = len(data["xy"])
    np.savez_compressed(folder / "support.npz", **data)
    rows = fit(data, folder)
    print("Fitted", len(rows), flush=True)
    stats["fitted"] = len(rows)
    ids = rows["site"]
    status = viewshed.classify(
        ORIGIN[2], data["xy"][ids], rows, *viewshed.registered_rays()
    )
    stats["holds"] = np.bincount(status, minlength=4).tolist()
    rows = rows[status == 0]
    ids = rows["site"]
    passed = field.protect(data, rows, np.zeros(len(data["xy"]), dtype=np.uint8))
    require(len(passed) == len(rows), "Legacy clearances disagree")
    xy = data["xy"][ids]
    scores = rows["high"] - rows["pivot"] + 0.13 * banks.hills.noise(xy * 19, 114)
    select = banks.select(xy, np.maximum(rows["radius"], 0.31), scores, spacing=0.59)
    rows = rows[select]
    print("After spacing", len(rows), stats, flush=True)
    visible, rays = road_clear(data, rows)
    stats["road_rays"] = rays
    stats["road_held"] = int((~visible).sum())
    rows = rows[visible]
    k = rows["site"]
    stats["count"] = len(rows)
    stats["left"] = int(data["left"][k].sum())
    stats["roles"] = dict(Counter(rows["role"].tolist()))
    stats["sha256"] = save(rows, data, folder)
    np.savez_compressed(folder / "accepted.npz", rows=rows)
    (folder / "result.json").write_text(
        json.dumps(stats, indent=2) + "\n", encoding="utf8"
    )
    print(stats, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=review.OUT)
    generate(parser.parse_args().output)
