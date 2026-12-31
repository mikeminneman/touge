"""Read the two immutable V9 packets back independently. No new output files."""

import json

import numpy as np

from integrations import sky_civil_edge_source as src
from integrations.sky_civil_edge_survey import WALL
from touge.acr import _require
from touge.project import sha

INDEX = "1833f2c7c00110e2c19a2c67579cee087810ac4e94c9cd8afa036b81559ba46e"
KEYS = {"-1_-10", "0_-10"}
SLOTS = {30, 32, 33}


def different(control, trial, raw, data):
    _require(
        control["id"] == trial["id"] and len(control["parts"]) == len(trial["parts"]),
        "Cell mismatch",
    )
    off = 0
    for before, after in zip(control["parts"], trial["parts"], strict=True):
        s, n, k = before[:3]
        _require(before[:3] == after[:3], "Changed topology")
        end = off + 28 * n
        top = end + 4 * k
        _require(raw[end:top] == data[end:top], "Changed indices")
        if s not in SLOTS:
            _require(
                before == after and raw[off:end] == data[off:end],
                "Changed protected stream",
            )
        else:
            old, new = [
                np.frombuffer(buf, src.gv.VERTEX, n, off) for buf in (raw, data)
            ]
            _require(
                np.all(new["slot"] == s) and np.array_equal(old["bgra"], new["bgra"]),
                "Changed binding",
            )
            _require(
                after[3:] == new["xyz"].min(0).tolist() + new["xyz"].max(0).tolist(),
                "Wrong bounds",
            )
            yield s, old, new
        off = top
    _require(off == len(raw) == len(data), "Truncated cell")


def restore(q, take, records, seen):
    again = seen[take]
    _require(
        np.array_equal(q[take[again]], records[again]), "Discontinuous cell copies"
    )
    q[take] = records
    seen[take] = True


def verify():
    file = src.HOME / "index.json"
    doc = json.loads(src.gv.checked(file, INDEX))
    survey = json.loads(src.gv.checked(src.HOME / "survey.json", doc["survey_sha256"]))
    control = src.v9.registered()[0]
    _require(
        sha(src.MESH) == src.gv.MESH
        and control["id"] == doc["control"]
        and doc["vertexStride"] == 28,
        "Stale control",
    )
    selected = {row["key"]: row for row in doc["cells"]}
    _require(len(doc["cells"]) == 2 and set(selected) == KEYS, "Missing wall half")
    layers = {}
    for old in control["terrain"]:
        if old["id"] not in KEYS:
            continue
        item = selected[old["id"]]
        new = item["cell"]
        _require(
            item["original"] + ".bin" == old["file"]
            and item["group"] == "plinth_hypothesis",
            "Stale source",
        )
        for s, a, b in different(
            old, new, src.v9.packet(old), src.v9.packet(new, src.HOME)
        ):
            layers[old["id"], s] = (a, b)
    r = next(row for row in survey["runs"] if row["id"] == WALL)
    quads = {}
    counts = {}
    copies = 0
    for s in sorted(SLOTS):
        v, f = src.section(s)
        out = v.copy()
        seen = np.zeros(len(v), bool)
        cell = np.floor(v["xyz"][f, :2].mean(1) / 128).astype(int)
        for key in sorted(KEYS):
            mask = (cell == list(map(int, key.split("_")))).all(1)
            take = np.unique(f[mask])
            old, new = layers[key, s]
            _require(np.array_equal(v[take], old), "Unexpected original section")
            copies += int(seen[take].sum())
            restore(out, take, new, seen)
        editable = np.zeros(len(out) // 8, bool)
        for slot, i, j in r["trial"]["ranges"]:
            if slot == s:
                editable[i:j] = True
        moved = (out != v).reshape(-1, 8).any(1)
        _require(np.array_equal(moved, editable), "Shared or missing strip")
        q = out["xyz"].reshape(-1, 8, 3)
        _require(np.array_equal(q[:, :4], q[:, 4:]), "Separated wall sides")
        if s in (30, 32):
            _require(
                np.array_equal(q[:, :2], v["xyz"].reshape(-1, 8, 3)[:, :2]),
                "Changed crest",
            )
        quads[s] = q
        counts[s] = int(moved.sum())
    _, i, j = r["parts"][0]
    lip = quads[33][i:j]
    ledge = np.vstack([quads[s][a:b] for s, a, b in r["parts"][2::6]])
    face = np.vstack([quads[s][a:b] for s, a, b in r["parts"][1::6]])
    _require(
        np.array_equal(lip[:, :2], ledge[:, :2])
        and np.array_equal(ledge[:, 2:4], face[:, 2:4])
        and np.array_equal(lip[:-1, 1], lip[1:, 0])
        and np.array_equal(face[:-1, 2], face[1:, 3]),
        "Open plinth joint",
    )
    return {"quads": counts, "cell_copies": copies, "paired_knots": len(lip) + 1}


if __name__ == "__main__":
    print(verify())
