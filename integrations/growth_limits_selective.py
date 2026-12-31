"""Optional surveyed lawn openings on top of the frozen 4.201 civil limits."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as sh

from integrations import growth_limits as base
from integrations import growth_limits_source as source
from touge.acr import _require
from touge.project import sha

Clearance = base.Clearance
FLAT_M = base.FLAT_M
MOW_M = base.MOW_M
SITES = Path(".work/skyline/growth/sites.npz")
SITE_PIN = "f2e8b6bd20d8cba2731dc3f9f8fac3309c837725bf67900ca7a4fc631a9fb244"
ROOT = source.ROOT / "selective"
# FY2019 orthophoto picks in metres forward and left at the named guide
# tangent. Only intersecting parts of earlier inferred reservations change.
PATCHES = {
    715: (
        (
            "approach_lip",
            [
                (-70, 7.9),
                (-68, 6.9),
                (-50.5, 6.2),
                (-45.9, 12.2),
                (-50, 10.55),
                (-59, 7.96),
                (-67, 8.01),
            ],
        ),
        ("north_shoulder", [(42, 3.2), (45.4, 2.21), (57, 1.34), (57, 15), (42, 15)]),
        (
            "south_shoulder",
            [
                (12, -24),
                (12, -16.8),
                (15.4, -14.28),
                (41.1, -15.9),
                (47, -18.3),
                (48, -23),
            ],
        ),
    ),
    10960: (
        (
            "island",
            [(-4.9, 5.33), (-0.26, 5.33), (-0.28, 9.21), (-3.52, 10.05), (-4.85, 8.12)],
        ),
        (
            "central_planting",
            [
                (1.17, 27.6),
                (13.1, 23.18),
                (23.78, 18.1),
                (29.64, 9.5),
                (31.34, 9.81),
                (20.4, 32.1),
                (10.45, 42.8),
                (6.7, 41),
            ],
        ),
        (
            "east_island",
            [
                (40, 0.79),
                (42.87, 0.74),
                (44, 4.6),
                (43.12, 8.74),
                (40.51, 8.8),
                (39.58, 5.2),
            ],
        ),
        (
            "south_bank",
            [
                (-19, -19.67),
                (-1, -22.68),
                (11, -25.93),
                (21, -30.6),
                (34, -38.75),
                (43, -46.6),
                (36, -53),
                (-25, -32),
            ],
        ),
    ),
    11453: (
        ("bend_nose", [(-12.8, -8.2), (-10.7, -5.46), (-4.25, -6.18), (-4.14, -8.33)]),
    ),
}

VERSION = (
    base.VERSION
    + "-lawn-"
    + hashlib.sha256(json.dumps(PATCHES, separators=(",", ":")).encode()).hexdigest()[
        :12
    ]
)


def openings(path):
    for anchor, picks in PATCHES.items():
        c = source._xy(path, anchor)
        t = source._xy(path, anchor + 2) - source._xy(path, anchor - 2)
        t /= np.linalg.norm(t)
        basis = np.stack([t, [-t[1], t[0]]])
        for name, points in picks:
            zone = sh.Polygon(np.asarray(points) @ basis + c)
            _require(zone.is_valid and zone.area > 1, "Invalid mowing window " + name)
            yield name, zone


def split(rows, lawns):
    """Release short cover in reviewed polygons only. Leave all other holds intact."""
    allowed = sh.union_all(lawns)
    result = {"paved": rows["paved"], "soft": list(rows["soft"]), "hard": []}
    changed = []
    for reason, shapes in rows["hard"]:
        if reason not in ("turnout", "lot_reserve"):
            result["hard"].append((reason, shapes))
            continue
        for shape in shapes:
            if not shape.intersects(allowed):
                result["hard"].append((reason, [shape]))
                continue
            cut = shape.intersection(allowed)
            keep = shape.difference(allowed)
            if not keep.is_empty:
                result["hard"].append((reason, [keep]))
            if cut.area > 0:
                changed.append(cut)
    _require(bool(changed), "Missing reviewed lawns")
    result["soft"].append(("median", changed))
    return result, sh.union_all(changed)


def profile(folder=base.ROOT):
    folder = Path(folder)
    doc = json.loads(base._verified(folder / "manifest.json", base.MANIFEST))
    _require(
        doc["frame"] == base.FRAME and doc["stage"] == "4.201", "Wrong stage frame"
    )
    rows = {"paved": [], "hard": [], "soft": []}
    for layer in doc["layers"]:
        raw = base._verified(folder / layer["file"], layer["sha256"])
        shapes = sh.from_wkb(
            [bytes.fromhex(x) for x in raw.decode("ascii").splitlines()]
        )
        _require(len(shapes) == layer["pieces"], "Incomplete exclusion cache")
        rows[layer["class"]].append((layer["reason"], shapes))
    viewer = source.registered(
        source.art_control.WEB / "ride/index.json",
        "2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51",
    )
    _require(
        viewer["frame"] == base.FRAME
        and tuple(viewer["origin"]) == source.art_control.ORIGIN,
        "Wrong guide",
    )
    patches = dict(openings(np.array(viewer["path"])))
    data, changed = split(rows, list(patches.values()))
    _require(
        all(p.intersection(changed).area > 0 for p in patches.values()),
        "Unregistered lawn location",
    )
    return base.Limits(data), changed, patches


def load(folder=base.ROOT):
    return profile(folder)[0]


def prepare(dest):
    _require(not dest.exists(), "Refusing to replace existing cache")
    _require(sha(SITES) == SITE_PIN, "Unexpected growth seed selection")
    limits, changed, picks = profile()
    with np.load(SITES) as db:
        xy = db["xy"]
    result = limits.query(xy)
    dest.mkdir(parents=True, exist_ok=False)
    output = dest / "limits.npz"
    np.savez_compressed(output, **vars(result), version=VERSION, sites=SITE_PIN)
    stats = {
        "version": VERSION,
        "sha256": sha(output),
        "area_m2": changed.area,
        "windows_m2": {k: changed.intersection(p).area for k, p in picks.items()},
    }
    (dest / "review.json").write_text(
        json.dumps(stats, indent=2) + "\n", encoding="utf8"
    )
    print(output, stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="selective")
    args = parser.parse_args()
    _require(
        args.name.isascii() and args.name.replace("-", "").isalnum(),
        "Expected private local name",
    )
    prepare(source.ROOT / args.name)
