"""Test contiguous understory against the strict skyline rule in two layers.

The thickets file is *always* a separate, optional review layer. Each of its
plants has failed the historical Fuji screen. All other tests still apply.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_banks as banks
from integrations import growth_field as field
from integrations import growth_mix as mix
from integrations import growth_weave as weave
from integrations.growth_sites import require
from integrations.growth_surface import HOME
from touge.project import sha

V4 = "46e1fa549a96c4412da52f19b65bb3291c9611dc3f861490eed5796560c48dcc"
OUT = HOME / "habitat"
DISTANCES = ("hard_m", "soft_m", "pavement_m")


def read_parent():
    ticket = HOME / "v4/ticket.json"
    require(sha(ticket) == V4, "Unreviewed reference study")
    doc = json.loads(ticket.read_bytes())
    require(doc["hedge_kit_sha256"] == banks.KIT_PIN, "Wrong thicket kit")
    refs = {}
    for layer in doc["layers"]:
        p = Path(layer["file"])
        require(sha(p) == layer["sha256"], "Changed parent layer")
        refs[layer["name"]] = mix.positions(p)
    return refs


def lattices():
    """Use both pre-surveyed root lattices, with their own full civil proof."""
    path = weave.OUT / "bank.npz"
    require(sha(path) == weave.BANK, "Changed interstitial survey")
    data = field.read_sites()
    with np.load(HOME / "limits.npz") as c:
        require(
            c["version"].item() == banks.gl.VERSION
            and c["sites"].item() == field.SITE_PIN,
            "Changed civil registration",
        )
        data.update({k: c[k] for k in DISTANCES})
    with np.load(path) as b:
        require(b["version"].item() == banks.gl.VERSION, "Old interstitial clearance")
        return {
            k: np.concatenate([data[k], b[k]])
            for k in (
                *DISTANCES,
                "guide",
                "timed",
                "left",
                "xy",
                "terrain",
                "obs",
                "habitat",
                "residual",
            )
        }


def supported(data, observed):
    """Anchor a lobed mass in its own observed metre, including back rows."""
    d = data["pavement_m"]
    obs = data["obs"]
    gap = np.minimum(data["hard_m"] - 0.09, data["soft_m"] - 0.11)
    valid = (d >= 1.48) & (d <= 22.5) & (gap > 0.51) & (observed >= 1.04)
    valid &= (obs[:, 2] >= 4) & (obs[:, 0] >= 5) & (np.abs(data["residual"]) < 0.26)
    valid &= np.isin(data["habitat"], ["scrub", "bamboo", "wood", "mixed"])
    t = data["terrain"]
    valid &= (t[:, 3] <= 2) & (np.linalg.norm(t[:, 1:3], axis=1) < 1.0)
    valid &= field.brush.guard(
        data["guide"], data["timed"], np.zeros(len(d)), data["left"], []
    )
    return valid


def candidates(data, observed, refs):
    xy = data["xy"]
    ids = np.flatnonzero(supported(data, observed))
    for p, r in [
        *zip(field.existing(), (0.65, 0.39, 0.27), strict=True),
        (refs["groves"], 0.56),
        (refs["banks"], 0.79),
        (np.vstack(list(refs.values())), 0.19),
    ]:
        ids = ids[cKDTree(p[:, :2]).query(xy[ids])[0] > r]
    e, n = xy[ids].T
    gap = np.minimum(data["hard_m"][ids] - 0.09, data["soft_m"][ids] - 0.11)
    d = data["pavement_m"][ids]
    clump = (
        0.5
        + 0.22 * np.sin(0.39 * e - 0.24 * n)
        + 0.18 * np.sin(0.52 * n + 0.11 * e)
        + 0.10 * np.cos(0.85 * e + 0.29 * n)
    )
    jitter = banks.hills.noise(xy[ids] * 23, 995)
    yaw = banks.hills.noise(xy[ids] * 13, 427) * np.pi * 2
    bamboo = (data["habitat"][ids] == "bamboo") | (
        (data["habitat"][ids] == "scrub") & (clump > 0.7)
    )
    # The observed third-highest return is a ceiling, not a species label.
    h = np.minimum(observed[ids], 2.68) * (0.82 + 0.09 * clump + 0.08 * jitter)
    h = np.minimum(h, 1.03 + 0.55 * (d - 1.48) + 0.13 * jitter)
    w = np.minimum(gap - 0.075, np.clip(0.6 + 0.23 * h + 0.19 * clump, 0.65, 1.4))
    return ids, np.where(bamboo, "Bamboo", "Coppice"), w, h, yaw


def partition(data, rows):
    """Screen every candidate against the lake, even a failed summit test."""
    state = np.zeros(len(data["xy"]), np.uint8)
    strict = field.protect(data, rows, state)
    held = rows[state[rows["site"]] == field.REASONS.index("summit")]
    if len(held):
        stamp = {"frame": field.control.FRAME, "archive": 43, "preview": field.PREVIEW}
        keep = field.gf.lake(
            data["xy"][held["site"]], held["radius"], held["low"], held["high"], stamp
        )
        state[held["site"][~keep]] = field.REASONS.index("lake")
        held = held[keep]
    return strict, held, state


def write(output, key, rows, data):
    site = rows["site"]
    path = output / (key + ".jsonl")
    with path.open("x", encoding="utf8", newline="\n") as out:
        for r in rows:
            row = field.fit.pack_row(r, data["xy"][r["site"]], field.control.ORIGIN[2])
            row[0] = key + "-" + row[0][7:]
            row[1] = "touge_hedge_" + str(r["role"]).lower()
            row[14:] = ["shrub", "thicket"]
            out.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
    bend = (
        data["left"][site]
        & (data["timed"][site] >= 11250)
        & (data["timed"][site] < 11275)
    )
    return {
        "sha256": sha(path),
        "rows": len(rows),
        "bend_left": int(bend.sum()),
        "minami_height_m": np.percentile(
            (rows["high"] - rows["pivot"])[bend], [10, 50, 90]
        ).tolist()
        if bend.any()
        else [],
    }


def generate(output=OUT):
    require(output.resolve().is_relative_to(HOME.resolve()), "Use private study output")
    output.mkdir(exist_ok=False, parents=True)
    refs = read_parent()
    data = lattices()
    measured = banks.observations(data["xy"], banks.hills.g.ROOT / "strata")
    args = candidates(data, measured, refs)
    print("Supported", len(args[0]), flush=True)
    ready, ok = banks.fit_banks(data, data, *args, output / "sampler")
    keep = banks.select(
        data["xy"][ready["site"]],
        ready["radius"],
        args[3][ok] + 0.18 * np.sin(args[4][ok]),
        spacing=0.425,
    )
    strict, held, state = partition(data, ready[keep])
    registered = ready[keep]["site"]
    np.savez_compressed(
        output / "ledger.npz",
        site=registered,
        reason=state[registered],
        measured=measured[registered],
        xy=data["xy"][registered],
        timed=data["timed"][registered],
    )
    doc = {
        "reference": V4,
        "original_sites": field.SITE_PIN,
        "interstitial": weave.BANK,
        "strata": banks.hills.STRATA,
        "civil": banks.gl.VERSION,
        "kit": banks.KIT_PIN,
        "eligible": len(args[0]),
        "fitted": len(ready),
        "spaced": len(registered),
        "lake_held": int((state == field.REASONS.index("lake")).sum()),
        "reinforce": write(output, "reinforce", strict, data),
        "thickets": write(output, "thickets", held, data),
        "warning": "thickets is optional only. All its padded envelopes conflict with the Fuji guard.",
    }
    require(
        doc["lake_held"] + len(held) + len(strict) == len(registered),
        "Incomplete screening",
    )
    mix.put(output / "report.json", doc)
    print(doc, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    generate(**vars(parser.parse_args()))
