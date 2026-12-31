"""The optional toe carries the exact two plinth cells with soil Z and normal changes."""

import copy
import hashlib
import json
import zlib
from collections import Counter

import numpy as np

from integrations import sky_civil_edge_check as check
from integrations import sky_civil_edge_grade as grade
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_toe_fit as fit
from touge.acr import _require


def lip(index, r, doc):
    # Read the registered comparison back, including both copies at x = 0.
    v, f = src.section(33)
    out = v.copy()
    seen = np.zeros(len(v), bool)
    cell = np.floor(v["xyz"][f, :2].mean(1) / 128).astype(int)
    for item in doc["cells"]:
        key = item["key"]
        (old,) = [row for row in index["terrain"] if row["id"] == key]
        mask = (cell == list(map(int, key.split("_")))).all(1)
        take = np.unique(f[mask])
        for slot, _, y in check.different(
            old, item["cell"], src.v9.packet(old), src.v9.packet(item["cell"], src.HOME)
        ):
            if slot == 33:
                check.restore(out, take, y, seen)
    _, a, b = r["parts"][0]
    _require(seen.reshape(-1, 8)[a:b].all(), "Missing toe")
    return grade.edges(out["xyz"].reshape(-1, 8, 3)[a:b])


def change(cell, raw, vertices, after, normal):
    """Return the whole packet, plus every touched original face for independent replay."""
    part = copy.deepcopy(cell)
    data = bytearray(raw)
    offset = 0
    seen = []
    changes = {}
    records = []
    for item in part["parts"]:
        slot, n, k = item[:3]
        old = np.frombuffer(raw, src.gv.VERTEX, n, offset)
        updated = np.frombuffer(data, src.gv.VERTEX, n, offset)
        offset += 28 * n
        ids = np.frombuffer(raw, "<u4", k, offset).reshape(-1, 3)
        offset += k * 4
        if slot not in src.GROUND:
            continue
        lookup = np.array([vertices.get(q.tobytes(), -1) for q in old["xyz"]])
        use = lookup >= 0
        if not use.any():
            continue
        _require(slot in fit.SLOTS, "Protected soil copy")
        selected = lookup[use]
        changes[slot] = int(use.sum())
        seen.extend(selected)
        updated["xyz"][use, 2] = after[selected, 2]
        updated["normal"][use] = normal[selected]
        _require(np.array_equal(updated["xyz"][use], after[selected]), "Moved plan")
        faces = ids[use[ids].any(1)]
        records.extend((slot, tri.tobytes()) for tri in old["xyz"][faces])
        item[3:] = updated["xyz"].min(0).tolist() + updated["xyz"].max(0).tolist()
    _require(offset == len(data) and changes, "No eligible cell")
    bounds = np.array([item[3:] for item in part["parts"]])
    part["box"] = bounds[:, :3].min(0).tolist() + bounds[:, 3:].max(0).tolist()
    return part, bytes(data), changes, seen, records


def key(slot, q):
    return int(slot), np.ascontiguousarray(q, dtype="<f4").tobytes()


def archive(folder, index, d, xyz, after, faces, slots):
    changed = np.flatnonzero(xyz[:, 2] != after[:, 2])
    vertices = {xyz[i].astype("<f4").tobytes(): i for i in changed}
    normals = fit.normals(after, faces)
    _require(
        len(vertices) == len(changed) and (normals[changed, 2] > 0).all(),
        "Ambiguous soil knot",
    )
    normal = np.rint(127 * normals).astype("i1")
    expected = Counter(
        key(s, xyz[f])
        for s, f in zip(slots, faces, strict=True)
        if np.any(xyz[f, 2] != after[f, 2])
    )
    rows = []
    total = []
    registered = {row["id"]: row for row in index["terrain"]}
    for entry in d["cells"]:
        original = registered[entry["key"]]
        _require(original["file"] == entry["original"] + ".bin", "Changed original")
        plinth = entry["cell"]
        raw = src.v9.packet(plinth, src.HOME)
        part, data, changes, seen, records = change(
            plinth, raw, vertices, after, normal
        )
        expected.subtract(records)
        total.extend(seen)
        packet = zlib.compress(data, 3)
        file = folder / (hashlib.sha256(packet).hexdigest() + ".bin")
        if not file.exists():
            file.write_bytes(packet)
        part.update(file=file.name, bytes=len(packet))
        _require(src.v9.packet(part, folder) == data, "Stale soil packet")
        rows.append(
            {
                "key": entry["key"],
                "original": entry["original"],
                "slots": sorted(set(changes) | set(entry["slots"])),
                "group": "toe_hypothesis",
                "cell": part,
            }
        )
    _require(
        not any(expected.values())
        and set(total) == set(changed)
        and {r["key"] for r in rows} == check.KEYS,
        "Omitted soil copy or face",
    )
    return rows, len(total)


def registered():
    check.verify()
    return json.loads(src.gv.checked(src.HOME / "index.json", check.INDEX))
