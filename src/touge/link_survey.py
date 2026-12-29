"""Prepare overlapping raw survey windows without decimating road observations."""

import hashlib
import itertools
import json
import math

import numpy as np
import shapely as sh
from shapely.ops import substring

from . import project, survey


def inputs(guide, settings, sources, folder):
    """Use the original tiles at connector and common-row locations.

    The existing clouds are also sampled for menu and preview purposes only.
    Interior fits continue to use all the original ground observations.
    """
    line = survey.route(guide)
    runs = [(r["start"], r.get("end", line.length)) for r in settings["review"]]
    sections = [
        json.loads((p / "generation.json").read_bytes())["section"] for p in sources
    ]
    for a, b in itertools.pairwise(sections):
        if a["start"] + a["length"] == b["start"]:
            runs.append((b["start"], b["start"]))
    parts = [substring(line, max(0, a - 55), min(line.length, b + 55)) for a, b in runs]
    xy = np.vstack(
        [
            survey.stations(p, np.linspace(0, p.length, math.ceil(p.length) + 1))
            for p in parts
        ]
    )
    tiles = survey.tiles(sh.union_all([p.buffer(15) for p in parts]))
    paths = [survey.fetch(code, "Ground") for code in tiles]
    raw = folder / "junctions"
    raw.mkdir(exist_ok=True, parents=True)
    key = hashlib.sha256(xy.tobytes())
    inventory = [*paths, *[p / "cloud.npz" for p in sources]]
    for f in inventory:
        key.update(str((f.name, f.stat().st_size, f.stat().st_mtime_ns)).encode())
    stamp = folder / "link.key"
    if (
        stamp.exists()
        and stamp.read_text() == key.hexdigest()
        and (raw / "cloud.npz").exists()
        and (folder / "cloud.npz").exists()
    ):
        return raw / "cloud.npz"
    print("Cropping connector ground from", len(paths), "sheets", flush=True)
    survey.crop_batches(project.batches(paths), xy, 15, raw)
    parts = []
    stats = {}
    for p in [*sources, raw]:
        stats.update(json.loads((p / "cloud.json").read_bytes()))
        with np.load(p / "cloud.npz") as cloud:
            parts.append({k: cloud[k][::16].copy() for k in ("p", "rgb", "cls")})
    np.savez(
        folder / "cloud.npz",
        **{k: np.concatenate([part[k] for part in parts]) for k in parts[0]},
    )
    survey.write_json(folder / "cloud.json", stats)
    stamp.write_text(key.hexdigest())
    return raw / "cloud.npz"
