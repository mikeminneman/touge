"""Prepare a private, colour-only habitat key for each existing V9 canopy.

Read original packet rows in order. Positions are local east, north, up
metres. Only horizontal coordinates are used to query legacy vegetation.
No model name is interpreted as a botanical identification.
"""

import argparse
import hashlib
import json
import re
import zlib
from pathlib import Path

import numpy as np

from integrations.growth_hills_data import ZONE
from integrations.growth_hills_field import BROAD, PINE, zones
from scripts.ground_survey import require

SOURCE = Path("site/generated/projects/skyline/growth")
OUTPUT = Path(".work/skyline/lab/season")
PARENT = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
HABITATS = "13a123917d85afcb2eadc0a2ba8d31cd30209d7a9b3fd3313fd39a145d48fc0f"
LABELS = ("conifer", "bamboo", "broad", "unresolved", "scrub")
ROWS = np.dtype(
    [
        ("en", "<f4", (2,)),
        ("other", "V22"),
        ("model", "u1"),
        ("packed", "u1"),
        ("seed", "<u4"),
    ]
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pinned(path, sha):
    data = path.read_bytes()
    require(digest(data) == sha, "Unexpected season input " + path.name)
    return data


def assign(codes):
    """Ambiguous or unmapped positions have no supported tree identity."""
    return np.select(
        [
            np.isin(codes, PINE),
            codes == 250105,
            np.isin(codes, BROAD),
            codes == 190000,
        ],
        [1, 2, 3, 5],
        default=4,
    ).astype("u1")


def read_rows(folder, records):
    """Verify the exact source and keep parent rows before proposal rows."""
    xy, models, order, seen = [], [], [], set()
    for record in records:
        name, n = record["file"], record["n"]
        require(
            re.fullmatch(r"[0-9a-f]{64}\.bin", name)
            and name not in seen
            and record["trees"] is True
            and record["compressed"] is True
            and n > 0
            and record["size"] == n * ROWS.itemsize,
            "Invalid tree registration",
        )
        seen.add(name)
        packet = pinned(folder / name, name[:-4])
        data = zlib.decompress(packet)
        require(
            len(packet) == record["bytes"] and len(data) == record["size"],
            "Incomplete tree packet",
        )
        entries = np.frombuffer(data, ROWS)
        require(
            np.all((entries["packed"] & 3) == 2)
            and np.all((entries["model"] >= 11) & (entries["model"] <= 23))
            and np.all(np.isfinite(entries["en"]))
            and np.all(np.floor(entries["en"] / 128) == np.asarray(record["xy"])),
            "Changed canopy form, stratum or location",
        )
        xy.append(entries["en"])
        models.append(entries["model"])
        order.append(f"{name} {n}\n")
    require(bool(order), "No tree packets")
    return np.vstack(xy), np.concatenate(models), digest("".join(order).encode("ascii"))


def build():
    meta = json.loads(pinned(SOURCE / "index.json", PARENT))
    habitat = json.loads(pinned(ZONE, HABITATS))
    records = [
        cell
        for layer in ("parent", "proposal")
        for cell in meta[layer]["cells"]
        if cell["trees"]
    ]
    positions, models, key = read_rows(SOURCE, records)
    require(len(records) == 541 and len(positions) == 52761, "Wrong canopy")
    absolute_en = positions.astype("f8") + np.asarray(meta["origin"][:2])
    source = zones(habitat["features"], absolute_en)
    codes = assign(source)
    conifers = np.isin(models, (15, 16))
    require(
        conifers.sum() == 1874 and np.all(codes[conifers] == 1),
        "Review conifer support before using this palette",
    )
    raw = codes.tobytes()
    packet = zlib.compress(raw, level=9)
    counts = {name: int(np.sum(codes == i)) for i, name in enumerate(LABELS, start=1)}
    report = {
        "schema": 1,
        "control": meta["id"],
        "frame": meta["frame"],
        "mesh": meta["mesh"],
        "parent": PARENT,
        "habitat": HABITATS,
        "credit": habitat["features"][0]["properties"]["source"],
        "terms": habitat["license"],
        "files": len(records),
        "order": key,
        "counts": counts,
        "raw": digest(raw),
        "packet": {
            "file": digest(packet) + ".bin",
            "bytes": len(packet),
            "size": len(raw),
            "compressed": True,
        },
    }
    return report, packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", default="initial")
    label = parser.parse_args().label
    require(re.fullmatch(r"[a-z][a-z0-9-]{0,31}", label), "Bad study name")
    report, packet = build()
    folder = OUTPUT if label == "initial" else OUTPUT / label
    folder.mkdir(parents=True, exist_ok=True)
    manifest = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    for file, data in [
        (report["packet"]["file"], packet),
        ("lab-autumn.json", manifest),
    ]:
        path = folder / file
        if path.exists():
            require(path.read_bytes() == data, "Use a separate replay label")
        else:
            path.write_bytes(data)
    print(digest(manifest), report["packet"], report["counts"])


if __name__ == "__main__":
    main()
