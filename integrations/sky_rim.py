"""Survey the final display boundary and close exact one-metre vista drops only.

Local ENU metres at the V9 origin. Neither the primary mesh nor collision
is rewritten. The only published object is an optional sidecar for localhost.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations.growth_audit_source import SOURCE
from integrations.growth_audit_summit import SIGHT_PIN
from integrations.growth_ridge_trace import DRIVE, TERRAIN, packet
from integrations.sky_horizon_probe import intersects
from scripts.ground_survey import require
from scripts.growth_view import SITE
from touge.project import sha

CONTROL = "bceeb93f22d4a11d"
MESH = "6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"
FRAME = "a4d5ebe7fbf8424ccc68"
OUT = Path(".work/skyline/lab/paint-diagnosis")
GROUND = {1, 5, 12, 13, 14}
ROAD = {2, 3, 6, 7, 9, 10, 11}
VERTEX = np.dtype(
    [
        ("p", "<f4", (3,)),
        ("n", "i1", (3,)),
        ("slot", "u1"),
        ("uv", "<f4", (2,)),
        ("color", "u1", (4,)),
    ]
)


def register(doc):
    canonical = json.dumps(
        doc["terrain"], sort_keys=True, separators=(",", ":")
    ).encode()
    require(
        doc["drive"]["file"] == DRIVE + ".bin"
        and doc["id"] == CONTROL
        and doc["mesh"] == MESH
        and doc["frame"] == FRAME
        and doc["origin"] == [43072.8238889594, -82134.17447920142, 907.9273217012517]
        and hashlib.sha256(canonical).hexdigest() == TERRAIN,
        "Different V9 terrain",
    )


def parts(desc):
    raw = packet(desc)
    at = 0
    for slot, n, k, *_ in desc["parts"]:
        vertices = np.frombuffer(raw, VERTEX, n, at)
        at += 28 * n
        indices = np.frombuffer(raw, "<u4", k, at).reshape(-1, 3)
        at += 4 * k
        require(
            np.all(vertices["slot"] == slot) and indices.max() < n,
            "Changed geometry binding",
        )
        yield slot, vertices, indices
    require(at == len(raw), "Unused geometry bytes")


def singleton(edges):
    """Remove interior edges using XYZ equality, including material split copies."""
    points, mapped = np.unique(edges.reshape(-1, 3), axis=0, return_inverse=True)
    key = np.sort(mapped.reshape(-1, 2), axis=1)
    unique, n = np.unique(key, axis=0, return_counts=True)
    return points[unique[n == 1]]


def extract(doc):
    tiles = []
    deck = []
    far = []
    faces = []
    at = 0
    for item in doc["terrain"]:
        near = []
        for slot, vertices, indices in parts(item):
            if slot == 38:
                far.append(vertices)
                faces.append(indices + at)
                at += len(vertices)
            elif slot in GROUND:
                near.append(vertices["p"][indices])
            elif slot in ROAD:
                deck.append(vertices["p"].copy())
        if near:
            tris = np.concatenate(near)
            tiles.append(singleton(tris[:, [[0, 1], [1, 2], [2, 0]]]))
    return (
        singleton(np.concatenate(tiles)),
        np.concatenate(far),
        np.concatenate(faces),
        np.concatenate(deck),
    )


def pair(rim, verts, faces):
    """Find a shared XY edge, including a covered face with a retained neighbor."""
    # Use XY only for lookup. Accept both endpoints only after checking the
    # exact drawing coordinates and expected vertical difference.
    z = verts["p"]
    edge_ids = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    # Select only edges that might touch the corridor.
    pix = {tuple(p[:2]) for p in rim.reshape(-1, 3)}
    keep = np.asarray([tuple(p[:2]) in pix for p in z])
    table = defaultdict(list)
    eps = keep[edge_ids].all(1)
    for i, j in edge_ids[eps]:
        a, b = tuple(z[i, :2]), tuple(z[j, :2])
        if a == b:
            continue
        key = (a, b) if a < b else (b, a)
        table[key].append((i, j) if a < b else (j, i))
    chosen = []
    top = []
    stats = defaultdict(int)
    reasons = []
    for row in rim:
        a, b = tuple(row[0, :2]), tuple(row[1, :2])
        options = table.get((a, b), [])
        if not options:
            reasons.append("no_edge")
            continue
        candidates = verts[np.array(options)]
        if not np.all(candidates["p"] == candidates["p"][0]):
            reasons.append("ambiguous")
            continue
        delta = row[:, 2].astype(float) - candidates[0]["p"][:, 2]
        if np.all(delta == 0):
            reasons.append("level")
            continue
        if np.any((delta != 0) & (delta != 1)):
            reasons.append("other_height")
            continue
        if (
            a >= b
            or np.linalg.norm(candidates[0]["uv"][1] - candidates[0]["uv"][0]) > 0.01
        ):
            reasons.append("material_seam")
            continue
        chosen.append(candidates[0])
        top.append(row)
        reasons.append("eligible")
        stats[len(options)] += 1
    return (
        np.asarray(top, dtype="<f4").reshape(-1, 2, 3),
        np.asarray(chosen, dtype=VERTEX).reshape(-1, 2),
        np.array(reasons),
        stats,
    )


def protected(doc):
    file = SOURCE / "sight.bin"
    require(sha(file) == SIGHT_PIN, "Different protected sightlines")
    rays = np.fromfile(file, "<f8").reshape(100609, 2, 3)
    rays[:, :, 2] -= doc["origin"][2]
    return rays


def screen(top, low, rays, pad=0.25):
    # Conservative, no thinning. Group boxes, then individual pairs.
    pts = np.concatenate([top.astype(float), low["p"].astype(float)], axis=1)
    origin = rays[:, 0]
    delta = rays[:, 1] - origin
    hits = []

    def visit(idx, row):
        box = np.r_[pts[idx].min((0, 1)), pts[idx].max((0, 1))]
        active = row[intersects(origin[row], delta[row], box, margin=pad + 1.0e-7)]
        if len(active) == 0:
            return
        if len(idx) < 2:
            hits.extend((int(idx[0]), int(i)) for i in active)
            return
        axis = np.argmax(box[3:5] - box[:2])
        ordered = idx[pts[idx, :, axis].mean(axis=1).argsort(kind="stable")]
        half = len(idx) // 2
        visit(ordered[:half], active)
        visit(ordered[half:], active)

    visit(np.arange(len(pts)), np.arange(len(rays)))
    return np.array(hits, dtype=int).reshape(-1, 2)


def horizontal_bound(top, samples, max_step):
    """Lower bound on distance to a connected path via nearest end samples."""
    xy = top[:, :, :2].astype(float)
    distance = cKDTree(samples).query(xy.mean(axis=1))[0]
    half_span = 0.5 * np.linalg.norm(xy[:, 1] - xy[:, 0], axis=1)
    return distance - half_span - 0.5 * max_step


def triangles(top, low):
    require(len(top) > 0 and len(top) == len(low), "Missing rim pairs")
    require(
        np.all(np.isfinite(top)) and np.array_equal(top[:, :, :2], low["p"][:, :, :2]),
        "Non-vertical rim",
    )
    delta = top[:, :, 2].astype(float) - low["p"][:, :, 2]
    require(
        ((delta == 0) | (delta == 1)).all() and (delta.sum(1) > 0).all(),
        "Unmatched rim height",
    )
    require(
        np.all(low["slot"] == 38) and np.all(np.isfinite(low["uv"])),
        "Expected vista attributes",
    )
    require(
        np.all(np.linalg.norm(top[:, 0, :2] - top[:, 1, :2], axis=1) > 0.001),
        "Zero width rim",
    )
    upper = low.copy()
    upper["p"] = top
    # No independent surface samples. The normal, material, colour and UV
    # are inherited from the lower edge. A coincident endpoint needs one face.
    corners = np.concatenate([low, upper], axis=1)
    tri = corners[:, [[0, 1, 2], [2, 1, 3]]]
    return tri[delta != 0]


def encode(top, low):
    """Use the ordinary 28-byte vertex stream and uint32 triangle indices."""
    tri = triangles(top, low)
    # Both triangles on each paired edge must stay in the same visible group.
    midpoint = (tri["p"][:, :, :2].min(axis=1) + tri["p"][:, :, :2].max(axis=1)) * 0.5
    groups = np.floor(midpoint / 128).astype(int)
    chunks = []
    parts = []
    for cell in np.unique(groups, axis=0):
        local = tri[np.all(groups == cell, axis=1)]
        v, idx = np.unique(local.reshape(-1), return_inverse=True)
        require(
            np.array_equal(v[idx].reshape(local.shape), local),
            "Different packed rim vertices",
        )
        box = np.r_[v["p"].min(0), v["p"].max(0)].tolist()
        parts.append([38, len(v), idx.size, *box])
        chunks.extend([v.tobytes(), idx.astype("<u4").tobytes()])
    return b"".join(chunks), parts


def canonical(value):
    return json.dumps(
        value, separators=(",", ":"), sort_keys=True, allow_nan=False
    ).encode()


def build(doc):
    register(doc)
    rim, verts, faces, deck = extract(doc)
    top, low, reason, counts = pair(rim, verts, faces)
    require(len(top) > 0, "No matched pairs")
    drive = np.frombuffer(packet(doc["drive"]), "<f8").reshape(-1, 6)[:, 1:3]
    step = np.linalg.norm(np.diff(drive, axis=0), axis=1).max()
    clearance = horizontal_bound(top, drive, step)
    require(
        step < 1 and clearance.min() > 55, "Proposed wall reaches the immediate drive"
    )
    nearest_vertex = horizontal_bound(top, deck[:, :2], 0)
    require(nearest_vertex.min() > 30, "Proposed wall close to a road vertex")
    rays = protected(doc)
    hit = screen(top, low, rays)
    keep = np.ones(len(top), bool)
    keep[hit[:, 0]] = False
    # Repeat after filtering. No old visibility decisions can exempt an edge.
    require(not len(screen(top[keep], low[keep], rays)), "Sightline clearance")
    raw, parts_info = encode(top[keep], low[keep])
    compressed = zlib.compress(raw, 3)
    key = hashlib.sha256(compressed).hexdigest()
    summary = {
        "reference": len(rim),
        "classes": dict(
            zip(
                *[i.tolist() for i in np.unique(reason, return_counts=True)],
                strict=True,
            )
        ),
        "source_incidence": dict(counts),
        "drive_bound_m": round(float(clearance.min()), 5),
        "deck_vertex_bound_m": round(float(nearest_vertex.min()), 5),
        "rays": SIGHT_PIN,
        "summit": 69960,
        "water": 30649,
        "pad_m": 0.25,
        "held_summit": len(np.unique(hit[hit[:, 1] < 69960, 0])),
        "held_water": len(np.unique(hit[hit[:, 1] >= 69960, 0])),
        "held": int((~keep).sum()),
        "accepted": int(keep.sum()),
        "faces": sum(r[2] // 3 for r in parts_info),
        "vertices": sum(r[1] for r in parts_info),
    }
    files = [[r["id"], r["file"]] for r in doc["terrain"]]
    desc = {
        "version": 1,
        "control": CONTROL,
        "frame": FRAME,
        "mesh": MESH,
        "drive": DRIVE,
        "files": hashlib.sha256(canonical(files)).hexdigest(),
        "report": summary,
        "packet": {
            "id": "vista-rim",
            "file": key + ".bin",
            "size": len(raw),
            "bytes": len(compressed),
            "compressed": True,
            "parts": parts_info,
        },
    }
    return (
        desc,
        compressed,
        {
            "top": top,
            "low": low,
            "keep": keep,
            "hits": hit,
            "boundary": rim,
            "reason": reason,
        },
    )


def immutable(file, raw):
    if file.exists():
        require(file.read_bytes() == raw, "Different existing " + file.name)
    else:
        with file.open("xb") as fp:
            fp.write(raw)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local",
        action="store_true",
        help="also write the optional localhost manifest and packet",
    )
    cli = parser.parse_args()
    doc = json.loads((SITE / "index.json").read_bytes())
    desc, compressed, arrays = build(doc)
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT / "pairs.npz", **arrays)
    raw = canonical(desc)
    for directory in [OUT, SITE] if cli.local else [OUT]:
        immutable(directory / desc["packet"]["file"], compressed)
        immutable(directory / "lab-rim.json", raw)
    print(
        hashlib.sha256(raw).hexdigest(),
        len(raw),
        desc["packet"]["file"],
        len(compressed),
    )
    print(json.dumps(desc["report"], indent=2))


if __name__ == "__main__":
    run()
