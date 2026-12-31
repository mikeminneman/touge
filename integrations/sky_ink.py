"""Recover local widths from paired V9 white-marking edges for the private renderer.

Use only simple uninterrupted strips, bounded by the driving surface on
both sides. The page stores coefficients for a coverage filter, never a
second surface, a new alignment, a paint decal or a physical correction.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import zlib
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from scripts.growth_view import VERTEX

BASE = Path("site/generated/projects/skyline/growth")
OUT = Path(".work/skyline/lab/ink")
IDENTITY = "bceeb93f22d4a11d"
ORIGIN = [-512, -8704]
BLOCKS = (576, 1120)
WIDTH = 2048


def sha(buf):
    return hashlib.sha256(buf).hexdigest()


def boundary(faces, *, host=False):
    """Find ordered, exterior edges of upward-facing triangles."""
    edges = np.stack((faces, np.roll(faces, -1, axis=1)), axis=2).reshape(-1, 2, 3)
    key = keys(edges)
    _, first, count = np.unique(key, return_index=True, return_counts=True)
    # Some asphalt junctions have extra interior joins. Never accept a host
    # edge unless it occurs exactly once. Paint itself must be manifold.
    if not host and np.any(count > 2):
        raise ValueError("Unexpected nonmanifold road")
    return edges[first[count == 1]]


def keys(edges):
    """Bit-identical XYZ, independent of direction."""
    ordered = np.ascontiguousarray(edges, dtype="<f4").copy()
    ordered[ordered == 0] = 0
    pair = ordered.view("V12").reshape(-1, 2)
    swap = pair.view("S12")[:, 0] > pair.view("S12")[:, 1]
    ordered[swap] = ordered[swap, ::-1]
    return ordered.reshape(-1, 6).view("V24").ravel()


def scan(root=BASE):
    data = json.loads((root / "index.json").read_bytes())
    if data["id"] != IDENTITY or VERTEX.itemsize != 28:
        raise ValueError("Unexpected registration")
    layers = {2: [], 6: [], 11: []}
    for cell in data["terrain"]:
        if not any(p[0] in layers for p in cell["parts"]):
            continue
        raw = (root / cell["file"]).read_bytes()
        if cell["file"] != sha(raw) + ".bin":
            raise ValueError("Changed source cell")
        buf = zlib.decompress(raw)
        off = 0
        for slot, n, m, *_ in cell["parts"]:
            if slot in layers:
                v = np.frombuffer(buf, VERTEX, n, offset=off)
                ix = np.frombuffer(buf, "<u4", m, offset=off + n * 28).reshape(-1, 3)
                if not (v["slot"] == slot).all() or ix.max() >= n:
                    raise ValueError("Bad road part")
                layers[slot].append(v["xyz"][ix])
            off += n * 28 + m * 4
        if off != len(buf):
            raise ValueError("Unexpected geometry stride")
    return {k: np.concatenate(q) for k, q in layers.items()}


def paired(layers):
    paint = layers[6].astype(float)
    if np.any(
        np.cross(paint[:, 1] - paint[:, 0], paint[:, 2] - paint[:, 0])[:, 2] <= 0
    ):
        raise ValueError("Reversed paint")
    e = boundary(layers[6])
    k = keys(e)
    host = np.zeros(len(e), dtype=np.uint8)
    for s in (2, 11):
        i = np.isin(k, keys(boundary(layers[s], host=True)))
        if np.any(host[i]):
            raise ValueError("Ambiguous neighbour")
        host[i] = s
    return e[:, :, :2].astype(float), host


def cloud(edges, host):
    d = edges[:, 1] - edges[:, 0]
    length = np.linalg.norm(d, axis=1)
    if np.min(length) <= 0:
        raise ValueError("Zero edge")
    count = np.ceil(length / 0.15).astype(int)
    ids = np.repeat(np.arange(len(length)), count)
    along = (np.arange(len(ids)) - (np.cumsum(count) - count)[ids] + 0.5) / count[ids]
    samples = edges[ids, 0] + d[ids] * along[:, None]
    t = d[ids] / length[ids, None]
    return samples, t, host[ids]


def fit(points, tree, pts, tan, materials):
    """Fit a pair of finite flanks. Reject gaps, bends with poor fits and junctions."""
    _, ix = tree.query(points, k=1)
    t = tan[ix]
    n = t[:, ::-1] * [-1, 1]
    # The first edge has white on its left. Both flanks have to carry
    # a nearly constant offset and opposite direction across the window.
    mid = pts[ix] + 0.075 * n
    dst, ids = tree.query(mid, k=72)
    # A short isolated run can contain fewer than 72 samples. The query
    # pads its result with out-of-range indices and infinite distances.
    valid = np.isfinite(dst)
    ids = np.where(valid, ids, 0)
    v = pts[ids] - mid[:, None]
    h = materials[ids]
    x = np.sum(v * t[:, None], axis=2)
    y = np.sum(v * n[:, None], axis=2)
    facing = np.sum(tan[ids] * t[:, None], axis=2)
    window = valid & (np.abs(x) < 1.08) & (np.abs(y) < 0.41)
    ok = (dst[:, -1] > 1.15) & ~np.any(
        window & ((h == 0) | (np.abs(facing) < 0.99)), axis=1
    )

    def flank(sign):
        m = window & (sign * facing > 0)
        count = np.maximum(1, m.sum(axis=1))
        lo = np.min(np.where(m, x, np.inf), axis=1)
        hi = np.max(np.where(m, x, -np.inf), axis=1)
        avg = np.sum(m * y, axis=1) / count
        err = np.max(np.where(m, np.abs(y - avg[:, None]), 0), axis=1)
        good = (lo < -0.89) & (hi > 0.89) & (err < 0.013) & (count >= 12)
        # Both sides of a centre line must be deck. A marginal line may
        # have a continuous outer apron on one side.
        apron = np.any(m & (h == 11), axis=1)
        good &= ~(apron & np.any(m & (h == 2), axis=1))
        return avg, apron, good

    near, left, good = flank(1)
    far, right, more = flank(-1)
    half = (far - near) * 0.5
    ok &= good & more & (half >= 0.045) & (half <= 0.126) & ~(left & right)
    # Signed normal always points toward the darker narrow apron where present.
    dist = np.sum((points - mid) * n, axis=1) - (near + far) * 0.5
    sign = np.where(left, -1.0, 1.0)
    coeff = np.column_stack(
        [n * sign[:, None], dist * sign, np.where(left | right, -half, half)]
    )
    return ok, coeff


def field(edges, host):
    pts, tan, materials = cloud(edges, host)
    tree = cKDTree(pts)
    ids = np.unique(np.floor(pts - np.asarray(ORIGIN)).astype(int), axis=0)
    around = np.indices((4, 4)).reshape(2, -1).T - 1
    knots = np.unique((ids[:, None] + around).reshape(-1, 2), axis=0)
    keep = tree.query(knots + ORIGIN, k=1)[0] < 1.52
    knots = knots[keep]
    gathered = []
    for j in range(0, len(knots), 4096):
        grid = knots[j : j + 4096]
        ok, coef = fit(grid + ORIGIN, tree, pts, tan, materials)
        gathered.append(np.column_stack((grid[ok], coef[ok])))
    return np.concatenate(gathered)


def pack(nodes):
    grid = nodes[:, :2].astype(int)
    if np.any(grid < 0) or np.any(grid // 8 >= BLOCKS):
        raise ValueError("Outside paint extent")
    macro, mapping = np.unique(grid // 8, axis=0, return_inverse=True)
    nhead = BLOCKS[0] * BLOCKS[1] // 4
    count = nhead + 64 * len(macro)
    buffer = np.zeros(((count + WIDTH - 1) // WIDTH * WIDTH, 4), dtype="<f4")
    header = buffer[:nhead].reshape(BLOCKS[1], BLOCKS[0])
    header[macro[:, 1], macro[:, 0]] = nhead + np.arange(len(macro)) * 64
    at = nhead + mapping.ravel() * 64 + grid[:, 0] % 8 + (grid[:, 1] % 8) * 8
    if len(np.unique(at)) != len(at):
        raise ValueError("Duplicate paint location")
    buffer[at] = nodes[:, 2:]
    return buffer.reshape(-1, WIDTH, 4)


def create(root=BASE):
    layers = scan(root)
    e, host = paired(layers)
    nodes = field(e, host)
    data = pack(nodes)
    raw = data.tobytes()
    compressed = zlib.compress(raw, 6)
    m = json.loads((root / "index.json").read_bytes())
    report = {
        "version": 1,
        "id": m["id"],
        "mesh": m["mesh"],
        "frame": m["frame"],
        "size": [WIDTH, len(data)],
        "blocks": BLOCKS,
        "origin": ORIGIN,
        "sites": len(nodes),
        "edges": len(e),
        "deck": int(np.sum(host == 2)),
        "apron": int(np.sum(host == 11)),
        "raw": sha(raw),
        "packet": {
            "file": sha(compressed) + ".bin",
            "bytes": len(compressed),
            "size": len(raw),
            "compressed": True,
        },
    }
    return report, compressed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    doc, payload = create()
    content = (json.dumps(doc, sort_keys=True, indent=2) + "\n").encode()
    print(sha(content), doc)
    for name, b in [(doc["packet"]["file"], payload), ("lab-ink.json", content)]:
        if args.verify:
            if (OUT / name).read_bytes() != b:
                raise ValueError("Changed " + name)
        else:
            OUT.mkdir(exist_ok=True, parents=True)
            (OUT / name).write_bytes(b)


if __name__ == "__main__":
    main()
