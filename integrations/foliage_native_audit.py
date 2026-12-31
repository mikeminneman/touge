"""Read a pinned foliage trial in a fresh workspace, never in the live game.

Convert the gameplay cell and any added hedge assets back to legacy packages.
Independently measure cluster geometry and ownership in that reconstruction.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct

import numpy as np

from integrations import foliage_native as native
from integrations.foliage_native import ROOT, booth, detail, grass, pilot
from touge.acr import _require


def _legacy_report(trial, release, hedges):
    mounted = release / "view" / pilot.PAKS
    dest = trial.dest / "back"
    trial.legacy(mounted, "TougeSkylinePilot/_Generated_/" + grass.CELL, dest)
    if hedges:
        trial.legacy(mounted, "TougeBrush/Hedge/", dest)
    paths = sorted([pilot.CELL, *hedges])
    report = {}
    with booth._read(release / "dist") as (data, index):
        for path in paths:
            target = dest / path.removeprefix("../../../")
            offset, size = index.ranges[index.paths[path]]
            h = struct.unpack_from("<15I", data, offset)
            expected = hashlib.sha256(
                memoryview(data)[offset + h[1] : offset + size]
            ).hexdigest()
            actual = grass.digest(target.with_suffix(".uexp"))
            _require(
                h[5] == target.stat().st_size and expected == actual,
                f"Bad reverse conversion of {target.name}",
            )
            report[target.stem] = {
                "legacy_header_bytes": h[5],
                "legacy_export_sha256": actual,
            }
    native._json(trial.dest / "reverse.json", report)
    return report


def _rows(cell, expected):
    data = cell.read_bytes()
    length, custom, name = struct.unpack_from("<IIi", data, 44)
    count, table = struct.unpack_from("<ii", data, 56 + name + 28)
    _require(
        length == len(data) and custom == 0 and name == 93 and count == expected,
        "Unexpected reversed legacy header",
    )
    cursor = 0
    for i in range(count):
        size, offset = struct.unpack_from("<QQ", data, table + i * 96 + 28)
        _require(offset == cursor + length and size > 0, "Changed export layout")
        yield size
        cursor += size
    _require(
        cursor + 4 == cell.with_suffix(".uexp").stat().st_size, "Truncated legacy cell"
    )


def _check_node_tree(nodes, matrix, model):
    """Recompute every world-space scaled box, without the C# clustering code."""
    n = len(matrix)
    _require(
        n > 0
        and nodes
        and np.isfinite(matrix).all()
        and np.array_equal(matrix[:, :, 3], np.broadcast_to([0, 0, 0, 1], (n, 4))),
        "Non-affine placement",
    )
    basis = matrix[:, :3, :3]
    scale = np.linalg.norm(basis, axis=2)
    _require(
        np.min(scale) > 0 and np.min(np.linalg.det(basis)) > 0,
        "Mirrored or collapsed model",
    )
    origin = np.array(model["origin_m"])[[0, 2, 1]] * 100
    extent = np.array(model["extent_m"])[[0, 2, 1]] * 100
    centres = origin @ basis + matrix[:, 3, :3]
    radii = extent @ np.abs(basis)
    mins, maxs = centres - radii, centres + radii
    leaves = []
    seen = {0}
    worst = 0.0
    for idx, row in enumerate(nodes):
        begin, end = row[8:10]
        first, last = row[3], row[7]
        _require(
            idx in seen
            and 0 <= begin <= end < n
            and (idx != 0 or (begin, end) == (0, n - 1)),
            "Bad instance range or unreachable node",
        )
        if first == -1:
            _require(last == -1, "Half-specified leaf")
            leaves.append(end - begin + 1)
        else:
            _require(idx < first <= last < len(nodes), "Bad child range")
            cursor = begin
            for child in range(first, last + 1):
                _require(
                    child not in seen and nodes[child][8] == cursor,
                    "Overlapping children or gap",
                )
                seen.add(child)
                cursor = nodes[child][9] + 1
            _require(cursor == end + 1, "Incomplete cluster")
        sl = slice(begin, end + 1)
        bounds = np.r_[mins[sl].min(axis=0), maxs[sl].max(axis=0)]
        serialized = np.array(row[:3] + row[4:7])
        error = np.max(np.abs(serialized - bounds))
        _require(
            error <= 0.10
            and np.allclose(
                np.r_[scale[sl].min(axis=0), scale[sl].max(axis=0)],
                row[10:16],
                rtol=1e-6,
                atol=1e-7,
            ),
            "Bad cluster bounds or scale",
        )
        worst = max(worst, float(error))
    _require(len(seen) == len(nodes) and sum(leaves) == n, "Missing leaves")
    return leaves, worst * 10


def _decode(block, entry, model, mounted):
    n = entry["instances"]
    k = entry["clusters"]
    tail = len(block) - 64 * k
    start = tail - 20 - 128 * n
    _require(
        0 < n <= 8192
        and k > 0
        and start >= 45
        and struct.unpack_from("<2i", block, start - 8) == (128, n)
        and struct.unpack_from("<2i", block, tail - 8) == (64, k),
        "Unrecognized HISM payload",
    )
    rows = np.frombuffer(block, dtype="<f8", count=n * 16, offset=start).reshape(
        n, 4, 4
    )
    _require(
        np.array_equal(rows[:, 3, :3].astype("<f4"), mounted[:, :3]),
        "Legacy root differs from mounted root",
    )
    nodes = list(struct.iter_unpack("<3fi3fi2i6f", block[tail:]))
    return _check_node_tree(nodes, rows, model)


def _profile(folder, release, record, bounds):
    cell = folder / "back" / native.CELL
    prior = native.PARENT / "back" / native.CELL
    blocks = record["component_list"]
    sizes = list(_rows(cell, native.COUNT + len(blocks)))
    old_sizes = list(_rows(prior, native.COUNT))
    data = np.memmap(release / "mounted.bin", dtype="<f4", mode="r").reshape(-1, 10)
    profile = {}
    max_mm = 0.0
    start = 0
    with (
        cell.with_suffix(".uexp").open("rb") as updated,
        prior.with_suffix(".uexp").open("rb") as before,
    ):
        for i, length in enumerate(old_sizes):
            if i == native.OWNER:
                native._owner(before.read(length), updated.read(sizes[i]), len(blocks))
            else:
                _require(length == sizes[i], "Changed prior export size")
                while length:
                    n = min(length, 1 << 20)
                    _require(
                        before.read(n) == updated.read(n),
                        "Changed prior export contents",
                    )
                    length -= n
        for entry, size in zip(blocks, sizes[native.COUNT :], strict=True):
            (key,) = entry["templates"]
            model = bounds[key]
            n = entry["instances"]
            _require(
                size == entry["bytes"]
                and model["path"] == entry["mesh"]
                and model["instanced"],
                "Unexpected component size or mesh",
            )
            leaves, error = _decode(
                updated.read(size), entry, model, data[start : start + n]
            )
            start += n
            max_mm = max(max_mm, error)
            stats = profile.setdefault(entry["layer"], {}).setdefault(
                key,
                {
                    "roots": 0,
                    "components": 0,
                    "nodes": 0,
                    "leaves": 0,
                    "largest_leaf": 0,
                    "component_bytes": 0,
                    "cull_cm": entry["cull_cm"],
                    "tile_m": entry["metres"],
                    "triangles_by_lod": [m["triangles"] for m in model["lods"]],
                },
            )
            _require(
                stats["cull_cm"] == entry["cull_cm"]
                and stats["tile_m"] == entry["metres"],
                "Inconsistent culls or squares",
            )
            stats["roots"] += n
            stats["components"] += 1
            stats["nodes"] += entry["clusters"]
            stats["leaves"] += len(leaves)
            stats["largest_leaf"] = max(stats["largest_leaf"], max(leaves))
            stats["component_bytes"] += size
        _require(
            before.read() == updated.read()
            and start == len(data) == record["instances"],
            "Unexpected footer or placement count",
        )
    return {"profile": profile, "instances": start, "cluster_max_error_mm": max_mm}


def audit(label, pin, output):
    _require(
        re.fullmatch("[a-z0-9][a-z0-9-]{0,48}", label), "Expected private release name"
    )
    root = ROOT / label
    _require(root.resolve() == root, "Unexpected symbolic release path")
    record = detail._digest_json(root / "summary.json", pin)
    _require(
        record["parent_sha256"] == native.PIN
        and record["mesh_sha256"] == native.MESH
        and record["collision_sha256"] == booth.COLLISION
        and record["event_instances"] == 31,
        "Unapproved trial family",
    )
    prior = native._prior()
    _require(record["control"] == prior["files"], "Wrong original distribution")
    grass.pinned(root / "dist", record["files"])
    grass.pinned(root / "view" / pilot.PAKS, record["files"])
    grass.pinned(
        root,
        {"mounted.bin": record["mounted_sha256"], "job.json": record["job_sha256"]},
    )
    groups = detail._digest_json(root / "hism.json", record["hism_sha256"])
    models = native.MODELS
    additions = set()
    if "hedge_kit_sha256" in record:
        from integrations import foliage_native_hedge as hedges

        _require(
            record["hedge_kit_sha256"] == hedges.KIT
            and set(record["hedge_packages"]) == hedges.PKGS,
            "Unregistered hedge option",
        )
        models = models | hedges.MODELS
        additions = hedges.PKGS
    trial = native.Trial(native._fresh(ROOT / "audit", output))
    converted = _legacy_report(trial, root, additions)
    trial.compile()
    native._json(trial.dest / "models.json", models)
    trial.invoke(
        root / "view", "inspect", trial.dest / "models.json", trial.dest / "bounds.json"
    )
    metrics = _profile(
        trial.dest, root, groups, json.loads((trial.dest / "bounds.json").read_bytes())
    )
    _require(
        metrics["instances"] == record["added_instances"]
        and {
            k: {m: v["roots"] for m, v in values.items()}
            for k, values in metrics["profile"].items()
        }
        == record["tiers"],
        "Different layer or model totals",
    )
    return booth._record(
        trial.dest,
        {
            "trial_sha256": pin,
            "converted": converted,
            "retained_export_bodies": native.COUNT - 1,
            "game_tested": False,
            **metrics,
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("pin")
    parser.add_argument("output")
    options = parser.parse_args()
    print(json.dumps(audit(**vars(options)), indent=2))
