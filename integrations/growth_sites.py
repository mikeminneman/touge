"""Sample the whole route in ENU and distinguish evidence from proposals.

The three independent stratified lattices are anchored to the local frame.
Camera position, drive direction, tile order and rejected sites do not change
neighbouring proposals. A plant is not inferred from a ground return alone.
"""

import json
import time
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import art_control as control
from integrations import brush_survey, grass_field, growth_species
from integrations.growth_surface import HOME, open_surface
from touge import art_boundary, ground_art
from touge.project import sha

CACHE = Path(".work/reviews/art-pass/skyline/evidence.npz")
EVIDENCE = "a7122e4ab7ba699456971e2cdb86a7df20cdeac5a664e8dab5a6fa85344973bc"
TIMING = "814a447124b2f4f79b1561540d71b55a9ef72e8292208e26df78c8ac42880bcc"
MESH = "536ec2314d36ce1d5641239aca09a2abf26b0fdf0a6f94695b465f4f68238e0c"
SITES = HOME / "sites.npz"
# Tile splits for ~0.55, 0.87 and 1.27 m. Extend along the road in plan,
# never use guide ordering as an ownership grid at bends.
PITCH = (29, 18, 13)
TILE = 16
SEED = 42619


def require(ok, message):
    if not ok:
        raise ValueError(message)


def tile_points(tiles, tier, seed=SEED):
    """One jittered site per subcell. Return stable keys and local EN metres."""
    n = PITCH[tier]
    out = []
    for i, j in np.asarray(tiles).tolist():
        rng = np.random.default_rng([seed, tier, i & 0xFFFFFFFF, j & 0xFFFFFFFF])
        offset = rng.uniform(0.13, 0.87, (n * n, 2))
        out.append(offset + np.indices((n, n)).reshape(2, -1).T + np.array([i, j]) * n)
    return (np.vstack(out) * (TILE / n)).round(5)


def lattices(path):
    cells = np.unique(np.floor(path[:, 1:3] / TILE).astype(int), axis=0)
    halo = np.indices((7, 7)).reshape(2, -1).T - 3
    tiles = np.unique((cells[:, None] + halo).reshape(-1, 2), axis=0)
    route = cKDTree(path[:, 1:3])
    centre = route.query(TILE * (tiles + 0.5))[0]
    for tier, (lo, hi) in enumerate(((0.0, 7.6), (7.6, 14.3), (14.3, 30.0))):
        keep = (centre < hi + 14) & (centre >= lo - 14)
        for block in np.array_split(tiles[keep], int(keep.sum()) // 220 + 1):
            xy = tile_points(block, tier)
            rough = route.query(xy)[0]
            xy = xy[(rough >= max(2.2, lo - 0.6)) & (rough <= hi + 1.1)]
            if not len(xy):
                continue
            station = art_boundary.station(np.c_[xy, np.zeros(len(xy))], path)
            d = station.distance
            # Break the guideline into irregular 10–20 m transitions rather
            # than draw two parallel lines through a whole forest.
            shift = 0.38 * np.sin(0.33 * xy[:, 0] + 0.22 * xy[:, 1])
            keep = (d >= (lo + shift if tier else 0)) & (
                d < (hi + shift if tier < 2 else hi)
            )
            if keep.any():
                yield (
                    tier,
                    xy[keep],
                    d[keep],
                    station.guide[keep],
                    station.left[keep] > 0,
                )


def read_evidence():
    require(
        sha(CACHE) == EVIDENCE and sha(grass_field.FOLDER / "mesh.npz") == MESH,
        "Ground survey or stage frame changed",
    )
    with np.load(CACHE) as raw:
        grid = ground_art.Grid(raw["origin"], raw["table"])
        field = ground_art.empty_field(grid.size)
        field[raw["ids"]] = raw["data"]
    return grid, field


def observations(xy, z, grid, field):
    """Nearest metre return and pooled 3 × 3 m evidence without double counts."""
    mid = grid.index(xy)
    record = field[mid]
    delta = xy - np.floor(xy) - 0.5
    floor = record["height"] + record["u"] * delta[:, 0] + record["v"] * delta[:, 1]
    support = (mid >= 0) & record["ok"]
    residual = np.where(support, floor - z, np.nan)
    counts = np.zeros((len(xy), 4), dtype=np.uint8)
    for dx, dy in np.indices((3, 3)).reshape(2, -1).T - 1:
        ix = grid.index(xy + [dx, dy])
        valid = (ix >= 0) & field["ok"][ix]
        counts[:, 0] += valid
        for k, layer in enumerate(("low", "middle", "upper"), 1):
            counts[:, k] += valid & (field[layer][ix] >= 3)
    return residual, counts


def candidates(query):
    timing = control.WEB / "timing.json"
    require(
        sha(timing) == TIMING and sha(grass_field.ZONES) == brush_survey.MOE,
        "Wrong timing or habitat clip",
    )
    mapping = np.array(json.loads(timing.read_bytes())["samples"])
    geo = json.loads(grass_field.ZONES.read_bytes())
    grid, field = read_evidence()
    path = control.path()
    for tier, xy, d, guide, left in lattices(path):
        terrain = query(xy, full=True)
        ok = np.isfinite(terrain).all(1)
        if not np.any(ok):
            continue
        xy = xy[ok]
        absolute = xy + control.ORIGIN[:2]
        residual, obs = observations(
            absolute, terrain[ok, 0] + control.ORIGIN[2], grid, field
        )
        habitat = growth_species.habitat_groups(brush_survey.labels(geo, absolute))
        yield {
            "xy": xy,
            "guide": guide[ok],
            "timed": np.interp(guide[ok], *mapping.T),
            "left": left[ok],
            "distance": d[ok],
            "terrain": terrain[ok],
            "tier": np.full(len(xy), tier, np.int8),
            "residual": residual,
            "obs": obs,
            "habitat": habitat,
        }


def survey(output=SITES):
    start = time.monotonic()
    batches = []
    with open_surface() as query:
        for i, block in enumerate(candidates(query)):
            batches.append(block)
            if i % 6 == 0:
                print(
                    "survey",
                    i,
                    sum(len(x["xy"]) for x in batches),
                    round(time.monotonic() - start, 1),
                    flush=True,
                )
    data = {k: np.concatenate([x[k] for x in batches]) for k in batches[0]}
    output.parent.mkdir(exist_ok=True, parents=True)
    np.savez_compressed(output, **data)
    print(
        "Candidates",
        len(data["xy"]),
        np.bincount(data["tier"]),
        sha(output),
        flush=True,
    )


if __name__ == "__main__":
    survey()
