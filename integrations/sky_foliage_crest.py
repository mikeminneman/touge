"""Isolated Shizuoka FY2019 terrain and canopy review below the Fuji opening.

No call from the route builder. Reads one separately approved survey archive.
Keep the existing 71-sheet inventory and the first two material studies intact.
"""

import json
import zipfile

import laspy
import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_hills_returns as returns
from integrations import sky_foliage_aspect as aspect
from scripts import art_hills
from scripts.ground_survey import require
from touge import survey
from touge.project import sha

HOME = aspect.HOME / "survey"
CODE = "08MF8006"
PREFIX = "2019/LP/Ground/08/MF/80"
INDEX = "ac03915feb5554f095328c39254c6abaa08c17ec3cd53555b071052270051779"
FILE = "0772a33115ecd262c57681a0dec902a710b3498c6ce9e7843051b45f8074a46f"
COUNT = 10832104
OBJECT = {
    "key": PREFIX + "/" + CODE + ".zip",
    "bytes": 197564590,
    "etag": "64ea62a19e340767f574d0e821de5894-12",
}
RAW = HOME / "raw" / OBJECT["key"]
DERIVED = HOME / "derived" / "profile.npz"
g = aspect.flank.geo.g


def check_index():
    name = PREFIX.replace("/", "_") + ".json"
    index = survey.RAW / "index" / name
    require(
        sha(index) == INDEX and json.loads(index.read_bytes())[CODE] == OBJECT,
        "Original survey inventory changed",
    )
    return index


def acquire():
    """Explicit single-sheet import. Call in a separate process with --fetch."""
    original = check_index()
    dest = HOME / "raw" / "index" / original.name
    dest.parent.mkdir(exist_ok=True, parents=True)
    if not dest.exists():
        with dest.open("xb") as f:
            f.write(original.read_bytes())
    require(sha(dest) == INDEX, "Foreign inventory")
    # Reuse the normal ETag and length check, redirecting only this standalone
    # process's download. No raw file is added to the main build's path.
    shared = survey.RAW
    try:
        survey.RAW = HOME / "raw"
        path = survey.fetch(CODE, "Ground")
    finally:
        survey.RAW = shared
    require(path == RAW and sha(path) == FILE, "Unexpected survey object")


def profile():
    check_index()
    require(sha(RAW) == FILE, "Wrong aerial sheet")
    origin = art_hills.origin(CODE)
    n = art_hills.N
    count = np.zeros(n, dtype=int)
    z = np.zeros(n)
    z2 = np.zeros(n)
    total = np.zeros(n, dtype=int)
    upper = np.full((n, 3), -np.inf)
    with (
        zipfile.ZipFile(RAW) as archive,
        archive.open(CODE + ".las") as stream,
        laspy.open(stream) as las,
    ):
        h = las.header
        require(
            h.point_count == COUNT
            and np.all(h.mins[:2] >= origin - 0.10)
            and np.all(h.maxs[:2] <= origin + art_hills.GRID + 0.10),
            "Wrong units or bounds",
        )
        for r in las.chunk_iterator(200000):
            x, y = (
                np.floor(np.asarray(q) - base).astype("i4")
                for q, base in zip((r.x, r.y), origin, strict=True)
            )
            require(art_hills.owned(x, y).all(), "Unexpected cross-sheet point")
            idx = x * 300 + y
            height = np.asarray(r.z)
            kind = np.asarray(r.classification)
            ground = kind == 2
            key = idx[ground]
            count += np.bincount(key, minlength=n)
            z += np.bincount(key, weights=height[ground], minlength=n)
            z2 += np.bincount(key, weights=height[ground] ** 2, minlength=n)
            high = kind == 1
            returns.third(idx[high], height[high], total, upper)
    avg = z / np.maximum(1, count)
    valid = (count >= 3) & ((z2 / np.maximum(1, count) - avg**2) <= 0.36)
    heights = np.sort(upper, axis=1)
    return {
        "valid": valid,
        "count": count,
        "ground": avg,
        "upper": heights,
        "origin": origin,
        "code": CODE,
        "sha": FILE,
    }


def cache():
    data = profile()
    DERIVED.parent.mkdir(exist_ok=True, parents=True)
    with DERIVED.open("xb") as dst:
        np.savez_compressed(dst, **data)
    print(sha(DERIVED))


PROFILE = "f1fd74e0b22dfbee9421129125f36b69c9b9b5490ce74417e8c1ef80ed8a744b"


def load():
    check_index()
    require(sha(RAW) == FILE and sha(DERIVED) == PROFILE, "Survey profile changed")
    with np.load(DERIVED, allow_pickle=False) as archive:
        data = dict(archive)
    require(
        data["code"].item() == CODE
        and data["sha"].item() == FILE
        and np.array_equal(data["origin"], art_hills.origin(CODE)),
        "Mismatched grid",
    )
    return data


def lattice(origin):
    return np.indices(art_hills.GRID).reshape(2, -1).T + 0.5 + origin - g.ORIGIN[:2]


def crest_sheets(en):
    """Return the owning FY2019 sheets, independent of route or camera.

    West and south boundaries belong to the cell. East and north go to the
    adjoining cell, consistent with art_hills.owned even on an exact join.
    """
    require(
        en.ndim == 2 and en.shape[1] == 2 and len(en) > 0 and np.isfinite(en).all(),
        "Invalid survey coordinates",
    )
    grid = np.unique(np.floor(en / art_hills.GRID).astype(int), axis=0)
    return sorted(survey.sheet(int(i), -int(j) - 1) for i, j in grid)


def occupied_cells(xy, origin):
    ij = np.floor(xy + g.ORIGIN[:2] - origin).astype(int)
    require(art_hills.owned(*ij.T).all(), "Outside the crest sheet")
    return ij[:, 0] * 300 + ij[:, 1]


def panorama(doc):
    trace = aspect.sky.camera.trace
    out = []
    for desc in doc["terrain"]:
        if desc["id"] != "sky":
            continue
        buf = trace.packet(desc)
        pos = 0
        for surface, n, k, *_ in desc["parts"]:
            vertices = np.frombuffer(buf, dtype=trace.view.VERTEX, count=n, offset=pos)
            pos += n * 28
            tri = np.frombuffer(buf, dtype="<u4", count=k, offset=pos).reshape(-1, 3)
            pos += k * 4
            if surface == 38:
                out.append(vertices["xyz"][tri].astype(float))
        require(pos == len(buf), "Unregistered panorama stride")
    p = np.vstack(out).reshape(-1, 3)
    return p, np.arange(len(p)).reshape(-1, 3)


def stems(doc):
    trace = aspect.sky.camera.trace
    rows = []
    for key in ("parent", "proposal"):
        for cell in doc[key]["cells"]:
            raw = trace.packet(cell)
            n = cell["n"]
            pts = np.ndarray((n, 2), "<f4", raw, strides=(36, 4))
            r = np.ndarray((n, 1), "<f2", raw, offset=26, strides=(36, 2))
            rows.append(np.column_stack((pts, r)).astype(float))
    roots = np.vstack(rows)
    require(
        len(roots) == sum(doc[k]["total"] for k in ("parent", "proposal")),
        "Missing plant rows",
    )
    return roots


def nearest_summary(values):
    return np.percentile(values, [5, 50, 95]).round(3).tolist()


def choose_sites(ground, upper, z, slope, valid):
    reliable = (
        valid
        & (upper[:, 0] >= ground + 4.0)
        & (upper[:, -1] < ground + 45.0)
        & np.isfinite(z)
    )
    ok = (
        reliable
        & (np.abs(z - ground) < 0.70)
        & (slope < 0.81)
        & (upper[:, 0] - z > 5.0)
    )
    return reliable, ok


def observations(frame, data, vista):
    from scipy.ndimage import uniform_filter

    require(aspect.aspect(frame) == aspect.ASPECT, "Different camera")
    hit = aspect.contour(frame, aspect.active(frame))
    crest = frame["xyz"][hit, :2]
    require(
        crest_sheets(crest + g.ORIGIN[:2]) == [CODE],
        "Register every new crest sheet first",
    )
    origin = data["origin"]
    flat = lattice(origin)
    distance = cKDTree(crest).query(flat)[0]
    locations = occupied_cells(crest, origin)
    r = distance <= 16
    xy = flat[r]
    ground = data["ground"] - g.ORIGIN[2]
    upper = data["upper"] - g.ORIGIN[2]
    p, tri = vista
    area = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])[:, 2]
    z, slope = g.surface(p, tri[np.abs(area) > 1.0e-4], xy)
    reliable, ok = choose_sites(ground[r], upper[r], z, slope, data["valid"][r])
    high = (
        data["valid"] & (upper[:, 0] >= ground + 4.0) & (upper[:, -1] < ground + 45.0)
    )

    # A lone high return cannot supply a group.
    def density(values):
        return uniform_filter(
            values.reshape(art_hills.GRID).astype(float), size=7, mode="constant"
        ).ravel()

    wood = density(high)[r]
    mean = density(np.where(high, upper[:, 0] - ground, 0.0))[r] / np.maximum(
        0.01, wood
    )

    def counts(ids):
        hh = high[ids]
        return {
            "n": len(ids),
            "valid": int(data["valid"][ids].sum()),
            "high": int(hh.sum()),
            "highest": nearest_summary((upper[ids, -1] - ground[ids])[hh]),
            "third": nearest_summary((upper[ids, 0] - ground[ids])[hh]),
        }

    report = {
        "crest": counts(locations),
        "within_8": counts(np.flatnonzero(distance <= 8.0)),
        "within_16": counts(np.flatnonzero(r)),
        "ground": nearest_summary((z - ground[r])[reliable]),
        "headroom": nearest_summary((upper[r, 0] - z)[reliable]),
        "registered": int(ok.sum()),
    }
    ok &= wood > 0.54
    ok &= np.linalg.norm((xy - [-280, -2070]) / [290, 210], axis=1) < 0.96
    gap = cKDTree(g.ac.path()[:, 1:3]).query(xy)[0] - 1.0
    result = {
        "xy": xy,
        "en": xy + g.ORIGIN[:2],
        "z": z,
        "bias": z - ground[r],
        "wood": wood,
        "top": np.minimum(upper[r, 0] - z, upper[r, 0] - ground[r]),
        "crest": mean,
        "dist": distance[r],
        "gap": gap,
        "slope": slope,
        "band": np.zeros(len(xy), int),
        "zone": np.zeros(len(xy), int),
    }
    return {k: v[ok] for k, v in result.items()}, report


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fetch", action="store_true", help="Import only the pinned Shizuoka sheet"
    )
    args = cli.parse_args()
    if args.fetch:
        acquire()
    if not DERIVED.exists():
        cache()
    saved = load()
    fresh = profile()
    require(
        all(np.array_equal(saved[k], fresh[k]) for k in saved), "Sheet replay changed"
    )
    print(CODE, sha(RAW), sha(DERIVED))
