"""Rebuild the 192 existing-root distance trial from V9. Only writes a new local review."""

import hashlib
import json
import struct
import zlib

import numpy as np

from integrations import brush
from integrations import growth_hills_verify as hv
from integrations import growth_hills_views as views
from integrations import sky_stand as stand
from scripts.ground_survey import require
from touge.project import sha

P = stand.P
OUT = P / "return"
RANK = "72e2a6c388f06fb762ca7fe93fe7e9df55c8363a9dda9f43108eaa02c6c47626"
FADE = (1700, 2140)
PRIOR = (800, 1100)
COUNT = 192
REGISTER = "250b6170733c494e8aa1d6d7eaf6ee0c1daef4c38b8d98f1b617c5baaff60cbf"
data = stand.data


def sources():
    # Ranking is an observation against this particular mesh and nine registered cameras.
    # Never apply it by chainage to another terrain or another set of trees.
    rank = P / "candidates.json"
    require(sha(rank) == RANK, "Unknown silhouette selection")
    ranking = json.loads(rank.read_bytes())
    require(
        len(ranking) == 568 and len({r[0] for r in ranking}) == 568,
        "Invalid crest inventory",
    )
    layers = hv.focus.parents()
    for label in ("compact", "south", "far"):
        layers.extend(hv.route.previous(label, hv.LAYERS[label]))
    by_id = {r[0]: r for r in layers}
    result = [by_id[k] for k, _ in ranking[:COUNT]]
    require(
        all(r[14] == "tree" for r in result), "Only standing trees may change distance"
    )
    return result


def check_views(rows):
    _, ir, _, receipt, path, target = data.stage()
    xy, radius, bottom, top = hv.extra.positions(rows)
    guard = views.upper_guard(path, target, ir, data.meshes(receipt)["vista"])
    require((data.ROOT / "rays.bin").is_file(), "Registered lake proof required")
    # Include quantization of the float position and half precision envelope in all guards.
    radius += 0.03
    bottom -= 0.03
    top += 0.03
    require(views.frustum(xy, radius, bottom, top, *guard).all(), "Upper relief hit")
    rays = views.water(data.ROOT)
    hit, rays_hit = views.cylinders(rays, xy, bottom, top, radius)
    require(not hit.any() and not rays_hit.any(), "Lake ray hit")
    eyes = path[:, 1:4] + [0, 0, 1.32]
    for start in range(0, len(rows), 96):
        j = slice(start, start + 96)
        require(
            brush.summit_clear(eyes, target, xy[j], bottom[j], top[j], radius[j]).all(),
            "Summit ray hit",
        )
    return {"eyes": len(path), "replay": 93, "water": len(rays), "clearance": 0.28}


def identify(raw, rows):
    """Identify by the original metre cell, then check the precise site, height and fade."""
    require(len(raw) % 36 == 0, "Broken stride")
    found = []
    for j in range(len(raw) // 36):
        x, y, z = struct.unpack_from("<fff", raw, j * 36)
        require(np.isfinite([x, y, z]).all(), "Non-finite root position")
        e, n = np.floor(data.ORIGIN[:2] + [x, y]).astype(int)
        tag = f"hill-{e}-{abs(n)}"
        if tag not in rows:
            continue
        row = rows[tag]
        a, b = struct.unpack_from("<ee", raw, j * 36 + 26)
        model, kind = struct.unpack_from("<BB", raw, j * 36 + 30)
        require(kind == 13 * 4 + 2 and 11 <= model <= 23, "Changed tree tier")
        delta = np.array([x - row[2], y + row[4], z - row[3] + data.ORIGIN[2]])
        require(
            np.isfinite(delta).all()
            and np.linalg.norm(delta) < 0.001
            and abs(a - row[12]) < 0.01
            and abs(b - row[13]) < 0.02,
            "Changed root envelope",
        )
        found.append((tag, j))
    return found


def pack(doc, selected):
    require(
        doc["id"] == "bceeb93f22d4a11d"
        and doc["frame"] == stand.FRAME
        and tuple(doc["proposal"]["ranges"][13]) == PRIOR,
        "Unregistered plant control",
    )
    rows = {row[0]: row for row in selected}
    require(all(row[14] == "tree" for row in selected), "Non-tree selection")
    require(len(rows) == COUNT == len(selected), "Duplicate or missing tree")
    cells = {
        tuple(np.floor(np.array([r[2], -r[4]]) / 128).astype(int)) for r in selected
    }
    refs = []
    pieces = []
    seen = set()
    for record in doc["proposal"]["cells"]:
        if not record["trees"] or tuple(record["xy"]) not in cells:
            continue
        buf = stand.s.camera.trace.packet(record)
        require(len(buf) == record["n"] * 36, "Registration length drift")
        hits = identify(buf, rows)
        if not hits:
            continue
        result = []
        for tag, j in hits:
            require(tag not in seen, "Ambiguous root")
            seen.add(tag)
            pieces.append(buf[j * 36 : (j + 1) * 36])
            result.append(j)
        refs.append(
            {
                "file": record["file"],
                "xy": record["xy"],
                "n": record["n"],
                "rows": result,
            }
        )
    require(len(refs) == 13 and seen == set(rows), "Incomplete root coverage")
    return refs, b"".join(pieces)


def generate():
    control = stand.s.camera.trace.control()
    selected = sources()
    guards = check_views(selected)
    refs, raw = pack(control, selected)
    compressed = zlib.compress(raw, 9)
    packet = {
        "file": hashlib.sha256(compressed).hexdigest() + ".bin",
        "bytes": len(compressed),
        "size": len(raw),
        "compressed": True,
    }
    cfg = {
        "version": 1,
        "control": control["id"],
        "frame": control["frame"],
        "mesh": control["mesh"],
        "count": COUNT,
        "prior": list(PRIOR),
        "fade": list(FADE),
        "rank": RANK,
        "guards": guards,
        "cells": refs,
        "packet": packet,
    }
    receipt = json.dumps(cfg, separators=(",", ":"), allow_nan=False).encode()
    require(
        hashlib.sha256(receipt).hexdigest() == REGISTER, "Unregistered return manifest"
    )
    OUT.mkdir(parents=True, exist_ok=True)
    for file, blob in [
        (OUT / packet["file"], compressed),
        (OUT / "return.json", receipt),
    ]:
        if file.exists():
            require(file.read_bytes() == blob, "Return data drift")
        else:
            with file.open("xb") as h:
                h.write(blob)
    print("Return", sha(OUT / "return.json"), len(receipt), packet, guards)


if __name__ == "__main__":
    generate()
