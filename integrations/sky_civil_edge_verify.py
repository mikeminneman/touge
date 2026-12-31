"""Read-only check of all three optional V9 registrations and their original controls."""

import json
from collections import Counter

import numpy as np

from integrations import sky_civil_edge_check as check
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone as stone
from integrations import sky_civil_edge_stone_mesh as mosaic
from integrations import sky_civil_edge_stone_packet as packet
from integrations import sky_civil_edge_stone_sight as sight
from integrations import sky_civil_edge_stone_view as view
from integrations import sky_civil_edge_toe as toe
from touge.acr import _require

STONE = "f490c96f63fbb55b0203eb4960d1a6e9e7891950c8859c361a055b54a27133f5"
TOE = "fa4fc39ee3be53508ef182aa2c094083a7d5a1b8a890e7d672da0fc328036a61"


def contents(root, pin, index):
    doc = json.loads(src.gv.checked(root / "index.json", pin))
    survey = json.loads(src.gv.checked(root / "survey.json", doc["survey_sha256"]))
    _require(
        doc["control"] == index["id"]
        and doc["vertexStride"] == 28
        and all(doc[k] == index[k] for k in ("mesh", "cell", "frame", "origin")),
        "Stale registration",
    )
    return doc["cells"], survey


def terrain_change(before, after, raw, data, expected):
    _require(
        before["id"] == after["id"] and len(before["parts"]) == len(after["parts"]),
        "Unrelated cell",
    )
    seen = Counter()
    off = 0
    for p, q in zip(before["parts"], after["parts"], strict=True):
        s, n, k = p[:3]
        top = off + 28 * n
        end = top + k * 4
        _require(p[:3] == q[:3] and data[top:end] == raw[top:end], "Changed topology")
        if s in (1, 12, 13):
            a, b = [np.frombuffer(buf, src.gv.VERTEX, n, off) for buf in (raw, data)]
            take = a != b
            _require(
                q[3:] == b["xyz"].min(0).tolist() + b["xyz"].max(0).tolist(),
                "Invalid bounds",
            )
            for row, new in zip(a[take], b[take], strict=True):
                key = tuple(row["xyz"].tolist())
                _require(
                    key in expected
                    and expected[key] == float(new["xyz"][2])
                    and np.array_equal(row["xyz"][:2], new["xyz"][:2])
                    and row.tobytes()[15:] == new.tobytes()[15:],
                    "Non-soil edit",
                )
                seen[key] += 1
            for xyz in a["xyz"][~take]:
                _require(tuple(xyz.tolist()) not in expected, "Stranded soil copy")
        else:
            _require(p == q and raw[off:top] == data[off:top], "Protected slot")
        off = end
    _require(off == len(raw) == len(data), "Incomplete file")
    return seen


def verify():
    results = check.verify()
    idx = src.v9.registered()[0]
    plinth, _ = contents(src.HOME, check.INDEX, idx)
    cells, report = contents(toe.OUT, TOE, idx)
    specs = report["measurements"]
    edits = {tuple(p): h for *p, h in specs["cuts_EN_oldU_newU"]}
    seen = Counter()
    for original, new in zip(plinth, cells, strict=True):
        a, b = original["cell"], new["cell"]
        _require(
            original["original"] == new["original"]
            and new["group"] == "toe_hypothesis",
            "Wrong toe source",
        )
        seen.update(
            terrain_change(
                a, b, src.v9.packet(a, src.HOME), src.v9.packet(b, toe.OUT), edits
            )
        )
    _require(
        len(seen) == specs["changed_vertices"]
        and seen.total() == specs["serialized_copies"],
        "Missing terrain contact",
    )
    results.update(toe_vertices=len(seen), toe_copies=seen.total())
    cells, report = contents(stone.OUT, STONE, idx)
    (entry,) = cells
    _, rows, mesh = cut.control()
    packet.gate(rows)
    (control,) = [c for c in idx["terrain"] if c["id"] == packet.KEY]
    raw = src.v9.packet(control)
    test = entry["cell"]
    data = src.v9.packet(test, stone.OUT)
    n = report["unchanged_prefix_bytes"]
    _require(
        entry["original"] == packet.PIN
        and raw[:n] == data[:n]
        and raw[n:] == packet.tail(mesh)
        and test["parts"][:-1] == control["parts"][:-2],
        "Unauthorized southern replacement",
    )
    v = np.frombuffer(data, src.gv.VERTEX, report["new_faces"] * 3, n)
    x = np.frombuffer(data, "<u4", offset=n + v.nbytes)
    _require(
        np.array_equal(x, np.arange(len(v))) and (v["slot"] == 30).all(),
        "Invalid masonry",
    )
    mosaic.sealed(v)
    rays = sight.registered()
    start = 0
    for case in report["cases"]:
        end = start + case["mesh"]["faces"] * 3
        q = v["xyz"][start:end].reshape(-1, 3, 3).astype(float)
        _require(
            not sight.contacts(q, rays, 0.255) and sight.road(q) > 0.25,
            "Obstructed view",
        )
        start = end
    _require(
        start == len(v) and view.views(idx, v) == report["views"],
        "Stale camera comparison",
    )
    results.update(
        stone_faces=len(v) // 3, rays=len(rays), cameras=len(report["views"])
    )
    return results


if __name__ == "__main__":
    print(verify())
