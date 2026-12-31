"""Build a reproducible additive roadside planting plan for the Detailed stage.

This module consumes geometry, observations and art-direction decisions. It does
not write any game files. All calculations use local ENU metres except JSONL.
"""

import argparse
import json
import time
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import art_control as control
from integrations import brush, sward_field
from integrations import grass_field as gf
from integrations import growth_fit as fit
from integrations import growth_species as palette
from integrations.growth_sites import MESH, SEED, SITES, require
from integrations.growth_surface import HOME, open_surface
from integrations.plant_envelopes import envelopes
from touge.project import sha

PREVIEW = "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"
PILOTS = "4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5"
# Single registered Kengamine target from the original Skyline vegetation plan.
FUJI = (20674.4279348394, -70886.67185253251, 3776.0)
EXISTING = sward_field.OUTPUT / "field.json"
REASONS = (
    "accepted",
    "rock",
    "steep",
    "survey",
    "reserve",
    "existing",
    "built",
    "hard",
    "contact",
    "soft",
    "spacing",
    "summit",
    "lake",
    "manual",
)
SITE_PIN = "f2e8b6bd20d8cba2731dc3f9f8fac3309c837725bf67900ca7a4fc631a9fb244"


def read_sites(path=SITES):
    require(
        sha(path) == SITE_PIN,
        "Sites changed. Inspect the new register before placement.",
    )
    with np.load(path) as data:
        return dict(data)


def existing():
    preview = gf.PREVIEW / "index.json"
    require(
        sha(preview) == PREVIEW and sha(EXISTING) == PILOTS, "Unexpected pilot or brush"
    )
    index = json.loads(preview.read_bytes())
    pilots = np.array(
        [sward_field.row(x) for x in json.loads(EXISTING.read_bytes())["instances"]]
    )
    require(len(pilots) == 21782, "Missing retained plants")
    return envelopes(index, "trees"), envelopes(index, "cover"), pilots


def mark(state, mask, name):
    state[(state == 0) & mask] = REASONS.index(name)


def screen_existing(data, state, trees, cover, pilots):
    xy = data["xy"]
    # Trees cast shade and admit understory. Do not count the crown as bare
    # soil coverage, or reserve a whole crown of empty terrain at every trunk.
    tree_d, tree_i = cKDTree(trees[:, :2]).query(xy)
    bush_d, bush_i = cKDTree(cover[:, :2]).query(xy)
    grass_d, grass_i = cKDTree(pilots[:, :2]).query(xy)
    shade = np.clip(1 - tree_d / (1.4 * trees[tree_i, 3]), 0, 1)
    mark(
        state,
        (tree_d < 0.38)
        | (bush_d < np.maximum(0.28, cover[bush_i, 3] * 0.5))
        | (grass_d < np.maximum(0.25, pilots[grass_i, 7:9].max(1) * 1.03)),
        "existing",
    )
    return shade


def eligible(data, hard):
    state = np.zeros(len(hard), np.uint8)
    terrain = data["terrain"]
    mark(state, terrain[:, 3] >= 4, "rock")
    grade = np.linalg.norm(terrain[:, 1:3], axis=1)
    mark(state, grade >= np.tan(np.deg2rad(55)), "steep")
    mark(state, hard <= 0.19, "hard")
    mark(
        state,
        ~brush.guard(
            data["guide"], data["timed"], np.zeros(len(hard)), data["left"], []
        ),
        "reserve",
    )
    # Keep a low procedural fallback where the single metre lacks its own
    # fit but repeated neighbouring class-2 samples support growing ground.
    residual = data["residual"]
    obs = data["obs"]
    direct = np.isfinite(residual) & (abs(residual) <= 0.32)
    nearby = ~np.isfinite(residual) & (obs[:, 0] >= 4) & (obs[:, 1:3].max(1) >= 2)
    mark(state, ~direct & ~nearby, "survey")
    # A mapped urban polygon is not permission to plant a forecourt.
    managed = np.isin(data["habitat"], ["managed", "unknown"])
    mark(state, managed & ((obs[:, 1:3].max(1) < 3) | (hard < 1.2)), "built")
    shade = screen_existing(data, state, *existing())
    return state, grade, shade, direct


def proposals(data, indices, edge, hard, soft, grade, shade, direct):
    """Distinguish clumped mass from the low layer using repeated returns."""
    xy = data["xy"][indices]
    g = grade[indices]
    d = edge[indices]
    h = data["habitat"][indices]
    obs = data["obs"][indices].astype(float)
    shelter = np.maximum(shade[indices], np.minimum(0.82, obs[:, 3] / 11))
    # Alternate meters of denser mass with seams of lower plants. Continuous
    # spatial input lets patches cross tile and habitat survey boundaries.
    x, y = xy.T
    mass = (
        0.50
        + 0.21 * np.sin(0.68 * x + 0.35 * y)
        + 0.18 * np.cos(0.19 * x - 0.44 * y)
        + 0.11 * np.sin(0.129 * x - 0.107 * y)
    )
    tall = (obs[:, 2] >= 3) & (mass + 0.045 * obs[:, 2] > 0.49) & direct[indices]
    tall &= (d > 2.65 + 0.85 * mass) & (g < 1.04)
    variant = np.where(tall, "middle", np.where(shelter > 0.55, "understory", "low"))
    variant = np.where((d < 1.8) | (hard[indices] < 0.85), "cut", variant)
    variant = np.where((d < 0.85) | (soft[indices] < 0.65), "mow", variant)
    choice = palette.select_many(
        x,
        y,
        d,
        h,
        layer=variant,
        shade=shelter,
        exposure=np.clip(1 - 0.68 * shelter, 0, 1),
        season=0.78,
        seed=SEED,
    )
    rows = np.zeros(len(x), dtype=fit.ROW)
    rows["site"] = indices
    rows["type"] = np.searchsorted(fit.TYPES, choice.key)
    require(np.all(np.array(fit.TYPES)[rows["type"]] == choice.key), "Unknown palette")
    rows["role"] = choice.role
    rows["scale"] = choice.scale_z
    rows["visible"] = choice.visible_m
    width = choice.scale_xy
    # A flat, wider skirt on steep slopes would bridge gullies. Start smaller
    # in broken ground. Leave full upright brush scale untouched.
    limit = (hard[indices] - 0.05 - choice.height_m * (g / np.hypot(g, 1))) / 1.41
    width = np.minimum(width * np.where(g > 0.7, 0.78, 1), np.maximum(0.14, limit))
    rows["width"] = np.where(choice.native, choice.scale_z, width)
    return rows, choice.yaw_rad


def qualified(q, data, rows, idx):
    r = rows["radius"]
    h = rows["high"] - rows["pivot"]
    safe = q.allowed(r, h)
    return safe & brush.guard(
        data["guide"][idx], data["timed"][idx], r, data["left"][idx], []
    )


def spacing(xy, rows):
    """No duplicate stems across lattices. Prefer taller, evidence-led forms."""
    # Directed pair rejection is order-independent. Existing siblings may
    # overlap their tips, but not share a pivot.
    reach = np.minimum(0.46, 0.46 * rows["width"])
    pairs = cKDTree(xy).query_pairs(0.92, output_type="ndarray")
    i, j = pairs.T
    delta = xy[i] - xy[j]
    bad = (delta * delta).sum(1) < (reach[i] + reach[j]) ** 2
    i, j = i[bad], j[bad]
    priority = rows["visible"]
    keep = np.ones(len(xy), bool)
    keep[np.where(priority[i] >= priority[j], j, i)] = False
    return keep


def protect(data, rows, state):
    require(sha(gf.FOLDER / "mesh.npz") == MESH, "Sightline registration changed")
    with np.load(gf.FOLDER / "mesh.npz") as source:
        eyes = source["centerline"] + [0, 0, 1.32]
    require(eyes.shape == (69960, 3), "Missing driver eyes")
    target = np.array(FUJI) - control.ORIGIN
    ids = rows["site"]
    xy = data["xy"][ids]
    good = np.ones(len(rows), bool)
    for start in range(0, len(rows), 8192):
        s = slice(start, start + 8192)
        good[s] = brush.summit_clear(
            eyes, target, xy[s], rows["low"][s], rows["high"][s], rows["radius"][s]
        )
    state[ids[~good]] = REASONS.index("summit")
    print("Fuji held", int((~good).sum()), flush=True)
    stamp = {"frame": control.FRAME, "archive": 43, "preview": PREVIEW}
    keep = gf.lake(
        xy[good], rows["radius"][good], rows["low"][good], rows["high"][good], stamp
    )
    state[ids[good][~keep]] = REASONS.index("lake")
    return rows[good][keep]


def publish(data, rows, state, output):
    output.mkdir(exist_ok=True, parents=True)
    require(
        len(rows) == (state == 0).sum() and np.all(state[rows["site"]] == 0),
        "Disposition does not match the output",
    )
    ids = rows["site"]
    require(len(np.unique(ids)) == len(rows), "Duplicated site")
    files = {}
    for layer, mask in (
        ("near", data["tier"][ids] == 0),
        ("middle", data["tier"][ids] != 0),
    ):
        file = output / (layer + ".jsonl")
        with file.open("w", encoding="utf8", newline="\n") as out:
            for row in rows[mask]:
                record = fit.pack_row(row, data["xy"][row["site"]], control.ORIGIN[2])
                out.write(
                    json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n"
                )
        files[file.name] = {"count": int(mask.sum()), "sha256": sha(file)}
    np.savez_compressed(output / "field.npz", rows=rows, state=state)
    receipt = {
        "frame": control.FRAME,
        "origin": control.ORIGIN,
        "sites": SITE_PIN,
        "pilots": PILOTS,
        "files": files,
        "register": sha(output / "field.npz"),
        "templates": dict(Counter(fit.TYPES[i] for i in rows["type"])),
        "roles": dict(Counter(rows["role"].tolist())),
        "status": {s: int((state == i).sum()) for i, s in enumerate(REASONS)},
    }
    print(receipt, flush=True)
    (output / "receipt.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf8"
    )
    return receipt


def cache_limits(path):
    """Measure all clearances once. Persist full precision and mask identity."""
    from integrations import growth_limits as gl

    limits = gl.load()
    data = read_sites()
    fields = ["hard_m", "soft_m", "pavement_m", "hard_reason", "soft_reason"]
    saved = {k: [] for k in fields}
    for chunk in np.array_split(data["xy"], 14):
        q = limits.query(chunk)
        for k in fields:
            saved[k].append(getattr(q, k))
        print("Clearances", sum(map(len, saved["hard_m"])), flush=True)
    np.savez_compressed(
        path,
        **{k: np.concatenate(v) for k, v in saved.items()},
        version=gl.VERSION,
        sites=SITE_PIN,
    )
    print("Clearance cache", sha(path), flush=True)


def alternative(rows, yaw, grade, hard, soft, step):
    """Retry small folds with a shorter contact spread or a mown fan.

    Upright brush that cannot follow a slope is never tilted. Keep its
    intended range of heights using the original leaf shapes instead.
    """
    ids = rows["site"]
    g = grade[ids]
    target = rows["visible"]
    mow = (soft[ids] < 0.65) | (hard[ids] < 0.51) | (step == 2)
    foliage = (target > 0.42) & ~mow
    rows["type"] = np.where(foliage, fit.TYPES.index(palette.CUT), fit.COVER)
    rows["role"] = np.where(mow, "mow", np.where(foliage, "fringe", "low"))
    h = np.where(
        mow,
        0.154,
        np.where(
            foliage,
            np.clip(target / 0.94, 0.42, 0.94),
            np.clip(target / 0.8474, 0.23, 0.48),
        ),
    )
    width = np.where(foliage, 0.57, 0.49) + 0.10 * np.cos(yaw)
    width = np.where(mow, 0.29 + 0.04 * np.sin(yaw), width)
    width = np.minimum(
        width,
        np.maximum(0.13, (hard[ids] - 0.032 - 1.05 * h * g / np.hypot(g, 1)) / 1.41),
    )
    rows["scale"] = h
    rows["width"] = np.minimum(
        width, np.where(step == 1, 0.84, 0.56) * rows["width"]
    ).clip(0.13, None)
    rows["visible"] = h * np.where(foliage, 0.9392, 0.84739)


def place(data, screen, query, *, batch=40000):
    from integrations import growth_limits as gl

    hard, soft, edge = [screen[k] for k in ("hard_m", "soft_m", "pavement_m")]
    state, grade, shade, direct = eligible(data, hard)
    groups = []
    total = 0
    waiting = np.flatnonzero(state == 0)
    start = time.monotonic()
    for pos in range(0, len(waiting), batch):
        ids = waiting[pos : pos + batch]
        rows, yaw = proposals(data, ids, edge, hard, soft, grade, shade, direct)
        for step in range(3):
            if not len(ids):
                break
            if step:
                alternative(rows, yaw, grade, hard, soft, step)
            hit = fit.fit(query, data["xy"][ids], data["terrain"][ids], rows, yaw)
            good = np.zeros(len(ids), bool)
            ix = ids[hit]
            if len(ix):
                good[hit] = qualified(
                    gl.Clearance(hard[ix], soft[ix], edge[ix]), data, rows[hit], ix
                )
            total += int(good.sum())
            groups.append(rows[good])
            if step == 2:
                mark_unfit(data, rows, state, hard, hit, good)
            rows, yaw, ids = rows[~good], yaw[~good], ids[~good]
        print(
            "Terrain",
            min(pos + batch, len(waiting)),
            total,
            round(time.monotonic() - start, 1),
            flush=True,
        )
    return np.concatenate(groups), state


def mark_unfit(data, rows, state, hard, hit, good):
    idx = rows["site"]
    state[idx[~hit]] = REASONS.index("contact")
    failed = hit & ~good
    r = rows["radius"]
    hold = ~brush.guard(
        data["guide"][idx], data["timed"][idx], r, data["left"][idx], []
    )
    state[idx[failed]] = REASONS.index("soft")
    state[idx[failed & (hard[idx] <= r + 0.05)]] = REASONS.index("hard")
    state[idx[failed & hold]] = REASONS.index("reserve")


def generate(cache, output):
    from integrations import growth_limits as gl

    data = read_sites()
    with np.load(cache) as source:
        require(
            source["version"].item() == gl.VERSION
            and source["sites"].item() == SITE_PIN,
            "Clearance or planting register changed",
        )
        limits = {k: source[k] for k in ("hard_m", "soft_m", "pavement_m")}
    require(
        all(
            v.shape == (len(data["xy"]),) and not np.isnan(v).any() and (v >= 0).all()
            for v in limits.values()
        ),
        "Invalid cached clearances",
    )
    output.mkdir(exist_ok=True, parents=True)
    with open_surface() as query:
        rows, state = place(data, limits, query)
    ids = rows["site"]
    keep = spacing(data["xy"][ids], rows)
    state[ids[~keep]] = REASONS.index("spacing")
    rows = rows[keep]
    np.savez_compressed(output / "fitted.npz", rows=rows, state=state)
    print("Before views", len(rows), flush=True)
    rows = protect(data, rows, state)
    return publish(data, rows, state, output)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--cache", type=Path, default=HOME / "limits.npz")
    parser.add_argument("--output", type=Path, default=HOME)
    parser.add_argument("--limits-only", action="store_true")
    args = parser.parse_args()
    if not args.cache.exists():
        cache_limits(args.cache)
    if not args.limits_only:
        generate(args.cache, args.output)


if __name__ == "__main__":
    main()
