"""Produce a Minami-only Stage IR placement receipt without editing a stage.

Run from the checkout with B43 paths.json, a new local output and --count.
The pinned builder applies ObjectColliders.Trs and GameMeshInstances.UeMatrix
with the actual stage's Placement.ToUe. Never bake in a guessed placement.
"""

import argparse
import json
import math
from pathlib import Path

import numpy as np

from integrations import brush_grove as grove
from integrations import brush_survey, minami_native, stage_preview, verge_sites
from integrations import visual_native as native
from touge.acr import _require
from touge.project import sha

TEMPLATE = "touge_hakone_bamboo"
UPSTREAM = "a956e4851bda3d8bf821878a00b4a785a4122e81"
PARENT = "744e0bbc81513200878f27bc672e7d3db9a5ffc4a6fd83f9b8c57e944b4eaa82"
PINS = {
    **grove.PINS,
    "grove/grove.json": "f571d6d2fac92185c50d3d5e502cd735f2ba6b42cdb3207f9824a25c705e2d1a",
}
COUNTS = (3, 8, 264)
# Thicket indices on the left bank, inside both review cameras. The first
# three are spaced apart in the driver's view. The full set keeps source order.
PILOT = (53, 51, 47, 49, 46, 41, 39, 34)
# site/brush.mjs station + offsetCamera and stage-model.mjs camera. Local ENU.
CAMERAS = [
    {
        "timed_m": 11190,
        "offset": 0,
        "eye": [2146.47913736, -7177.02906832, 51.78968300],
        "forward": [0.293254813, -0.937602593, -0.186823427],
    },
    {
        "timed_m": 11205,
        "offset": -12,
        "eye": [2161.03186850, -7188.17070941, 50.34227465],
        "forward": [0.293101106, -0.930978872, -0.217646688],
    },
]


def pose(row):
    """Match site/bamboo-grove.mjs. The initial 2 cm sink is already in z."""
    x, y, z, radius, height, kind, seed, zone, e, n = row
    scale = min(radius / 1.44, height / 1.72)
    sink = 0.31 * math.hypot(e, n) * scale
    _require(
        kind == 2
        and zone == "bamboo"
        and 0 <= sink <= 0.25
        and type(seed) is int
        and 0 < seed < 2**24
        and scale > 0,
        "Invalid Minami addition",
    )
    return [x, y, z - sink, seed * math.tau / 2**24, scale]


def instance(p, origin_z, envelope):
    """Root-centred asset in the builder's east, up, south template basis."""
    x, y, z, yaw, s = p
    a, b, low, radius, span = envelope[:5]
    elevation = round(origin_z + z, 6)
    _require(
        all(map(math.isfinite, p))
        and 0 < s
        and math.hypot(x - a, y - b) + 1.44 * s <= radius + 1e-9
        and low <= elevation - origin_z <= low + span - 1.72 * s,
        "Bamboo leaves registered cylinder",
    )
    return {
        "id": "bamboo_" + native.digest([TEMPLATE, x, y])[:16],
        "template": TEMPLATE,
        "kind": "basic",
        "tag": None,
        "transform": {
            "position": [x, elevation, -y],
            "rotation": minami_native._yaw(yaw),
            "scale": [s] * 3,
            "matrix": None,
        },
    }


def replacements(positions, sites, protected, count):
    """Only the 64 legacy groups have tall grass incumbents in Full."""
    remove = []
    for i, p in enumerate(positions):
        site = sites.get(tuple(p[:2]))
        if i >= count:
            _require(site is None, "Additional root already in Full")
            continue
        _require(site and site[5] == 2 and 11200 <= site[7] <= 11400, "Wrong Full root")
        key, _ = native.fit(site, True)
        name, _ = native._identity(site, key, True)
        _require(name not in protected, "Attempt to replace inherited B43 instance")
        remove.append(name)
    _require(len(set(remove)) == count, "Wrong replacement count")
    return remove


def registration(manifest):
    config = json.loads(manifest.read_bytes())
    stage = Path(config["prepared"]) / "stage.json"
    baseline = Path(config["plant_plan"])
    _require(
        config["upstream"] == UPSTREAM
        and sha(stage) == brush_survey.STAGE
        and sha(baseline) == config["plant_sha256"] == PARENT
        and all(sha(grove.BASE / k) == h for k, h in PINS.items()),
        "Changed B43 stage, plan, upstream or Minami source",
    )
    stage = json.loads(stage.read_bytes())
    ref = stage["validation"]["native_cover"]
    parent = json.loads(baseline.read_bytes())
    rows = parent["plan"]["sites"]
    ids = {native._identity(r, native.fit(r, True)[0], True)[0] for r in rows}
    objects = stage["objects"]["instances"]
    _require(
        native.digest(parent["plan"]) == parent["plan_sha256"] == ref["plan_sha256"]
        and len(ids) == ref["instances"] == 1417
        and native.digest([r for r in objects if r["id"] in ids])
        == ref["instances_sha256"],
        "Missing or altered B43 cover",
    )
    return stage, parent


def receipt(manifest, count):
    _require(type(count) is int and count in COUNTS, "Unknown bamboo pilot size")
    stage, parent = registration(manifest)

    def read(name):
        return json.loads((grove.BASE / name).read_bytes())

    doc = read("v5/full/plant-plan.json")
    full = doc["plan"]
    old = read("thicket2/instances.json")
    extra = read("grove/grove.json")
    index = grove.PREVIEW / "index.json"
    _require(
        native.digest(full)
        == doc["plan_sha256"]
        == old["stage_plan"]
        == extra["stage_plan"]
        and full["site_id"] == native.SITE_ID
        and full["frame"] == old["frame"] == extra["frame"] == parent["plan"]["frame"]
        and full["origin"]
        == old["origin"]
        == extra["origin"]
        == parent["plan"]["origin"]
        and sha(index) == extra["preview"]
        and sha(grove.MESH) == json.loads(index.read_bytes())["hashes"]["mesh.npz"],
        "Invalid Minami registration",
    )
    sites = {tuple(r[:2]): r for r in full["sites"]}
    _require(
        all(sites.get(tuple(r[:2])) == r for r in parent["plan"]["sites"]),
        "Lost B43 row",
    )
    positions = old["positions"] + [
        pose(r) for r in extra["rows"] + extra["satellites"]
    ]
    _require(
        len(positions) == len({tuple(p[:2]) for p in positions}) == 264,
        "Duplicate roots",
    )
    # The interval governs 113 centre roots. Offset shoots must fit inside
    # their parent's cylinder even when that cylinder straddles the boundary.
    with np.load(grove.MESH) as mesh:
        path, _ = stage_preview.station_path(stage, mesh)
    timed = verge_sites._station(path, np.array(positions)[:, :2])
    _require(np.all(np.abs(timed[:113] - 11300) <= 100), "Outside Minami interval")
    holds = set(map(tuple, read("v5/hold.json")))
    envelope = {
        tuple(r[:2]): r
        for r in read("v5/envelopes.json")["rows"]
        if tuple(r[:2]) not in holds and r[7] == "bamboo"
    }
    parents = list(range(113)) + extra["satellite_parents"]
    indices = list(range(264)) if count == 264 else list(PILOT[:count])
    records = [
        instance(
            positions[i], full["origin"][2], envelope[tuple(positions[parents[i]][:2])]
        )
        for i in indices
    ]
    protected = {r["id"] for r in stage["objects"]["instances"]}
    names = {r["id"] for r in records}
    _require(
        len(names) == count and names.isdisjoint(protected), "B43 identity conflict"
    )
    remove = replacements(
        [positions[i] for i in indices], sites, protected, min(count, 64)
    )
    return {
        "scheme": "minami-bamboo-v1",
        "count": count,
        "template": TEMPLATE,
        "upstream": UPSTREAM,
        "frame": full["frame"],
        "origin": full["origin"],
        "stage_sha256": brush_survey.STAGE,
        "base_plan_sha256": parent["plan_sha256"],
        "full_plan_sha256": doc["plan_sha256"],
        "sources": PINS,
        "credits": full["sources"],
        "coordinates": "Stage IR metres, east offset, absolute survey elevation, south offset. Quaternion xyzw.",
        "review_enu": {
            "horizontal_fov_deg": 81,
            "viewport": [1280, 720],
            "cameras": CAMERAS,
        },
        "source_indices": indices,
        "timed_m": [round(float(timed[i]), 3) for i in indices],
        "remove_from_b43": [],
        "remove_from_full": remove,
        "instances": records,
        "instances_sha256": native.digest(records),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--count", type=int, choices=COUNTS, default=8)
    args = parser.parse_args()
    data = receipt(args.manifest, args.count)
    with args.out.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(
            data, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
    print(args.count, sha(args.out), data["instances_sha256"])
