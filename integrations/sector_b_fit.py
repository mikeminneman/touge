"""Conservative optional understorey and fine leaf placement, no terrain edits."""

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_banks as banks
from integrations import growth_weave as weave
from integrations import sector_b_audit as audit
from integrations.sector_b_review import require

# All foliage envelopes include their own 15 mm allowance at every LOD.
# Add 60 mm horizontally to every clearance test for leaf motion.
MOTION = 0.06


def stem_kind(key):
    """Classify the actual root. The vertical span of a tilted mat can exceed 1 m."""
    if key.startswith(("touge_mat_", "touge_susuki_")):
        return 0
    if key.startswith(("acrmg_decor_grass", "acrmg_decor_highgrass")):
        return 1
    if key.startswith(("touge_hedge_", "acrmg_decor_willow")):
        return 2
    if key.startswith(
        ("acrmg_decor_silverbirch", "acrmg_decor_blackpine", "acrmg_decor_blackmaple")
    ):
        return 3
    raise ValueError("Unrecognised parent template")


def stem_types(path):
    import csv

    with path.open(encoding="utf8", newline="") as f:
        stream = csv.reader(f)
        require(
            next(stream) == ["id", "template", "source", "line"], "Wrong stem ledger"
        )
        return np.fromiter((stem_kind(row[1]) for row in stream), dtype=np.int8)


def archive(xy):
    """Original vegetation, full V7 and optional V9. Keep each original root."""
    lo = xy.min(0) - 20
    hi = xy.max(0) + 20
    controls = []
    n = 0
    for group in ("before", "v7", "v9-supplement"):
        b = np.memmap(audit.ROOT / group / "bounds.bin", "<f8", mode="r").reshape(-1, 5)
        n += len(b)
        take = ((b[:, :2] > lo) & (b[:, :2] < hi)).all(1)
        a = b[take]
        if group != "before":
            declared = np.memmap(
                audit.ROOT / group / "declared.bin", "<f8", mode="r"
            ).reshape(-1, 5)
            require(
                declared.shape == b.shape
                and np.array_equal(declared[take, :2], a[:, :2]),
                "Unmatched old roots",
            )
            a[:, 4] = np.maximum(a[:, 4], declared[take, 3])
            kinds = stem_types(audit.ROOT / group / "index.csv")
            require(len(kinds) == len(b), "Missing parent template")
            level = kinds[take]
        else:
            level = np.zeros(len(a))
        controls.append(np.c_[a, level])
    for kind in ("trees", "cover"):
        a = (
            np.fromfile(audit.SOURCE / f"{kind}.bin", "<f4")
            .reshape(-1, 5)
            .astype(float)
        )
        n += len(a)
        controls.append(
            np.c_[
                a[:, :3],
                a[:, 2] + a[:, 4],
                a[:, 3],
                np.full(len(a), 3 if kind == "trees" else 2),
            ]
        )
    require(n == 26632 + 1216033 + 24459, "Different old plant count")
    return np.vstack(controls)


def previous(xy, old):
    """Root clearance, allowing understorey foliage beneath a measured crown."""
    prior = []
    for level in range(4):
        mask = old[:, 5] >= level
        prior.append(cKDTree(old[mask, :2]).query(xy)[0])
    return np.column_stack(prior)


def separation(d, tall):
    # Earlier roots stay in place, even if optional habitat is switched off.
    thresholds = np.where(
        tall[:, None], [0.39, 0.55, 0.8, 1.12], [0.32, 0.45, 0.63, 0.92]
    )
    return (d > thresholds).all(1)


def choices(s, old):
    xy = s["xy"]
    x, y = xy.T
    gap = audit.masks(s)["paired_gap"]
    prior = previous(xy, old)
    # Vary the size of adjacent groups across whole metres in survey space.
    clump = (
        0.46
        + 0.25 * np.sin(0.41 * x - 0.34 * y)
        + 0.16 * np.sin(0.24 * x + 0.64 * y)
        + 0.13 * np.cos(0.73 * x - 0.59 * y)
    )
    jitter = banks.hills.noise((xy + audit.ac.ORIGIN[:2]) * 11, 42)
    yaw = 2 * np.pi * banks.hills.noise((xy + audit.ac.ORIGIN[:2]) * 19, 83)
    cap = s["observed"] + s["residual"][:, None]
    green = (abs(s["residual"]) < 0.21) & (s["rms"] < 0.135) & (s["slope"] < 1.02)
    green &= (s["low_n"] >= 3) & (s["observed"][:, 0] > 0)
    # This pass does not narrow the recognised right-hand Fuji opening.
    green &= s["left"] | ((s["timed"] < 2950) | (s["timed"] >= 3900))
    tall = green & audit.masks(s)["understudy"] & (s["mid_n"] >= 8) & (cap[:, 1] > 1.20)
    tall &= (s["offset"] >= 2.75) & (s["offset"] < 30)
    tall &= (s["high_n"] < 3) | ((s["mid_n"] >= 14) & (s["low_n"] >= 5))
    tall &= (clump > 0.41) | (gap & (clump > 0.2))
    tall &= separation(prior, np.ones(len(xy), bool))
    short = green & gap & (cap[:, 0] > 0.26) & (clump > 0.21)
    short &= separation(prior, np.zeros(len(xy), bool))
    sel = np.flatnonzero(tall | short)
    # Only the type of habitat is observed. The clumps and their silhouettes
    # are artistic choices. Keep the more upright bamboo to brush habitat.
    bamboo = (s["habitat"] == 2) & (clump > 0.61) & (jitter > 0.45)
    kind = np.where(tall, np.where(bamboo, "Bamboo", "Coppice"), "Leaf")
    h = np.minimum(1.61, cap[:, 1] - 0.15) * (0.66 + 0.18 * clump + 0.13 * jitter)
    h = np.minimum(h, 0.86 + s["offset"] * 0.14)
    lower = np.minimum(0.52, cap[:, 0] - 0.05) * (0.7 + 0.20 * jitter)
    height = np.where(tall, h, lower)
    width = np.where(
        tall, 0.50 + 0.12 * height + 0.07 * jitter, 0.38 + 0.13 * clump + 0.06 * jitter
    )
    rank = (
        1.05 * gap
        + 0.94 * clump
        + 0.21 * jitter
        + 0.14 * tall
        + 0.28 * s["main_exposed"]
    )
    return sel, kind, height, width, yaw, rank


def settle(s, ids, choices, terrain, kit):
    _, kind, height, width, yaw, _ = choices
    rows = np.zeros(len(ids), dtype=banks.field.fit.ROW)
    ok = np.zeros(len(rows), bool)
    for name, points in kit.items():
        pick = np.flatnonzero(kind[ids] == name)
        if not len(pick):
            continue
        ix = ids[pick]
        xy = s["xy"][ix]
        base, gradient = terrain.sample(xy)
        require(
            np.isfinite(base).all() and (abs(base - s["floor"][ix]) < 0.001).all(),
            "Lost ground registration",
        )
        floor = base - audit.Z
        scale = height[ix] / points[:, 2].max()
        if name == "Leaf":
            good, pivot, q, extent, lo, hi = weave.fit_mats(
                terrain, points, xy, width[ix], scale, yaw[ix], floor[:, None]
            )
            radius, bottom, top = extent.T
        else:
            good, pivot, q, _, radius, bottom, top, lo, hi = banks.settle(
                terrain, xy, floor, gradient, points, width[ix], height[ix], yaw[ix]
            )
        cap = s["observed"][ix, int(name != "Leaf")] + s["residual"][ix]
        good &= (pivot + top - floor < cap) & (radius + MOTION < 1.25)
        # Reject a bank meeting a steep second face on the outer contact ring.
        ring = np.array(
            [
                [1, 0],
                [0, 1],
                [-1, 0],
                [0, -1],
                [0.707, 0.707],
                [-0.707, 0.707],
                [0.707, -0.707],
                [-0.707, -0.707],
            ]
        )
        sample = xy[:, None, :] + (radius + MOTION)[:, None, None] * ring
        test = terrain(sample.reshape(-1, 2)).reshape(len(ix), -1)
        good &= np.isfinite(test).all(1)
        for key, value in {
            "site": ix,
            "role": name,
            "width": width[ix],
            "scale": scale,
            "pivot": pivot,
            "quat": q,
            "radius": radius,
            "low": pivot + bottom,
            "high": pivot + top,
            "embed_min": lo,
            "embed_max": hi,
        }.items():
            rows[key][pick] = value
        ok[pick] = good
    return rows[ok]


def civil(s, rows, limits):
    i = rows["site"]
    xy = s["xy"][i]
    radius = rows["radius"] + MOTION
    high = rows["high"] - rows["pivot"]
    q = limits.query(xy)
    held = q.allowed(radius, high) & (q.soft_m > radius + 0.1)
    held &= banks.field.brush.guard(
        s["guide"][i], s["timed"][i], radius, s["left"][i], []
    )
    held &= q.pavement_m > radius + 1.0
    return held, q


def placements(s, terrain, kit, old, limits):
    choices_all = choices(s, old)
    ids = choices_all[0]
    rows = settle(s, ids, choices_all, terrain, kit)
    ok, _ = civil(s, rows, limits)
    valid = rows[ok]
    sites = valid["site"]
    choose = banks.select(
        s["xy"][sites], valid["radius"] + MOTION, choices_all[-1][sites], spacing=0.83
    )
    return valid[choose], {
        "shape_and_old_spacing": len(ids),
        "fitted": len(rows),
        "civil": len(valid),
        "sibling_spacing": int(choose.sum()),
    }
