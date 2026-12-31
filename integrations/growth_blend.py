"""Reconcile independent preview layers, preserving historical controls.

The canonical ticket only lists placements with full summit, water and civil
clearance. A separately reviewed skyline comparison is never concatenated.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_habitat as habitat
from integrations import growth_mix as mix
from integrations.growth_sites import require
from integrations.growth_surface import HOME
from touge.project import sha

SOURCES = {
    "companions": (
        "growth-groves/groves-companions.jsonl",
        "d780409b586ce5026504a6a5846af0a5fb067887bdc99dcc407462dc5b3bd9c6",
    ),
    "compact": (
        "growth-hills/compact/balanced.jsonl",
        "3ef8f8b1a4ef8be1a83cf3c99b60e114ea5f6af52c1a94bcffa243353d93c61b",
    ),
    "far": (
        "growth-hills/far/balanced.jsonl",
        "125286df8e702c9a4fd01a13985582f04aa454e8286a130392e47c17436fb63f",
    ),
    "south": (
        "growth-hills/south/balanced.jsonl",
        "c14922142935c4859daeabea94bc48810996c9e0248c8f9904d09b82e1202ec3",
    ),
    "reinforce": (
        "growth/habitat/reinforce.jsonl",
        "8dc03dc63e4fd3924ebd8889dd80e103af625ba3d38565a41e395b7d6296c719",
    ),
    "turf": (
        "growth-limits/selective/turf.jsonl",
        "0d6265c693b4c78cbccc83f14ec62d92dd31af7aae4e501d78c964ef0f12f294",
    ),
    "verge": (
        "growth/verge/verge.jsonl",
        "3cb1354e6cf85c708f0cbd56ece7619383280931ed530366e68c067b1ab8c30f",
    ),
    "mown": (
        "growth/verge/mown.jsonl",
        "73fbefe03dd2d1c5432aadb3da66ead16fd36bf5ae80145e9b4b4d02ff0bfead",
    ),
}


def source(key):
    name, pin = SOURCES[key]
    path = HOME.parent / name
    require(sha(path) == pin, f"Changed {key} layer")
    return path


def registered(path, pin):
    require(sha(path) == pin, "Incorrect parent ticket")
    doc = json.loads(path.read_bytes())
    names = set()
    for layer in doc["layers"]:
        key = layer["name"]
        require(
            key not in names and sha(Path(layer["file"])) == layer["sha256"],
            "Duplicate or altered growth source",
        )
        names.add(key)
    return doc


def fit(trees, xy, key):
    distance = trees.query(xy)[0]
    gap = 0.54 if key in ("reinforce", "banks") else 0.45
    return distance > gap


def assemble(output):
    require(
        output.resolve().is_relative_to(HOME.resolve()), "Use a private study folder"
    )
    doc = registered(HOME / "v4/ticket.json", habitat.V4)
    output.mkdir(parents=True, exist_ok=False)
    active = {x["name"]: x for x in doc["layers"]}
    require(not (set(SOURCES) - {"mown"}).intersection(active), "Repeated addition")
    new = {key: source(key) for key in SOURCES}
    trees = cKDTree(mix.positions(new["companions"]))
    for key in (
        "compact",
        "far",
        "south",
        "companions",
        "reinforce",
        "turf",
        "verge",
        "mown",
    ):
        like = (
            "hills0"
            if key in ("compact", "south", "far")
            else "groves"
            if key == "companions"
            else "banks"
            if key == "reinforce"
            else "mown"
        )
        active[key] = mix.layer(key, new[key], active[like]["cull_m"])
    drops = {}
    kept = {}
    for key, layer in list(active.items()):
        path = Path(layer["file"])
        xy = mix.positions(path)
        ok = np.ones(len(xy), bool)
        if key in (
            "near",
            "middle",
            "mown",
            "lip",
            "skirt",
            "under",
            "carpet",
            "verge",
            "banks",
            "reinforce",
        ):
            ok = fit(trees, xy, key)
        if key == "reinforce":
            ok &= cKDTree(mix.positions(new["verge"])).query(xy)[0] > 0.155
        if key == "turf":
            require(
                cKDTree(mix.positions(new["verge"])).query(xy)[0].min() > 0.14,
                "A new verge pivot conflicts with the lawn",
            )
        kept[key] = int(ok.sum())
        if not ok.all():
            require(kept[key] > 0, "Lost a whole layer")
            drops[key] = len(xy) - kept[key]
            dest = output / f"{key}.jsonl"
            require(mix.subset(path, dest, ok) == kept[key], "Incorrect filtered count")
            active[key] = mix.layer(key, dest, layer["cull_m"])
    require(
        all(
            drops[key] == n
            for key, n in {"middle": 5545, "skirt": 62, "carpet": 1933}.items()
        ),
        "Unrecognized tree conflicts",
    )
    for key in SOURCES:
        source(key)
    doc["layers"] = list(active.values())
    path = output / "ticket.json"
    mix.put(path, doc)
    registered(path, sha(path))
    record = {
        "reference": habitat.V4,
        "parent_layers": SOURCES,
        "filtered": drops,
        "layers": kept,
        "total": sum(kept.values()),
        "ticket_sha256": sha(path),
        "start_warnings": 748,
        "companion_review": 212,
    }
    mix.put(output / "blend.json", record)
    print(kept, sum(kept.values()), drops, sha(path), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HOME / "v5")
    assemble(**vars(parser.parse_args()))
