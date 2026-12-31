"""Private V9 low-mat bindings and exact 3-LOD contact probes at the southern shelf."""

import hashlib
import json
import struct
from dataclasses import dataclass

import numpy as np
import shapely as sh
from scipy.sparse import csr_matrix
from scipy.spatial.transform import Rotation

from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone_sight as sight
from integrations import sky_civil_edge_wall as wall
from touge.acr import _require

FILE = "582a60b7598ae74d0ba1a9555d92cc998b871e282f39619c708b518650643cd5.bin"
ROWS = (7290, 7335, *range(9391, 9414), *range(9473, 9478))
INSTANCE = src.gv.INSTANCE


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load(index, roots):
    (cell,) = [
        r for r in index["proposal"]["cells"] if r["xy"] == [25, -66] and not r["trees"]
    ]
    _require(
        cell["file"] == FILE
        and cell["n"] == 10505
        and INSTANCE.size == 36
        and index["mats"]["sha256"] == src.gv.MAT_SHA,
        "Unexpected proposal",
    )
    raw = src.v9.packet(cell)
    lods = json.loads(src.v9.packet(index["mats"]["lod"]))
    records = list(INSTANCE.iter_unpack(raw))

    def locate(i):
        r = records[i]
        match = np.flatnonzero((roots == [r[0], r[1], r[10]]).all(1))
        _require(len(match) == 1 and r[12] in (26, 28), "Ambiguous mat")
        return match[0]

    active = np.zeros(len(roots), bool)
    active[[locate(i) for i in ROWS]] = True
    # This fixed root lies on a face reaching across the wall. Split on the
    # original plane, keep its entire support locked and verify after rounding.
    fixed = locate(9525)
    _require(active.sum() == len(ROWS) and not active[fixed], "Invalid mat selection")
    items = [Mat(records[i], lods[records[i][12] - 26]) for i in ROWS]
    return raw, items, active, fixed


@dataclass
class Mat:
    record: tuple
    lods: list

    def world(self, points):
        r = self.record
        # Same signed quaternion, scales and ESU -> ENU reflection as growth-shaders.
        return np.asarray(r[:3]) + Rotation.from_quat(r[3:7]).apply(
            points * r[7:10]
        ) * [1, -1, 1]

    def geometry(self):
        return [np.asarray(m["pos"], float) * 0.01 for m in self.lods]

    def faces(self):
        return np.vstack(
            [
                self.world(p)[np.array(m["indices"]).reshape(-1, 3)]
                for p, m in zip(self.geometry(), self.lods, strict=True)
            ]
        )

    def bases(self):
        # Each LOD uses a prefix of the original thirteen two-corner stems.
        pts = self.geometry()
        feet = [p[p[:, 2] < 0] for p in pts]
        _require(
            [len(v) for v in feet] == [26, 16, 10]
            and all(np.array_equal(v, feet[0][: len(v)]) for v in feet),
            "Changed mat bases",
        )
        return self.world(feet[0]).reshape(-1, 2, 3)


def project(q, faces, xy):
    i, f = sh.STRtree(sh.polygons(q[faces, :2])).query(
        sh.points(xy), predicate="intersects"
    )
    ids, take = np.unique(i, return_index=True)
    _require(len(ids) == len(xy), "Unsupported plant sample")
    triangles = faces[f[take]]
    weights = wall.bary(xy, q[triangles])
    _require(
        np.isfinite(weights).all() and weights.min() > -1e-5, "Invalid plant weight"
    )
    return csr_matrix(
        (weights.ravel(), (ids.repeat(3), triangles.ravel())), shape=(len(ids), len(q))
    )


def basal_knots(q, faces, seg):
    # The depth is piecewise affine. Its extrema occur at the two tips of the
    # root segment or at a ground edge crossing, including small split faces.
    tree = sh.STRtree(sh.polygons(q[faces, :2]))
    lines = sh.linestrings(seg[:, :, :2])
    a, b = tree.query(lines, predicate="intersects")
    piece = sh.intersection(lines[a], tree.geometries[b])
    # A stem along a shared edge can be counted by both incident faces.
    # A doubled segment must not hide a gap elsewhere on the same stem.
    length = np.array([sh.union_all(piece[a == k]).length for k in range(len(lines))])
    _require(
        np.allclose(length, sh.length(lines), atol=1.0e-8, rtol=0),
        "Incomplete basal coverage",
    )
    xy, j = sh.get_coordinates(piece, return_index=True)
    ind = a[j]
    first = seg[ind, 0]
    d = seg[ind, 1] - first
    t = ((xy - first[:, :2]) * d[:, :2]).sum(1) / (d[:, :2] ** 2).sum(1)
    _require(
        np.isfinite(t).all() and t.min() > -1.0e-6 and t.max() < 1 + 1.0e-6,
        "Invalid base",
    )
    return first + d * t[:, None], ind


def contacts(q, faces, mats):
    seg = np.vstack([m.bases() for m in mats])
    pts, ind = basal_knots(q, faces, seg)
    probes = []
    low = []
    high = []
    owner = []
    feet = []
    for k, m in enumerate(mats):
        root = pts[ind // 13 == k]
        v = np.vstack(m.geometry())
        tips = m.world(np.unique(v[v[:, 2] > 0], axis=0))
        # Hold the pivot close to the ground and keep part of the crown above.
        probes.extend([m.record[:3], *root, *tips])
        low.extend([0.001, *[0.008] * len(root), *[-2.0] * len(tips)])
        high.extend(
            [
                0.45 * v[:, 2].max() * m.record[9],
                *[0.11] * len(root),
                *[np.nan] * len(tips),
            ]
        )
        feet.extend([False, *[True] * len(root), *[False] * len(tips)])
        owner.extend([k] * (len(root) + 1 + len(tips)))
    probes = np.asarray(probes)
    weights = project(q, faces, probes[:, :2])
    dz = weights @ q[:, 2] - probes[:, 2]
    high = np.asarray(high)
    tops = np.isnan(high)
    high[tops] = np.maximum(dz[tops], 0.028) + 0.002
    return (
        weights,
        probes[:, 2],
        np.asarray(owner),
        np.asarray(low),
        high,
        np.asarray(feet),
    )


def verify_support(q, faces, mats, drop):
    weights, z, ids, low, high, feet = contacts(q, faces, mats)
    depth = weights @ q[:, 2] - z + drop[ids]
    _require(
        depth[feet].min() >= 0.0079 and depth[feet].max() < 0.1101,
        "Detached or buried base",
    )
    sinks = depth[low == 0.001]
    _require(
        sinks.min() > 0.0009 and (sinks < high[low == 0.001] + 1e-5).all(),
        "Unsupported pivot",
    )
    visible = []
    for mat, d in zip(mats, drop, strict=True):
        for lod in mat.geometry():
            tips = mat.world(lod[lod[:, 2] > 0])
            offset = tips[:, 2] - d - project(q, faces, tips[:, :2]) @ q[:, 2]
            visible.append([(offset > 0).mean(), offset.max()])
    visibility, heights = np.array(visible).T
    _require(visibility.min() >= 0.4 and heights.min() > 0.01, "Buried mat LOD")
    return {
        "basal_segments": len(mats) * 13,
        "depth_samples": int(feet.sum()),
        "embed_m": [float(depth[feet].min()), float(depth[feet].max())],
        "sink_m": [float(sinks.min()), float(sinks.max())],
        "min_lod_visible_fraction": float(visibility.min()),
        "min_lod_rise_m": float(heights.min()),
    }


def sight_check(mats, drop, rays, groups):
    old = [mat.faces() for mat in mats]
    tri = np.vstack(old)
    new = np.vstack([v - [0, 0, d] for v, d in zip(old, drop, strict=True)])
    gap = sight.road(new)
    # Low blades already occupy the verge. Keep their full horizontal reach
    # identical, outside the deck sight corridor, and lower every vertex.
    _require(
        np.array_equal(tri[:, :, :2], new[:, :, :2])
        and np.all(new[:, :, 2] < tri[:, :, 2])
        and gap == sight.road(tri)
        and gap > 0,
        "Changed road clearance",
    )
    separation = {
        k: float(
            sh.distance(sh.polygons(new[:, :, :2]), sh.union_all(t.geometries)).min()
        )
        for k, t in groups.items()
    }
    _require(min(separation.values()) > 0.025, "Plant on protected surface")
    spare = min(
        m.record[10] - np.linalg.norm(t[:, :, :2] - m.record[:2], axis=2).max()
        for m, t in zip(mats, old, strict=True)
    )
    _require(spare > 0.014, "Exceeded original mat footprint")
    hits = {}
    for pad in (0.0, 0.25):
        before = sight.contacts(tri, rays, pad)
        after = sight.contacts(new, rays, pad)
        _require(not after, "Plant in protected sightline")
        hits[str(pad)] = [before, after]
    return {
        "triangles": len(tri),
        "unchanged_road_gap_m": gap,
        "horizontal_gap_m": separation,
        "radius_spare_m": float(spare),
        "ray_hits_before_after": hits,
    }


def patch(raw, rows):
    """Only accept the exact registered rows and representable downward Z edits."""
    _require(len(raw) == 10505 * INSTANCE.size, "Unexpected proposal length")
    _require(
        [d["row"] for d in rows] == list(ROWS), "Missing, duplicate or out-of-order row"
    )
    result = bytearray(raw)
    for d in rows:
        offset = INSTANCE.size * d["row"]
        r = INSTANCE.unpack_from(raw, offset)
        _require(
            (d["x"], d["y"], d["old"], d["seed"], d["model"]) == (*r[:3], r[-1], r[12])
            and r[12] in (26, 28)
            and r[13] == 28,
            "Stale root binding",
        )
        z = d["z"]
        _require(float(np.float32(z)) == z and 0 < r[2] - z < 0.7, "Invalid Z edit")
        struct.pack_into("<f", result, offset + 8, z)
    return bytes(result)


def overlay(index, raw, mats, drop):
    rows = []
    for i, m, d in zip(ROWS, mats, drop, strict=True):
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
    out = patch(raw, rows)
    doc = {
        "version": 1,
        "control": index["id"],
        "frame": index["frame"],
        "mesh": index["mesh"],
        "layer": "proposal",
        "cell": [25, -66],
        "file": FILE,
        "stride": INSTANCE.size,
        "count": len(raw) // INSTANCE.size,
        "raw_sha256": digest(raw),
        "patched_sha256": digest(out),
        "rows": rows,
    }
    return doc, np.array([d["old"] - d["z"] for d in rows])
