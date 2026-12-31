"""Separately selectable hill stands beyond the old five-degree rejection.

Parent: an existing conservative tier. The extension cannot repeat a root
from it, or intercept any sightline to the actual upper mountain.
"""

import hashlib
import json
from pathlib import Path

import numpy as np

from integrations import brush
from integrations import growth_hills as h
from integrations import growth_hills_data as g
from integrations import growth_hills_field as f
from integrations import growth_hills_views as views
from scripts.ground_survey import require
from touge.project import sha

BASE_PIN = "33733505e94cb3f53a9226446b13f7662f049f1bf65da900a5f220501b68f388"
EXTRA_PIN = "fc428d035273028b0384758e869110771239e36c501fe8b08ffee54a7e0fad0c"


def read_parent():
    path = g.ROOT / "balanced.jsonl"
    require(sha(path) == BASE_PIN, "Changed hillside parent")
    with path.open(encoding="utf8") as stream:
        return [json.loads(row) for row in stream]


def positions(rows):
    r = np.asarray([p[2:14] for p in rows])
    xy = r[:, [0, 2]] * [1, -1]
    size = r[:, 10]
    floor = r[:, 1] - g.ORIGIN[2]
    assets = f.inventory()
    bounds = {k: f.sizes(item) for k, item in assets.items()}
    below = np.array([bounds[p[1]][1] for p in rows]) * r[:, 7]
    return xy, size + 0.25, floor + below - 0.28, floor + r[:, 11] + 0.25


def parent_gap(d, parent):
    points, size, *_ = positions(parent)
    # No interleaving extension crowns into the first tier. This strict
    # separation also holds when the lead chooses the lean subset.
    return h.clear_old(d["xy"], d["radius"], points, size)


def check(rows, root):
    """Re-test the final rounded coordinates with the source screening methods."""
    _, ir, _, receipt, path, target = g.stage()
    xy, radius, bottom, top = positions(rows)
    guard = views.upper_guard(path, target, ir, g.meshes(receipt)["vista"])
    require(
        views.frustum(xy, radius, bottom, top, *guard).all(), "Upper relief occlusion"
    )
    eyes = path[:, 1:4] + [0, 0, 1.32]
    for start in range(0, len(xy), 400):
        j = slice(start, start + 400)
        require(
            brush.summit_clear(
                eyes, target, xy[j], bottom[j], top[j], radius[j] - 0.25
            ).all(),
            "Actual Kengamine sightline hit",
        )
    require(
        not views.cylinders(views.water(root), xy, bottom, top, radius)[1].any(),
        "Water sightline hit",
    )
    return {
        "centreline": len(path),
        "replay": 93,
        "sweep": 30116,
        "openings": [29, 504],
        "upper_face_bounds": [a.tolist() for a in guard[1]],
    }


def select(d, counts, dest, *, outer=False):
    parent = read_parent()
    if outer:
        file = g.ROOT / "extra/balanced.jsonl"
        require(sha(file) == EXTRA_PIN, "Changed extension")
        with file.open(encoding="utf8") as stream:
            parent.extend(json.loads(line) for line in stream)
    d = h.subset(d, parent_gap(d, parent))
    counts["after_parent"] = len(d["xy"])
    order = np.argsort(-h.priority(d), kind="stable")
    ids = h.thin(d["xy"], d["radius"], order, d["tree"], d["guide"])
    d = h.subset(d, ids)
    rays = views.water(g.ROOT)
    held, affected = views.cylinders(
        rays, d["xy"], d["base"], d["cap"], d["radius"] + 0.25
    )
    counts["water_holds"] = int(held.sum())
    counts["affected_before_holds"] = int(affected.sum())
    d = h.subset(d, ~held)
    rows = h.records(d)
    print("extra", len(rows), counts, flush=True)
    combined = parent + rows
    require(len({r[0] for r in combined}) == len(combined), "Duplicated extension root")
    visible = check(combined, g.ROOT)
    stages = {}
    for k, idx in (
        ("balanced", np.arange(len(rows))),
        (
            "lean",
            h.thin(
                d["xy"],
                d["radius"],
                np.arange(len(rows)),
                d["tree"],
                d["guide"],
                lean=True,
            ),
        ),
    ):
        selection = [rows[i] for i in idx]
        raw = b"".join(
            (json.dumps(row, allow_nan=False, separators=(",", ":")) + "\n").encode()
            for row in selection
        )
        stages[k] = dict(
            h.detail(h.subset(d, idx), selection, f.inventory()),
            sha256=hashlib.sha256(raw).hexdigest(),
            bytes=len(raw),
        )
        with (dest / (k + ".jsonl")).open("xb") as stream:
            stream.write(raw)
        print(k, len(selection), stages[k]["levels"], stages[k]["sha256"], flush=True)
    with (dest / "report.json").open("x", encoding="utf8") as stream:
        json.dump(
            dict(
                parent=BASE_PIN,
                extension=EXTRA_PIN if outer else None,
                counts=counts,
                views=visible,
                **stages,
            ),
            stream,
            allow_nan=False,
            indent=2,
        )


def generate(folder=g.ROOT / "extra", *, outer=False):
    dest = Path(folder).resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "Choose a fresh private output",
    )
    d, counts = h.prepare(g.ROOT / "strata", extension=True, outer=outer)
    dest.mkdir(parents=True)
    with (dest / "proof.npz").open("xb") as stream:
        np.savez(stream, **d)
    select(d, counts, dest, outer=outer)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=g.ROOT / "extra")
    parser.add_argument("--outer", action="store_true")
    args = parser.parse_args()
    generate(args.output, outer=args.outer)
