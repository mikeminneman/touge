"""Optional local fractional coverage on intact, registered guardrail quads."""

import argparse
import hashlib
import json
import zlib
from pathlib import Path

import numpy as np

from integrations import sky_civil_edge_source as civil
from integrations import sky_horizon as terrain
from scripts import growth_view as gv
from touge.acr import _require
from touge.project import sha

SURVEY = civil.HOME / "survey.json"
SURVEY_SHA = "e022ca152484fe63768ab063d4accba04219719e5c31cdbe2d3ce202cf740ed0"
PARENT_SHA = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
OUTPUT = Path(".work/skyline/lab/wire")
HEADER = "lab-wire.json"
SLOT = 31
STRIDE = 44


def permitted(rows, count):
    """Only registered barrier cables. Path fencing and power lines share slot 31."""
    rail = np.zeros(count, bool)
    runs = 0
    for row in rows:
        if "bands" not in row:
            continue
        bands = row["bands"]
        _require(
            "/guardrail/" in row["id"]
            and len(bands) == 4
            and len({end - start for start, end in bands}) == 1,
            "Unregistered cable group",
        )
        for first, end in bands:
            _require(
                0 <= first < end <= count
                and [SLOT, first, end] in row["parts"]
                and not rail[first:end].any(),
                "Missing or reused cable",
            )
            rail[first:end] = True
        runs += 1
    return rail, runs


def encode_quads(vertices):
    """Losslessly store original high endpoints, low Z, U and second-side normal."""
    xyz = vertices["xyz"]
    uv = vertices["uv"]
    _require(
        len(vertices.shape) == 2
        and vertices.shape[1] == 8
        and np.isfinite(xyz).all()
        and np.isfinite(uv).all()
        and np.array_equal(xyz[:, :4], xyz[:, 4:])
        and np.array_equal(uv[:, :4], uv[:, 4:])
        and np.all(vertices["slot"] == SLOT)
        and np.all(vertices["bgra"] == 255),
        "Changed cable vertex",
    )
    _require(
        np.array_equal(xyz[:, :2, :2], xyz[:, 3:1:-1, :2])
        and np.array_equal(uv[:, :2, 0], uv[:, 3:1:-1, 0])
        and (uv[:, :4, 1] == [0, 0, 1, 1]).all(),
        "Cable is not a vertical strip",
    )
    n = vertices["normal"].astype(int)
    width = xyz[:, :2, 2] - xyz[:, 3:1:-1, 2]
    _require(
        (n[:, 4:] == n[:, 4:5]).all()
        and (n[:, :4] == -n[:, 4:]).all()
        and np.all((width >= 0.0259) & (width <= 0.0261)),
        "Changed normal or cable width",
    )
    payload = np.empty((len(vertices), STRIDE), dtype="u1")
    payload[:, :40].view("<f4")[:] = np.c_[
        xyz[:, 0], xyz[:, 3, 2], xyz[:, 1], xyz[:, 2, 2], uv[:, :2, 0]
    ]
    payload[:, 40:43] = n[:, 4].astype("i1").view("u1")
    payload[:, 43] = SLOT
    return payload.tobytes()


def ranges(quad_ids):
    """Return cell-local first corner and number of consecutive complete quads."""
    ids = np.flatnonzero(quad_ids >= 0)
    if not len(ids):
        return []
    groups = np.split(ids, np.flatnonzero(np.diff(ids) != 4) + 1)
    return [[int(g[0]) * 3, len(g)] for g in groups]


def build():
    site = gv.SITE
    _require(
        sha(SURVEY) == SURVEY_SHA
        and sha(site / "index.json") == PARENT_SHA
        and sha(civil.MESH) == gv.MESH,
        "Changed wire control",
    )
    register = json.loads(SURVEY.read_bytes())
    control = json.loads((site / "index.json").read_bytes())
    _require(
        register["mesh"] == control["mesh"] == gv.MESH
        and register["control"] == control["id"] == "bceeb93f22d4a11d"
        and register["control_sha256"] == PARENT_SHA
        and register["frame"] == control["frame"],
        "Unmatched preview",
    )
    vertices, faces = civil.section(SLOT)
    quads = vertices.reshape(-1, 8)
    _require(
        np.array_equal(
            faces.reshape(-1, 4, 3),
            civil.QUAD + 8 * np.arange(len(quads))[:, None, None],
        ),
        "Changed guardrail winding",
    )
    allowed, runs = permitted(register["runs"], len(quads))
    xy = np.floor(vertices["xyz"][faces, :2].mean(axis=1) / control["cell"]).astype(int)
    cells = xy.reshape(-1, 4, 2)
    split = np.any(cells != cells[:, :1], axis=(1, 2))
    eligible = allowed & ~split
    _require(
        len(quads) == 24918
        and runs == 232
        and eligible.sum() == 23976
        and allowed.sum() == 24004,
        "Changed guardrail partition",
    )
    by_tile = {}
    source = []
    for (i, j), verts, local in gv.split(vertices, faces):
        tile_id = f"{i}_{j}"
        by_tile[tile_id] = verts.tobytes() + local.tobytes()
    records = []
    seen = np.zeros(len(quads), bool)
    for tile in control["terrain"]:
        key = tile["id"]
        if not any(group[0] == SLOT for group in tile["parts"]):
            continue
        raw = terrain.trace.packet(tile)
        parts = [
            bytes(data)
            for part, _, _, data in terrain.parts(tile, raw)
            if part[0] == SLOT
        ]
        _require(parts == [by_tile.pop(key)], "Tile differs from original strip")
        ix = np.flatnonzero((xy == list(map(int, key.split("_")))).all(axis=1))
        first = (ix % 4 == 0) & eligible[ix // 4]
        ids = ix[first] // 4
        offsets = np.flatnonzero(first)
        _require(
            np.array_equal(
                ix[offsets[:, None] + np.arange(4)], 4 * ids[:, None] + np.arange(4)
            )
            and not seen[ids].any(),
            "Partial or duplicate guardrail",
        )
        seen[ids] = True
        if not ids.size:
            continue
        packet_ranges = ranges(np.where(first, ix // 4, -1))
        records.append(
            {
                "id": key,
                "file": tile["file"],
                "count": 3 * len(ix),
                "ranges": packet_ranges,
            }
        )
        source.append(encode_quads(quads[ids]))
    _require(not by_tile and np.array_equal(seen, eligible), "Missing cable faces")
    blob = b"".join(source)
    _require(len(blob) == 23976 * STRIDE, "Wrong cable payload")
    compressed = zlib.compress(blob, 6)
    file = hashlib.sha256(compressed).hexdigest() + ".bin"
    manifest = {
        "version": 1,
        "id": control["id"],
        "frame": control["frame"],
        "mesh": gv.MESH,
        "survey": SURVEY_SHA,
        "control": PARENT_SHA,
        "slot": SLOT,
        "stride": STRIDE,
        "runs": runs,
        "split": int((split & allowed).sum()),
        "excluded": int((~allowed).sum()),
        "count": int(eligible.sum()),
        "cells": records,
        "packet": {
            "file": file,
            "size": len(blob),
            "bytes": len(compressed),
            "compressed": True,
        },
    }
    return gv.encode(manifest), compressed


def write(folder):
    manifest, packet = build()
    name = json.loads(manifest)["packet"]["file"]
    folder.mkdir(parents=True, exist_ok=True)
    for key, data in [(name, packet), (HEADER, manifest)]:
        dest = folder / key
        if dest.exists():
            _require(
                dest.read_bytes() == data, "Refusing to replace a different wire study"
            )
        else:
            with dest.open("xb") as fp:
                fp.write(data)
    print(name, len(packet), hashlib.sha256(manifest).hexdigest(), len(manifest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish-local", action="store_true")
    args = parser.parse_args()
    write(gv.SITE if args.publish_local else OUTPUT)
