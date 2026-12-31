"""Collect independent roadside passes into an optional private V9 overlay.

The sector studies own the placement evidence. Check complete source identities,
the packed transform path and neighbouring roots again at the join.
"""

import json
import math
import struct
import zlib
from collections import defaultdict

import numpy as np
from scipy.spatial import cKDTree

from scripts import growth_view as gv
from scripts.sky_lab import CONTROL, LAB, manifest
from scripts.sky_review import STARTS
from touge.acr import _require

# Approving another section requires replaying that sector's evidence and
# inspecting both sides of the join. This file never consumes unlisted rows.
REGISTRY = {
    "a": ("f2f5e94b128145ad648e7bfab20cde95c464f97b710c183c269836be2da7f6f5", 721),
    "b": ("a827f6cc998885528c23c7f6dfb481a0d893496ba8120fcc059542325e9b48cc", 1363),
    "c": ("255751bfc252c006f841fc1cf004132d3ffcadb536a55a15fa1ece0db7667740", 1865),
    "d": ("8390d882204fc86e563305c4839b4b6574e8cf63446f53bfd35608b40f60e74b", 4469),
    "e": ("21f21c313ee6d745fbf9035bd647942d8e915740a5a617b68590035b53953c83", 5403),
}
MIN_DISTANCE = 0.14


def encode(name, rows, seen):
    cells = defaultdict(bytearray)
    for row in rows:
        _require(
            len(row) == 16
            and isinstance(row[0], str)
            and row[0].startswith(f"sector-{name}-")
            and row[0] not in seen,
            "Wrong sector or repeated id",
        )
        grass = row[1] in gv.MATS or (
            name == "c" and row[1] in ("touge_susuki_cover", "touge_susuki_cut")
        )
        _require(
            (grass and row[14] == "grass")
            or (row[1] in gv.HEDGES and row[14] == "shrub"),
            "Unexpected template",
        )
        data = gv.encode_patch(row)
        x, y = struct.unpack_from("<ff", data)
        seen.add(row[0])
        cells[math.floor(x / gv.CELL), math.floor(y / gv.CELL)].extend(data)
    raw = bytearray()
    index = []
    for (x, y), chunk in sorted(cells.items()):
        index.append([x, y, len(chunk) // 36])
        raw.extend(chunk)
    _require(bool(raw), "Missing proposals")
    return bytes(raw), index


def xy(data):
    _require(len(data) % 36 == 0, "Incomplete position")
    return np.ndarray((len(data) // 36, 2), "<f4", data, strides=(36, 4)).astype(float)


def prior(meta):
    for group in ("parent", "proposal", "habitat"):
        for rec in meta[group]["cells"]:
            raw = gv.checked(gv.SITE / rec["file"], rec["file"].split(".")[0])
            if rec["compressed"]:
                raw = zlib.decompress(raw)
            _require(len(raw) == rec["size"] == rec["n"] * 36, "Incomplete V9 row")
            yield xy(raw)


def spacing(positions, old):
    _require(len(positions) > 1, "Empty sector review")
    loc = cKDTree(positions)
    closest = float(loc.query(positions, k=2)[0][:, 1].min())
    previous = float(cKDTree(old).query(positions)[0].min())
    _require(
        min(closest, previous) >= MIN_DISTANCE,
        f"Coincident roots after packing {closest:.6f} / {previous:.6f}",
    )
    return {"to_existing": previous, "among_proposals": closest}


def collect(meta):
    seen = set()
    positions = []
    sections = []
    # Use the same reference path as the V9 histogram. Exclude ambiguous
    # assignments further than a metre from the owner's timed interval.
    art = json.loads(
        gv.checked(gv.control.WEB / "art-pass/index.json", gv.detail_roadside.BASE)
    )
    path = np.frombuffer(
        gv.checked(
            gv.control.WEB / "art-pass" / art["id"] / "drive.bin",
            art["drive"]["sha256"],
        ),
        "<f8",
    ).reshape(-1, 6)
    tree = cKDTree(path[:, 1:3])
    ends = dict(zip("abcdef", [*list(STARTS.values())[1:], 13596.883], strict=True))
    for key, (digest, n) in REGISTRY.items():
        source = LAB / "sectors" / key / "plants.jsonl"
        lines = gv.checked(source, digest).decode("utf-8").splitlines()
        _require(len(lines) == n, "Changed source count")
        raw, cells = encode(key, map(json.loads, lines), seen)
        points = xy(raw)
        dist, near = tree.query(points)
        t = path[near, 4]
        _require(
            dist.max() <= 45
            and t.min() >= STARTS[key.upper()] - 1
            and t.max() <= ends[key] + 1,
            f"Outside {key} registration {dist.max():.2f}, {t.min():.2f}–{t.max():.2f}",
        )
        sections.append(
            {
                "name": key,
                "sha256": digest,
                "cells": cells,
                "total": n,
                "data": gv.publish(raw, compress=True),
            }
        )
        positions.append(points)
    audit = spacing(np.concatenate(positions), np.concatenate(list(prior(meta))))
    return {
        "version": 1,
        "parent": CONTROL,
        "frame": meta["frame"],
        "sections": sections,
        "total": len(seen),
        "clearance": audit,
    }


def main():
    meta = json.loads(gv.checked(gv.SITE / "index.json", CONTROL))
    data = collect(meta)
    print(manifest("sectors", data), data["total"], data["clearance"])


if __name__ == "__main__":
    main()
