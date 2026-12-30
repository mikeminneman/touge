"""Original Japanese plants. Write portable glTF models and a private placement trial."""

import argparse
import json
import struct
from pathlib import Path

import numpy as np

from integrations import (
    brush_conifers,
    brush_grasses,
    brush_shrubs,
    brush_surface,
    minami_plan,
    visual_native,
)
from touge.acr import _require
from touge.project import sha

PLANTS = {
    "bamboo": (brush_grasses, "Hakone bamboo", "ハコネダケ"),
    "susuki": (brush_grasses, "Japanese silvergrass", "ススキ"),
    "skimmia": (brush_shrubs, "Creeping skimmia", "ツルシキミ"),
    "holly": (brush_shrubs, "Japanese holly", "イヌツゲ"),
    "sugi": (brush_conifers, "Japanese cedar", "スギ"),
    "hinoki": (brush_conifers, "Hinoki cypress", "ヒノキ"),
}


def dump(path, value):
    with path.open("x", encoding="utf8", newline="\n") as out:
        json.dump(
            value, out, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )


def glb(species, xyz, rgb, triangles):
    """Single double-sided opaque material. Linear vertex colour and glTF Y-up."""
    points = (xyz[:, [0, 2, 1]] * [1, 1, -1]).astype("<f4")
    _require(
        np.isfinite(points).all()
        and rgb.shape == points.shape
        and np.isfinite(rgb).all()
        and (rgb >= 0).all()
        and (rgb <= 1).all()
        and triangles.dtype.kind in "ui"
        and triangles.min() >= 0
        and triangles.max() < len(points) < 65536,
        "Invalid botanical mesh",
    )
    a, b, c = points[triangles].transpose(1, 0, 2)
    _require(np.any(np.cross(b - a, c - a), axis=1).all(), "Collapsed plant face")
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    colours = np.rint(np.column_stack([linear, np.ones(len(points))]) * 65535).astype(
        "<u2"
    )
    binary = points.tobytes() + colours.tobytes() + triangles.astype("<u2").tobytes()
    n = len(points)
    doc = {
        "asset": {"version": "2.0", "generator": "Touge original vegetation"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": species}],
        "materials": [
            {
                "name": species,
                "doubleSided": True,
                "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.91},
            }
        ],
        "meshes": [
            {
                "name": species,
                "primitives": [
                    {
                        "attributes": {"POSITION": 0, "COLOR_0": 1},
                        "indices": 2,
                        "material": 0,
                    }
                ],
            }
        ],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 12 * n, "target": 34962},
            {"buffer": 0, "byteOffset": 12 * n, "byteLength": 8 * n, "target": 34962},
            {
                "buffer": 0,
                "byteOffset": 20 * n,
                "byteLength": 6 * len(triangles),
                "target": 34963,
            },
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": n,
                "type": "VEC3",
                "min": points.min(0).tolist(),
                "max": points.max(0).tolist(),
            },
            {
                "bufferView": 1,
                "componentType": 5123,
                "count": n,
                "type": "VEC4",
                "normalized": True,
            },
            {
                "bufferView": 2,
                "componentType": 5123,
                "count": 3 * len(triangles),
                "type": "SCALAR",
            },
        ],
    }
    info = json.dumps(doc, allow_nan=False, separators=(",", ":")).encode()
    info += b" " * (-len(info) % 4)
    binary += b"\0" * (-len(binary) % 4)
    return (
        struct.pack(
            "<4sIIII", b"glTF", 2, 28 + len(info) + len(binary), len(info), 0x4E4F534A
        )
        + info
        + struct.pack("<I4s", len(binary), b"BIN\0")
        + binary
    )


def library(folder):
    folder.mkdir(parents=True)
    manifest = {}
    for key, (artist, title, local) in PLANTS.items():
        files = []
        for variant in (0, 1):
            for lod in (0, 1):
                pts, col, faces = artist.build(key, variant, lod)
                file = folder / f"{key}-{variant}-{lod}.glb"
                file.write_bytes(glb(key, pts, col, faces))
                files.append(
                    {
                        "file": file.name,
                        "vertices": len(pts),
                        "triangles": len(faces),
                        "height": float(pts[:, 2].max()),
                        "radius": float(np.linalg.norm(pts[:, :2], axis=1).max()),
                        "sha256": sha(file),
                    }
                )
        manifest[key] = {"title": title, "local": local, "files": files}
    dump(folder / "plants.json", manifest)
    return manifest


def poses(plan, rows, geometry, count=64):
    """Replace eligible tall-grass positions, never stack with their incumbent."""
    sites = {tuple(s[:2]): s for s in plan["sites"]}
    radius = max(np.linalg.norm(p[:, :2], axis=1).max() for p in geometry)
    height = max(p[:, 2].max() for p in geometry)
    eligible = []
    for row in rows:
        x, y, z, _, h, kind, seed, zone, e, n = row
        if zone != "bamboo" or kind != 2 or np.hypot(e, n) > 0.36:
            continue
        s = sites[(x, y)]
        if abs(s[7] - 11300) > 100:
            continue
        _require(
            s[5:7] == [kind, seed] and abs(z + visual_native.SINK - s[2]) < 1e-5,
            "Mismatched Minami root",
        )
        factor = 0.98 * min(s[3] / radius, min(h, s[4]) / height)
        # Seat the sloping base of the culm cluster. Stay above the lower bound
        # of the very same padded visibility cylinder used for both lake and Fuji.
        sink = 0.32 * np.hypot(e, n) * factor
        yaw = seed * 2 * np.pi / 2**24
        _require(
            0 <= sink < 0.25
            and factor > 0
            and factor * radius < s[3]
            and factor * height < s[4],
            "Bamboo leaves approved envelope",
        )
        eligible.append((abs(s[7] - 11300), [x, y, z - sink, yaw, factor]))
    poses = [p for _, p in sorted(eligible)[:count]]
    _require(
        len({tuple(p[:2]) for p in poses}) == count,
        "Insufficient distinct bamboo roots",
    )
    return poses


def transform(pts, pose):
    x, y, z, yaw, scale = pose
    a, b = np.cos(yaw), np.sin(yaw)
    return (pts @ np.array([[a, b, 0], [-b, a, 0], [0, 0, 1]])) * scale + [x, y, z]


def pilot(full, output):
    doc = json.loads((full / "plant-plan.json").read_bytes())
    plan = doc["plan"]
    brush = full / "brush.json"
    _require(
        visual_native.digest(plan) == doc["plan_sha256"]
        and minami_plan.parent_size(doc["plan_sha256"]) == 16342
        and sha(brush)
        == "8e7d1c81de99703b02b578d63cc2c82ac7cf3ce6feeaee47e64b490aebe42af3",
        "The instance trial requires the registered full layout",
    )
    p, c, f = brush_grasses.build("bamboo", 0, 0)
    q, d, g = brush_grasses.build("bamboo", 0, 1)
    positions = poses(plan, json.loads(brush.read_bytes())["rows"], [p, q])
    union = np.vstack((p, q))
    output.mkdir(parents=True)
    for i, geometry in enumerate(((p, c, f), (q, d, g))):
        (output / f"bamboo-0-{i}.glb").write_bytes(glb("bamboo", *geometry))
    report = {
        "mesh": "bamboo-0-0.glb",
        "mesh_sha256": sha(output / "bamboo-0-0.glb"),
        "reduced": "bamboo-0-1.glb",
        "reduced_sha256": sha(output / "bamboo-0-1.glb"),
        "stage_plan": doc["plan_sha256"],
        "origin": plan["origin"],
        "frame": plan["frame"],
        "coordinates": "local ENU m, yaw rad CCW from East, scale",
        "positions": positions,
        "vertices": len(p),
        "triangles": len(f),
        "collision": False,
        "mode": "replacement study only",
        "bounds": np.r_[union.min(0), union.max(0)].tolist(),
    }
    dump(output / "instances.json", report)
    # Cost comparison for a separate, very small opaque surface. Never installed.
    sample = positions[: brush_surface.MAX_TRIANGLES // (2 * len(g))]
    pts = np.vstack([transform(q, s) for s in sample]) + [0, 0, plan["origin"][2]]
    faces = np.vstack([g + i * len(q) for i in range(len(sample))])
    fallback = brush_surface.export(output, pts, np.tile(d, (len(sample), 1)), faces)
    fallback.update(positions=sample, parent=sha(output / "instances.json"))
    dump(output / "surface.json", fallback)
    print(
        len(positions), "instances, merged sample", len(sample), fallback["triangles"]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--full", type=Path)
    args = parser.parse_args()
    if args.full:
        pilot(args.full, args.output)
    else:
        library(args.output)
