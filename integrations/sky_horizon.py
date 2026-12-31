"""Select distant, already-authored road corridor faces for local WebGL only.

The regional mesh omits the surveyed corridor. The normal 1,220 m local draw
radius can therefore expose sky under summits. Keep source packets immutable,
including their exact positions, UVs, material slots, bounds and index order.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d, minimum_filter1d

from integrations import growth_ridge_trace as trace
from touge.project import sha

OUT = Path(".work/skyline/lab/sectors/b/horizon")
INDEX = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
GROUND = (1, 2, 5, 7, 12, 13, 14)
OLD_END = 1220
STEP = 50
LOOKAHEAD = 5600
ANGLES = 360
BUCKET = 200
PADDING = 2
TOLERANCE = 0.004


def require(condition, message):
    if not condition:
        raise ValueError(message)


def registered():
    require(sha(trace.view.SITE / "index.json") == INDEX, "Expected V9 horizon input")
    doc = trace.control()
    require(doc["id"] == "bceeb93f22d4a11d", "Unexpected preview")
    tiles = [row for row in doc["terrain"] if row["id"] != "sky"]
    sky = next(row for row in doc["terrain"] if row["id"] == "sky")
    require(len(tiles) == len({r["id"] for r in tiles}) == 282, "Unregistered grid")
    drive = np.frombuffer(trace.packet(doc["drive"]), "<f8").reshape(-1, 6)
    require(len(drive) == 17491 and (np.diff(drive[:, 0]) > 0).all(), "Invalid path")
    return doc, tiles, sky, drive


def parts(desc, raw):
    """Return unchanged byte spans, rejecting malformed faces before selection."""
    offset = 0
    for part in desc["parts"]:
        slot, n, k, *box = part
        size = n * 28 + k * 4
        require(n and k and k % 3 == 0 and offset + size <= len(raw), "Truncated part")
        buf = memoryview(raw)[offset : offset + size]
        vertices = np.frombuffer(buf, trace.view.VERTEX, count=n)
        faces = np.frombuffer(buf, "<u4", count=k, offset=n * 28)
        xyz = vertices["xyz"]
        require(
            (vertices["slot"] == slot).all() and faces.max() < n, "Wrong slot or index"
        )
        require(
            np.isfinite(xyz).all()
            and np.allclose(np.r_[xyz.min(0), xyz.max(0)], box, atol=0.001, rtol=0),
            "Wrong part bounds",
        )
        offset += size
        yield part, xyz, faces.reshape(-1, 3), buf
    require(offset == len(raw), "Extra bytes after terrain packet")


def heights(vertices, spacing=5):
    """Use the upper vertex of each cell only to shortlist whole, unaltered tiles."""
    x, y = np.floor(vertices[:, :2] / spacing).astype(int).T
    order = np.lexsort((-vertices[:, 2], y, x))
    keep = np.r_[True, (np.diff(x[order]) != 0) | (np.diff(y[order]) != 0)]
    return vertices[order[keep]]


def distance(eye, boxes):
    xy = eye[:2]
    return np.linalg.norm(
        np.maximum(0, np.maximum(boxes[:, :2] - xy, xy - boxes[:, 3:5])), axis=1
    )


def candidates(eye, xyz, ids, boxes):
    """Potential line of sight in all directions, independent of the camera yaw.

    Use a weak occlusion estimate. Ignore the nearest two radial shells for
    each point, keep the lowest horizon of three neighbouring azimuths and
    allow four milliradians of additional slope. These are estimates only.
    """
    dx, dy, dz = (xyz - eye).T
    d = np.hypot(dx, dy)
    sector = (
        np.floor((np.arctan2(dy, dx) + np.pi) * ANGLES / (2 * np.pi)).astype(int)
        % ANGLES
    )
    slope = dz / np.maximum(d, 1)
    shells = LOOKAHEAD // BUCKET
    radial = np.minimum(shells, (d / BUCKET).astype(int))
    profile = np.full((shells + 1, ANGLES), -np.inf)
    valid = (d > 35) & (d <= LOOKAHEAD)
    np.maximum.at(profile, (radial[valid], sector[valid]), slope[valid])
    upper = np.maximum.accumulate(profile, axis=0)
    weak = minimum_filter1d(upper, size=3, axis=1, mode="wrap")
    maybe = (d > OLD_END - 140) & (d < LOOKAHEAD)
    maybe &= slope > weak[np.maximum(radial - 2, 0), sector] - TOLERANCE
    wanted = np.zeros(len(boxes), bool)
    wanted[ids[maybe[: len(ids)]]] = True
    wanted &= distance(eye, boxes) >= OLD_END - 80
    return wanted


def pad(rows):
    """Extend tile membership over +/-100 m to limit selection changes in turns."""
    return (
        maximum_filter1d(rows.astype(np.uint8), 1 + 2 * PADDING, axis=0, mode="nearest")
        > 0
    )


def adjacency(tiles, sky, drive):
    high = []
    for row in tiles:
        points = [v for p, v, _, _ in parts(row, trace.packet(row)) if p[0] in GROUND]
        high.append(heights(np.vstack(points)))
    distant = [v for p, v, _, _ in parts(sky, trace.packet(sky)) if p[0] == 38]
    xyz = np.vstack(high + distant).astype(float)
    ids = np.repeat(np.arange(len(tiles)), list(map(len, high)))
    boxes = np.asarray([row["box"] for row in tiles])
    guides = np.arange(0, drive[-1, 0] + STEP, STEP)
    eyes = np.column_stack([np.interp(guides, drive[:, 0], a) for a in drive[:, 1:4].T])
    eyes[:, 2] += 1.4
    return pad(np.vstack([candidates(eye, xyz, ids, boxes) for eye in eyes]))


def index_row(row):
    """Reference the registered packet by digest, omitting duplicate bytes."""
    signature = [p[:3] for p in row["parts"] if p[0] in GROUND]
    require(signature, "Missing corridor surface")
    return {
        "id": row["id"],
        "source": row["file"],
        "box": row["box"],
        "size": sum(n * 28 + k * 4 for _, n, k in signature),
        "parts": signature,
    }


def verify(manifest, tiles):
    lookup = {r["id"]: r for r in tiles}
    n = len(manifest["tiles"])
    require(len({r["id"] for r in manifest["tiles"]}) == n, "Duplicate tile")
    used = set()
    for selected in manifest["adjacent"]:
        require(
            selected == sorted(set(selected)) and all(0 <= j < n for j in selected),
            "Invalid visibility address",
        )
        used.update(selected)
    require(used == set(range(n)), "Unreferenced terrain")
    for record in manifest["tiles"]:
        tile = lookup[record["id"]]
        require(record == index_row(tile), "Changed slot, terrain or bounds")


def generate(label):
    require(re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", label), "Choose a fresh study label")
    doc, tiles, sky, drive = registered()
    adj = adjacency(tiles, sky, drive)
    active = adj.any(0)
    folder = OUT / label
    folder.mkdir(parents=True, exist_ok=False)
    table = [index_row(tiles[i]) for i in np.flatnonzero(active)]
    keep = adj[:, active]
    manifest = {
        "schema": 1,
        "id": doc["id"],
        "frame": doc["frame"],
        "mesh": doc["mesh"],
        "index": INDEX,
        "sky": sky["file"],
        "drive": doc["drive"]["file"],
        "step": STEP,
        "near_end": OLD_END,
        "lookahead": LOOKAHEAD,
        "slots": list(GROUND),
        "tiles": table,
        "adjacent": [np.flatnonzero(row).tolist() for row in keep],
    }
    verify(manifest, tiles)
    file = folder / "lab-horizon.json"
    file.write_bytes((json.dumps(manifest, separators=(",", ":")) + "\n").encode())
    size = np.array([r["size"] for r in table])
    tris = np.array([sum(p[2] // 3 for p in r["parts"]) for r in table])

    def stats(a):
        return dict(
            zip(("median", "p90", "peak"), np.percentile(a, [50, 90, 100]).tolist())
        )

    receipt = {
        "sha256": sha(file),
        "tiles": len(table),
        "manifest_bytes": file.stat().st_size,
        "packet_bytes": 0,
        "active": stats(keep.sum(1)),
        "geometry_bytes": stats(keep @ size),
        "triangles_before_frustum": stats(keep @ tris),
    }
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    verify(json.loads(file.read_bytes()), tiles)
    print(json.dumps(receipt))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("label")
    generate(cli.parse_args().label)
