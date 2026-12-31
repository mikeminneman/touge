"""Derive a preview wetness field from the local Skyline Detailed road TIN.

No elevation edits. Positions are local east, north and up in metres at the
registered stage datum. Only the spill test reads actual elevation differences
as a possible depth. Runoff strength is a relative display signal.
"""

import argparse
import hashlib
import json
import re
import zlib
from heapq import heapify, heappop, heappush
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.ndimage import gaussian_filter
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve_triangular
from scipy.spatial import cKDTree

SOURCE = Path("site/generated/projects/skyline/growth")
ROOT = Path(".work/skyline/lab/drainage")
V9 = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
TRIALS = {
    "plinth": "1833f2c7c00110e2c19a2c67579cee087810ac4e94c9cd8afa036b81559ba46e",
    "toe": "fa4fc39ee3be53508ef182aa2c094083a7d5a1b8a890e7d672da0fc328036a61",
    "stone": "f490c96f63fbb55b0203eb4960d1a6e9e7891950c8859c361a055b54a27133f5",
    "rubble": "7cf2f586f8867eafe48187dc0126325092ba51d23fb6a7eae07ee47c14fc378e",
}
# Include the apron, drains, ochre flanks and red panels in continuity checks.
# Their existing shaders and any unrelated hardware remain untouched.
LINK = (2, 6, 7, 8, 9, 10, 11)
DRAW = (2, 6, 11)
SHELTER = (26, 35)
ROW = np.dtype(
    [("xyz", "<f4", (3,)), ("normal", "i1", (3,)), ("slot", "u1"), ("other", "V12")]
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified(file, pin):
    data = file.read_bytes()
    require(digest(data) == pin, f"Changed Skyline packet {file.name}")
    return data


def packet(record):
    name = record["file"]
    require(re.fullmatch("[a-f0-9]{64}[.]bin", name), "Invalid terrain filename")
    data = verified(SOURCE / name, name[:-4])
    require(len(data) == record["bytes"], "Changed terrain packet length")
    raw = zlib.decompress(data) if record["compressed"] else data
    require(len(raw) == record["size"], "Changed expanded terrain length")
    return raw


def parts(record, raw):
    start = 0
    for slot, n, count, *_ in record["parts"]:
        end = start + n * 28 + count * 4
        if slot in LINK + SHELTER:
            points = np.frombuffer(raw, dtype=ROW, count=n, offset=start)
            faces = np.frombuffer(
                raw, dtype="<i4", count=count, offset=start + n * 28
            ).reshape(-1, 3)
            require(
                (points["slot"] == slot).all()
                and np.isfinite(points["xyz"]).all()
                and faces.min() >= 0
                and faces.max() < n,
                "Invalid pavement part",
            )
            yield slot, points["xyz"], faces, digest(raw[start:end])
        start = end
    require(start == len(raw), "Trailing terrain bytes")


def verify_cell(ref, other):
    # Allow a changed offset into a larger tile, never a changed order of road
    # vertices, any road triangle or the shelter used for rainfall.
    require(ref == other, "Replacement changes road or roof data")


def read_surface(meta):
    points = []
    faces = []
    slots = []
    files = []
    roofs = []
    entries = []
    base = 0
    known = {}
    for tile, record in enumerate(meta["terrain"]):
        if not any(part[0] in LINK + SHELTER for part in record["parts"]):
            continue
        proof = []
        rendered = []
        for s, p, f, sha in parts(record, packet(record)):
            proof.append((s, sha))
            if s in SHELTER:
                roofs.append(p[f])
                continue
            points.append(p.copy())
            faces.append(f + base)
            slots.append(np.full(len(f), s, np.uint8))
            files.append(np.full(len(f), tile, np.int32))
            if s in DRAW:
                rendered.append((s, base, len(p)))
            base += len(p)
        versions = [record["file"]]
        known[record["id"]] = (proof, versions)
        if rendered:
            entries.append((record["id"], versions, rendered))
    for trial, pin in TRIALS.items():
        doc = json.loads(verified(SOURCE / ("lab-" + trial + ".json"), pin))
        for row in doc["cells"]:
            record = row["cell"]
            expected, versions = known[record["id"]]
            require(versions[0] == row["original"] + ".bin", "Wrong trial parent")
            verify_cell(
                expected, [(s, sha) for s, _, _, sha in parts(record, packet(record))]
            )
            versions.append(record["file"])
    return (*(np.concatenate(a) for a in (points, faces, slots, files, roofs)), entries)


def topology(vertices, faces, slots, tiles):
    # Exact float32 triplets weld duplicated material, chart and tile corners.
    raw = np.ascontiguousarray(vertices, dtype="<f4")
    _, idx, ids = np.unique(
        raw.view("V12").ravel(), return_index=True, return_inverse=True
    )
    xyz = raw[idx].astype(float)
    ids = ids.astype(np.int32)
    n = len(xyz)
    f = ids[faces]

    def key(a, b):
        return np.minimum(a, b).astype(np.int64) * n + np.maximum(a, b)

    a, b, c = f.T
    edges = np.concatenate([key(a, b), key(b, c), key(c, a)])
    order = np.argsort(edges)
    combined = edges[order]
    starts = np.r_[0, np.diff(combined).nonzero()[0] + 1]
    count = np.diff(np.r_[starts, len(edges)])
    first = order[starts] % len(f)
    last = order[starts + count - 1] % len(f)
    keys = combined[starts]
    u = (keys // n).astype(np.int32)
    v = (keys % n).astype(np.int32)
    rim = np.unique(np.r_[u[count == 1], v[count == 1]])
    masks = np.zeros(n, np.uint16)
    for s in LINK:
        masks[f[slots == s].ravel()] |= 1 << s
    shared = (masks & (masks - 1)) > 0
    stats = {
        "vertices": len(vertices),
        "nodes": n,
        "triangles": len(f),
        "outlets": len(rim),
        "multi": int((count > 2).sum()),
        "materials": int(shared.sum()),
        "white": int((shared & (masks & 64 != 0)).sum()),
        "tile_edges": int(np.sum(tiles[first] != tiles[last])),
        "material_edges": int(np.sum(slots[first] != slots[last])),
    }
    return xyz, f, ids, masks, u, v, rim, stats


def shelter(p, triangles):
    # Intersect vertical rays with the actual kerbs, booths and roofs, keeping
    # vegetation and uncertain heights out of this registration.
    a, b, c = triangles.astype(float).transpose(1, 0, 2)
    b -= a
    c -= a
    div = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]
    use = np.nonzero(np.abs(div) > 1e-8)[0]
    if not len(use):
        return np.zeros(len(p), bool)
    tree = sh.STRtree(sh.polygons(triangles[use, :, :2]))
    i, j = tree.query(sh.points(p[:, :2]), predicate="intersects")
    j = use[j]
    x, y = (p[i, :2] - a[j, :2]).T
    m = (x * c[j, 1] - y * c[j, 0]) / div[j]
    n = (y * b[j, 0] - x * b[j, 1]) / div[j]
    depth = a[j, 2] + m * b[j, 2] + n * c[j, 2] - p[i, 2]
    blocked = np.zeros(len(p), bool)
    blocked[i[(depth > 0.04) & (depth < 18)]] = True
    return blocked


def basins(z, u, v, rim):
    """Lowest outlet head for a vertex on the unmodified triangular surface."""
    adjacency = csr_matrix(
        (np.ones(len(u) * 2, np.uint8), (np.r_[u, v], np.r_[v, u])),
        shape=(len(z), len(z)),
    )
    filled = np.full(len(z), np.inf)
    filled[rim] = z[rim]
    heap = [(float(z[i]), int(i)) for i in rim]
    heapify(heap)
    indexes = adjacency.indices
    starts = adjacency.indptr
    while heap:
        level, i = heappop(heap)
        for j in indexes[starts[i] : starts[i + 1]]:
            if filled[j] != np.inf:
                continue
            new = max(level, float(z[j]))
            filled[j] = new
            heappush(heap, (new, int(j)))
    require(np.isfinite(filled).all(), "Pavement component has no open edge")
    return filled, adjacency


def specific(p, f, u, v, open_nodes, blocked):
    # Every triangle contributes its plan area in thirds at its corners.
    n = len(p)
    a, b, c = (p[col, :2] for col in f.T)
    b -= a
    c -= a
    area = np.abs(b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]) * 0.5
    vertex_area = np.bincount(f.ravel(), weights=np.repeat(area / 3, 3), minlength=n)
    del a, b, c, area
    outlet = np.zeros(n, bool)
    outlet[open_nodes] = True
    # Water can only run downhill. A short diagonal cannot take priority
    # merely by being a centimetre away. Each lower neighbour receives a
    # fraction proportional to grade. Open edges release all incoming flow.
    descending = p[u, 2] > p[v, 2]
    start, end = np.where(descending, u, v), np.where(descending, v, u)
    drop = p[start, 2] - p[end, 2]
    valid = (drop > 0.0) & ~outlet[start]
    start, end, drop = start[valid], end[valid], drop[valid]
    length = np.hypot(p[start, 0] - p[end, 0], p[start, 1] - p[end, 1])
    tilt = np.minimum(0.36, drop / np.maximum(0.035, length))
    total = np.bincount(start, weights=tilt, minlength=n)
    weights = tilt / total[start]
    order = np.argsort(-p[:, 2], kind="stable")
    rank = np.empty(n, np.int32)
    rank[order] = np.arange(n, dtype=np.int32)
    flow = csr_matrix((-weights, (rank[end], rank[start])), shape=(n, n))
    source = vertex_area * (~blocked)
    thru = spsolve_triangular(flow, source[order], lower=True, unit_diagonal=True)[rank]
    require(
        np.isclose(thru[total == 0].sum(), source.sum(), rtol=1e-10),
        "Unbalanced drainage paths",
    )
    volume = thru[start] * weights

    def halves(w):
        return 0.5 * (
            np.bincount(start, w, minlength=n) + np.bincount(end, w, minlength=n)
        )

    return vertex_area, halves(volume * length), halves(volume * drop), source


def kernel(xy, columns, step=0.25, sigma=0.52):
    # Smooth world-anchored area and discharge, without averaging geometry.
    # Separate blocks with a complete halo avoid an empty 36 million cell raster.
    radius = int(np.ceil(3 * sigma / step))
    span = 512
    ij = xy / step
    sums = np.full_like(columns, np.nan, dtype=float)
    # Linear scatter and gather, each output uses the same global lattice.
    lo = np.floor(ij).astype(np.int32)
    blend = ij - lo
    page = lo // span
    tree = cKDTree(lo)
    for r in np.unique(page, axis=0):
        offset = r * span - radius - 1
        edge = span + 2 * radius + 4
        ids = np.asarray(
            tree.query_ball_point(
                r * span + span // 2, span // 2 + radius + 1, p=np.inf
            )
        )
        k = lo[ids] - offset
        j = np.all((k >= radius + 1) & (k < radius + 1 + span), axis=1)
        flat = k[:, 0] + k[:, 1] * edge
        x, y = blend[ids].T
        corners = (
            (flat, (1 - x) * (1 - y)),
            (flat + 1, x * (1 - y)),
            (flat + edge, (1 - x) * y),
            (flat + edge + 1, x * y),
        )
        for channel in range(columns.shape[1]):
            src = columns[ids, channel]
            splat = sum(
                np.bincount(c, src * w, minlength=edge * edge) for c, w in corners
            )
            filtered = gaussian_filter(
                splat.reshape(edge, edge), sigma / step, radius=radius, mode="constant"
            ).ravel()
            sums[ids[j], channel] = sum(filtered[c[j]] * w[j] for c, w in corners)
    require(np.isfinite(sums).all(), "Invalid spatial kernel")
    return sums


def waterline(z, level, adj, blocked):
    # The deepest point stores at most 8 mm in the preview. Keep a common
    # horizontal level inside each connected depression, including a signed
    # depth on its outer dry corners for correct linear interpolation.
    ids = np.where((level - z) > 0.0001)[0]
    head = np.full(len(z), -np.inf)
    groups, labels = connected_components(adj[ids][:, ids], directed=False)
    for label in range(groups):
        part = ids[labels == label]
        require(np.ptp(level[part]) < 1e-7, "Unequal spill levels in connected pool")
        if blocked[part].any():
            continue
        pool = min(level[part[0]], z[part].min() + 0.008)
        members = np.r_[part, adj[part].indices]
        np.maximum.at(head, members, pool)
    return np.maximum(-0.056, head - z), groups


def measure(p, f, slots, u, v, rim, blocked, masks):
    z = p[:, 2]
    level, adj = basins(z, u, v, rim)
    storage, groups = waterline(z, level, adj, blocked)
    area, flow, drop, source = specific(p, f, u, v, rim, blocked)
    a, q, d, exposed = kernel(p[:, :2], np.stack([area, flow, drop, source], axis=-1)).T
    require((a > 0).all(), "Isolated road corner")
    pitch = d / np.maximum(1e-8, q)
    potential = np.cbrt((q / a) / np.maximum(0.01, pitch))
    damp = 0.5 + 0.39 * np.log2(np.maximum(0.01, potential) / 5.5)
    damp = np.clip(damp, 0, 1) * (0.16 + 0.84 * exposed / a)
    # Keep the original weather behaviour at every untreated material edge.
    neighbour = (masks & sum(1 << s for s in LINK if s not in DRAW)) != 0
    rows = np.column_stack((np.clip(damp, 0, 1) * 255, (storage + 0.056) * 255 / 0.064))
    field = np.rint(np.clip(rows, 0, 255)).astype("u1")
    field[neighbour] = [128, 0]
    review = {
        "closed": groups,
        "held": int((level - z > 0.0001).sum()),
        "shielded": int(blocked.sum()),
        "potential": np.percentile(potential, [5, 50, 95]).round(5).tolist(),
        "positive": int((field[:, 1] >= 224).sum()),
        "flow": int((field[:, 0] > 192).sum()),
        "supported_m2": round(area.sum(), 3),
        "sky_m2": round(source.sum(), 3),
    }
    return field, review


def pack(field, ids, entries):
    data = bytearray()
    cells = []
    for name, versions, parts in entries:
        layout = []
        for slot, base, count in parts:
            rows = field[ids[base : base + count]]
            require(len(rows) == count and rows.shape[1] == 2, "Missing road vertices")
            layout.append([slot, count, len(data)])
            data.extend(rows.tobytes())
        cells.append([name, versions, layout])
    return cells, bytes(data)


def generate(folder):
    meta = json.loads(verified(SOURCE / "index.json", V9))
    points, faces, slots, tiles, roofs, entries = read_surface(meta)
    p, f, ids, masks, u, v, rim, stats = topology(points, faces, slots, tiles)
    require(
        (len(p), len(f), stats["tile_edges"], stats["white"], stats["multi"])
        == (617745, 1142802, 4500, 212038, 1),
        "Road continuity changed",
    )
    field, review = measure(p, f, slots, u, v, rim, shelter(p, roofs), masks)
    cells, data = pack(field, ids, entries)
    require(len(data) == 926521 * 2, "Unexpected road field length")
    payload = zlib.compress(data, 6)
    file = digest(payload) + ".bin"
    meta = {
        "schema": 1,
        "id": meta["id"],
        "frame": meta["frame"],
        "mesh": meta["mesh"],
        "parent": V9,
        "cells": cells,
        "packet": {
            "file": file,
            "size": len(data),
            "bytes": len(payload),
            "compressed": True,
        },
    }
    document = (json.dumps(meta, separators=(",", ":")) + "\n").encode()
    receipt = {
        **stats,
        **review,
        "sha256": digest(document),
        "payload": file,
        "bytes": len(payload),
        "tiles": len(cells),
    }
    folder.mkdir(parents=True, exist_ok=False)
    (folder / file).write_bytes(payload)
    (folder / "receipt.json").write_bytes(
        (json.dumps(receipt, indent=2) + "\n").encode()
    )
    (folder / "lab-runoff.json").write_bytes(document)
    print(receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label")
    label = parser.parse_args().label
    require(re.fullmatch("[a-z][a-z0-9_-]{0,39}", label), "Invalid study label")
    generate(ROOT / label)
