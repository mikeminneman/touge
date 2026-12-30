"""Generate the local full-route A/B viewer, never a game package."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from integrations import art_review as ar
from integrations import valley_trial
from scripts.ground_survey import require
from touge import bank_detail, ground_finish
from touge.project import sha

OUTPUT = ar.WEB / "art-pass"
TILES = [
    ("soil", "floor", 128),
    ("forest", "floor", 512),
    ("straw", "straw", 512),
    ("rock", "stone", 256),
]
CELL = 96


def tiles(output):
    """Preview the actual decoded base mip, and report complete mip chain bytes."""
    encode = valley_trial._encoder()
    info = {}
    for key, kind, n in TILES:
        pixels = bank_detail.grain(kind, n)
        dds = output / (key + ".dds")
        encode(dds, pixels)
        raw = dds.read_bytes()
        require(raw[:4] == b"DDS " and raw[84:88] == b"DXT1", "Wrong tile format")
        with Image.open(dds) as source:
            require(source.size == (n, n), "Unexpected BC1 size")
            sample = source.convert("RGB")
        error = np.abs(np.asarray(sample, dtype=float) - pixels)
        png = output / (key + ".png")
        sample.save(png)
        info[key] = {
            "name": png.name,
            "sha256": sha(png),
            "pixels": n,
            "bytes": png.stat().st_size,
            "bc1": len(raw),
            "hash": sha(dds),
            "mean_abs_rgb": round(float(error.mean()), 3),
        }
    return info


def cells(xyz, faces):
    """Sort triangle indices only. Cull with conservative bounds of every corner."""
    centre = xyz[faces, :2].mean(1)
    xy = np.floor(centre / CELL).astype(int)
    keys = xy[:, 0] * int(np.ptp(xy[:, 1]) + 1) + xy[:, 1]
    ids = np.argsort(keys, kind="stable")
    start = np.r_[0, 1 + np.flatnonzero(np.diff(keys[ids]))]
    ordered = faces[ids].astype("<u4")
    corners = xyz[ordered]
    lo = np.minimum.reduceat(corners.min(1), start, axis=0)
    hi = np.maximum.reduceat(corners.max(1), start, axis=0)
    counts = np.diff(np.r_[start, len(faces)])
    spans = [
        [int(offset) * 3, int(n) * 3, *a.tolist(), *b.tolist()]
        for offset, n, a, b in zip(
            start, counts, np.floor(lo - 0.01), np.ceil(hi + 0.01), strict=True
        )
    ]
    return ordered, spans


def terrain(root, meshes, masks):
    """Positions in local ENU. Normals and appearance are separate from positions."""
    spec = []
    for name, (v, f) in meshes.items():
        if name in masks:
            weights, n = masks[name]
        else:
            weights = np.zeros((len(v), 4), dtype="u1")
            n = ground_finish.normals(v, f)
        require(n.shape == v.shape and np.isfinite(n).all(), "Invalid terrain normals")
        faces, chunks = cells(v, f)
        packed = np.zeros(
            len(v), dtype=[("xyz", "<f4", 3), ("normal", "i1", 4), ("mix", "u1", 4)]
        )
        packed["xyz"] = v
        packed["normal"][:, :3] = np.rint(n * 127).clip(-127, 127)
        packed["mix"] = weights
        dest = root / f"{name}.bin"
        with dest.open("wb") as stream:
            packed.tofile(stream)
            faces.tofile(stream)
        spec.append(
            {
                "key": name,
                "file": dest.name,
                "sha256": sha(dest),
                "chunks": chunks,
                "vertices": len(v),
                "faces": len(f),
                "bytes": dest.stat().st_size,
                "max_rounding_mm": round(
                    float(np.linalg.norm(packed["xyz"] - v, axis=1).max() * 1000), 6
                ),
            }
        )
    return spec


def context(scene):
    """Use display-only objects, not host assets. Fixed across every mode."""
    keys = {"vista", "water", "wall", "rail", "post", "fixture", "plaza"}
    layers = [
        m
        for m in scene["meshes"]
        if m["kind"] in keys
        or m["name"] in {"touge_island_setback", "touge_approach_paint"}
    ]
    for m in layers:
        require(sha(ar.B43 / m["file"]) == m["sha256"], "Context mesh changed")
        if "texture" in m:
            require(
                sha(ar.B43 / m["texture"]) == m["texture_sha256"],
                "Context texture changed",
            )
    water = ar.WEB / "lake-finish/deep.png"
    require(
        sha(water)
        == "a70b467e2fd14350288d2fec80178d9124f89c2e0d6c559e908c78b19d878b42",
        "Expected Deep Blue comparison",
    )
    return layers


def field(scene, output):
    """One stand-in at every registered root using the conservative LOD envelope."""
    field = ar.event_ground._sward()
    require(
        field.shape == (21782, 5) and np.isfinite(field).all(),
        "Unexpected grass population",
    )
    field[:, 2] -= scene["origin"][2]
    field[:, 3:] = np.maximum(0.04, field[:, 3:] - 0.015)
    # Root positions must agree with the complete field independently of grouping.
    records = ar.survey.read(ar.FIELD)["instances"]
    placed = np.array([r["transform"]["position"] for r in records])[:, [0, 2, 1]] * [
        1,
        -1,
        1,
    ]
    placed[:, 2] -= scene["origin"][2]

    def ordered(a):
        return a[np.lexsort(a.T)]

    require(
        np.array_equal(ordered(field[:, :3]), ordered(placed)),
        "Changed sward positions",
    )
    file = output / "sward.bin"
    field.astype("<f4").tofile(file)
    return {
        "file": file.name,
        "bytes": file.stat().st_size,
        "sha256": sha(file),
        "count": len(field),
    }


def ready(output):
    rules, scene, drive, report, meshes, masks, summary = ar.registered()
    layers = context(scene)
    info = {
        "version": 1,
        "project": report["project"],
        "frame": report["frame"],
        "release": rules["release"],
        "summary": summary,
        "windows": report["windows"],
        "views": rules["view"],
        "hold": rules["hold"],
        "reserve": rules["reserve"],
        "mowing": rules["mowing"],
        "reference": report["reference"],
        "survey_cells": report["observed"],
        "archive": rules["pin"]["archive"],
        "registration": rules["pin"]["mesh"],
        "context": layers,
        "sward": field(scene, output),
    }
    info["terrain"] = terrain(output, meshes, masks)
    print("Ground verified", summary["hashes"], flush=True)
    info["tiles"] = tiles(output)
    path = output / "drive.bin"
    drive.astype("<f8").tofile(path)
    info["drive"] = {
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": sha(path),
        "count": len(drive),
    }
    info["credit"] = (
        "Virtual Shizuoka FY2019 LP and Ortho, Shizuoka Prefecture via AIGID, CC BY 4.0. Guide © OpenStreetMap contributors. Ground processing and procedural finishes by Touge."
    )
    info["id"] = hashlib.sha256(json.dumps(info, sort_keys=True).encode()).hexdigest()[
        :16
    ]
    (output / "index.json").write_text(
        json.dumps(info, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return info


def build():
    OUTPUT.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=OUTPUT) as temp:
        src = Path(temp)
        index = ready(src)
        # Emit a complete version before changing the small entry point.
        dest = OUTPUT / index["id"]
        dest.mkdir(exist_ok=True)
        for file in src.iterdir():
            path = dest / file.name
            if path.exists():
                require(sha(file) == sha(path), "A frozen review file differs")
            else:
                os.replace(file, path)
        staging = src / "active.json"
        staging.write_bytes((dest / "index.json").read_bytes())
        os.replace(staging, OUTPUT / "index.json")
    print(index["id"], "Web cache bytes", sum(f.stat().st_size for f in dest.iterdir()))


if __name__ == "__main__":
    build()
