"""Exact ENU triangle tests for optional stems. Never adjust the survey lattice."""

import struct

import numpy as np
import shapely as sh

from integrations.sector_b_audit import SOURCE, Z, require

GROUND = (1, 5, 12, 13, 14)
SOIL = (1, 12)


def faces(scan):
    """Return signed ground around the study, with original unrounded coordinates."""
    low = scan.min(0) - 3.0
    high = scan.max(0) + 3.0
    slots, parts = [], []
    with (SOURCE / "mesh.bin").open("rb") as f:
        (count,) = struct.unpack("<i", f.read(4))
        require(count == 36, "Wrong surface section count")
        for _ in range(count):
            slot, m, n = struct.unpack("<3i", f.read(12))
            if slot not in GROUND:
                f.seek(12 * (m + n), 1)
                continue
            v = np.fromfile(f, dtype="<f4", count=m * 3).reshape(m, 3)
            for first in range(0, n, 65536):
                k = min(n - first, 65536)
                indices = np.fromfile(f, dtype="<i4", count=3 * k).reshape(k, 3)
                require(indices.min() >= 0 and indices.max() < m, "Off-grid triangle")
                xyz = v[indices]
                take = (xyz[:, :, :2].max(1) >= low).all(1) & (
                    xyz[:, :, :2].min(1) <= high
                ).all(1)
                if take.any():
                    slots.append(np.full(int(take.sum()), slot, np.int32))
                    parts.append(xyz[take])
        require(not f.read(1) and parts, "Incomplete surface register")
    return np.concatenate(parts).astype(float), np.concatenate(slots)


class Terrain:
    def __init__(self, points, slots):
        require(
            points.shape == (len(slots), 3, 3)
            and np.isfinite(points).all()
            and np.isin(slots, GROUND).all(),
            "Invalid ground mesh",
        )
        self.slots = slots
        self.a, b, c = points.transpose(1, 0, 2)
        self.u = b - self.a
        self.v = c - self.a
        self.n = np.cross(self.u, self.v)
        self.valid = abs(self.n[:, 2]) > 1e-10
        lo = points[:, :, :2].min(1) - 1e-8
        hi = points[:, :, :2].max(1) + 1e-8
        self.tree = sh.STRtree(sh.box(*lo.T, *hi.T))

    def sample(self, xy):
        """Highest unambiguous support. Reject rock, gaps and shoulders at boundaries."""
        require(
            xy.ndim == 2 and xy.shape[1] == 2 and np.isfinite(xy).all(),
            "Invalid contact",
        )
        p, i = self.tree.query(sh.points(xy))
        d = xy[p] - self.a[i, :2]
        x, y = d.T
        den = np.where(self.valid[i], self.n[i, 2], 1.0)
        l1 = (x * self.v[i, 1] - y * self.v[i, 0]) / den
        l2 = (y * self.u[i, 0] - x * self.u[i, 1]) / den
        tol = 1e-8
        keep = self.valid[i] & (l1 >= -tol) & (l2 >= -tol) & (l1 + l2 <= 1 + tol)
        p, i = p[keep], i[keep]
        z = self.a[i, 2] + self.u[i, 2] * l1[keep] + self.v[i, 2] * l2[keep]
        top, base = np.full(len(xy), -np.inf), np.full(len(xy), np.inf)
        np.maximum.at(top, p, z)
        np.minimum.at(base, p, z)
        invalid = ~np.isfinite(top) | (top - base > 0.03)
        invalid[p[~np.isin(self.slots[i], SOIL)]] = True
        best = z == top[p]
        face = np.full(len(xy), len(self.a), dtype=np.int32)
        np.minimum.at(face, p[best], i[best])
        slope = np.full((len(xy), 2), np.nan)
        chosen = face[~invalid]
        slope[~invalid] = -self.n[chosen, :2] / self.n[chosen, 2, None]
        top[invalid] = np.nan
        return top, slope

    def __call__(self, xy):
        return self.sample(xy)[0] - Z


def road_lines(axis, start, end, distances=(10, 20, 30, 40, 50, 55)):
    """Padded eye test on the registered metre lattice in both travel directions."""
    left = axis[:, 6:8] - axis[:, 8:10]
    normal = left / np.linalg.norm(left, axis=1)[:, None]
    guide = axis[:, 0]
    require((np.diff(guide) > 0).all(), "Reversed guide")
    eyes = np.flatnonzero((axis[:, 2] >= start - 80) & (axis[:, 2] <= end + 80))
    origins = []
    targets = []
    for d in distances:
        for sign in (-1, 1):
            dest = eyes + sign * d
            require(
                np.all((dest >= 0) & (dest < len(axis))), "Missing line of sight margin"
            )
            require(
                np.allclose(abs(guide[dest] - guide[eyes]), d, atol=1e-5, rtol=0),
                "Non-metre guide",
            )
            o = axis[eyes, 3:6].copy()
            o[:, :2] += normal[eyes] * (-1.45 * sign)
            o[:, 2] += 1.4
            for offset in (-1.45, 0, 1.45):
                for height in (0.4, 1.2):
                    t = axis[dest, 3:6].copy()
                    t[:, :2] += normal[dest] * offset
                    t[:, 2] += height
                    origins.append(o)
                    targets.append(t)
    return np.stack([np.concatenate(origins), np.concatenate(targets)], axis=1)


def road_hits(lines, xy, radius, low, high, margin=0.25):
    """Finite-segment/cylinder overlap with exact height at chord entry and exit."""
    from scipy.spatial import cKDTree

    mid = lines.mean(1)
    tree = cKDTree(mid[:, :2])
    origin = lines[:, 0]
    direction = lines[:, 1] - origin
    length = np.linalg.norm(direction[:, :2], axis=1)
    require((length > 0).all(), "Invalid eye ray")
    direction /= length[:, None]
    hits = np.zeros(len(xy), bool)
    for k in range(0, len(xy), 100):
        s = slice(k, k + 100)
        neighbors = tree.query_ball_point(xy[s], length.max() / 2 + radius[s] + margin)
        ix = np.repeat(np.arange(len(neighbors)), list(map(len, neighbors)))
        target = np.concatenate(neighbors).astype(int)
        q = xy[s][ix] - origin[target, :2]
        u = direction[target]
        across = abs(q[:, 0] * u[:, 1] - q[:, 1] * u[:, 0])
        along = np.einsum("ij,ij->i", q, u[:, :2])
        r = radius[s][ix] + margin
        half = np.sqrt(np.maximum(0, r * r - across * across))
        enter = np.maximum(0, along - half)
        leave = np.minimum(length[target], along + half)
        z = origin[target, 2]
        a = z + u[:, 2] * enter
        b = z + u[:, 2] * leave
        inside = (
            (across <= r)
            & (enter <= leave)
            & (np.maximum(a, b) >= low[s][ix] - margin)
            & (np.minimum(a, b) <= high[s][ix] + margin)
        )
        hits[k + ix[inside]] = True
    return hits


MESH = "536ec2314d36ce1d5641239aca09a2abf26b0fdf0a6f94695b465f4f68238e0c"


def road_windows(vertices, station, xy):
    """Full-width 60 m road hulls at 2 m intervals, including every cross-section."""
    from scipy.spatial import cKDTree

    require(
        vertices.shape == (len(station), 13, 2)
        and np.isfinite(vertices).all()
        and np.all(np.diff(station) > 0)
        and station[0] == 0,
        "Unregistered road extent",
    )
    root = cKDTree(xy)
    cells = []
    for centre in np.arange(0, station[-1] + 2, 2):
        lo, hi = np.searchsorted(station, [centre - 30, centre + 30])
        # Bound the actual window first. Close approaches from different
        # route sections remain in scope. Prospective radii stay below 1.25 m.
        pts = vertices[max(0, lo - 1) : hi + 1].reshape(-1, 2)
        a = pts.min(0)
        b = pts.max(0)
        if root.query((a + b) * 0.5)[0] <= np.linalg.norm(b - a) * 0.5 + 3:
            cells.append(sh.convex_hull(sh.LineString(pts)))
    require(cells, "No registered road near band")
    return sh.STRtree(cells)


def road_envelope(xy):
    from pathlib import Path

    from integrations.sector_b_audit import ac
    from touge.project import sha

    file = Path("data/processed/skyline/mesh.npz")
    require(sha(file) == MESH, "Signed roadway changed")
    with np.load(file) as mesh:
        require(
            np.allclose(mesh["origin"], ac.ORIGIN, rtol=0, atol=1e-8),
            "Wrong road frame",
        )
        v = mesh["vertices"].reshape(-1, 13, 3)[:, :, :2]
        require(
            np.array_equal(v[:, 6], mesh["centerline"][:, :2]), "Shifted road vertices"
        )
        return road_windows(v, mesh["station"], xy)


def envelope_hits(tree, xy, radius, margin=0.25):
    require(
        np.isfinite(radius).all()
        and (radius > 0).all()
        and (radius + margin <= 3).all(),
        "Oversize road protection radius",
    )
    a, _ = tree.query(sh.points(xy), predicate="dwithin", distance=radius + margin)
    return np.bincount(a, minlength=len(xy)) > 0
