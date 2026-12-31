"""Second-storey preview from observed crowns and scrub in the middle distance.

A denser competition pass reuses the exact contact and evidence decisions.
The file is a delta. It never changes the earlier placement transforms.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_hills as h
from integrations import growth_hills_data as g
from integrations import growth_hills_extra as extra
from integrations import growth_hills_field as f
from integrations import growth_hills_focus as focus
from integrations import growth_hills_views as views
from scripts.ground_survey import require
from touge.project import sha

PROOFS = (
    ("", "d5993ab8ba258ef4e5de1ab0e7d16819fa6fe924e674af74bf54ba542f47d26e"),
    ("extra", "f041a71c1cd42ba409246d714debf2e37812387988cd8b44d0a15a7cbea8ce6c"),
    ("wings", "0c49f5e7c68a71f1fa7afe350f8c748bbbb83e1b9179ece51f4e75cba03149c2"),
)
AGGREGATE = focus.V3.with_name("plants.json")
AGG_PIN = "d888fcd8c44f700dec27126cac9bf64542f40ae98a7a387594bb1361fc7763f9"


def proofs():
    sources = []
    for sub, pin in PROOFS:
        file = g.ROOT / sub / "proof.npz"
        require(sha(file) == pin, "Re-register the contact candidates")
        with np.load(file) as data:
            sources.append(dict(data))
    d = {k: np.concatenate([s[k] for s in sources]) for k in sources[0]}
    require(
        len(np.unique(d["en"], axis=0)) == len(d["xy"]), "Unresolved ownership in proof"
    )
    return d


def outside():
    """V3 additions excluding our three hill layers. No interpenetration with them."""
    manifest = g.ar.pinned(AGGREGATE, AGG_PIN)
    bounds = focus.read_v3()
    use = np.ones(len(bounds), bool)
    start = 0
    for file in manifest["files"]:
        end = start + file["count"]
        if file["sha256"] in (extra.BASE_PIN, extra.EXTRA_PIN, focus.WING_PIN):
            use[start:end] = False
        start = end
    require(
        start == len(use) and (~use).sum() == 34940, "Different aggregate partition"
    )
    return bounds[use]


def neighbours(xy, old, within):
    near = cKDTree(old).query_ball_point(xy, within, return_sorted=True)
    i = np.repeat(np.arange(len(near)), list(map(len, near)))
    j = np.concatenate(near).astype(int)
    return i, j, np.linalg.norm(xy[i] - old[j], axis=1)


def competition(r, s, tree, other):
    """Keep trunks separate. Only leaves may interlock within the hill group."""
    wood = tree & other
    mixed = tree | other
    distance = np.where(wood, 2.65, np.where(mixed, 1.48, 0.96))
    return np.maximum(
        distance, (r + s) * np.where(wood, 0.415, np.where(mixed, 0.40, 0.37))
    )


def interlock(d, parent):
    old, radius, *_ = extra.positions(parent)
    size = radius - 0.25
    tree = np.array([r[14] == "tree" for r in parent])
    xy = d["xy"]
    i, j, gap = neighbours(xy, old, 10.0)
    limit = competition(d["radius"][i], size[j], d["tree"][i], tree[j])
    require(limit.max() < 10.0, "Larger sweep needs a fresh neighbourhood")
    ok = np.ones(len(xy), bool)
    ok[i[gap <= limit + 0.001]] = False
    # Expect an existing patch. This avoids lone extra stems in a clearing.
    return ok & (np.bincount(i, minlength=len(xy)) > 0)


def pack(d):
    """Per-plant exclusion with stable order under crop or tile reordering."""
    priority = h.priority(d) + 0.16 * (d["gap"] < 75) + 0.09 * d["wood"]
    order = np.lexsort((d["en"][:, 1], d["en"][:, 0], -priority))
    i, j, gap = neighbours(d["xy"], d["xy"], 10.0)
    r, t = d["radius"], d["tree"]
    limits = competition(r[i], r[j], t[i], t[j])
    require(limits.max() < 10.0, "Larger sweep needs a fresh neighbourhood")
    pair = gap <= limits + 0.001
    end = np.r_[0, np.cumsum(np.bincount(i[pair], minlength=len(r)))]
    others = j[pair]
    chosen = []
    stop = np.zeros(len(r), bool)
    for k in order:
        if stop[k]:
            continue
        chosen.append(k)
        stop[others[end[k] : end[k + 1]]] = True
    return h.subset(d, chosen)


def choose():
    parent = focus.parents()
    d = proofs()
    d = h.subset(d, interlock(d, parent))
    print("trunk clearance", len(d["xy"]), flush=True)
    rest = outside()
    # Middle layers are far from most near-disc obstacles. Cull by the
    # maximum possible sum of radii before querying the full shell.
    r = rest[:, 4]
    idx = cKDTree(d["xy"]).query(
        rest[:, :2], distance_upper_bound=d["radius"].max() + r.max() + 0.5
    )[0]
    rest = rest[np.isfinite(idx)]
    d = h.subset(d, h.clear_old(d["xy"], d["radius"], rest[:, :2], rest[:, 4]))
    print("external clearance", len(d["xy"]), flush=True)
    d = pack(d)
    print("packed", len(d["xy"]), flush=True)
    denied, _ = views.cylinders(
        views.water(g.ROOT), d["xy"], d["base"], d["cap"], d["radius"] + 0.25
    )
    d = h.subset(d, ~denied)
    print("clear of lake", len(d["xy"]), flush=True)
    return d, int(denied.sum())


def generate(dest):
    dest = Path(dest).resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "Fresh private output required",
    )
    d, water_holds = choose()
    # Check the rounded poses against *both* mountain controls. At the
    # boundary the rounded lower extent can be a few micrometres deeper.
    xy, r, b, t = extra.positions(h.records(d))
    _, ir, _, receipt, path, target = g.stage()
    guard = views.upper_guard(path, target, ir, g.meshes(receipt)["vista"])
    clear = views.frustum(xy, r, b, t, *guard)
    print("upper holds", int((~clear).sum()), flush=True)
    d = h.subset(d, clear)
    rows = h.records(d)
    paired = focus.parents() + rows
    require(len(paired) == len({r[0] for r in paired}), "Overlapping bin")
    checked = extra.check(rows, g.ROOT)
    ok = h.growth_limits.load().allowed(d["xy"], d["radius"] + 0.25, d["above"])
    require(ok.all(), "Changed civil clearance")
    raw = b"".join(
        (json.dumps(r, allow_nan=False, separators=(",", ":")) + "\n").encode()
        for r in rows
    )
    report = dict(
        h.detail(d, rows, f.inventory()),
        views=checked,
        aggregate=AGG_PIN,
        sha256=hashlib.sha256(raw).hexdigest(),
        bytes=len(raw),
        water_holds=water_holds,
        upper_holds=int((~clear).sum()),
    )
    dest.mkdir(parents=True)
    with (dest / "balanced.jsonl").open("xb") as stream:
        stream.write(raw)
    with (dest / "report.json").open("x", encoding="utf8") as stream:
        json.dump(report, stream, allow_nan=False, indent=2)
    print(report["levels"], report["sha256"], report["all_last_lod"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    generate(parser.parse_args().out)
