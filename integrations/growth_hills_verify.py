"""Read the six delivered preview deltas back from disk and check their union."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_hills as h
from integrations import growth_hills_data as g
from integrations import growth_hills_extra as extra
from integrations import growth_hills_field as f
from integrations import growth_hills_focus as focus
from integrations import growth_hills_route as route
from scripts.ground_survey import require
from touge.project import sha

LAYERS = {
    "": extra.BASE_PIN,
    "extra": extra.EXTRA_PIN,
    "wings": focus.WING_PIN,
    "compact": "3ef8f8b1a4ef8be1a83cf3c99b60e114ea5f6af52c1a94bcffa243353d93c61b",
    "south": route.SOUTH,
    "far": route.FAR,
}


def parse(rows, assets):
    require(rows and all(len(row) == 16 for row in rows), "Invalid record layout")
    require(len({r[0] for r in rows}) == len(rows), "Repeated root")
    p = np.asarray([row[2:14] for row in rows], dtype=float)
    require(
        np.isfinite(p).all()
        and np.all(p[:, 7:] > 0)
        and np.all(p[:, 7:10] == p[:, 7:8])
        and np.all(p[:, [3, 5]] == 0)
        and np.max(abs(np.linalg.norm(p[:, 3:7], axis=1) - 1)) < 1e-8,
        "Invalid growth transform",
    )
    require(
        all(row[1] in assets and row[14] in h.LAYERS for row in rows),
        "Wrong stock template or layer",
    )
    dimensions = {k: f.sizes(v) for k, v in assets.items()}
    bounds = np.asarray([dimensions[r[1]] for r in rows]) * p[:, 7:8]
    require(
        np.max(abs(bounds[:, 0] + 0.055 - p[:, 10])) <= 0.0000051
        and np.max(abs(bounds[:, 2] + 0.03 - p[:, 11])) <= 0.0000051,
        "Unregistered sweep",
    )
    xy = p[:, [0, 2]] * [1, -1]
    anchors = xy + g.ORIGIN[:2]
    require(
        np.max(abs(anchors - np.floor(anchors) - 0.5)) < 1e-6,
        "Shift off the observed lattice",
    )
    keys = [f"hill-{e}-{abs(n)}" for e, n in np.floor(anchors).astype(int)]
    require(keys == [r[0] for r in rows], "Unregistered root address")
    tree = np.array([r[14] == "tree" for r in rows])
    require(
        np.array_equal(tree, ["birch" in r[1] or "pine" in r[1] for r in rows]),
        "Incorrect tree identity",
    )
    return xy, p[:, 1] - g.ORIGIN[2], p[:, 10], p[:, 11], tree


def verify():
    rows = focus.parents()
    for label in ("compact", "south", "far"):
        rows.extend(route.previous(label, LAYERS[label]))
    require(len(rows) == 44783, "Incomplete hill review")
    xy, z, radius, height, tree = parse(rows, f.inventory())
    gap, guide = g.guides(xy, g.ac.path())
    require(
        np.all(gap - radius > 30.5)
        and np.all(gap <= 350)
        and np.all(gap[-80:] - radius[-80:] > 180),
        "Wrong guide partition",
    )
    _, _, _, receipt, _, _ = g.stage()
    surface, slope, vista = h.contact(g.meshes(receipt), xy)
    root_error = abs(z + np.where(tree, 0.11, 0.025) - surface)
    require(
        np.isfinite(root_error).all()
        and root_error.max() < 0.0001
        and np.all(slope < np.where(tree, 0.93, 0.75)),
        "Stale or ambiguous root contact",
    )
    require(
        h.growth_limits.load().allowed(xy, radius + 0.25, height).all(),
        "Civil obstruction",
    )
    spacing = cKDTree(xy[tree]).query(xy[tree], k=2)[0][:, 1]
    require(spacing.min() > 2.65, "Colliding stems")
    proof = extra.check(rows, g.ROOT)
    return {
        "layers": LAYERS,
        "mesh": receipt["mesh_sha256"],
        "frame": g.ac.FRAME,
        "collision": receipt["collision_sha256"],
        "trees": int(tree.sum()),
        "total": len(rows),
        "intervals_100m": len(np.unique(guide // 100)),
        "middle_11000_13000": int(((guide >= 11000) & (guide < 13000)).sum()),
        "min_trunk_spacing_m": float(spacing.min()),
        "min_inner_m": float((gap - radius).min()),
        "max_contact_error_mm": float(root_error.max() * 1000),
        "vista": int(vista.sum()),
        "sightlines": proof,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    dest = parser.parse_args().out.resolve()
    require(
        dest.is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "Choose a new private receipt",
    )
    report = verify()
    with dest.open("x", encoding="utf8") as stream:
        json.dump(report, stream, allow_nan=False, indent=2)
    print(sha(dest))
