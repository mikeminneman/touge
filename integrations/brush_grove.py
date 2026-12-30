"""Private Minami density study. Reuse cleared v5 cylinders without moving them.

Run from the root with the archived B43 stage.json as the sole argument.
Rows are additive display proposals in local ENU metres. The prior visibility
test reserved 25 cm below the seated root. Never add that pad to canopy height.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import (
    brush_survey,
    brush_thicket,
    stage_preview,
    verge_banks,
    verge_sites,
)
from touge.acr import _require
from touge.project import sha

BASE = Path(".work/reviews/brush")
PREVIEW = Path("site/generated/projects/skyline/history/b43")
MESH = Path("data/processed/skyline/mesh.npz")
CLOUD = Path("data/processed/minami/cloud.npz")
PINS = {
    "v5/envelopes.json": "b636a8abd910649e86b1a2e276316ecfb76912a7931de3fd12e5af3351fb3c05",
    "v5/hold.json": "00e806a7f13ac8be8c03cecc443796a62ffd15b044362ea0868ab2ad748b87a1",
    "v5/full/plant-plan.json": brush_thicket.PLAN,
    "thicket2/instances.json": "0ed231c08ec8591c1f14f6e65770ba5b48e4372b98dc0cfb71176a12d8a84579",
    "survey/minami.npz": "8e5ccaa05b1b01604f15dbe2b3a5878867e49dc5ad221c4e84e9593cbdf707d0",
}


def select(rows, stations, held, existing):
    """Favour larger patches, allowing foliage overlap but distinct stems.

    The short fringe can have opening exceptions. Keep it out of this trial.
    """
    occupied = cKDTree(existing)
    chosen = []
    for i in sorted(range(len(rows)), key=lambda i: -rows[i][3]):
        row = rows[i]
        xy = tuple(row[:2])
        if (
            row[7] == "bamboo"
            and row[5] in (1, 2)
            and 11200 <= stations[i] <= 11400
            and xy not in held
            and occupied.query(xy)[0] >= 0.4
            and all(np.linalg.norm(np.subtract(xy, rows[j][:2])) >= 0.4 for j in chosen)
        ):
            chosen.append(i)
    return sorted(chosen, key=lambda i: stations[i])


def seat(row, ground):
    x, y, bottom, r, span, _, seed, _ = row
    z = round(bottom + 0.25, 5)
    _require(
        np.isfinite(ground).all() and abs(ground[0] - z - 0.02) < 0.000006,
        "Missing or shifted display surface",
    )
    e, n = ((ground[1::2] - ground[2::2]) / 0.4).round(4)
    return [x, y, z, r, span - 0.25, 2, seed, "bamboo", float(e), float(n)]


def offset_fit(parent, xy, ground, seed):
    """Intersect a smaller upright stand with the parent's screened cylinder."""
    if not np.isfinite(ground).all():
        return None
    e, n = ((ground[1::2] - ground[2::2]) / 0.4).round(4)
    z = round(ground[0] - 0.02, 5)
    grade = np.hypot(e, n)
    gap = parent[3] - np.linalg.norm(xy - parent[:2])
    height = parent[2] + parent[4] - z
    scale = min((gap - 0.01) / 1.44, (height - 0.01) / 1.72, 0.65)
    if scale < 0.24 or grade > 0.36 or z - 0.31 * grade * scale < parent[2] + 0.01:
        return None
    return [*xy, z, scale * 1.44, scale * 1.72, 2, seed, "bamboo", e, n]


def heights(terrain, xy):
    probes = xy[:, None] + np.array([[0, 0], [0.2, 0], [-0.2, 0], [0, 0.2], [0, -0.2]])
    return verge_sites._surface(*terrain, probes.reshape(-1, 2))[0].reshape(-1, 5)


def verify(rows, parents, terrain):
    """Check the renderer's upright stand and sample 36 points around its foot."""
    bases, rings = [], []
    angles = np.arange(36) * np.pi / 18
    for row, p in zip(rows, parents, strict=True):
        xy = np.array(row[:2])
        scale = min(row[3] / 1.44, row[4] / 1.72)
        base = row[2] - 0.31 * np.hypot(*row[8:]) * scale
        _require(
            scale > 0
            and base >= p[2]
            and base + 1.72 * scale <= p[2] + p[4]
            and np.linalg.norm(xy - p[:2]) + 1.44 * scale <= p[3],
            "Grove leaves screened cylinder",
        )
        bases.append(base)
        rings.append(xy + 0.31 * scale * np.c_[np.cos(angles), np.sin(angles)])
    z, _ = verge_sites._surface(*terrain, np.vstack(rings))
    _require((z.reshape(-1, 36).min(1) >= bases).all(), "Unsupported grove foot")


def satellites(parents, terrain, occupied, origin):
    """Try 12 supported offsets per stand. The timed interval bounds parent
    centres, so outer shoots can extend slightly beyond it within their cylinder.
    """
    xy = []
    for p in parents:
        a = 2 * np.pi * (np.arange(12) / 12 + p[6] / 2**24)
        xy.extend(p[:2] + min(0.85, p[3] * 0.55) * np.c_[np.cos(a), np.sin(a)])
    xy = np.round(xy, 4)
    ground = heights(terrain, xy)
    with np.load(CLOUD) as data:
        points = data["p"]
        absolute = xy + origin[:2]
        mask = np.all(
            (points[:, :2] >= absolute.min(0) - 1.2)
            & (points[:, :2] <= absolute.max(0) + 1.2),
            axis=1,
        )
        observed, _ = verge_banks._observed(
            xy, ground[:, 0], points[mask] - origin, data["cls"][mask]
        )
    distance = cKDTree(occupied).query(xy)[0]
    selections, parents_used = [], []
    for j, parent in enumerate(parents):
        options = {}
        for i in range(j * 12, j * 12 + 12):
            seed = 1 + (parent[6] + i * 104729) % (2**24 - 1)
            trial = offset_fit(parent, xy[i], ground[i], seed)
            if observed[i] and trial:
                options[i] = trial
        for _ in range(min(3, len(options))):
            i = max(options, key=lambda k: distance[k])
            if distance[i] < 0.45:
                break
            selections.append(options.pop(i))
            parents_used.append(j)
            distance = np.minimum(distance, np.linalg.norm(xy - xy[i], axis=1))
    return selections, parents_used


def build(stage):
    def read(name):
        return json.loads((BASE / name).read_bytes())

    _require(
        sha(stage) == brush_survey.STAGE
        and all(sha(BASE / key) == digest for key, digest in PINS.items()),
        "Expected reviewed B43 survey, screening, Full plan and thicket",
    )
    envelope = read("v5/envelopes.json")
    original = read("thicket2/instances.json")
    plan = read("v5/full/plant-plan.json")
    index = json.loads((PREVIEW / "index.json").read_bytes())
    _require(
        sha(PREVIEW / "index.json") == envelope["preview"]
        and sha(MESH) == index["hashes"]["mesh.npz"]
        and original["stage_plan"] == plan["plan_sha256"]
        and original["frame"] == envelope["frame"] == index["frame"],
        "Wrong frame or plan",
    )
    with np.load(MESH) as survey:
        path, _ = stage_preview.station_path(json.loads(stage.read_bytes()), survey)
    existing = {tuple(row[:2]) for row in plan["plan"]["sites"]}
    roots = {tuple(p[:2]) for p in original["positions"]}
    _require(len(roots) == 64 and roots <= existing, "Missing original thicket")
    rows = envelope.pop("rows")
    stations = verge_sites._station(path, np.array([r[:2] for r in rows]))
    keep = select(rows, stations, set(map(tuple, read("v5/hold.json"))), list(existing))
    xy = np.array([rows[i][:2] for i in keep])
    with np.load(BASE / "survey/minami.npz") as survey:
        dist, ids = cKDTree(survey["xy"]).query(xy)
        _require(
            (dist == 0).all()
            and sha(CLOUD) == str(survey["cloud"])
            and (ids >= int(survey["n"])).all()
            and survey["ok"][ids].all()
            and (survey["layer"][ids] == verge_sites.LOW_COVER[0]).all(),
            "Unconfirmed bamboo habitat or unsupported root",
        )
        depth = survey["depth"][ids]
        side = survey["side"][ids]
    terrain = verge_sites._mesh(PREVIEW, index, "ground")
    additions = [
        seat(rows[i], g) for i, g in zip(keep, heights(terrain, xy), strict=True)
    ]
    cleared = {tuple(r[:2]): r for r in rows}
    parents = [cleared[tuple(p[:2])] for p in original["positions"]]
    offsets, indices = satellites(
        parents, terrain, np.vstack((list(existing), xy)), np.array(original["origin"])
    )
    verify(
        additions + offsets,
        [rows[i] for i in keep] + [parents[j] for j in indices],
        terrain,
    )
    print(len(offsets), "satellites on", len(set(indices)), "parents")
    result = {
        **envelope,
        "stage_plan": original["stage_plan"],
        "origin": original["origin"],
        "thicket_sha256": PINS["thicket2/instances.json"],
        "sources": PINS,
        "coordinates": "local ENU m, display ground minus 0.02 m, radius and height limits",
        "timed_m": [11200, 11400],
        "rows": additions,
        "satellites": offsets,
        "satellite_parents": indices,
    }
    folder = BASE / "grove"
    folder.mkdir(exist_ok=True)
    with (folder / "grove.json").open("x", encoding="utf8") as f:
        json.dump(result, f, allow_nan=False, separators=(",", ":"))
    print(
        len(keep),
        "additional roots, left",
        int(sum(side > 0)),
        "depth",
        depth.min(),
        depth.max(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    build(parser.parse_args().stage)
