"""Read-only readiness audit of registered Skyline preview selections.

Offline. No game access, graphics context, stage generation or package handling.
Run from the checkout with python -m integrations.sky_readiness.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import shutil
import struct
import subprocess
import zlib
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import foliage_native, foliage_native_hedge
from integrations import foliage_native_mat as mat
from scripts import growth_preview as preview
from scripts import growth_view as view
from scripts import sky_climate
from touge.acr import _require
from touge.project import sha

D = view.WORK
OUT = D / "lab/readiness"
TRIAL = "921ba752cfa06e9c6e3748165a353e0faa5abfbb72f00ff3a363b26eea1a582b"
CHECK = Path(".work/acr/checks/ab98becbf6994db8ae8c4964e4ff42e7")
SPEC = "f4dc2a462b5bbe27052c1f6ce1a544e00f039a8c4d1662833bc65c79a9be7ace"
WEATHER = "f3974d55eaedc42c09c8109d8e6ec821224938f6a67ed77e7981e1caf5f0a0b5"
FORECAST = [
    "a54ac7b647355688749b7860b35f67018ae1bd5de02c05e455b5fc50d9acb343",
    "4c81bd32ae988da7f3ac5b557d615b91d58d9d8d8bd585ebfce9af9f72636502",
]
MOTION = {
    "tour-route": "7720d298d18f4a8668d384f43f899f74569e3d26fc4d0dc2c47b5465294cc8d1",
    "storm-route": "8eae7584fd949066b28c7ec46dbdf29f4a9721a536b258dfb0266265d9382214",
}
EVIDENCE = (
    "same_v3_layer",
    "model_only",
    "unused_mat_cull",
    "preview_mat",
    "unverified",
)
WITNESSES = (
    (450, -31, -7, 94),
    (450, 31, -7, 94),
    (470, -31, -7, 94),
    (3068.5, 0, -4, 81),
    (4000, 31, -7, 94),
    (4400, 31, -7, 94),
    (4800, 0, -4, 81),
    (5700, -16, -6, 81),
    (8340, 0, -3, 81),
    (11250, -39, -10, 81),
    (11742, 0, -4, 81),
    (13540, 0, -4, 81),
)


def _read(path, pin):
    return json.loads(view.checked(path, pin))


def _packet(info):
    data = preview.packet(view.SITE, info)
    return zlib.decompress(data) if info["compressed"] else data


def _check_kit(group, folder, digest, names):
    """Verify which geometry and alpha maps the preview counts refer to."""
    _require(group["sha256"] == digest, "Unknown preview kit")
    pins = _read(folder / "hashes.json", digest)
    lods = json.loads(_packet(group["lod"]))
    for name, levels in zip(names, lods, strict=True):
        _require(len(levels) == 3, "Missing detail levels")
        for i, level in enumerate(levels):
            key = f"{name}/grass-{i}.json"
            _require(level == _read(folder / key, pins[key]), "Model order changed")
    for key in ("color", "spec", "normal"):
        _require(
            sha256(_packet(group["maps"][key])).hexdigest() == pins[key + ".dds"],
            "Changed kit map",
        )


def _history():
    """Follow digest-pinned summaries only. Never follow a package or install path."""
    trial = _read(D / "foliage-native/grass03/summary.json", TRIAL)
    parent = _read(view.RELEASE, view.RECEIPT)
    rally = _read(D / "event-native/rally/summary.json", parent["parent_sha256"])
    scene = _read(D / "sward-toll/scenery/summary.json", rally["prior_summary_sha256"])
    approved = _read(CHECK / "scenery-approved.json", scene["buildings_ticket_sha256"])
    _require(approved["files"] == scene["toll"], "Wrong scenery registration")
    for before, after in ((scene, rally), (rally, parent), (parent, trial)):
        registry = [k for k in before["files"] if "_registry_" in k]
        _require(
            before["files"] == after["control"]
            and before["collision_sha256"] == after["collision_sha256"]
            and len(registry) == 3
            and all(before["files"][k] == after["files"][k] for k in registry),
            "Changed parent, registry or collision",
        )
    _require(
        trial["parent_sha256"] == view.RECEIPT
        and trial["mesh_sha256"] == parent["mesh_sha256"] == view.MESH
        and trial["events_sha256"] == parent["events_sha256"] == rally["events_sha256"]
        and trial["old_instances"] == scene["control_instances"] + scene["total_grass"]
        and trial["added_instances"]
        == sum(sum(t.values()) for t in trial["tiers"].values())
        and not trial["game_tested"],
        "Unrecognized trial evidence",
    )
    return parent, trial


def _weather_templates(spec):
    observed = sky_climate.inspect(spec)
    _require(
        observed["explicit_region"] is None
        and observed["track_template"] == "WalesS4HafrenSouth"
        and observed["variant_templates"] == ["WelesS4HafrenSouthFullForward"],
        "Weather inference needs review",
    )
    return observed


def _climate():
    source = Path(".work/acr/ACRMapGenerator")
    spec = _read(CHECK / "spec/tougeskylinepilot.json", SPEC)
    view.checked(source / "builder/tools/acr-additive/Weather.cs", WEATHER)
    estimate = sky_climate.forecast(source / "src/acr_map_generator", "JP")
    _require(estimate["source_pins"] == FORECAST, "Changed weather metadata")
    return {
        **_weather_templates(spec),
        "spec_sha256": SPEC,
        "visual_style": spec["VisualStyle"],
        "climate_code_sha256": WEATHER,
        "separate_python_estimate": estimate,
        "inferred_template_weather": "Wales",
        "inference_basis": "Archived spec has no Weather override. Track and variant use Wales templates.",
        "runtime_region": None,
        "runtime_weather": None,
    }


def _timings(name, pin, meta):
    report = _read(D / "lab/motion" / name / "report.json", pin)
    reg = report["registration"]
    _require(
        not report["faults"]
        and all(reg[k] == meta[k] for k in ("id", "mesh", "ticket"))
        and all(not x["failed"] for x in report["verification"].values()),
        "Mismatched motion evidence",
    )
    frames = [
        frame for clip in report["captures"] for frame in clip["trial"]["results"]
    ]
    _require(
        all(not (frame["glError"] or frame["pending"]) for frame in frames),
        "Unsettled browser telemetry",
    )
    peak = max(frames, key=lambda frame: frame["triangles"])
    return {
        "sha256": pin,
        "browser": report["version"],
        "registration": reg,
        "clips": len(report["captures"]),
        "frames": len(frames),
        "query": report["trial"]["query"],
        "timers_ms": report["summary"]["trial"],
        "verification": report["verification"],
        "heaviest_frame": {k: peak[k] for k in ("m", "triangles", "calls", "w", "h")},
    }


def classify(layer, counts, earlier, tiers):
    """Conservative, disjoint evidence classes. Membership alone gives no approval."""
    if layer in earlier:
        _require(
            counts == tiers[layer["name"]], "Same source has different model counts"
        )
        return "same_v3_layer"
    models = set(counts)
    if models and models <= set(view.MATS):
        return "preview_mat"
    if not models or not models <= set().union(*tiers.values()):
        return "unverified"
    if "mat" in layer.get("cull_m", {}):
        return "unused_mat_cull"
    return "model_only"


class Replay:
    """Replay the packet order without retaining a second copy of the private field."""

    def __init__(self):
        self.digest = defaultdict(sha256)
        self.labels = defaultdict(bytearray)

    def add(self, item, fade, source):
        _require(0 <= fade < 64, "Invalid fade")
        raw = bytearray(view.encode_patch(item))
        raw[31] |= fade << 2
        x, y = struct.unpack_from("<2f", raw)
        key = (math.floor(x / view.CELL), math.floor(y / view.CELL), item[-2] == "tree")
        self.digest[key].update(raw)
        self.labels[key].append(source)

    def check(self, key, data):
        _require(
            key in self.digest
            and self.digest.pop(key).digest() == sha256(data).digest(),
            "Viewer row order, culling or placement changed",
        )
        return np.frombuffer(self.labels.pop(key), np.uint8)


def _check_culls(layer, field, counts, status):
    """Compare metadata only, in memory. No replacement ticket is emitted."""
    if status in ("preview_mat", "unverified"):
        return
    if status == "unused_mat_cull":
        # Only this unused class may be omitted in the hypothesis.
        limits = {k: v for k, v in layer["cull_m"].items() if k != "mat"}
        layer = {**layer, "cull_m": limits}
    (native,) = foliage_native._layers([layer], foliage_native_hedge.Hedge.models)
    _require(
        native["metres"] == field["metres"]
        and all(native["cull_cm"].get(k) == field["cull_cm"][k] for k in counts),
        "Non-mat distance settings differ",
    )


def _sources(ticket, earlier, trial, meta):
    _require(
        ticket["mat_kit_sha256"] == view.MAT_SHA == mat.KIT
        and ticket["hedge_kit_sha256"]
        == earlier["hedge_kit_sha256"]
        == trial["hedge_kit_sha256"]
        == view.HEDGE_SHA,
        "Changed original kit",
    )
    layers = mat.layers(ticket["layers"])
    replay = Replay()
    ledger = []
    ranges = meta["proposal"]["ranges"]
    for i, (layer, field, source) in enumerate(
        zip(ticket["layers"], layers, meta["sources"], strict=True)
    ):
        path = Path(field["path"])
        _require(
            source == {"name": path.name, "sha256": layer["sha256"]},
            "Wrong preview source",
        )
        fades = {
            k: ranges.index([x / 100 for x in v]) for k, v in field["cull_cm"].items()
        }
        counts = Counter()
        for item in view.candidates([path]):
            replay.add(item, fades[item[1]], i)
            counts[item[1]] += 1
        status = classify(layer, counts, earlier["layers"], trial["tiers"])
        _check_culls(layer, field, counts, status)
        ledger.append(
            {
                "name": layer["name"],
                "sha256": layer["sha256"],
                "status": status,
                "roots": counts.total(),
                "models": dict(counts),
            }
        )
    return replay, ledger


class Corridor:
    """Same nearest-axis and normal convention as the published density strips."""

    def __init__(self, guide, length):
        _require(
            length > 0
            and guide.ndim == 2
            and guide.shape[1] == 6
            and np.isfinite(guide).all()
            and guide[0, 4] < 0 < length < guide[-1, 4]
            and (np.diff(guide[:, [0, 4]], axis=0) > 0).all(),
            "Wrong axis",
        )
        self.guide = guide
        self.tangent = np.gradient(guide[:, 1:3], axis=0)
        self.tree = cKDTree(guide[:, 1:3])
        self.length = length
        self.n = math.ceil(length / 50)

    def assign(self, points):
        d, idx = self.tree.query(points)
        x, y = (points - self.guide[idx, 1:3]).T
        t = self.guide[idx, 4]
        within = (d <= 35) & (t >= 0) & (t <= self.length)
        right = x * self.tangent[idx, 1] > y * self.tangent[idx, 0]
        bins = np.minimum((t[within] // 50).astype(int), self.n - 1)
        return within, bins, right[within].astype(int)


def _count(route, field, replay=None, layers=None):
    shape = (route.n, 2)
    density = np.zeros((*shape, 3), np.int64)
    by_model = np.zeros((*shape, len(view.TEMPLATES)), np.int64)
    by_status = np.zeros((*shape, len(EVIDENCE)), np.int64)
    totals = np.zeros(len(view.TEMPLATES), np.int64)
    labels = np.array([EVIDENCE.index(x["status"]) for x in layers or []])
    seen = set()
    for row in field["cells"]:
        data = _packet(row)
        key = (*row["xy"], row["trees"])
        _require(
            key not in seen and len(data) == row["n"] * view.INSTANCE.size,
            "Invalid cell",
        )
        seen.add(key)
        points = np.ndarray((row["n"], 2), "<f4", data, strides=(36, 4))
        model = np.frombuffer(data, np.uint8)[30::36]
        kind = np.frombuffer(data, np.uint8)[31::36] & 3
        _require(
            (model < len(totals)).all()
            and (kind < 3).all()
            and ((kind == 2) == key[2]).all()
            and (points // view.CELL == row["xy"]).all(),
            "Unregistered preview packet",
        )
        keep, i, j = route.assign(points)
        np.add.at(totals, model, 1)
        np.add.at(density, (i, j, kind[keep]), 1)
        np.add.at(by_model, (i, j, model[keep]), 1)
        if replay is not None:
            layer_indices = replay.check(key, data)
            np.add.at(by_status, (i, j, labels[layer_indices[keep]]), 1)
    if replay is not None:
        _require(
            not replay.digest and np.array_equal(by_model.sum(2), by_status.sum(2)),
            "Missing source cells",
        )
    counts = {k: int(n) for k, n in zip(view.TEMPLATES, totals, strict=True) if n}
    _require(
        np.array_equal(density, field["density"])
        and counts == field.get("models", counts)
        and totals.sum() == field["total"],
        "Histogram differs from published strata",
    )
    return (
        by_model,
        by_status,
        {
            "total": int(totals.sum()),
            "models": counts,
            "outside_corridor": int(totals.sum() - by_model.sum()),
        },
    )


def _sector_rows(route, base, main, optional, proof):
    for i in range(route.n):
        for j, side in enumerate(("left", "right")):
            counts = main[i, j]
            yield {
                "start_m": i * 50,
                "end_m": min((i + 1) * 50, route.length),
                "side": side,
                "parent": int(base[i, j].sum()),
                "main": int(counts.sum()),
                "optional_only": int(optional[i, j].sum()),
                "susuki": int(counts[:8].sum()),
                "stock": int(counts[8:24].sum()),
                "hedge": int(counts[24:26].sum()),
                "skirt": int(counts[26]),
                "leaf": int(counts[27]),
                "straw": int(counts[28]),
                "without_mats": int(counts[:26].sum()),
                **dict(zip(EVIDENCE, map(int, proof[i, j]), strict=True)),
            }


def _poses(route, extras):
    def camera(name, m, yaw, pitch, fov):
        _require(
            0 <= m <= route.length
            and abs(yaw) <= 180
            and abs(pitch) <= 85
            and 42 <= fov <= 108,
            "Invalid camera",
        )
        return {
            "name": name,
            "m": m,
            "yaw": yaw,
            "pitch": pitch,
            "fov": fov,
            "height": 1.4,
            "lateral": -1.45,
        }

    for i in range(route.n):
        centre = (i * 50 + min((i + 1) * 50, route.length)) / 2
        for side, yaw in (("left", -31), ("right", 31)):
            yield camera(side, centre, yaw, -7, 94)
    for pose in WITNESSES:
        if pose[0] <= route.length:
            yield camera("witness", *pose)
    for pose in extras:
        yield camera("extra", *pose)


# Use the browser's actual CPU packet decoder, driver camera, LOD and frustum
# functions. No renderer, fetch, browser, or GL calls. A cell's diagonal plus
# its longest fade is a conservative shortcut for the centre-distance check.
CAMERA_SETUP = r"""import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {inflateSync} from 'node:zlib';
import {join} from 'node:path';
import {drive,roots,viewpoint} from './site/growth-model.mjs';
import {selection} from './site/growth-plants.mjs';
Error.stackTraceLimit=0;
const {folder,route,cells,ranges,models,poses}=JSON.parse(readFileSync(0,"utf8"));
function packet(row){
  if(!/^[0-9a-f]{64}\.bin$/.test(row.file))throw Error("Bad packet name");
  const bytes=readFileSync(join(folder,row.file));
  if(createHash("sha256").update(bytes).digest("hex")!==row.file.slice(0,64))throw Error("Packet drift");
  const raw=row.compressed?inflateSync(bytes):bytes;
  if(bytes.length!==row.bytes || raw.length!==row.size)throw Error("Length mismatch");
  return raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength);
}
const path=drive(packet(route));
const views=poses.map(p=>viewpoint(path,p,982/552));
"""

CAMERA = (
    CAMERA_SETUP
    + r"""const counts=views.map(()=>models.map(()=>[0,0,0]));
for(const row of cells){
  const a=roots(packet(row),row,1,true,ranges,true);
  for(const [j,view] of views.entries()){
    const dx=view.eye[0]-128*(row.xy[0]+.5),dy=view.eye[1]-128*(row.xy[1]+.5);
    if(Math.hypot(dx,dy)>row.reach+Math.SQRT2*64)continue;
    for(let i=0;i<a.length;i+=16){
      const k=selection(view,a,i,false,ranges,true);
      if(k>=0)counts[j][a[i+13]][k%3]++;
    }
  }
}
process.stdout.write(JSON.stringify(counts));"""
)


def _project(meta, poses, script):
    node = shutil.which("node")
    _require(node, "Node required for CPU projection")
    request = {
        "folder": str(view.SITE),
        "route": meta["drive"],
        "models": meta["models"],
        "cells": meta["proposal"]["cells"],
        "ranges": meta["proposal"]["ranges"],
        "poses": poses,
    }
    child = subprocess.run(
        [node, "--input-type=module", "-e", script],
        check=False,
        input=json.dumps(request).encode(),
        capture_output=True,
        timeout=120,
    )
    _require(
        child.returncode == 0,
        "CPU selection failed: " + child.stderr[-400:].decode(errors="replace"),
    )
    return json.loads(child.stdout)


def _cameras(meta, poses):
    levels = np.asarray(_project(meta, poses, CAMERA))
    _require(
        levels.shape == (len(poses), 29, 3)
        and levels.dtype.kind in "iu"
        and (levels >= 0).all(),
        "Bad preview counts",
    )
    costs = mat.measurements()
    tris = np.array([[lod["triangles"] for lod in costs[k]["lods"]] for k in view.MATS])
    for pose, selected in zip(poses, levels, strict=True):
        n = selected.sum(1)
        yield {
            **pose,
            "main": int(n.sum()),
            "without_mats": int(n[:26].sum()),
            "skirt": int(n[26]),
            "leaf": int(n[27]),
            "straw": int(n[28]),
            "mat_triangles": int((selected[26:] * tris).sum()),
            **{f"mat_lod{i}": int(selected[26:, i].sum()) for i in range(3)},
        }


def build(extras=()):
    meta = _read(view.SITE / "index.json", preview.INDEX)
    _require(
        meta["models"] == list(view.TEMPLATES)
        and view.TEMPLATES[26:] == view.MATS
        and meta["mesh"] == view.MESH
        and meta["frame"] == view.control.FRAME
        and meta["origin"] == list(view.control.ORIGIN)
        and meta["cell"] == view.CELL == 128
        and meta["stride"] == view.INSTANCE.size == 36
        and meta["habitat"]["default"] is False,
        "Unknown preview registration",
    )
    parent, trial = _history()
    old = _read(D / "growth/v3/ticket.json", trial["ticket_sha256"])
    main = _read(preview.TICKET, meta["ticket"])
    _check_kit(meta["mats"], mat.ASSETS, view.MAT_SHA, ("Skirt", "Leaf", "Straw"))
    _check_kit(
        meta["hedges"], D / "growth/hedge-kit", view.HEDGE_SHA, ("Bamboo", "Coppice")
    )
    _require(
        meta["habitat"]["sources"]
        == [{"name": preview.OPT_IN.name, "sha256": preview.EXTRA}],
        "Unexpected habitat source",
    )
    route = Corridor(
        np.frombuffer(_packet(meta["drive"]), "<f8").reshape(-1, 6), meta["length"]
    )
    raw, layers = _sources(main, old, trial, meta)
    base, _, previous = _count(route, meta["parent"])
    strict, proof, proposal = _count(route, meta["proposal"], raw, layers)
    optional_raw = Replay()
    view.checked(preview.OPT_IN, preview.EXTRA)
    for item in view.candidates([preview.OPT_IN]):
        optional_raw.add(item, int(item[1] in view.MATS), 0)
    optional, _, habitat = _count(
        route, meta["habitat"], optional_raw, [{"status": "unverified"}]
    )
    sectors = list(_sector_rows(route, base, strict, optional, proof))
    cameras = list(_cameras(meta, list(_poses(route, extras))))
    by_status = {
        k: sum(r["roots"] for r in layers if r["status"] == k) for k in EVIDENCE
    }
    _require(sum(by_status.values()) == proposal["total"], "Incomplete layer evidence")
    report = {
        "schema": 1,
        "registration": {
            k: meta[k]
            for k in (
                "id",
                "release",
                "origin",
                "length",
                "frame",
                "mesh",
                "ticket",
                "models",
            )
        },
        "index_sha256": preview.INDEX,
        "habitat_sha256": preview.EXTRA,
        "parent": previous,
        "proposal": proposal,
        "habitat_separate": habitat,
        "layers": layers,
        "strict_status": by_status,
        "historical_native_trial": {
            "summary_sha256": TRIAL,
            "parent_bytes": parent["package_bytes"],
            **{
                k: trial[k]
                for k in (
                    "ticket_sha256",
                    "parent_sha256",
                    "old_instances",
                    "event_instances",
                    "added_instances",
                    "components",
                    "clusters",
                    "package_bytes",
                    "maximum_error",
                    "game_tested",
                    "collision_sha256",
                    "mesh_sha256",
                    "events_sha256",
                )
            },
        },
        "weather": _climate(),
        "historical_browser": {k: _timings(k, v, meta) for k, v in MOTION.items()},
        "projection": {
            "viewport": [982, 552],
            "source": "strict proposal only",
            "cpu_only": True,
            "counts": "Root bounds selected before occlusion. No optional layers or lab substitutions.",
            "modules": {
                name: sha(Path("site") / name)
                for name in (
                    "growth-model.mjs",
                    "growth-plants.mjs",
                    "stage-model.mjs",
                    "art-pass-model.mjs",
                )
            },
        },
        "v9_native": {
            "verified": False,
            "game_tested": False,
            "package_bytes": None,
            "performance": None,
            "unsupported_ticket_key": "mat_kit_sha256",
            "unproven_models": sorted(
                set(proposal["models"]) - set().union(*trial["tiers"].values())
            ),
            "preview_only": [
                "stock proxies",
                "custom material and seasonal shading",
                "moving storm and wet surface shaders",
                "lab geometry and placement options",
            ],
        },
    }
    return report, sectors, cameras


def _csv(rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--camera",
        nargs=4,
        metavar=("M", "YAW", "PITCH", "FOV"),
        type=float,
        action="append",
        default=[],
        help="Add a timed driver view in metres and degrees",
    )
    args = parser.parse_args()
    report, sectors, cameras = build(args.camera)
    files = {"sectors.csv": _csv(sectors), "cameras.csv": _csv(cameras)}
    report["files"] = {k: sha256(v).hexdigest() for k, v in files.items()}
    files["readiness.json"] = (
        json.dumps(report, indent=2, sort_keys=True) + "\n"
    ).encode()
    # Immutable reports, including custom cameras. Do not update the viewer.
    folder = OUT / sha256(files["readiness.json"]).hexdigest()[:16]
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        file = folder / name
        if not file.exists():
            with file.open("xb") as handle:
                handle.write(data)
        _require(file.read_bytes() == data, "Different archived output")
    print(folder)
    print(json.dumps(report["strict_status"], sort_keys=True))


if __name__ == "__main__":
    main()
