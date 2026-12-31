"""Estimate plant draw pressure from local preview evidence only.

Optional mat tickets use their authored source geometry. No packer, live game,
shader extraction or remote service participates in these estimates.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.spatial.transform import Rotation

from integrations import art_control
from integrations import foliage_cost_view as view
from integrations import foliage_native as native
from integrations import foliage_native_hedge as hedge
from integrations import foliage_native_mat as mat
from integrations.foliage_native import ROOT, grass, sward
from touge.acr import _require

AREA = ROOT.parent
OUTPUT = ROOT / "cost"
PINS = {
    "axis": "ada16b6788539fc867c73065e26a4f7fd09e6da2d8b678ff1bd5d202c94e9958",
    "bounds": "794d48a07bb444d8b739cec109093dabe74fa131da039465b064ff272eb0945a",
    "v2": "c30a1734af88a371ba3594f501cfcb779a2bd3e1d5e5804ee3865e526ae325ef",
    "v3": "f04e30b06f731acd9ec544a73973981807a4aaf5be4a436b2ba80b411c72acbe",
    "stage": "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
    "original": "4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5",
    "components": "3511b61d7bdacfa8d356a005a5b7e1666b89112fa8dd344f21121fd79691570e",
    "v2_clusters": "54991af0757b4d0f568b67f2645ddc1ac7fe57b3c1636fa2729d665bafc5ac49",
    "v3_clusters": "a6d7b75c76600a30b9e6bade3903321078333291af967fb0e6cc51594aaf03fa",
}
CONTROL = "existing"


def _pinned(file, pin):
    _require(grass.digest(file) == pin, "Changed preview source " + file.name)
    return json.loads(file.read_bytes())


def _inputs():
    meta = _pinned(ROOT / "audit/grass03/bounds.json", PINS["bounds"])
    axis = AREA / "growth-audit/source/axis.npy"
    _require(grass.digest(axis) == PINS["axis"], "Changed axis")
    src = {}
    for root, digest, names, prefix in [
        (sward.ASSETS, sward.KIT_SHA, sward.VARIANTS, "touge_susuki_"),
        (hedge.ASSETS, hedge.KIT, hedge.VARIANTS, "touge_hedge_"),
        (mat.ASSETS, mat.KIT, mat.VARIANTS, "touge_mat_"),
    ]:
        pins = _pinned(root / "hashes.json", digest)
        grass.pinned(
            root,
            {k: v for k, v in pins.items() if k == "color.dds" or k.endswith(".json")},
        )
        src.update({prefix + n.lower(): root / n for n in names})
    meta.update(mat.measurements())
    return meta, src, np.load(axis)


def _existing():
    registered = _pinned(*art_control.RECORDS[art_control.RELEASE][:2])
    stage = _pinned(Path(registered["stage"]) / "stage.json", PINS["stage"])
    stock = [
        i
        for i in stage["objects"]["instances"]
        if i["template"].startswith("acrmg_decor_")
    ]
    prior = _pinned(sward.ROOT / "field.json", PINS["original"])["instances"]
    _require(len(stock) == 4850 and len(prior) == 21782, "Wrong prior control")
    for i in stock + prior:
        tr = i["transform"]
        yield [i["id"], i["template"], *tr["position"], *tr["rotation"], *tr["scale"]]


def _source(path):
    with Path(path).open("rb") as handle:
        for line in handle:
            yield json.loads(line)


def _profile(source):
    # Screen gates are relative projected diameters. Skip the first (LOD0)
    # value. A trailing zero selects the last level only if the engine forces it.
    levels = np.zeros((len(source), 4), int)
    thresholds = np.zeros((len(source), 3))
    for i, info in enumerate(source.values()):
        n = len(info["lods"])
        _require(1 <= n <= 4, "Unexpected LOD count")
        levels[i, :n] = [x["triangles"] for x in info["lods"]]
        thresholds[i, : n - 1] = info["screens"][1:n]
    return levels, thresholds


def _group(field, stream, models, component, offset):
    names = {name: i for i, name in enumerate(models)}
    points = []
    which = []
    parts = []
    bins = {}
    fill = {}
    is_control = field["name"] == CONTROL
    for row in stream:
        _require(len(row) in (12, 16) and row[1] in models, "Unexpected preview row")
        i = names[row[1]]
        if component is not None:
            part = component.pop(row[0])
        else:
            key = (
                (i,)
                if is_control
                else (i, int(row[2] // field["metres"]), int(row[4] // field["metres"]))
            )
            # Estimate 8,192-root splits in unregistered previews, matching
            # the size guard of the recorded cohorts.
            used = fill.get(key, 0)
            fill[key] = used + 1
            part = bins.setdefault((*key, used // 8192), len(bins)) + offset
        points.append(row[2:12])
        which.append(i)
        parts.append(part)
    _require(len(points) > 0, "Empty layer")
    poses = np.asarray(points, float)
    which = np.asarray(which, np.int32)
    origin = np.asarray([m["origin_m"] for m in models.values()])
    radii = np.asarray([m["radius_m"] for m in models.values()])
    if is_control:
        ranges = np.asarray(
            [
                [100, 150]
                if name.startswith("touge_") or "/GroundCover/" in m["path"]
                else [0, 0]
                for name, m in models.items()
            ]
        )
    else:
        ranges = (
            np.asarray([field["cull_cm"].get(key, [0, 0]) for key in models], float)
            / 100
        )
    scales = poses[:, 7:]
    _require(
        np.isfinite(poses).all()
        and (scales > 0).all()
        and np.max(np.abs(np.linalg.norm(poses[:, 3:7], axis=1) - 1)) < 0.0001,
        "Invalid vegetation pose",
    )
    frame = Rotation.from_quat(poses[:, 3:7]).as_matrix() * scales[:, None, :]
    # Geometry arrives east/south/up. Stage poses are east/up/south.
    # The dashboard axis uses east/north/up.
    centres = (poses[:, :3] + np.einsum("nij,nj->ni", frame, origin[which]))[
        :, [0, 2, 1]
    ] * [1, -1, 1]
    frame = (
        frame[:, [0, 2, 1], :][:, :, [0, 2, 1]] * np.array([1, -1, 1])[None, :, None]
    )
    return {
        "centre": centres,
        "radius": scales.max(axis=1) * radii[which],
        "inverse": np.linalg.inv(frame).astype(np.float32),
        "volume": scales.prod(axis=1),
        "cull": ranges[which],
        "model": which,
        "parts": np.asarray(parts, np.int32),
    }


def _assemble(models, paths, fields, use_receipt=True):
    _require(all(f["name"] != CONTROL for f in fields), "Reserved control layer")
    # Read prior component IDs only from the signed, local sidecar. No package access.
    membership = None
    if use_receipt:
        receipt = _pinned(ROOT / "grass03/hism.json", PINS["components"])
        membership = {
            uid: i for i, c in enumerate(receipt["component_list"]) for uid in c["ids"]
        }
        _require(
            len(membership) == receipt["instances"] == 688310,
            "Repeated or missing placement ID",
        )
    groups = []
    names = []
    offset = 0
    for field in [{"name": CONTROL}, *fields]:
        prior = field["name"] == CONTROL
        rows = _existing() if prior else _source(field["path"])
        group = _group(field, rows, models, None if prior else membership, offset)
        group["layer"] = np.full(len(group["model"]), len(names), np.int16)
        names.append(field["name"])
        offset = max(offset, int(group["parts"].max()) + 1)
        groups.append(group)
    _require(not membership, "Unused registered component IDs")
    merged = {key: np.concatenate([x[key] for x in groups]) for key in groups[0]}
    tris, gates = _profile(models)
    return SimpleNamespace(
        **merged,
        layers=names,
        nparts=offset,
        tris=tris,
        thresholds=gates,
        authored=np.asarray([name in paths for name in models]),
    )


def _fields():
    a, b = [_pinned(AREA / f"growth/{k}/ticket.json", PINS[k]) for k in ("v2", "v3")]

    def identity(i):
        return {k: v for k, v in i.items() if k != "file"}

    _require(
        a["hedge_kit_sha256"] == b["hedge_kit_sha256"] == hedge.KIT
        and [identity(i) for i in a["layers"]]
        == [identity(i) for i in b["layers"][: len(a["layers"])]],
        "Cannot share layers between these tickets",
    )
    return native._layers(b["layers"], hedge.Hedge.models), len(a["layers"])


def _summarize(addr, values):
    rows = {}
    for f, fov in enumerate(view.FOVS):
        stats = rows[str(fov)] = {}
        for j, key in enumerate(view.COLUMNS):
            x = values[:, f, :, :, j].sum(axis=(1, 2))
            i = int(x.argmax())
            stats[key] = {
                "p50": float(np.median(x)),
                "p95": float(np.percentile(x, 95)),
                "max": float(x[i]),
                "guide_m": float(addr[i, 0]),
                "timed_m": float(addr[i, 1]),
                "left": float(values[i, f, 0, :, j].sum()),
                "right": float(values[i, f, 1, :, j].sum()),
            }
    return rows


def cluster_profiles():
    """Exact offline counts from signed sidecars. No rendering or game I/O."""
    output = {}
    for tag, path in (("v2", "hedge02/profile.json"), ("v3", "grass03/summary.json")):
        data = _pinned(ROOT / "audit" / path, PINS[tag + "_clusters"])
        layers = {}
        for name, group in data["profile"].items():
            layers[name] = {
                k: sum(v[k] for v in group.values())
                for k in ("roots", "nodes", "leaves", "components", "component_bytes")
            }
            layers[name]["largest_leaf"] = max(
                v["largest_leaf"] for v in group.values()
            )
        _require(
            data["instances"] == sum(v["roots"] for v in layers.values()),
            "Wrong cluster population",
        )
        output[tag] = layers
    return output


def _output(dest, addr, results, names, groups, extra):
    records = {
        "columns": view.COLUMNS,
        "fovs": view.FOVS,
        "sides": ["left", "right"],
        "layers": names,
        "views": len(addr),
        "groups": groups,
        "summary": {},
        "recorded_clusters": cluster_profiles(),
        **extra,
    }
    np.savez(dest / "views.npz", address=addr, values=results)
    with (dest / "views.csv").open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["group", "guide_m", "timed_m", "horizontal_fov", "side", *view.COLUMNS]
        )
        for key, ids in groups.items():
            subset = results[:, :, :, ids, :]
            records["summary"][key] = _summarize(addr, subset)
            totals = subset.sum(axis=3)
            for i, (g, t) in enumerate(addr):
                for j, h in enumerate(view.FOVS):
                    for s, side in enumerate(("left", "right")):
                        writer.writerow(
                            [
                                key,
                                round(g, 3),
                                round(t, 3),
                                h,
                                side,
                                *np.round(totals[i, j, s], 7),
                            ]
                        )
    return native.booth._record(dest, records)


def preview_groups(fields):
    """Remove optional layers from matching views for pressure comparisons."""
    ids = list(range(len(fields) + 1))
    groups = {"control": [0], "preview": ids}
    optional = {f["name"] for f in fields} & {"mown", "lip", "skirt", "under", "carpet"}
    if optional:
        groups["without_mats"] = [0] + [
            i + 1 for i, f in enumerate(fields) if f["name"] not in optional
        ]
        for label in sorted(optional):
            groups[f"without_{label}"] = [0] + [
                i + 1 for i, f in enumerate(fields) if f["name"] != label
            ]
    return groups


def run(label, step=5, ticket=None, pin=None):
    _require(type(step) is int and 1 <= step <= 250, "Bad sample interval")
    _require((ticket is None) == (pin is None), "Need both ticket and digest")
    dest = native._fresh(OUTPUT, label)
    models, paths, axis = _inputs()
    lookup, areas = view.card_table(paths, models)
    if ticket is None:
        fields, common = _fields()
        groups = {
            "control": [0],
            "v2": list(range(1 + common)),
            "v3": list(range(1 + len(fields))),
            "increment": list(range(1 + common, 1 + len(fields))),
            "hills_only": [0]
            + [
                i + 1
                for i, x in enumerate(fields)
                if not x["name"].startswith("infill")
            ],
            "lip_only": [0]
            + [i + 1 for i, x in enumerate(fields) if x["name"] != "infill1"],
            "under_only": [0]
            + [i + 1 for i, x in enumerate(fields) if x["name"] != "infill0"],
        }
    else:
        spec = _pinned(ticket, pin)
        _require(
            spec.get("mat_kit_sha256") == mat.KIT
            and spec.get("hedge_kit_sha256") == hedge.KIT,
            "Wrong preview kit",
        )
        fields = mat.layers(spec["layers"])
        groups = preview_groups(fields)
    data = _assemble(models, paths, fields, use_receipt=ticket is None)
    print("Projecting", len(data.model), "roots", flush=True)
    addr, result = view.project(data, axis, lookup, step)
    counts = dict(zip(data.layers, np.bincount(data.layer).tolist(), strict=True))
    return _output(
        dest,
        addr,
        result,
        data.layers,
        groups,
        {
            "roots": counts,
            "area": areas,
            "step_m": step,
            "preview_ticket": pin,
            "mat_kit_sha256": mat.KIT,
            "measured_components": ticket is None,
            "pins": PINS,
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("label")
    cli.add_argument("--step", type=int, default=5)
    cli.add_argument("--ticket", type=Path)
    cli.add_argument("--pin")
    result = run(**vars(cli.parse_args()))
    print(
        json.dumps(
            {
                key: report["81"]["triangles"]
                for key, report in result["summary"].items()
            },
            indent=2,
        )
    )
