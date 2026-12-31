"""Spatially stable hill proposals. No evidence propagates into an empty cell."""

import hashlib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy import ndimage
from scipy.spatial import cKDTree

from integrations import growth_hills_data as g
from scripts.ground_survey import require
from touge import foothills, scenery
from touge.project import sha

BOUNDS = Path(".work/skyline/foliage-native/probe/bounds.json")
PIN = "b23c1170f853891a4e336615020d33b2a5eb927fbd97a80205c79aabfbbe2c26"
STRATA = "e1746ac493939ede7e78a20d2e3f2eaf24d1a36e8dfa158775757a84f49bb0df"
PINE = (540100, 541101)
BROAD = (220102, 130101, 410101)
LOW = (190000, 250105)
MEADOW = (210201, 250200, 450101)
MAPPED = PINE + BROAD + LOW + MEADOW


def noise(xy, channel):
    """Independent integer hash per absolute 1 m bin, stable under reordering."""
    x, y = np.floor(xy).astype("i8").astype("u8").T
    h = (
        (x * np.uint64(2654435761))
        ^ (y * np.uint64(2246822519))
        ^ np.uint64(channel * 3266489917)
    )
    h = (h ^ (h >> 30)) * np.uint64(13787848793156543929)
    h = (h ^ (h >> 27)) * np.uint64(10723151780598845931)
    return ((h ^ (h >> 31)) >> 11).astype(float) / (2**53)


def measure(obs):
    # Smooth the likelihood, never the evidence gate. The window extends into
    # real neighbouring sheets on every side. A missing neighbour votes zero.
    def mean(a, n):
        return ndimage.uniform_filter(a.astype("f4"), size=n, mode="constant")

    valid, low, mid, high, top = obs.transpose(2, 0, 1)
    woody = mean(high, 7)
    shrub = mean(mid, 5)
    mass = mean(np.maximum(mid, low), 11)
    crest = mean(top, 5) / np.maximum(0.01, mean(high, 5))
    peaks = ndimage.maximum_filter(top, size=5)
    # A portal or single mast cannot supply a 3D stand.
    canopy = (
        (high > 0)
        & (woody > 0.39)
        & (mean(high, 3) > 0.55)
        & (top >= peaks - 0.35)
        & (top <= crest * 1.48 + 1.2)
    )
    thicket = (mid > 0) & (high == 0) & (shrub > 0.43) & (mass > 0.4)
    grass = (low > 0) & (mid == 0) & (high == 0) & (mass > 0.58) & (mean(low, 5) > 0.47)
    supported = (valid > 0) & (mean(valid, 5) > 0.55)
    return (
        np.stack([canopy & supported, thicket & supported, grass & supported], axis=-1),
        woody,
        shrub,
        mass,
        crest,
    )


def zones(features, xy):
    geoms = [scenery._project(sh.geometry.shape(f["geometry"])) for f in features]
    codes = np.asarray([int(f["properties"]["code"]) for f in features])
    require(all(p.is_valid for p in geoms), "Invalid habitat clip")
    i, j = sh.STRtree(geoms).query(sh.points(xy), predicate="within")
    values = np.zeros(len(xy), int)
    values[i] = codes[j]
    values[np.bincount(i, minlength=len(xy)) > 1] = -1
    return values


def approval(zone, band, gap, wood, mid):
    # Outside the clipped historical map only dense repeated returns can
    # establish plant form. No broad inference along an unmapped inner gap.
    unknown = (zone == 0) & (gap > 100)
    trees = (
        np.isin(zone, PINE + BROAD)
        | (np.isin(zone, LOW) & (wood > 0.62))
        | (unknown & (wood > 0.69))
    )
    thickets = np.isin(zone, MAPPED) | (unknown & (mid > 0.78))
    low = np.isin(zone, MAPPED)
    return np.choose(band, [trees, thickets, low])


def proposals(tiles, guide, strata=None, *, distant=False):
    """Single-owner maxima and local clumps. Each surviving stem has its own evidence."""
    near = cKDTree(guide[:, 1:3])
    blocks = []
    digest = hashlib.sha256()
    for key, (code, _, _, _) in sorted(tiles.items(), key=lambda item: item[1][0]):
        a = g.halo(tiles, key)
        bands, wood, shrub, mass, crest = measure(a)
        i, j, k = np.nonzero(bands[6:-6, 6:-6])
        en = np.c_[i, j] + key + 0.5
        r = noise(en, 2)
        # Reduce the proposal count before the nearest-road calculation.
        keep = k == 0 if distant else r < np.choose(k, [1.0, 0.41, 0.18])
        xy = en[keep] - g.ORIGIN[:2]
        ids = np.flatnonzero(keep)
        dist = near.query(xy, distance_upper_bound=352.0 if distant else 182.0)[0]
        if distant:
            ids = ids[(dist > 180) & (dist <= 351)]
        else:
            ids = ids[(dist > 30) & (dist <= np.choose(k[keep], [181.0, 121.0, 72.0]))]
        height = np.zeros((400, 300))
        if strata is not None:
            file = strata / (code + ".npy")
            digest.update((code + sha(file)).encode())
            height = np.load(file) * 0.001
        if not len(ids):
            continue
        x, y = i[ids] + 6, j[ids] + 6
        band = k[ids]
        h = np.choose(band, [a[x, y, 4], height[i[ids], j[ids]], np.zeros(len(ids))])
        blocks.append(
            np.column_stack(
                (en[ids], band, h, wood[x, y], shrub[x, y], mass[x, y], crest[x, y])
            )
        )
    if strata is not None:
        require(digest.hexdigest() == STRATA, "Stale low-height survey")
    q = np.vstack(blocks)
    xy = q[:, :2] - g.ORIGIN[:2]
    gap, station = g.guides(xy, guide)
    features = g.ar.pinned(g.ZONE, g.MOE)["features"]
    biome = zones(features, q[:, :2])
    b = q[:, 2].astype(int)
    keep = approval(biome, b, gap, q[:, 4], q[:, 5])
    # Lobes follow the local density and repeated height of the surveyed return
    # field. Adjacent stems share the same shelter, not bands along the road.
    if distant:
        keep &= (gap > 180) & (gap <= 350) & (q[:, 4] > 0.76) & (q[:, 3] >= 6.5)
    else:
        keep &= (gap >= 30) & (gap <= np.choose(b, [180.0, 120.0, 71.0]))
    if strata is not None:
        keep &= (b != 1) | (q[:, 3] > 0.79)
    return {
        "en": q[keep, :2],
        "xy": xy[keep],
        "band": b[keep],
        "top": q[keep, 3],
        "wood": q[keep, 4],
        "mid": q[keep, 5],
        "mass": q[keep, 6],
        "crest": q[keep, 7],
        "zone": biome[keep],
        "gap": gap[keep],
        "guide": station[keep],
    }


def heights(en, tiles):
    """Use the same robust class-2 fit across sheet joins, including corner joins."""
    codes = np.floor(en / [400, 300]).astype(int) * [400, 300]
    ground = np.full(len(en), np.nan)
    groups = {}
    for i, key in enumerate(map(tuple, codes)):
        groups.setdefault(key, []).append(i)
    for key, idx in groups.items():
        pts = []
        for i in (-400, 0, 400):
            for j in (-300, 0, 300):
                k = (key[0] + i, key[1] + j)
                if k not in tiles:
                    continue
                p = np.load(tiles[k][1], mmap_mode="r")
                inside = (p[:, 0] >= max(k[0], key[0] - 4)) & (
                    p[:, 0] < min(k[0] + 400, key[0] + 404)
                )
                inside &= (p[:, 1] >= max(k[1], key[1] - 4)) & (
                    p[:, 1] < min(k[1] + 300, key[1] + 304)
                )
                pts.append(p[inside])
        support = np.vstack(pts)
        ground[idx] = foothills.fit(support, en[idx])
    return ground


def inventory():
    return g.ar.pinned(BOUNDS, PIN)


def sizes(item):
    """Bounds in IR order. Use the longest swept radius under any yaw."""
    ext = np.asarray(item["extent_m"])
    origin = np.asarray(item["origin_m"])
    require(
        ext.shape == origin.shape == (3,)
        and (ext > 0).all()
        and np.isfinite(origin).all(),
        "Invalid tree bounds",
    )
    far = np.abs(origin) + ext + 0.015
    return np.array([np.hypot(far[0], far[2]), origin[1] - ext[1] - 0.02, far[1]])


def choose(d, assets):
    x = d["en"]
    roll = noise(x, 5)
    b, h = d["band"], d["top"]
    pine = np.isin(d["zone"], PINE)
    # Reserve broad crowns for occasional taller gaps. Shorter stems gather
    # into low-form thickets, never a row of evenly separated tall trees.
    keys = np.select(
        [
            (b == 2),
            (b == 1) & (h >= 2.55) & (roll < 0.36) & ~np.isin(d["zone"], MEADOW),
            (b == 1) & (h < 1.01) & (roll < 0.62),
            b == 1,
            (h < 6.1),
            pine & (h >= 10) & (roll < 0.41),
            pine,
            (h > 11.2) & (roll < 0.26),
            (h > 9) & (roll > 0.91),
            (h > 14),
        ],
        [
            "grasstall_01",
            "silverbirch04",
            "willow_01",
            "highgrass_01",
            "silverbirch04",
            "blackpine06",
            "blackpine03",
            "silverbirch12",
            "silverbirch14",
            "silverbirch12",
        ],
        default="silverbirch11",
    )
    keys = np.char.add("acrmg_decor_", keys)
    bounds = np.vstack([sizes(assets[k]) for k in keys])
    tree = np.char.find(keys, "birch") >= 0
    tree |= np.char.find(keys, "pine") >= 0
    target = np.select(
        [b == 0, b == 1],
        [np.minimum(h, d["crest"] * 1.23), np.where(h > 0, h, 0.81)],
        default=0.37,
    )
    scale = np.minimum(
        np.where(tree, 1.47, 1.52), target * (0.82 + 0.17 * noise(x, 6)) / bounds[:, 2]
    )
    scale = np.floor(np.minimum(scale, 9.2 / bounds[:, 0]) * 1e5) / 1e5
    d.update(
        key=keys,
        tree=tree,
        scale=scale,
        radius=bounds[:, 0] * scale + 0.055,
        below=bounds[:, 1] * scale - 0.03,
        above=bounds[:, 2] * scale + 0.03,
        sink=np.where(tree, 0.11, 0.025),
        yaw=noise(x, 7) * np.pi * 2,
    )
    return (scale >= np.where(tree, 0.49, 0.46)) & (d["gap"] > 30.5 + d["radius"])
