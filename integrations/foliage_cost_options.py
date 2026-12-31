"""Resample a single optional preview mat layer at shorter draw distances."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from integrations import foliage_cost as cost
from integrations import foliage_cost_view as view
from integrations import foliage_native_mat as mat
from touge.acr import _require


def _rerange(group, limits):
    start, end = limits
    _require(
        0 <= start < end and np.all(group["cull"][:, 1] >= end),
        "Expected a shorter, valid cull",
    )
    return np.tile([float(start), float(end)], (len(group["parts"]), 1))


def compare(
    source,
    source_pin,
    arrays_pin,
    ticket,
    output,
    layer="carpet",
    options=((40, 65), (25, 45)),
):
    _require(
        source.is_dir() and source.resolve().parent == cost.OUTPUT.resolve(),
        "Unknown preview source",
    )
    meta = cost._pinned(source / "summary.json", source_pin)
    _require(cost.grass.digest(source / "views.npz") == arrays_pin, "Views changed")
    spec = cost._pinned(ticket, meta["preview_ticket"])
    _require(
        spec["mat_kit_sha256"] == mat.KIT
        and meta["mat_kit_sha256"] == mat.KIT
        and meta["columns"] == list(view.COLUMNS)
        and meta["fovs"] == list(view.FOVS),
        "Unexpected preview contract",
    )
    (field,) = [x for x in mat.layers(spec["layers"]) if x["name"] == layer]
    slot = meta["layers"].index(layer)
    base = np.load(source / "views.npz")
    address = base["address"]
    reference = base["values"]
    models, paths, axis = cost._inputs()
    rows = cost._group(field, cost._source(field["path"]), models, None, 0)
    _require(
        len(rows["parts"]) == meta["roots"][layer]
        and all(list(models)[i] in mat.MODELS for i in np.unique(rows["model"])),
        "Expected a pure mat layer",
    )
    data = SimpleNamespace(**rows)
    data.layers = [layer]
    data.layer = np.zeros(len(data.parts), np.int16)
    data.nparts = int(data.parts.max()) + 1
    data.tris, data.thresholds = cost._profile(models)
    data.authored = np.array([name in paths for name in models])
    lookup, _ = view.card_table(paths, models)
    values = [reference]
    names = meta["layers"].copy()
    groups = cost.preview_groups(spec["layers"])
    base_ids = [i for i in range(len(names)) if i != slot]
    for start, end in options:
        data.cull = _rerange(rows, (start, end))
        addr, sample = view.project(data, axis, lookup, meta["step_m"])
        _require(np.array_equal(addr, address), "Different camera samples")
        key = f"{layer}_{start}_{end}"
        groups[key] = base_ids + [len(names)]
        names.append(key)
        values.append(sample)
    dest = cost.native._fresh(cost.OUTPUT, output)
    return cost._output(
        dest,
        address,
        np.concatenate(values, axis=3),
        names,
        groups,
        {
            "source_sha256": source_pin,
            "source_arrays_sha256": arrays_pin,
            "preview_ticket": meta["preview_ticket"],
            "mat_kit_sha256": mat.KIT,
            "step_m": meta["step_m"],
            "cull_metres": options,
            "mat_layer": layer,
            "profile_note": "Alternative columns reuse the original poses. Use named groups only.",
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("source_pin")
    cli.add_argument("arrays_pin")
    cli.add_argument("ticket", type=Path)
    cli.add_argument("output")
    cli.add_argument("--layer", default="carpet")
    receipt = compare(**vars(cli.parse_args()))
    print(
        json.dumps(
            {k: r["81"]["triangles"] for k, r in receipt["summary"].items()}, indent=2
        )
    )
