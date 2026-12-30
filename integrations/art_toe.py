"""Reversible WebGL-only shade attributes for the surveyed grass bank."""

import hashlib
import json
import os
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from integrations import art_bank as bank
from integrations import art_review as ar
from scripts import ground_survey as gs
from scripts.ground_survey import require
from touge import art_toe, ground_art, ground_finish
from touge.project import sha

CONFIG = Path("routes/skyline.art-toe.toml")
ROOT = ar.WEB / "art-toe"


def trial():
    cfg = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    folder = ar.WEB / "art-pass" / cfg["ground"]
    model = ar.pinned(folder / "index.json", cfg["index"])
    rules, _, road, _, _, holds = ar.bind()
    require(
        cfg["frame"] == model["frame"] == rules["frame"]
        and model["summary"]["rules"] == sha(ar.RECIPE)
        and model["registration"] == rules["pin"]["mesh"],
        "Wrong toe study",
    )
    grid, field, reg = gs.reopen(ar.SURVEY, "skyline", gs.folder("skyline"))
    require(reg["cache_sha256"] == rules["pin"]["evidence"], "Stale toe evidence")
    origin = np.array(rules["origin"])
    raw = {}
    parts = []
    sizes = []
    for key in ("mixed", "grass"):
        v, f = bank.read(folder, model, key)
        if key == "grass":
            require(not v["mix"].any(), "Prior verge colour data in use")
        raw[key] = v["xyz"], f
        parts.append(v["xyz"])
        sizes.append(len(v))
    v, inv = np.unique(np.vstack(parts), axis=0, return_inverse=True)
    inv = inv.ravel()
    joined = np.vstack([raw["mixed"][1], raw["grass"][1] + sizes[0]])
    faces = inv[joined]
    active = np.zeros(len(inv), bool)
    active[joined.ravel()] = True
    _, register, _, _ = ground_art.project(road, v[:, :2] + origin[:2])
    locked = ground_finish.safe_section(register, rules["hold"]) == 0
    for shapes, radius in holds.values():
        hit = ground_finish.protected_faces(v, faces, shapes, radius)
        locked[faces[hit].ravel()] = True
    result, audit = art_toe.finish(v, faces, road, origin, grid, field, cfg, locked)
    values = result[inv]
    values[~active] = 0
    masks = {
        key: (p.view("u1"), None)
        for key, p in zip(raw, np.split(values, [sizes[0]]), strict=True)
    }
    checks = ar.verify_masks(raw, masks, holds)
    ids = np.flatnonzero(values[:, 3]).astype("<u4")
    records = np.column_stack((ids, values.view("<u4").ravel()[ids])).astype("<u4")
    blob = records.tobytes()
    block = {
        "version": 1,
        "recipe": sha(CONFIG),
        "frame": cfg["frame"],
        "ground": model["id"],
        "proof": audit,
        "checks": checks,
        "slots": sizes,
        "entries": len(ids),
        "bytes": len(blob),
        "sha256": hashlib.sha256(blob).hexdigest(),
    }
    master = (
        json.dumps(block, allow_nan=False, sort_keys=True, indent=2).encode() + b"\n"
    )
    digest = hashlib.sha256(master).hexdigest()
    dest = ROOT / digest[:16]
    dest.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as scratch:
        for name, data in [("bank.bin", blob), ("index.json", master)]:
            target = dest / name
            if target.exists():
                require(target.read_bytes() == data, "Changed toe review")
            else:
                src = Path(scratch) / name
                src.write_bytes(data)
                os.replace(src, target)
    print(digest, master.decode())


if __name__ == "__main__":
    trial()
