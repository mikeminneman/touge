"""Preview-only signed distance across the registered V9 trajectory.

The centre is the drive guide. No lane borders, wheel paths or repairs are inferred.
Coordinates are local east and north metres. Elevations and geometry pass untouched.
"""

import json
import zlib
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import sky_runoff as wet
from integrations.sky_horizon import parts
from integrations.sky_runoff import digest, require
from scripts.growth_view import VERTEX

HOME = Path(".work/skyline/lab/course")
ALTERNATES = {
    **wet.TRIALS,
    "bench": "5dc888deb69b5030572867d02d7518709134ea8ca220641c62e6ca63ba94004a",
    "terrace": "e3b0230969d3a7ede35487e00a0966efb78bf1f19b07eb8f71b890d2dd76f575",
}
SLOTS = (2, 11)


class Guide:
    def __init__(self, xy):
        require(np.all(np.isfinite(xy)) and len(xy) > 1, "Missing drive")
        self.points = np.asarray(xy, dtype=float)
        self.segments = np.diff(self.points, axis=0)
        self.length2 = np.sum(self.segments**2, axis=1)
        require(self.length2.min() > 0, "Zero-length guide section")
        self.ends = cKDTree(self.points)
        self.midpoints = cKDTree(self.points[:-1] + self.segments * 0.5)
        self.limit = np.sqrt(self.length2.max()) * 0.5

    def lateral(self, xy):
        """Test every segment which can improve on the nearest drive vertex."""
        result = np.empty(len(xy))
        for start in range(0, len(xy), 16384):
            p = np.asarray(xy[start : start + 16384], dtype=float)
            bound = self.ends.query(p)[0] + self.limit + 1e-7
            bins = self.midpoints.query_ball_point(p, bound)
            counts = np.fromiter(map(len, bins), int, count=len(bins))
            ids = np.concatenate(bins).astype(int)
            rows = np.repeat(np.arange(len(p)), counts)
            seg = self.segments[ids]
            v = p[rows] - self.points[ids]
            factor = np.clip(np.sum(seg * v, axis=1) / self.length2[ids], 0, 1)
            gap = v - factor[:, None] * seg
            score = np.sum(gap * gap, axis=1)
            best = np.lexsort((ids, score, rows))[np.cumsum(counts) - counts]
            right = seg[best, ::-1] * [1, -1]
            sign = np.where(np.sum(right * gap[best], axis=1) >= 0, 1, -1)
            result[start : start + len(p)] = np.sqrt(score[best]) * sign
        return result


def encode(distance):
    # Keep zero free for all other surfaces and disabled vertex arrays.
    code = np.rint(distance / 0.04) + 128
    require(np.all((code >= 1) & (code <= 255)), "Lateral coordinate out of range")
    return code.astype(np.uint8)


def section(record):
    proof = []
    for row, xyz, ids, buf in parts(record, wet.packet(record)):
        slot, n, count = row[:3]
        if slot not in SLOTS:
            continue
        v = np.frombuffer(buf, VERTEX, count=n)
        require(not np.any(v["bgra"]), "Pavement already has material shares")
        proof.append([slot, n, count, digest(buf)])
        yield proof[-1], xyz, ids


def build():
    meta = json.loads(wet.verified(wet.SOURCE / "index.json", wet.V9))
    drive = np.frombuffer(wet.packet(meta["drive"]), "<f8").reshape(-1, 6)
    guide = Guide(drive[:, 1:3])
    points = []
    triangles = []
    cells = []
    known = {}
    start = 0
    for record in meta["terrain"]:
        if not any(row[0] in SLOTS for row in record["parts"]):
            continue
        versions = [record["file"]]
        groups = []
        proof = []
        for entry, xyz, ids in section(record):
            slot, n, count, _ = entry
            proof.append(entry)
            groups.append([slot, n, count, start])
            points.append(xyz.copy())
            triangles.append(ids + start)
            start += n
        known[record["id"]] = (proof, versions)
        cells.append([record["id"], versions, groups])
    for label, pin in ALTERNATES.items():
        study = json.loads(wet.verified(wet.SOURCE / f"lab-{label}.json", pin))
        for tile in study["cells"]:
            sub = tile["cell"]
            proof, versions = known[sub["id"]]
            require(versions[0] == tile["original"] + ".bin", "Wrong variant parent")
            wet.verify_cell(proof, [entry for entry, _, _ in section(sub)])
            versions.append(sub["file"])
    xy = np.concatenate(points)[:, :2].astype(float)
    faces = np.concatenate(triangles)
    require(
        len(cells) == 144 and len(xy) == 692360 and len(faces) == 823404,
        "Pavement population changed",
    )
    xy_keys, reverse = np.unique(xy, axis=0, return_inverse=True)
    codes = encode(guide.lateral(xy_keys))[reverse.ravel()]
    exact = guide.lateral(xy[faces].mean(axis=1))
    error = np.abs(0.04 * (codes[faces].mean(axis=1) - 128) - exact)
    require(error.max() < 0.05, "Projected error above 5 cm at a triangle centre")
    packed = zlib.compress(codes.tobytes(), 6)
    file = digest(packed) + ".bin"
    doc = {
        "schema": 1,
        "parent": wet.V9,
        "id": meta["id"],
        "mesh": meta["mesh"],
        "frame": meta["frame"],
        "cells": cells,
        "packet": {
            "file": file,
            "size": len(codes),
            "bytes": len(packed),
            "compressed": True,
        },
    }
    manifest = (json.dumps(doc, separators=(",", ":")) + "\n").encode()
    stats = {
        "sha256": digest(manifest),
        "file": file,
        "bytes": len(packed),
        "xy": len(xy_keys),
        "vertices": len(codes),
        "faces": len(faces),
        "range": [int(codes.min()), int(codes.max())],
        "median_p95_max_centroid_error_m": np.quantile(error, [0.5, 0.95, 1]).tolist(),
    }
    return manifest, packed, stats


if __name__ == "__main__":
    manifest, packed, stats = build()
    HOME.mkdir(parents=True, exist_ok=True)
    for name, data in [(stats["file"], packed), ("lab-course.json", manifest)]:
        dest = HOME / name
        if dest.exists():
            require(dest.read_bytes() == data, "Keep previous " + name)
        else:
            with dest.open("xb") as handle:
                handle.write(data)
    print(json.dumps(stats))
