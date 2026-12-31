"""Signed, per-side V9 coverage and physical support for the north woodland.

Each sample addresses a metre of the original guide and half a metre of
distance from its own edge. The bins themselves use the timed driving path.
"""

import json
import zipfile
from pathlib import Path

import numpy as np

from integrations import art_control as ac
from integrations import sector_b_review as review
from integrations.growth_audit_evidence import (
    COVER,
    EVIDENCE,
    REASONS,
    SHAPE,
    SURFACE,
    VIEW,
    mapped,
)
from integrations.growth_audit_source import ROOT, SOURCE
from integrations.sector_b_review import END, OUT, START, STEP, require
from scripts import ground_survey as survey
from touge import ground_art as ga
from touge.project import sha

PINS = {
    "v7/index.csv": "24e4f929e26eac08c4f17fd544f9ef7a2ea824530ac157563c0b1d2eeff30d25",
    "v9-supplement/index.csv": "effe8d8d11c254a956e97b5d8ac9415fb64f1bf56f72c08f087d1f65e0999642",
    "v7.json": "3f419e865770a0ac747370cc9db139fde4218508a86930f4d2784afb1fa3e26d",
    "v9-paired.json": "d4006a32b6c74a3da19ca2e7af46703f916e4243e7783da2161d6f29fb3b3e2f",
    "before/bounds.bin": "864f1c5b857eb3bf2668a3d0e4e157f6e58d14e6c7150ab269830d04966624a1",
    "v7/bounds.bin": "a1585e128057be22cd3356ef68729ac185e9842e70d5fe36f6bd7597f6fe2f37",
    "v7/declared.bin": "a96005be0d62cfd954c209abe28379fc24c996494ff34f24e575ffbefd2e1800",
    "v9-supplement/bounds.bin": "5a40f53385496c7c6740451497b2188990662bd083e61a98ff1f29f0abc64c45",
    "v9-supplement/declared.bin": "fd96035be58895137492f8d8fed57c49b1e4ded0964c04a3505d818a06d40782",
    "../growth/v7/ticket.json": "4d27ae9a5d77be16b482e88c717b2b88eb320d690d6305eba2df12ab4bbef95a",
    "../growth/v9/optional.jsonl": "ab31f7d0393eb59d4012744a12cfbd486a40f816c36699f7f81b7d72573ee68a",
}
LP = "501b063aa2918fd7555ff5d22aef491f1441fb74bd869122e6a847efa84ff115"
Z = ac.ORIGIN[2]


def registered():
    for file, pin in PINS.items():
        require(sha(ROOT / file) == pin, f"Changed parent {file}")
    grid = None
    for key in ("v7", "v9-paired"):
        doc = json.loads((ROOT / f"{key}.json").read_bytes())
        for stem in ("coverage", "view"):
            require(sha(ROOT / key / (stem + ".bin")) == doc[stem], "Stale audit")
        if grid is None:
            grid = doc["grid"]
            for name, pin in grid.items():
                require(sha(SOURCE / name) == pin, f"Changed survey {name}")
        require(doc["grid"] == grid, "Different audit denominator")


def address(timed, side):
    require(
        np.isfinite(timed).all()
        and ((timed >= START) & (timed < END)).all()
        and np.isin(side, [0, 1]).all(),
        "Outside section B",
    )
    return 2 * ((timed - START) // STEP).astype(int) + side


def grid():
    axis = np.load(SOURCE / "axis.npy")
    stations = np.flatnonzero((axis[:, 2] >= START) & (axis[:, 2] < END))
    ix = np.arange(stations[0] * 128, (stations[-1] + 1) * 128)
    require(np.array_equal(stations, ix[::128] // 128), "Discontinuous ownership")
    g = ix // 128
    side = ix // 64 % 2
    timed = axis[g, 2]
    ground = mapped(SOURCE / "surface.bin", SURFACE).reshape(-1)[ix]
    evidence = np.load(SOURCE / "evidence.npy", mmap_mode="r").reshape(-1)[ix]
    trial = np.load(SOURCE / "trial.npy", mmap_mode="r").reshape(-1)[ix]
    coords = (
        np.memmap(SOURCE / "samples.bin", "<f4", mode="r", shape=(*SHAPE, 2))
        .reshape(-1, 2)[ix]
        .astype(float)
    )
    site = {
        "address": ix,
        "xy": coords,
        "guide": axis[g, 0],
        "timed": timed,
        "left": side == 0,
        "cell": address(timed, side),
        "offset": 0.25 + 0.5 * (ix % 64),
        "signals": evidence["signals"],
        "habitat": evidence["habitat"],
        "reason": evidence["reason"],
        "floor": ground["z"].astype(float),
        "slope": ground["grade"],
        "slot": ground["slot"],
        "trial": trial,
    }
    for key, prefix in (("v7", "main"), ("v9-paired", "all")):
        c = mapped(ROOT / key / "coverage.bin", COVER).reshape(-1)[ix]
        p = mapped(ROOT / key / "view.bin", VIEW).reshape(-1)[ix]
        site[prefix + "_flags"] = c["flags"]
        site[prefix + "_seen"] = p["seen"] > 0
        site[prefix + "_blade"] = p["plant"] > 0
        site[prefix + "_exposed"] = p["exposed"] > 0
    require(np.array_equal(site["main_seen"], site["all_seen"]), "Unregistered eyes")
    return site


def masks(s):
    support = s["signals"] & 12 != 0
    asked = (s["trial"] == 5) & (s["reason"] == 0) & s["main_seen"] & support
    gap = asked & (s["all_flags"] & 5 == 0) & ~s["all_blade"]
    # Grass crossing the same pixel does not rule out a second height layer.
    # A trunk, existing shrub reach, or hedge radius already fills the niche.
    missing = asked & (s["signals"] & 8 != 0) & (s["all_flags"] & (4 | 16 | 64) == 0)
    return {
        "seen": s["main_seen"],
        "view_hold": s["trial"] == 4,
        "low_returns": s["signals"] & 4 != 0,
        "middle_returns": s["signals"] & 8 != 0,
        "upper_returns": s["signals"] & 16 != 0,
        "main_low": s["main_flags"] & 514 != 0,
        "all_low": s["all_flags"] & 514 != 0,
        "visible_supported": asked,
        "main_gap": asked & (s["main_flags"] & 5 == 0) & ~s["main_blade"],
        "paired_gap": gap,
        "background_gap": gap & (s["offset"] >= 16),
        "understudy": missing & np.isin(s["habitat"], [2, 3]) & (s["offset"] >= 2.25),
    }


def counts(s, proposals=None):
    masks_by_name = masks(s)
    names = review.addresses()
    metrics = {"samples": np.ones(len(s["cell"]), bool), **masks_by_name}
    for i, reason in enumerate(REASONS):
        metrics["decision_" + reason] = s["reason"] == i
    tab = {
        name: np.bincount(s["cell"][sel], minlength=len(names))
        for name, sel in metrics.items()
    }
    if proposals is not None:
        tab["proposed"] = np.bincount(s["cell"][proposals], minlength=len(names))
    return [
        {"m": m, "side": side, **{k: int(v[i]) for k, v in tab.items()}}
        for i, (m, side) in enumerate(names)
    ]


def shortlist(s):
    m = masks(s)
    low = m["paired_gap"] & (s["signals"] & 4 != 0)
    return (
        (low | m["understudy"])
        & np.isin(s["slot"], [1, 12])
        & (s["slope"] < 1.15)
        & ((s["timed"] >= START + 4) & (s["timed"] < END - 4))
    )


def stream_header(fp, dtype, extra):
    require(np.lib.format.read_magic(fp) == (1, 0), "Expected V1 survey")
    shape, fortran, stored = np.lib.format.read_array_header_1_0(fp)
    require(
        not fortran and shape[1:] == extra and stored == np.dtype(dtype),
        "Wrong LP layout",
    )
    return shape[0]


def repeats(cell, height, size):
    """Third-highest return inside each of two separate ground-relative bands."""
    out = np.zeros((size, 2), float)
    for k, (low, high) in enumerate(((0.15, 0.8), (0.8, 4.0))):
        mask = (height >= low) & (height < high)
        ids = cell[mask]
        levels = height[mask]
        count = np.bincount(ids, minlength=size)
        end = np.cumsum(count)
        order = np.lexsort((levels, ids))
        out[count >= 3, k] = levels[order[end[count >= 3] - 3]]
    return out


def read_support(file, owner, model, ids, index, batch=250_000):
    """Stream only the owning crop, using the same metre ground plane as the audit."""
    selected = model["owner"] == owner
    look = np.full(index.size + 1, -1, dtype=int)
    look[ids[selected]] = np.flatnonzero(selected)
    centres = index.centres(ids)
    rows, levels = [], []
    with (
        zipfile.ZipFile(file) as archive,
        archive.open("p.npy") as xyz,
        archive.open("cls.npy") as labels,
    ):
        total = stream_header(xyz, "<f8", (3,))
        require(total == stream_header(labels, "u1", ()), "Unmatched LP points")
        for start in range(0, total, batch):
            n = min(total - start, batch)
            p = np.frombuffer(xyz.read(24 * n), "<f8").reshape(n, 3)
            cls = np.frombuffer(labels.read(n), "u1", count=n)
            q = p[cls == 1]
            local = look[index.index(q)]
            keep = local >= 0
            r = local[keep]
            uv = q[keep, :2] - centres[r]
            plane = (
                model["height"][r] + model["u"][r] * uv[:, 0] + model["v"][r] * uv[:, 1]
            )
            dz = q[keep, 2] - plane
            hit = (dz >= 0.15) & (dz < 4)
            rows.append(r[hit])
            levels.append(dz[hit])
        require(not xyz.read(1) and not labels.read(1), "Unmatched crop tail")
    return np.concatenate(rows), np.concatenate(levels)


def supports(s):
    """Keep the pinned owner and reject any previously unsupported or stale cell."""
    folder = survey.folder("skyline")
    require(
        sha(folder / "evidence.json") == LP
        and sha(folder / "evidence.npz") == EVIDENCE,
        "Changed LP registration",
    )
    clouds = json.loads((folder / "evidence.json").read_bytes())["clouds"]
    with np.load(folder / "evidence.npz") as raw:
        index = ga.Grid(raw["origin"], raw["table"])
        ids, inv = np.unique(index.index(s["xy"] + ac.ORIGIN[:2]), return_inverse=True)
        ref = np.searchsorted(raw["ids"], ids)
        require(
            (ids >= 0).all() and np.array_equal(raw["ids"][ref], ids),
            "Missing LP sample",
        )
        model = raw["data"][ref]
    require(model["ok"].all(), "Invalid support plane")
    rows, levels = [], []
    for owner in np.unique(model["owner"]):
        name = list(clouds)[owner - 1]
        file = Path("data/processed") / name / "cloud.npz"
        require(sha(file) == clouds[name], "Stale LP crop")
        cell, height = read_support(file, owner, model, ids, index)
        rows.append(cell)
        levels.append(height)
    cell, height = np.concatenate(rows), np.concatenate(levels)
    cap = repeats(cell, height, len(ids))
    for k, mask in (("low", height < 0.8), ("middle", height >= 0.8)):
        measured = np.bincount(cell[mask], minlength=len(ids))
        require((abs(measured - model[k].astype(int)) <= 1).all(), "LP counts diverged")
    delta = s["xy"] + ac.ORIGIN[:2] - index.centres(ids[inv])
    ref = model[inv]
    plane = ref["height"] + delta[:, 0] * ref["u"] + delta[:, 1] * ref["v"]
    return {
        "observed": cap[inv],
        "low_n": ref["low"],
        "mid_n": ref["middle"],
        "high_n": ref["upper"],
        "residual": plane - s["floor"],
        "rms": ref["rms"],
    }


def prepare():
    registered()
    all_sites = grid()
    sel = np.flatnonzero(shortlist(all_sites))
    sites = {k: a[sel] for k, a in all_sites.items()}
    sites.update(supports(sites))
    return all_sites, sel, sites


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    sites, ids, data = prepare()
    report = counts(sites)
    print(len(ids), int(sum(r["paired_gap"] for r in report)), len(report))
    print(np.percentile(data["observed"], [0, 10, 50, 90, 100], axis=0))
    (OUT / "audit.json").write_text(json.dumps(report, indent=2) + "\n")
    np.savez(OUT / "study.npz", **data)
