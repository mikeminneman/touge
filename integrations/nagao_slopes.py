"""Recover the Nagao approach across survey crop boundaries for local review.

Virtual Shizuoka 2019 LP, EPSG:6676. Use the original classified points.
Keep the narrow 3D planting sample separate from the broader terrain study.
"""

import argparse
import zipfile
from pathlib import Path

import laspy
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from integrations import grass_field as gf
from touge.acr import _require
from touge.project import sha

RAW = Path("data/raw/2019/LP/Ground/08/MF/70")
ROOT = Path(".work/skyline/nagao-slopes")
WEB = Path("site/generated/projects/skyline/brush/slopes")
SHEETS = {
    7046: "16f7d64046aa677de83a7564491f5e13b5eeb2650d722fca766ef28d325b4c71",
    7047: "35c5e8ef66d10e7c3b96d884855aebbf897147ee3cd8fa103cb20c148090a139",
    7056: "7595995d69c76f1e70e8ff9e6c6968f6e206b686aa239d3cb048816c8a8ad301",
    7057: "31bfcafebc71d788f57a4c42574da927b0bf546bec00e42bd9f24aad08b54c60",
    7058: "49ab47f02be03cfec7a6f40659af93d970be433510c0b8c6e4e5c5837cf6b52d",
    7067: "988f2c974699b37e10355a1d5f9646e4d134246439de8a352653652b0d56e7fd",
    7068: "4115f9ddc00b0267669a8279c2e9b1e4945ba9dab365d951a07235762ee68b6a",
}
LOW = np.array([42680, -83000])
SIDE = 768
CLOUD = ROOT / "approach.npz"
GRID = ROOT / "relief.npz"


def extract():
    """Stream tiles once. The smaller crop keeps full coordinates and classes."""
    ROOT.mkdir(parents=True, exist_ok=True)
    _require(not CLOUD.exists() and not GRID.exists(), "Choose fresh slope outputs")
    with np.load(gf.FOLDER / "road.npz") as road:
        axis = road["s"]
        line = road["xy"][(axis >= 390) & (axis <= 1040)]
    yy, xx = np.mgrid[:SIDE, :SIDE]
    cells = np.c_[xx.ravel(), yy.ravel()] + LOW + 0.5
    corridor = cKDTree(line[::5]).query(cells)[0] < 43
    n = SIDE**2
    count = np.zeros(n, np.int64)
    ground = np.zeros(n)
    # For the colour study, summarize ground and upper returns on 25 cm cells.
    # No height correction is fed back into the terrain mesh.
    lower = np.full(n * 16, np.inf, np.float32)
    upper = -lower.copy()
    candidate = []
    for number, digest in SHEETS.items():
        file = RAW / f"08MF{number}.zip"
        _require(sha(file) == digest, "Survey tile mismatch")
        with (
            zipfile.ZipFile(file) as z,
            z.open(file.stem + ".las") as raw,
            laspy.open(raw) as src,
        ):
            for chunk in src.chunk_iterator(400000):
                xy = np.c_[chunk.x, chunk.y]
                fine = np.floor((xy - LOW) * 4).astype(np.int32)
                use = ((fine >= 0) & (fine < 4 * SIDE)).all(1)
                if not use.any():
                    continue
                x, y = fine[use].T
                index = (y // 4) * SIDE + x // 4
                sub = index * 16 + 4 * (y % 4) + x % 4
                c = np.asarray(chunk.classification)[use]
                h = np.asarray(chunk.z)[use]
                g = c == 2
                count += np.bincount(index[g], minlength=n)
                ground += np.bincount(index[g], weights=h[g], minlength=n)
                np.minimum.at(lower, sub[g], h[g])
                np.maximum.at(upper, sub[~g], h[~g])
                keep = corridor[index]
                if keep.any():
                    candidate.append(np.c_[xy[use][keep], h[keep], c[keep]])
        print(number, sum(len(a) for a in candidate), flush=True)
    pts = np.concatenate(candidate)
    _require(np.isin(pts[:, 3], [1, 2]).all(), "Unknown LP classes")
    np.savez(CLOUD, p=pts[:, :3].copy(), cls=pts[:, 3].astype(np.uint8))
    np.savez(
        GRID,
        count=count,
        ground=ground,
        lower=lower.reshape(-1, 16),
        upper=upper.reshape(-1, 16),
    )
    print(sha(CLOUD), sha(GRID), flush=True)


CLOUD_PIN = "3aabcda4a45a37ab603dfd88d93a7cbe9e348dd2ba7fd0f7a343a5c8fdb1961a"
GRID_PIN = "68af9b579241db6c665175a7acb410f1db2ad8061d7e0fa7b4e3713c6c8c1887"
PARK = "osm/way/986806774"
GATE = "hakone-toll"
ORIGINAL = Path(".work/skyline/nagao/field.json")
TRIAL = ROOT / "approach.json"


def clearance(guide, r, distance, parking):
    """Original apron, road, building, utility, summit and water checks run later."""
    outer = (distance - r > 8) & (parking - r > 6)
    outside_gate = (guide + r < 674) | (guide - r > 824)
    return outer & outside_gate


def approach_guard(guide, t, r, left, windows, xy, d, mapped, origin):
    import shapely as sh

    register = {key: (a, b) for a, b, key in windows}
    _require(
        register.get(GATE) == (535, 920) and register.get(PARK) == (503.5, 587),
        "Changed toll or parking survey",
    )
    original = gf.brush.guard(guide, t, r, left, windows)
    other = [w for w in windows if w[2] not in (GATE, PARK)]
    guard = gf.brush.guard(guide, t, r, left, other)
    osm = Path("data/processed/hakone/osm.geojson")
    _require(
        sha(osm) == "f3bdf96ba6806c98c352b6ee7c68d32ebb6075c61634c5c546dd5347d718f620",
        "Changed map",
    )
    features = gf.vc._read(osm)["features"]
    (zone,) = [
        gf.scenery._project(sh.geometry.shape(f["geometry"]))
        for f in features
        if "osm/" + f["id"] == PARK
    ]
    _require(
        zone.is_valid and zone.geom_type in ("Polygon", "MultiPolygon"),
        "Expected mapped parking area",
    )
    gap = sh.distance(sh.points(xy + origin[:2]), zone)
    ok = original | (guard & clearance(guide, r, d, gap))
    for f in features:
        tags = f["properties"]["tags"]
        if "building" in tags or tags.get("highway") in (
            "service",
            "track",
            "path",
            "footway",
            "steps",
            "pedestrian",
        ):
            geometry = gf.scenery._project(sh.geometry.shape(f["geometry"]))
            ok &= sh.distance(sh.points(xy + origin[:2]), geometry) > r + 6
    _require(
        sha(ORIGINAL)
        == "2929eff7689a12c7c243b71c0b80566a26c149ef99b952624b819f19465b82a7",
        "Changed Nagao field",
    )
    old = np.asarray(gf.vc._read(ORIGINAL)["patches"])
    ok &= cKDTree(old[:, :2]).query(xy)[0] > 0.55 * (
        np.max(old[:, 7:9]) + r / gf.CANOPY
    )
    print(
        "Initial coarse and refined holds",
        int(original.sum()),
        int(ok.sum()),
        flush=True,
    )
    return ok


def field(manifest, *, control=False):
    trial = ROOT / "proposal.json" if control else TRIAL
    _require(not trial.exists(), "Existing registered trial")
    p = gf.Pilot(
        "Approach",
        200,
        650,
        CLOUD,
        CLOUD_PIN,
        (*gf.NAGAO.habitats, *gf.vc.GRASS),
        41299,
    )
    doc = gf.build(manifest, p, approach_guard=None if control else approach_guard)
    gf.brush.write(trial, doc)
    print(sha(trial), flush=True)


def shade_layer(count, ground, lower, upper, allowed, side):
    """Fractional low returns above local terrain. NoData and unclassified held."""
    _require(
        count.size == side * side
        and upper.shape == lower.shape == (count.size, 16)
        and allowed.size == count.size,
        "Slope grid mismatch",
    )
    # Where a 25 cm bin lacks ground, sample a plane through neighbouring 1 m means.
    enough = (count >= 5).reshape(side, side)
    means = (ground / np.maximum(1, count)).reshape(side, side)
    yy, xx = np.mgrid[:4, :4].reshape(2, 16) / 4 - 0.375
    fit = ndi.binary_erosion(enough, structure=ndi.generate_binary_structure(2, 1))
    north, east = np.gradient(means)
    plane = means.reshape(-1, 1) + north.reshape(-1, 1) * yy + east.reshape(-1, 1) * xx
    base = np.where(np.isfinite(lower), lower, plane)
    diff = upper - base
    green = ((diff > 0.23) & (diff < 3.8)).sum(1)
    elevated = ((diff >= 3.8) & (diff < 26)).sum(1)
    score = (0.78 * green + elevated).reshape(side, side) / 16
    mask = fit & allowed.reshape(side, side) & (np.hypot(north, east) < 0.93)
    score = np.where(mask, score, 0.0)
    # Vary the amount of shadowing across clumps and groves. A missing return
    # cannot create a dark patch. Keep distant levels continuous across sheets.
    broad = ndi.gaussian_filter(score, 3)
    fine = ndi.gaussian_filter(score, 0.7)
    factor = np.minimum(1, 0.32 * score + 0.55 * fine + 0.32 * broad)
    return (np.where(mask & (score > 0), factor, 0) * 255).round().astype(np.uint8)


def terrain():
    _require(
        sha(GRID) == GRID_PIN and gf.sha(gf.ZONES) == gf.survey.MOE,
        "Slope inputs changed",
    )
    y, x = np.mgrid[:SIDE, :SIDE]
    cells = np.c_[x.ravel(), y.ravel()] + LOW + 0.5
    habitat = gf.survey.labels(gf.vc._read(gf.ZONES), cells)
    active = np.isin(habitat, (*gf.NAGAO.habitats, *gf.vc.GRASS, *gf.vc.WOOD))
    with np.load(GRID) as data:
        shade = shade_layer(**data, allowed=active, side=SIDE)
    return shade


def publish():
    # Reuse the same meshes and cutouts as the driven field. Additional placements
    # and the lighting estimate are separate opt-ins in the browser.
    from integrations import grass_review

    src = grass_review.DEST.with_name("nagao") / "field.json"
    _require(
        sha(TRIAL) == "001cc76835243789c034eabbca00f899f73f1b78497864c0619b4b39c3638a74",
        "Unregistered approach field",
    )
    _require(
        sha(src) == "731b6946135e747d058a1645983b2b3fe458c46200083fef6dffb37eef96a400",
        "Changed pilot",
    )
    base = gf.vc._read(src)
    doc = gf.vc._read(TRIAL)
    _require(
        doc["instances_sha256"] == gf.native.digest(doc["instances"])
        and doc["timed_m"] == [200, 650]
        and doc["cloud_sha256"] == CLOUD_PIN
        and all(
            doc[k] == base[k]
            for k in (
                "archive",
                "frame",
                "origin",
                "preview",
                "template",
                "zones_sha256",
            )
        ),
        "Wrong comparison parent",
    )
    mask = terrain()
    base["parentCount"] = base["count"]
    base["patches"] += grass_review.local(doc["patches"], doc["origin"])
    base["count"] = len(base["patches"])
    base["stats"]["beyond_20_m"] += doc["stats"]["beyond_20_m"]
    base["timed_m"] = [0, 650]
    base["slopeStats"] = doc["stats"]
    base["credits"] = list(
        dict.fromkeys(
            [*base["credits"], *doc["credits"], "© OpenStreetMap contributors, ODbL"]
        )
    )
    _require(not WEB.exists(), "Already published")
    WEB.mkdir(parents=True)
    mask.tofile(WEB / "shade.bin")
    base["shade"] = {
        "hash": sha(WEB / "shade.bin"),
        "extent": [*(LOW - np.array(doc["origin"][:2])), SIDE],
        "cells": int(np.count_nonzero(mask)),
    }
    gf.brush.write(WEB / "field.json", base)
    print(base["count"], base["shade"], sha(WEB / "field.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("extract", "control", "fit", "publish"))
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    if args.step == "extract":
        extract()
    elif args.step == "publish":
        publish()
    elif args.manifest:
        field(args.manifest, control=args.step == "control")
    else:
        parser.error("--manifest required for field generation")
