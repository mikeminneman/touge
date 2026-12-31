"""Recompute 3D envelopes from instanced geometry independently of proposals."""

import csv
import json
from collections import Counter
from contextlib import ExitStack
from itertools import islice, product

import numpy as np

from integrations import growth_audit_source as src
from integrations import growth_audit_stock as stock
from integrations import sward_field
from touge.acr import _require
from touge.project import sha

TOLERANCE = 0.015
HEDGE = ("touge_hedge_bamboo", "touge_hedge_coppice")
KIT = src.WORK / "growth/hedge-kit"
MAT = ("touge_mat_skirt", "touge_mat_leaf", "touge_mat_straw")
MAT_KIT = src.WORK / "growth/mat-kit"
MAT_HASH = "37e2c02d470f96f7f181ab8e300f4542c3d9653eb76a8d21d953af79f8a97e37"
START = "58ea156436cee7873f590db72fd728aa57df676d15b6ea324094aae6c8e15246"
TURF = "0d6265c693b4c78cbccc83f14ec62d92dd31af7aae4e501d78c964ef0f12f294"
LAWN = "0bf2deed22f7a60f18d93b944678ca7981cb7ab76be32a70e3a8785d9a2abc00"


def points(lods):
    """Every authored vertex at every level, in local east, south, up metres."""
    out = np.concatenate([np.asarray(lod["pos"], float) / 100 for lod in lods])
    _require(
        out.ndim == 2 and out.shape[1] == 3 and np.isfinite(out).all(), "Invalid plant"
    )
    return out


def corners(bound):
    """Measured native Stage IR asset AABB. Keep possible empty corners."""
    signs = np.asarray(list(product((-1, 1), repeat=3)))
    return (np.array(bound["origin_m"]) + signs * np.array(bound["extent_m"]))[
        :, [0, 2, 1]
    ]


def envelopes(frame, vertices):
    """Root-centred cylinders in local EN, absolute Z with 15 mm tolerance."""
    out = np.empty((len(frame), 5))
    for start in range(0, len(frame), 640):
        q = frame[start : start + 640]
        p = vertices[None, :, :] @ q[:, 3:].reshape(-1, 3, 3)
        lower = q[:, 2] + p[:, :, 2].min(1) - TOLERANCE
        upper = q[:, 2] + p[:, :, 2].max(1) + TOLERANCE
        radius = np.sqrt((p[:, :, 0] ** 2 + p[:, :, 1] ** 2).max(1)) + TOLERANCE
        out[start : start + len(q)] = np.column_stack([q[:, :2], lower, upper, radius])
    return out


def fitted(frames, names, models):
    """Preserve line numbers across batches for actionable obstruction reports."""
    box = np.empty((len(frames), 5))
    for key in sorted(set(names)):
        ids = np.flatnonzero(names == key)
        box[ids] = envelopes(frames[ids], models[key])
    return box


def geometry():
    bounds = src.checked(src.WORK / "foliage-native/probe/bounds.json", src.BOUNDS)
    cards, _ = sward_field.load_models()
    models = {k: corners(v) for k, v in bounds.items()}
    models.update(
        {
            k: points(cards[n.title()])
            for k, n in zip(src.TEMPLATES, src.NAMES, strict=True)
        }
    )
    return models


def original_bounds(folder):
    instances = src.checked(src.FIELD, src.REGISTER)["instances"]
    frames = []
    with (folder / "index.csv").open("w", encoding="utf-8", newline="") as index:
        log = csv.writer(index)
        log.writerow(("id", "template", "source", "line"))
        for line, row in enumerate(instances, 1):
            log.writerow((row["id"], row["template"], src.FIELD.name, line))
            t = row["transform"]
            frames.append([*t["position"], *t["rotation"], *t["scale"]])
    names = np.asarray([r["template"] for r in instances])
    fitted(src.transforms(frames), names, geometry()).astype("<f8").tofile(
        folder / "bounds.bin"
    )
    return {"roots": len(names), "field": src.REGISTER}


KIT_HASH = "359d8c406dddb69a7b7c36f9b01d8ce0f844181f25a3fd5e34b12c0f56171cf8"


def extra(folder, models, *, mat=False):
    path, pin, keys, labels, stem = (
        (MAT_KIT, MAT_HASH, MAT, ("Skirt", "Leaf", "Straw"), "mat")
        if mat
        else (KIT, KIT_HASH, HEDGE, ("Bamboo", "Coppice"), "hedge")
    )
    hashes = src.checked(path / "hashes.json", pin)
    _require(sha(path / "color.dds") == hashes["color.dds"], "Changed optional atlas")
    radii = []
    lods = []
    for name, key in zip(labels, keys, strict=True):
        paths = [f"{name}/grass-{i}.json" for i in range(3)]
        mesh = [src.checked(path / file, hashes[file]) for file in paths]
        models[key] = v = points(mesh)
        # Infer pivot-independent sphere around the complete local box centre.
        centre = (v.min(0) + v.max(0)) / 2
        radii.append(np.linalg.norm(v - centre, axis=1).max())
        lods.append(mesh)
    src.pack(folder / f"{stem}.bin", lods)
    np.asarray(radii, "<f4").tofile(folder / f"{stem}-radii.bin")
    from PIL import Image

    with Image.open(path / "color.dds") as img:
        _require(img.size == (1024, 1024) and img.mode == "RGBA", "Invalid hedge alpha")
        np.asarray(img)[:, :, 3].copy().tofile(folder / f"{stem}-alpha.bin")


def field(rows, seen, models):
    """Validate the additive stream and retain the producer envelope separately."""
    for row in rows:
        _require(
            isinstance(row, list)
            and len(row) == 16
            and all(isinstance(row[i], str) and row[i].strip() for i in (0, 1, 14, 15))
            and row[1] in models
            and row[14] in ("grass", "shrub", "tree"),
            "Invalid growth record",
        )
        _require(row[0] not in seen, "Reused growth identity")
        seen.add(row[0])
        _require(
            all(type(x) in (float, int) for x in row[2:14]), "Non-numeric growth row"
        )
        if row[1] in src.TEMPLATES + HEDGE + MAT:
            _require(
                row[14] == ("shrub" if row[1] in HEDGE else "grass"),
                "Unexpected card layer",
            )
        else:
            _require(
                (row[1] in stock.LOW) == (row[14] != "tree"), "Incorrect stock layer"
            )
    raw = np.asarray([r[2:14] for r in rows], dtype=float)
    _require(
        np.isfinite(raw).all()
        and np.all(raw[:, 10:] > 0)
        and np.all(abs(raw[:, [0, 2]]) < 25000)
        and np.all((raw[:, 1] > 300) & (raw[:, 1] < 2000)),
        "Invalid absolute growth position or dimensions",
    )
    frame = src.transforms(raw[:, :10])
    names = np.asarray([r[1] for r in rows])
    layers = np.asarray([r[14] for r in rows])
    extent = fitted(frame, names, models)
    _require(np.all(extent[:, 4] < 100), "Implausible growth scale")
    measured = np.column_stack((extent[:, 4], extent[:, 3] - frame[:, 2]))
    return names, layers, frame, extent, measured - raw[:, 10:]


def additions(folder, paths, *, layers=None):
    """Inspect one or more additive JSONL files in a new scratch directory.

    Per-instance bounds here cover *only additions*. Coverage and the drive
    pass always include original vegetation. Baseline protected rays have their
    own receipt, so a new contact can be traced to its originating file.
    """
    cards = src.TEMPLATES + HEDGE + MAT
    models = geometry()
    assets = src.checked(src.WORK / "foliage-native/probe/bounds.json", src.BOUNDS)
    counts, totals, roles = Counter(), Counter(), Counter()
    seen = {item["id"] for item in src.checked(src.FIELD, src.REGISTER)["instances"]}
    record = {}
    earlier = len(seen)
    errors = np.zeros(2)
    worst = np.zeros(2)
    input_files = []
    with ExitStack() as stack:
        handles = {
            k: stack.enter_context((folder / (k + ".bin")).open("wb"))
            for k in ("cards", "low", "brush", "trees", "bounds", "declared", "stock")
        }
        log = csv.writer(
            stack.enter_context(
                (folder / "index.csv").open("w", encoding="utf-8", newline="")
            )
        )
        log.writerow(("id", "template", "source", "line"))
        for position, path in enumerate(paths):
            pin = sha(path)
            layer = layers[position]["name"] if layers else "unlabelled"
            if layers:
                _require(layers[position]["sha256"] == pin, "Unmatched candidate layer")
            if layer == "turf":
                _require(pin == TURF, "Unregistered selective lawn opening")
            if layer == "lawn-nagao" or pin == LAWN:
                doc = src.checked(
                    src.WORK / "growth-limits/lawn/lawn-nagao.json",
                    "634e695c55f8687add51e55f2e9c3c064b56b1c0b28544eb75cd307603ba40dc",
                )
                _require(
                    doc["sha256"] == pin == LAWN and doc["count"] == 3216,
                    "Bad Nagao lawn registration",
                )
                record["lawn_exception"] = {
                    "warning": doc["warning"],
                    "roots": 3216,
                    "sha256": pin,
                }
            if (
                pin
                == "d780409b586ce5026504a6a5846af0a5fb067887bdc99dcc407462dc5b3bd9c6"
            ):
                doc = src.checked(
                    src.WORK / "growth-groves/groves-companions.json",
                    "bf42fe58e585abf7139ad5ce5325d27776b4d4c74b6fa31f3950a2a85145b762",
                )
                _require(
                    doc["sha256"] == pin and doc["flags"] == {"start": 39, "toll": 173},
                    "Bad companion option",
                )
                record["companion_flags"] = {
                    key: doc[key] for key in ("flags", "warning", "sha256")
                }
            if pin == START:
                doc = src.checked(
                    src.WORK / "growth-start/start.json",
                    "bb7455d3681cfcd3f20fb8fdb6388ac8333484cdbff990029a8f4758dc4727f4",
                )
                _require(
                    doc["sha256"] == pin and doc["legacy_brush_guard_holds"] == 748,
                    "Bad start option",
                )
                record["start_exception"] = {
                    "warning": doc["warning"],
                    "roots": 748,
                    "sha256": pin,
                }
            start = len(seen)
            with path.open("rb") as fd:
                n = 0
                while data := list(islice(fd, 4096)):
                    batch = [json.loads(line) for line in data]
                    if HEDGE[0] not in models and any(
                        isinstance(r, list) and len(r) > 1 and r[1] in HEDGE
                        for r in batch
                    ):
                        extra(folder, models)
                        record["hedge_kit"] = KIT_HASH
                    if MAT[0] not in models and any(
                        isinstance(r, list) and len(r) > 1 and r[1] in MAT
                        for r in batch
                    ):
                        extra(folder, models, mat=True)
                        record["mat_kit"] = MAT_HASH
                    names, classes, frame, extent, delta = field(batch, seen, models)
                    if layer == "turf":
                        _require(
                            np.all(classes == "grass"),
                            "Only grass allowed on selective lawn",
                        )
                    if pin != START:
                        _require(
                            not any(r[0].startswith("start-") for r in batch),
                            "Unsigned start option",
                        )
                    if pin != LAWN:
                        _require(
                            not any(r[0].startswith("lawn-nagao-") for r in batch),
                            "Unsigned Nagao lawn",
                        )
                    stock.project(names, frame, assets, handles["stock"])
                    for i, row in enumerate(batch, 1):
                        log.writerow((row[0], row[1], path.name, n + i))
                    n += len(batch)
                    errors += (delta > 0.0001).sum(0)
                    worst = np.maximum(worst, delta.max(0))
                    counts.update(r[1] for r in batch)
                    totals.update(r[14] for r in batch)
                    roles.update(r[15] for r in batch)
                    extent.astype("<f8").tofile(handles["bounds"])
                    declared = np.array([[r[12], r[13]] for r in batch])
                    np.c_[frame[:, :3], declared].astype("<f8").tofile(
                        handles["declared"]
                    )
                    ids = np.array(
                        [cards.index(r[1]) if r[1] in cards else -1 for r in batch]
                    )
                    foliage = ids >= 0
                    np.c_[ids[foliage], frame[foliage]].astype("<f4").tofile(
                        handles["cards"]
                    )
                    for key, stock_layer in (
                        ("trees", "tree"),
                        ("low", "grass"),
                        ("brush", "shrub"),
                    ):
                        keep = ~foliage & (classes == stock_layer)
                        v = extent[keep]
                        np.c_[v[:, :3], v[:, 4], v[:, 3] - v[:, 2]].astype(
                            "<f4"
                        ).tofile(handles[key])
            _require(pin == sha(path), "Additive file changed during inspection")
            input_files.append(
                {
                    "source": path.as_posix(),
                    "sha256": pin,
                    "count": len(seen) - start,
                    "layer": layer,
                }
            )
    n = len(seen) - earlier
    _require(
        n > 0
        and n == sum(counts.values())
        and (folder / "bounds.bin").stat().st_size == n * 40,
        "Missing candidate rows",
    )
    return dict(
        record,
        files=input_files,
        roots=n,
        templates=counts,
        layers=totals,
        roles=roles,
        assets=src.BOUNDS,
        beyond_declared_radius=int(errors[0]),
        beyond_declared_top=int(errors[1]),
        maximum_excess_m=worst.tolist(),
    )
