"""Refit mown grass to follow contours within the same roadside reserves.

At the top of a steep ditch a round tuft runs out of headroom on its uphill
edge. Vary the two horizontal axes independently. Use actual all-LOD contact,
not the footprint radius, to accept each tuft. No underlying surface edits.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_field as field
from integrations import growth_habitat as habitat
from integrations import growth_mix as mix
from integrations import growth_mow as mow
from integrations import growth_weave as weave
from integrations.growth_sites import require
from integrations.growth_surface import HOME, open_surface
from touge.project import sha

OUT = HOME / "verge"


def sizes(gradient, gap, phase, variation, attempt):
    """Follow a contour in UE east/south axes, with irregular edges."""
    east, north = gradient.T
    incline = np.linalg.norm(gradient, axis=1)
    angle = np.arctan2(east, north)
    yaw = (
        angle
        + np.pi * (phase > 0.5)
        + (variation - 0.5) * (0.19 + 0.37 * np.exp(-6 * incline))
    )
    yaw = np.where(incline < 0.055, phase * np.pi * 2, yaw)
    # Spend most of the 18 cm on the uphill tips on steep banks, and
    # more of it on stalk height on a level one. Size in model scales.
    upright = (0.31 + 0.23 * variation) * np.clip(1 - 0.38 * incline, 0.64, 1)
    across = np.minimum(
        0.62 + 0.28 * phase, 0.126 * np.hypot(1.0, incline) / np.maximum(0.035, incline)
    )
    along = np.minimum(1.1 + 0.48 * phase, 0.79 + 1.15 * across)
    along = np.minimum(along, np.maximum(0.0, gap - 0.067) / 0.71)
    across = np.minimum(across, along * (0.53 + 0.30 * variation))
    return (
        along * (1, 0.77, 0.54)[attempt],
        across * (1, 0.71, 0.52)[attempt],
        upright * (1, 0.87, 0.79)[attempt],
        yaw,
    )


def fit(query, data, ids, models):
    rows = np.zeros(len(ids), dtype=field.fit.ROW)
    rows["site"] = ids
    transverse = np.zeros(len(ids))
    good = np.zeros(len(ids), bool)
    xy = data["xy"][ids]
    phase = weave.banks.hills.noise(xy * 91, 410)
    variation = weave.banks.hills.noise(xy * 51, 141)
    role = weave.shape(data, ids, 1)[0]
    for attempt in range(3):
        k = np.flatnonzero(~good)
        along, across, scale, yaw = sizes(
            data["terrain"][ids[k], 1:3],
            data["hard_m"][ids[k]],
            phase[k],
            variation[k],
            attempt,
        )
        for name in ("Skirt", "Straw"):
            target = np.flatnonzero(
                (role[k] == name) & (along > 0.125) & (across > 0.078)
            )
            if not len(target):
                continue
            sub = k[target]
            idx = ids[sub]
            valid, pivot, q, extent, lo, hi = weave.fit_mats(
                query,
                models[name],
                xy[sub],
                along[target],
                scale[target],
                yaw[target],
                data["terrain"][idx],
                across=across[target],
            )
            rows["quat"][sub] = q
            rows["width"][sub] = along[target]
            transverse[sub] = across[target]
            rows["scale"][sub] = scale[target]
            rows["pivot"][sub] = pivot
            rows["radius"][sub] = extent[:, 0]
            rows["low"][sub] = pivot + extent[:, 1]
            rows["high"][sub] = pivot + extent[:, 2]
            rows["role"][sub] = name
            rows["embed_min"][sub] = lo
            rows["embed_max"][sub] = hi
            valid &= extent[:, 2] < 0.1799
            valid &= extent[:, 0] < data["hard_m"][idx] - 0.025
            group = sub[valid]
            clearance = weave.gl.Clearance(
                *(data[key][ids[group]] for key in habitat.DISTANCES)
            )
            good[group] = field.qualified(clearance, data, rows[group], ids[group])
    return rows[good], transverse[good]


def save(output, rows, across, data):
    with output.open("x", encoding="utf8", newline="\n") as stream:
        for row, w in zip(rows, across, strict=True):
            v = field.fit.pack_row(
                row, data["xy"][row["site"]], field.control.ORIGIN[2]
            )
            v[0] = "verge-" + v[0][7:]
            v[1] = "touge_mat_" + str(row["role"]).lower()
            v[11] = round(float(w), 8)
            v[14:] = ["grass", "mow"]
            stream.write(json.dumps(v, separators=(",", ":"), allow_nan=False) + "\n")


def generate(output=OUT):
    require(
        output.resolve().is_relative_to(HOME.resolve()), "Use a private study folder"
    )
    output.mkdir(parents=True, exist_ok=False)
    refs = habitat.read_parent()
    require(sha(mow.CACHE) == mow.PIN, "Non-registered verge")
    with np.load(mow.CACHE) as bank:
        data = dict(bank)
    require(data["version"].item() == weave.gl.VERSION, "Changed mowing mask")
    with np.load(HOME / "v4/mown.npz") as ref:
        mown = ref["rows"]["site"]
        require(np.array_equal(data["xy"][mown], refs["mown"]), "Wrong mowing register")
    state = field.eligible(data, data["hard_m"])[0]
    require(np.all(state[mown] == 0), "Changed exclusions")
    valid = np.flatnonzero(state == 0)
    p = data["xy"][valid]
    # Keep past placements if any replacement fails contact or either view.
    clearance = cKDTree(np.vstack(list(refs.values()))).query(p)[0]
    close = (clearance < 0.147) | (cKDTree(refs["groves"]).query(p)[0] < 0.36)
    state[valid[close]] = field.REASONS.index("existing")
    state[mown] = 0
    ids = np.flatnonzero((state == 0) & (data["pavement_m"] < 1.47))
    print("Verge proposals", len(ids), flush=True)
    kit = weave.models()
    with open_surface(directory=output / "sampler") as query:
        batches = [
            fit(query, data, ids[i : i + 12000], kit) for i in range(0, len(ids), 12000)
        ]
    rows, width = [np.concatenate(chunk) for chunk in zip(*batches, strict=True)]
    active = rows["site"]
    # Keep original pivots first. Only thin duplicate new neighbours.
    original = np.zeros(len(state), bool)
    original[mown] = True
    pairs = cKDTree(data["xy"][active]).query_pairs(0.136, output_type="ndarray")
    take = np.ones(len(rows), bool)
    _i, j = pairs.T
    take[j[~original[active[j]]]] = False
    source = rows[take]
    accepted = field.protect(data, source, state)
    across = width[take][state[source["site"]] == 0]
    path = output / "verge.jsonl"
    save(path, accepted, across, data)
    omitted = ~np.isin(mown, accepted["site"])
    keep = output / "mown.jsonl"
    n = mix.subset(HOME / "v4/mown.jsonl", keep, omitted)
    stats = {
        "v4": habitat.V4,
        "verge": sha(path),
        "mown": sha(keep),
        "old": len(mown),
        "replaced": len(mown) - n,
        "retained": n,
        "new": int((~original[accepted["site"]]).sum()),
        "proposals": len(ids),
        "fitted": len(rows),
        "spaced": int(take.sum()),
        "written": len(accepted),
        "summit": int((state == field.REASONS.index("summit")).sum()),
        "lake": int((state == field.REASONS.index("lake")).sum()),
        "height_m": np.percentile(
            accepted["high"] - accepted["pivot"], [10, 50, 90]
        ).tolist(),
        "radius_m": np.percentile(accepted["radius"], [10, 50, 90]).tolist(),
    }
    require(
        stats["written"] == stats["new"] + stats["replaced"], "Missing verge placements"
    )
    np.savez_compressed(output / "verge.npz", rows=accepted, across=across)
    mix.put(output / "report.json", stats)
    print(stats, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    generate(**vars(parser.parse_args()))
