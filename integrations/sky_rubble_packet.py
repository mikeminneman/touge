"""Rebind one cell to the original wall alternative and a local, split earth surface."""

import hashlib
import zlib
from collections import Counter

import numpy as np

from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone_mesh as stone
from integrations import sky_civil_edge_toe_fit as tf
from integrations import sky_civil_edge_wall as wall
from touge.acr import _require

SLOTS = {1, 12}


def parts(cell, raw):
    off = 0
    for name, count, n, *_ in cell["parts"]:
        v = np.frombuffer(raw, src.gv.VERTEX, count, off)
        off += 28 * count
        f = np.frombuffer(raw, "<u4", n, off).reshape(-1, 3)
        off += 4 * n
        _require(np.all(v["slot"] == name) and f.max() < count, "Cell topology")
        yield name, v, f
    _require(len(raw) == off, "Cell length")


def masonry(v, index):
    """Keep the exact relief. Use a dark mineral joint behind the raised stones."""
    dark, patches = stone.palette(index)
    use = np.all(v["uv"] == dark.astype("f4"), axis=1)
    _require(use.sum() == 312, "Wrong mortar range")
    out = v.copy()
    # A quiet, neutral patch. Prefer subregions around the lower middle
    # of the same authored material for the joint behind the projecting faces.
    out["uv"][use] = patches[len(patches) // 30]
    _require(
        np.array_equal(out["xyz"], v["xyz"]) and (out["slot"] == 30).all(),
        "Displaced relief",
    )
    return out


def identity(slot, q):
    return int(slot), np.ascontiguousarray(q, dtype="<f4").tobytes()


def normals(xyz, children, hidden):
    # Omit the backs of the near-vertical concealed return from exposed normals.
    a = tf.normals(xyz, children[~hidden])
    missing = np.linalg.norm(a, axis=1) < 0.5
    a[missing] = tf.normals(xyz, children)[missing]
    return np.rint(a * 127).astype("i1")


def rewritten(slot, v, f, lookup, old, xyz, normal, tri, children, owners, indices):
    new = v.copy()
    moved = np.flatnonzero(xyz[: len(old), 2] != old[:, 2])
    keys = {old[i].astype("f4").tobytes(): i for i in moved}
    replace = np.array([keys.get(p.tobytes(), -1) for p in v["xyz"]])
    use = replace >= 0
    new["xyz"][use] = xyz[replace[use]]
    new["normal"][use] = normal[replace[use]]
    parent = np.array([lookup.pop(identity(slot, t), -1) for t in v["xyz"][f]])
    change = parent >= 0
    _require(change.any() and not use[f[~change]].any(), "Unregistered shared vertex")
    rows = parent[change]
    # UVs and painted terrain attributes belong to the individual parent.
    # Share XYZ and normals across parent, material and duplicated seams.
    table = np.zeros(len(tri), dtype=int)
    table[rows] = np.flatnonzero(change)
    child_ids = np.flatnonzero(np.isin(owners, rows))
    ids = children[child_ids]
    src_face = owners[child_ids]
    unique, remap = np.unique(
        np.c_[np.repeat(src_face, 3), ids.ravel()], axis=0, return_inverse=True
    )
    face, point = unique.T
    original = point < len(old)
    add = ~original
    out = np.empty(len(point), dtype="<u4")
    where = indices[face[original]] == point[original, None]
    _require((where.sum(1) == 1).all(), "Parent lost corner")
    out[original] = f[table[face[original]], where.argmax(1)]
    out[add] = len(v) + np.arange(add.sum())
    extra = np.empty(add.sum(), src.gv.VERTEX)
    extra["xyz"] = xyz[point[add]]
    extra["slot"] = slot
    extra["normal"] = normal[point[add]]
    corner = v[f[table[face[add]]]]
    weights = wall.bary(extra["xyz"][:, :2].astype(float), tri[face[add]])
    # Very thin triangles can round a point just across an edge in plan.
    # Keep all interpolated attributes inside the source palette.
    weights = np.maximum(weights, 0)
    weights /= weights.sum(1)[:, None]
    extra["uv"] = np.einsum("ij,ijk->ik", weights, corner["uv"])
    extra["bgra"] = np.rint(np.einsum("ij,ijk->ik", weights, corner["bgra"]))
    points = np.r_[new, extra]
    faces = np.vstack([f[~change], out[remap].reshape(-1, 3)])
    _require(
        np.array_equal(points["xyz"][faces[len(f) - len(rows) :]], xyz[ids]),
        "Split registration",
    )
    _require(len(np.unique(faces)) == len(points), "Unused soil vertex")
    return (
        points,
        faces,
        {
            "parents": len(rows),
            "children": len(ids),
            "added_vertices": len(extra),
            "moved_copies": int(use.sum()),
        },
    )


def compose(cell, raw, index, tri, slots, old, indices, xyz, children, owners, hidden):
    moved = np.any(old != xyz[: len(old)], axis=1)
    changed = (np.bincount(owners) > 1) | moved[indices].any(1)
    _require(np.isin(slots[changed], list(SLOTS)).all(), "Unexpected parent")
    lookup = {identity(slots[i], tri[i]): int(i) for i in np.flatnonzero(changed)}
    _require(len(lookup) == changed.sum(), "Ambiguous parent key")
    normal = normals(xyz, children, hidden)
    data = bytearray()
    revised = []
    report = {}
    for slot, v, f in parts(cell, raw):
        if slot in SLOTS:
            v, f, report[slot] = rewritten(
                slot, v, f, lookup, old, xyz, normal, tri, children, owners, indices
            )
        elif slot == 30:
            v = masonry(v, index)
        revised.append(
            [slot, len(v), f.size, *v["xyz"].min(0).tolist(), *v["xyz"].max(0).tolist()]
        )
        data.extend(v.tobytes())
        data.extend(f.tobytes())
    _require(not lookup and set(report) == SLOTS, "Unmatched split")
    box = np.array([row[3:] for row in revised])
    new = {
        "id": cell["id"],
        "parts": revised,
        "box": [*box[:, :3].min(0).tolist(), *box[:, 3:].max(0).tolist()],
        "compressed": True,
        "size": len(data),
    }
    return new, bytes(data), report


def verify(base, raw, cell, data, tri, slots, xyz, children, owners):
    # Replay all affected and unaffected triangle positions, independent of
    # vertex reindexing. Check all unrelated sections as original byte strings.
    for a, b in zip(parts(base, raw), parts(cell, data), strict=True):
        slot, v, f = a
        name, q, ids = b
        _require(slot == name, "Renumbered material")
        if slot not in SLOTS:
            _require(np.array_equal(ids, f), "Changed object topology")
            if slot != 30:
                _require(v.tobytes() == q.tobytes(), "Unrelated slot")
            else:
                _require(
                    all(
                        np.array_equal(v[key], q[key])
                        for key in ("xyz", "normal", "slot", "bgra")
                    ),
                    "Stone geometry changed",
                )
                stone.sealed(q)
            continue
        expected = Counter(t.tobytes() for t in v["xyz"][f])
        expected.subtract(t.astype("f4").tobytes() for t in tri[slots == slot])
        expected.update(
            t.astype("f4").tobytes() for t in xyz[children[slots[owners] == slot]]
        )
        actual = Counter(t.tobytes() for t in q["xyz"][ids])
        _require(expected == actual, "Unexpected ground change")


def write(folder, entry, part, data):
    compressed = zlib.compress(data, 3)
    path = folder / (hashlib.sha256(compressed).hexdigest() + ".bin")
    if not path.exists():
        path.write_bytes(compressed)
    part.update(file=path.name, bytes=len(compressed))
    _require(src.v9.packet(part, folder) == data, "Packet drift")
    return {
        "key": entry["key"],
        "original": entry["original"],
        "group": "rubble_hypothesis",
        "slots": [1, 12, 30, 31, 34],
        "cell": part,
    }
