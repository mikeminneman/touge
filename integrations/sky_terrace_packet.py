"""Paired shelf registration over the exact accepted V9 bench cell and low layer."""

import json
import struct
from collections import Counter

import numpy as np

from integrations import sky_bench as bench
from integrations import sky_bench_mats as mats
from integrations import sky_civil_edge_source as src
from integrations import sky_rubble_packet as packet
from touge.acr import _require

ROWS = (*range(9314, 9321), 9322, 9440)
SLOTS = (1, 12, 13)


def read(index, roots):
    parent = json.loads(src.gv.checked(bench.OUT / "index.json", bench.PIN))
    overlay = json.loads(
        src.gv.checked(bench.OUT / "roots.json", parent["roots_sha256"])
    )
    cell = next(c for c in index["proposal"]["cells"] if c["file"] == mats.FILE)
    raw = src.v9.packet(cell)
    _require(
        overlay["file"] == mats.FILE
        and overlay["raw_sha256"] == mats.digest(raw)
        and overlay["patched_sha256"] == mats.digest(mats.patch(raw, overlay["rows"]))
        and index["mats"]["sha256"] == src.gv.MAT_SHA,
        "Unregistered bench plants",
    )
    models = json.loads(src.v9.packet(index["mats"]["lod"]))

    def mat(i):
        r = mats.INSTANCE.unpack_from(raw, mats.INSTANCE.size * i)
        matches = np.flatnonzero((roots == [r[0], r[1], r[10]]).all(1))
        _require(
            len(matches) == 1 and r[12] in (26, 28) and r[13] == 28,
            "Unexpected low mat",
        )
        return matches[0], mats.Mat(r, models[r[12] - 26])

    move = np.zeros(len(roots), bool)
    items = []
    for i in ROWS:
        n, plant = mat(i)
        items.append(plant)
        move[n] = True
    fixed = mat(9482)[0]
    _require(move.sum() == len(ROWS) and not move[fixed], "Back-bank hold")
    return raw, overlay, items, move, fixed


def pair(raw, old, rows):
    _require(tuple(item["row"] for item in rows) == ROWS, "Unregistered terrace rows")
    _require(old["raw_sha256"] == mats.digest(raw), "Unexpected plant source")
    prior = mats.patch(raw, old["rows"])
    _require(mats.digest(prior) == old["patched_sha256"], "Changed ledge plants")
    data = bytearray(prior)
    for row in rows:
        off = row["row"] * mats.INSTANCE.size
        r = mats.INSTANCE.unpack_from(prior, off)
        z = row["z"]
        _require(
            r[12] in (26, 28)
            and r[13] == 28
            and (row["x"], row["y"], row["old"], row["model"], row["seed"])
            == (*r[:3], r[12], r[-1])
            and float(np.float32(z)) == z
            and 0 < r[2] - z < 0.700,
            "Unregistered plant edit",
        )
        struct.pack_into("<f", data, off + 8, z)
    combined = sorted([*old["rows"], *rows], key=lambda r: r["row"])
    _require(
        len({r["row"] for r in combined}) == len(combined), "Overlapping plant edits"
    )
    return {**old, "patched_sha256": mats.digest(data), "rows": combined}


def overlay(raw, prior, items, delta):
    rows = []
    for i, m, d in zip(ROWS, items, delta, strict=True):
        r = m.record
        rows.append(
            {
                "row": i,
                "seed": r[-1],
                "model": r[12],
                "x": r[0],
                "y": r[1],
                "old": r[2],
                "z": float(np.float32(r[2] - d)),
            }
        )
    return pair(raw, prior, rows), np.array([r["old"] - r["z"] for r in rows])


def verify(base, raw, cell, data, tri, slots, xyz, children, owners, changed):
    _require(
        base["box"] == cell["box"] and base["id"] == cell["id"] == "25_-66",
        "Changed cell bounds",
    )
    for a, b in zip(packet.parts(base, raw), packet.parts(cell, data), strict=True):
        slot, v, f = a
        name, q, ids = b
        _require(slot == name, "Renumbered slot")
        if slot not in SLOTS:
            _require(
                v.tobytes() == q.tobytes() and f.tobytes() == ids.tobytes(),
                "Unrelated geometry or masonry",
            )
            continue
        # All unchanged faces, including the entire earlier bench, must keep
        # complete vertex attributes and winding as well as the original positions.
        removed = {t.astype("<f4").tobytes() for t in tri[changed & (slots == slot)]}
        keep = np.array([t.tobytes() not in removed for t in v["xyz"][f]])
        prefix = ids[: keep.sum()]
        _require(
            (~keep).sum() == len(removed)
            and np.array_equal(f[keep], prefix)
            and v[f[keep]].tobytes() == q[prefix].tobytes(),
            "Changed protected parent",
        )
        expected = Counter(
            t.astype("<f4").tobytes()
            for t in xyz[children[changed[owners] & (slots[owners] == slot)]]
        )
        _require(
            expected == Counter(t.tobytes() for t in q["xyz"][ids[keep.sum() :]]),
            "Incorrect shelf faces",
        )


def compose(
    cell, raw, tri, slots, old, indices, xyz, children, owners, hidden, changed
):
    _require(set(slots[changed]) == set(SLOTS), "Wrong terrace slots")
    lookup = {
        packet.identity(slots[i], tri[i]): int(i) for i in np.flatnonzero(changed)
    }
    _require(len(lookup) == changed.sum(), "Ambiguous parent")
    normal = packet.normals(xyz, children, hidden)
    out = bytearray()
    revised = []
    cost = {}
    for slot, v, f in packet.parts(cell, raw):
        if slot in SLOTS:
            v, f, cost[slot] = packet.rewritten(
                slot, v, f, lookup, old, xyz, normal, tri, children, owners, indices
            )
        revised.append(
            [slot, len(v), f.size, *v["xyz"].min(0).tolist(), *v["xyz"].max(0).tolist()]
        )
        out.extend(v.tobytes())
        out.extend(f.tobytes())
    _require(not lookup, "Unmatched edit")
    box = np.array([r[3:] for r in revised])
    new = {
        "id": cell["id"],
        "parts": revised,
        "box": [*box[:, :3].min(0).tolist(), *box[:, 3:].max(0).tolist()],
        "compressed": True,
        "size": len(out),
    }
    data = bytes(out)
    verify(cell, raw, new, data, tri, slots, xyz, children, owners, changed)
    return new, data, cost
