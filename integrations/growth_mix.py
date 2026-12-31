"""Combine additive, immutable layers around an unchanged Detailed control.

One replacement decision per *proposed* root. No deletion of earlier work.
The final ticket lists exact files in order. No folder scanning or live mount.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_banks as banks
from integrations import growth_field as field
from integrations.growth_sites import require
from integrations.growth_surface import HOME
from touge.project import sha


def records(path):
    with path.open("rb") as stream:
        for line in stream:
            row = json.loads(line)
            require(
                len(row) == 16 and row[14] in ("tree", "grass", "shrub"),
                "Not a measured placement",
            )
            yield row


def positions(path):
    return np.asarray([[r[2], -r[4]] for r in records(path)], dtype=float).reshape(
        -1, 2
    )


def layer(key, path, cull):
    return {
        "name": key,
        "file": path.as_posix(),
        "sha256": sha(path),
        "tile_m": 384,
        "cull_m": cull,
    }


def put(path, doc):
    path.write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
        encoding="utf8",
        newline="\n",
    )


def subset(source, target, keep):
    n = 0
    with source.open("rb") as f, target.open("xb") as out:
        for line, take in zip(f, keep, strict=True):
            if take:
                out.write(line)
                n += 1
    return n


def merge(output, *, groves, hills, banks_dir=HOME, grass_dir=HOME, add=()):
    require(
        output.resolve().is_relative_to(HOME.resolve()), "Expected private study output"
    )
    output.mkdir(exist_ok=False, parents=True)
    active = [
        groves,
        *hills,
        banks_dir / "banks.jsonl",
        grass_dir / "near.jsonl",
        grass_dir / "middle.jsonl",
        *add,
    ]
    pins = {p.as_posix(): sha(p) for p in active}
    receipt = json.loads((grass_dir / "receipt.json").read_bytes())
    require(
        receipt["sites"] == field.SITE_PIN
        and receipt["pilots"] == field.PILOTS
        and sha(grass_dir / "field.npz") == receipt["register"]
        and all(sha(grass_dir / k) == v["sha256"] for k, v in receipt["files"].items()),
        "Wrong grass register",
    )
    bankdoc = json.loads((banks_dir / "banks.json").read_bytes())
    require(
        sha(banks_dir / "banks.jsonl") == bankdoc["sha256"]
        and bankdoc["kit"] == banks.KIT_PIN,
        "Wrong bank register",
    )
    catalog = field.read_sites()
    with np.load(grass_dir / "field.npz") as register:
        rows = register["rows"]
    xy = catalog["xy"][rows["site"]]
    tree_positions = positions(groves)
    stems = cKDTree(tree_positions)
    outer = np.concatenate([positions(p) for p in hills])
    distant = cKDTree(outer)
    locations = positions(banks_dir / "banks.jsonl")
    keep = (stems.query(locations)[0] > 0.54) & (distant.query(locations)[0] > 0.38)
    count = {"banks": subset(banks_dir / "banks.jsonl", output / "banks.jsonl", keep)}
    hedge = cKDTree(locations[keep])
    d = hedge.query(xy)[0]
    good = (
        (stems.query(xy)[0] > 0.36)
        & (d > np.maximum(0.32, rows["width"] * 0.5))
        & (distant.query(xy)[0] > 0.25)
    )
    if len(add):
        refill = cKDTree(np.concatenate([positions(p) for p in add]))
        require(refill.query(xy[good])[0].min() > 0.09, "Duplicate infill root")
    by_layer = catalog["tier"][rows["site"]] == 0
    layers = []
    for name, mask in (("near", by_layer), ("middle", ~by_layer)):
        count[name] = subset(
            grass_dir / (name + ".jsonl"), output / (name + ".jsonl"), good[mask]
        )
        layers.append(
            layer(
                name,
                output / (name + ".jsonl"),
                {
                    "sward": [100, 150],
                    "shrub": [120, 175],
                    "ground": [85, 130],
                    "acrmg_decor_highgrass_01": [110, 165],
                    "touge_susuki_cover": [80, 125],
                },
            )
        )
    layers.extend(
        [
            layer("banks", output / "banks.jsonl", {"hedge": [140, 205]}),
            layer("groves", groves, {"tree": [550, 760]}),
        ]
    )
    count["groves"] = len(tree_positions)
    for i, path in enumerate(hills):
        key = "hills" + str(i)
        layers.append(
            layer(
                key,
                path,
                {"tree": [800, 1100], "ground": [165, 240], "shrub": [175, 250]},
            )
        )
        count[key] = sum(1 for _ in records(path))
    for i, path in enumerate(add):
        key = "infill" + str(i)
        layers.append(layer(key, path, {"sward": [72, 108], "ground": [84, 124]}))
        count[key] = sum(1 for _ in records(path))
    require(
        all(sha(Path(path)) == pin for path, pin in pins.items()),
        "Input changed while merging",
    )
    ticket = output / "ticket.json"
    put(ticket, {"layers": layers, "hedge_kit_sha256": banks.KIT_PIN})
    summary = {
        "parents": pins,
        "instances": count,
        "total": sum(count.values()),
        "ticket_sha256": sha(ticket),
        "omitted_low": int((~good).sum()),
        "omitted_banks": int((~keep).sum()),
    }
    put(output / "mix.json", summary)
    np.savez_compressed(
        output / "chosen.npz", grass=rows["site"][good], banks=np.flatnonzero(keep)
    )
    print(count, summary["total"], summary["ticket_sha256"], flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--groves", type=Path, default=HOME.parent / "growth-groves/groves-rich.jsonl"
    )
    parser.add_argument(
        "--hills",
        type=Path,
        nargs="+",
        default=[HOME.parent / "growth-hills/balanced.jsonl"],
    )
    parser.add_argument("--add", type=Path, nargs="*", default=[])
    merge(**vars(parser.parse_args()))
