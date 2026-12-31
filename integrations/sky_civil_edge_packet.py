"""V9 geometry cells with frozen ownership, topology and unrelated streams."""

import copy
import hashlib
import zlib

import numpy as np

from integrations import sky_civil_edge_source as src
from touge.acr import _require


def changed(original, parts):
    """Return full candidate vertex streams. Keep both windings coincident."""
    out = {s: q.copy() for s, q in original.items()}
    seen = set()
    for slot, a, b, q in parts:
        _require(
            slot in (30, 31, 32, 33, 34)
            and q.shape == (b - a, 4, 3)
            and 0 <= a < b <= len(original[slot])
            and np.isfinite(q).all(),
            "Invalid civil range",
        )
        keys = {(slot, j) for j in range(a, b)}
        _require(not keys & seen, "Conflicting civil ranges")
        seen.update(keys)
        old = original[slot][a:b]
        target = out[slot][a:b]
        if slot in (31, 34):
            _require(
                np.array_equal(old["xyz"][:, :4, :2], q[:, :, :2]), "Rail moved in plan"
            )
        if slot in (30, 32):
            _require(np.array_equal(old["xyz"][:, :2], q[:, :2]), "Moved crest")
        target["xyz"][:, :4] = target["xyz"][:, 4:] = q
        if slot in (31, 34):
            continue

        # Retain course scale in each stretched or shortened vertical strip.
        def depth(p):
            return np.linalg.norm(p[:, [2, 3]] - p[:, [1, 0]], axis=2)

        scale = depth(q) / depth(old["xyz"])
        target["uv"][:, [2, 3, 6, 7], 1] *= np.tile(scale, (1, 2))
        faces = q.astype(float)[:, src.QUAD[:2]]
        normals = np.cross(
            faces[:, :, 1] - faces[:, :, 0], faces[:, :, 2] - faces[:, :, 0]
        )
        length = np.linalg.norm(normals, axis=2, keepdims=True)
        _require(length.min() > 1.0e-7, "Collapsed wall")
        normals /= length
        align = (normals * old["normal"][:, :1]).sum(2)
        _require(np.all(align > 0), "Reversed wall")
        mid = normals.sum(1)
        mid /= np.linalg.norm(mid, axis=1, keepdims=True)
        n = np.stack([mid, normals[:, 0], mid, normals[:, 1]], axis=1)
        target["normal"][:, :4] = np.rint(n * 127).astype("i1")
        target["normal"][:, 4:] = -target["normal"][:, :4]
    return out


def replacements(original, proposed):
    """Replay the original centroid assignment even when a civil vertex moves."""
    edits = {}
    for slot, base in original.items():
        v = base.reshape(-1)
        new = proposed[slot].reshape(-1)
        if np.array_equal(v, new):
            continue
        faces = (8 * np.arange(len(base))[:, None, None] + src.QUAD).reshape(-1, 3)
        ref = np.empty(len(v), dtype=[("xyz", "<3f4"), ("id", "<u4")])
        ref["xyz"] = v["xyz"]
        ref["id"] = np.arange(len(v))
        for (i, j), records, indices in src.gv.split(ref, faces):
            take = records["id"]
            if np.array_equal(v[take], new[take]):
                continue
            key = f"{i}_{j}"
            edits.setdefault(key, {})[slot] = (v[take], new[take], indices)
    return edits


def patch(cell, raw, edits):
    """Copy unrelated part bytes verbatim. Reject any changed source indices."""
    _require(
        cell["id"] != "sky" and set(edits) <= set(src.SLOTS.values()), "Reserved slot"
    )
    part = copy.deepcopy(cell)
    data = bytearray(raw)
    offset = 0
    touched = set()
    for item in part["parts"]:
        s, n, k = item[:3]
        i = offset + n * src.gv.VERTEX.itemsize
        end = i + 4 * k
        if s in edits:
            old, new, indices = edits[s]
            _require(
                s not in touched
                and len(old) == len(new) == n
                and len(indices) == k
                and raw[offset:i] == old.tobytes()
                and raw[i:end] == indices.tobytes(),
                "Stale V9 civil registration",
            )
            _require(
                old.dtype == new.dtype == src.gv.VERTEX
                and np.all(new["slot"] == s)
                and np.array_equal(old["bgra"], new["bgra"]),
                "Changed vertex format",
            )
            data[offset:i] = new.tobytes()
            item[3:] = new["xyz"].min(0).tolist() + new["xyz"].max(0).tolist()
            touched.add(s)
        offset = end
    _require(
        touched == set(edits) and offset == len(data) == len(raw),
        "Incomplete V9 packet",
    )
    bounds = np.array([item[3:] for item in part["parts"]])
    part["box"] = bounds[:, :3].min(0).tolist() + bounds[:, 3:].max(0).tolist()
    return part, bytes(data)


def write(index, original, proposed, root):
    edits = replacements(original, proposed)
    cells = []
    for old in index["terrain"]:
        key = old["id"]
        if key not in edits:
            continue
        changes = edits.pop(key)
        raw = src.v9.packet(old)
        part, data = patch(old, raw, changes)
        packet = zlib.compress(data, 3)
        digest = hashlib.sha256(packet).hexdigest()
        dest = root / (digest + ".bin")
        if not dest.exists():
            dest.write_bytes(packet)
        part.update(file=dest.name, compressed=True, size=len(data), bytes=len(packet))
        _require(src.v9.packet(part, root) == data, "Changed civil packet")
        cells.append(
            {
                "key": key,
                "original": old["file"][:-4],
                "slots": sorted(changes),
                "cell": part,
            }
        )
    _require(not edits and cells, "Unmatched civil cell")
    return cells
