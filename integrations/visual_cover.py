"""Replay the pinned compact ground mask for the independent vista cover check.

The builder clips ground faces in physics metres, then tests cells in horizontal
UE centimetres. Keep the original surveyed polygon as the removed-area check.
"""

import hashlib
import json
import struct

import numpy as np
import shapely as sh

from touge import acr, paint_ir, terrain_ir
from touge.acr import _require


def _surface(render, visuals):
    """Read the exact compact GLB used by Visuals.Build, including apron refinement."""
    layers = ["touge_surface"]
    if "touge_apron_surface_sha256" in visuals:
        layers.append("touge_apron_surface")
    for layer in layers:
        path = render / (layer + ".glb")
        _require(path.is_file(), f"Missing {layer} mesh")
        raw = path.read_bytes()
        _require(
            hashlib.sha256(raw).hexdigest() == visuals.get(layer + "_sha256"),
            f"Stale {layer} mesh",
        )
    magic, version, size, n, kind = struct.unpack_from("<4sIII4s", raw)
    _require(
        (magic, version, size, kind) == (b"glTF", 2, len(raw), b"JSON")
        and struct.unpack_from("<I4s", raw, 20 + n) == (len(raw) - 28 - n, b"BIN\0"),
        "Invalid compact surface GLB",
    )
    doc = json.loads(raw[20 : 20 + n])
    data = memoryview(raw)[28 + n :]
    _require(
        len(doc["meshes"]) == 1 and len(doc["meshes"][0]["primitives"]) == 3,
        "Expected the compact road, terrain and paint",
    )
    for i, code in enumerate((acr.CODE, terrain_ir.GRASS, paint_ir.PAINT)):
        yield terrain_ir._arrays(doc, data, i, code)


def _keys(points):
    """Pack the two signed 100 m cell coordinates into one key for set comparisons."""
    ij = np.floor(points.astype(float) / 10000)
    return np.ascontiguousarray(ij, dtype="<i4").view("<i8").ravel()


class _PlanMask:
    """Visuals.cs PlanMask. The 1 m grid starts at the fractional host minimum."""

    def __init__(self, world):
        self.low = np.array([world["min_x"], world["min_z"]], dtype=float)
        self.high = np.array([world["max_x"], world["max_z"]], dtype=float)
        self.anchor = self.low * 100
        self.size = np.ceil(self.high - self.low).astype(int)
        _require(np.all(self.size > 0), "Invalid host bounds")
        self.drawn = np.zeros(self.size, dtype=bool)
        self.cells = np.empty(0, dtype="<i8")

    def add(self, metres, faces):
        # Reproduce the builder's centroid test before rounding to UE centimetres.
        a, b, c = faces.T
        centre = metres[a] / 3 + metres[b] / 3 + metres[c] / 3
        keep = faces[((centre >= self.low) & (centre <= self.high)).all(1)]
        cm = (metres * 100).astype("f4")
        self.cells = np.union1d(self.cells, _keys(cm[np.unique(keep)]))
        for start in range(0, len(keep), 20000):
            self._raster(cm[keep[start : start + 20000]])

    def _raster(self, triangles):
        # Enumerate cell centres in each projected triangle's bounding box.
        low = np.ceil((triangles.min(1) - self.anchor) / 100 - 0.5)
        high = np.floor((triangles.max(1) - self.anchor) / 100 - 0.5)
        low = np.maximum(low, 0).astype(int)
        high = np.minimum(high, self.size - 1).astype(int)
        span = np.maximum(0, high - low + 1)
        runs = np.prod(span, axis=1)
        t = np.repeat(np.arange(len(runs)), runs)
        offset = np.arange(len(t)) - np.repeat(runs.cumsum() - runs, runs)
        i = low[t, 0] + offset % span[t, 0]
        j = low[t, 1] + offset // span[t, 0]

        a, b, c = triangles.transpose(1, 0, 2)
        ab, ac = b - a, c - a
        # C# computes the determinant in float32, then promotes it to double.
        # Promoting the products first can flip a sample on a shared edge.
        d = (ab[:, 0] * ac[:, 1] - ac[:, 0] * ab[:, 1])[t].astype(float)
        x = self.anchor[0] + (i + 0.5) * 100 - a[t, 0]
        y = self.anchor[1] + (j + 0.5) * 100 - a[t, 1]
        with np.errstate(invalid="ignore", divide="ignore"):
            u = (x * ac[t, 1] - ac[t, 0] * y) / d
            v = (ab[t, 0] * y - x * ab[t, 1]) / d
        hit = (abs(d) >= 1e-6) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        self.drawn[i[hit], j[hit]] = True

    def covered(self, cm):
        ij = np.floor((cm - self.anchor) / 100).astype(int)
        valid = ((ij >= 0) & (ij < self.size)).all(1)
        result = np.zeros(len(ij), bool)
        result[valid] = self.drawn[tuple(ij[valid].T)]
        return result

    def exclusions(self, plan, faces, n):
        """VistaCover.Hides samples the full face, including its interior, every ≤3 m."""
        mask = self.covered(plan)
        eligible = np.flatnonzero(mask[faces].all(1))
        cells = _keys(plan[faces[eligible]].mean(1))
        eligible = eligible[np.isin(cells, self.cells)]
        dropped = np.zeros(len(faces), bool)
        tri = plan[faces[eligible]]
        longest = np.linalg.norm(tri - np.roll(tri, 1, axis=1), axis=2).max(1)
        steps = np.maximum(1, np.ceil(longest.astype(float) / 300)).astype(int)
        for count in np.unique(steps):
            indices = eligible[steps == count]
            a, b, c = plan[faces[indices]].transpose(1, 0, 2)
            row, col = np.tril_indices(count + 1)
            u, v, w = np.array([count - row, col, row - col], dtype="f4")[:, :, None]
            points = (a[:, None] * u + b[:, None] * v + c[:, None] * w) / int(count)
            hits = self.covered(points.reshape(-1, 2)).reshape(len(indices), -1)
            dropped[indices] = hits.all(1)

        missing = sh.difference(sh.polygons(plan[faces[dropped]]), sh.Polygon(plan[:n]))
        return {
            "dropped_under_ground": int(dropped.sum()),
            "vertices_sunk_under_ground": int(mask[np.unique(faces[~dropped])].sum()),
            "rim_vertices_sunk": int(mask[:n].sum()),
            "uncovered_m2": float(sh.area(missing).sum() / 10000),
        }


def compact_cover(target, report, plan, faces, n):
    """Return the same metrics as horizon.cover_estimate for strict validate_cover."""
    p = report["placement"]
    mask = _PlanMask(p["world"])
    angle = np.deg2rad(p["theta_deg"])
    c, s = np.cos(angle), np.sin(angle)
    for vertices, triangles in _surface(target / "render", report["cell"]["visuals"]):
        local = vertices[:, [0, 2]] - [p["cx"], p["cz"]]
        metres = local @ np.array([[c, -s], [s, c]]) + [p["tx"], p["tz"]]
        mask.add(metres, triangles)
    return mask.exclusions(np.asarray(plan, dtype="f4"), faces, n)
