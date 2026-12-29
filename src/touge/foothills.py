"""Optional visual ground outside the collision mesh, in local E,N,U metres."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from . import survey, terrain


def _ease(x):
    t = np.clip(x, 0, 1)
    return t * t * (3 - 2 * t)


def lattice(rim, shell, center, existing):
    """Refine the first two banks of the regional mesh, even at route ends."""
    # Keep a common origin. Avoid nearly coincident samples against the
    # original (sometimes 8 m) lattice or the survey boundary.
    margin = 192
    lo = np.floor((rim[:, :2].min(0) - center - margin) / 8).astype(int)
    hi = np.ceil((rim[:, :2].max(0) - center + margin) / 8).astype(int)
    tree = cKDTree(rim[:, :2])
    old = cKDTree(existing)
    blocks = []
    for i in range(lo[0], hi[0], 64):
        x, y = np.mgrid[i : min(i + 64, hi[0]), lo[1] : hi[1]]
        q = center + 8 * np.column_stack([x.ravel(), y.ravel()])
        distance = tree.query(q, distance_upper_bound=margin)[0]
        extra = (x.ravel() % 2 == 0) & (y.ravel() % 2 == 0)
        keep = (distance > 5) & (distance < np.where(extra, margin, 80))
        q = q[keep]
        q = q[~sh.contains_xy(shell, *q.T)]
        blocks.append(q[old.query(q, distance_upper_bound=3)[0] >= 3])
    return np.vstack(blocks)


def fit(points, queries):
    """Local ground with two robust plane fits. Reject extrapolation at gaps."""
    if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
        raise ValueError("Expected finite ENU observations")
    tree = cKDTree(points[:, :2])
    z = np.full(len(queries), np.nan)
    for start in range(0, len(queries), 4096):
        q = queries[start : start + 4096]
        d, ids = tree.query(q, k=32, distance_upper_bound=4.0)
        use = d[:, 11] < 3.5
        if not use.any():
            continue
        p = points[np.minimum(ids[use], len(points) - 1)]
        dx = p[:, :, :2] - q[use, None, :]
        x = np.concatenate((dx, np.ones_like(dx[:, :, :1])), axis=2)
        y = p[:, :, 2]
        weights = np.isfinite(d[use]).astype(float)
        # Ridge only on derivatives, to make a collinear fit finite.
        for _ in range(2):
            a = x.transpose(0, 2, 1) * weights[:, None]
            params = np.linalg.solve(
                a @ x + np.diag([0.01, 0.01, 0]),
                a @ y[:, :, None],
            )
            errors = np.abs(y - (x @ params)[:, :, 0])
            weights = np.isfinite(d[use]) * np.minimum(
                1, 0.12 / np.maximum(errors, 1e-8)
            )
        support = (errors < 0.32) & np.isfinite(d[use])
        lo = np.where(support[:, :, None], dx, np.inf).min(1)
        hi = np.where(support[:, :, None], dx, -np.inf).max(1)
        ok = (support.sum(1) >= 12) & (lo < 0).all(1) & (hi > 0).all(1)
        z[start + np.flatnonzero(use)[ok]] = params[ok, 2, 0]
    return z


def check_surface(vertices, faces, rim, reserved):
    """Report actual triangle interpolation on withheld squares, excluding the rim."""
    from matplotlib.tri import LinearTriInterpolator, Triangulation

    d = cKDTree(rim[:, :2]).query(reserved[:, :2])[0]
    samples = []
    # Exclude vertical skirts and reject unsupported checks.
    p = vertices[faces, :2].astype(float)
    ab, ac = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    inside = ab[:, 0] * ac[:, 1] > ab[:, 1] * ac[:, 0]
    tin = Triangulation(*vertices[:, :2].T, triangles=faces[inside])
    interp = LinearTriInterpolator(tin, vertices[:, 2])
    for lo, hi in ((6, 95), (95, 142)):
        q = reserved[(d >= lo) & (d < hi)]
        z = interp(*q[:, :2].T)
        if np.any(np.ma.getmaskarray(z)) or not np.isfinite(z.data).all():
            raise ValueError("Uncovered foothill sample")
        e = np.abs(z.data - q[:, 2])
        samples.append(
            {
                "rim_distance_m": [lo, hi],
                "returns": len(q),
                "abs_error_m_p50_p95_max": np.percentile(e, [50, 95, 100])
                .round(4)
                .tolist()
                if len(q)
                else None,
            }
        )
    if not samples[0]["returns"]:
        raise ValueError("Missing reserved near-ground returns")
    return samples


@dataclass
class Survey:
    points: np.ndarray
    sheets: list[str]

    def apply(self, xy, z, rim):
        """Pin supported heights, feather residuals across unsurveyed margins."""
        gap = cKDTree(rim[:, :2]).query(xy, distance_upper_bound=192)[0]
        active = np.flatnonzero((gap > 0) & (gap <= 144))
        ground = fit(self.points, xy[active])
        valid = np.isfinite(ground)
        pins = active[valid]
        if not len(pins):
            raise ValueError("No ground support for regional transition")
        delta = ground[valid] - z[pins]
        # Approach zero at the outer edge, including where a sheet ends
        # early. The original rim always has exactly zero displacement.
        weight = _ease((144 - gap[pins]) / 48)
        support = np.r_[np.arange(len(rim)), pins]
        residual = np.r_[np.zeros(len(rim)), delta * weight]
        blend = np.flatnonzero(np.isfinite(gap))
        d, idx = cKDTree(xy[support]).query(xy[blend], k=12)
        w = 1 / np.maximum(d, 0.01) ** 2
        offset = (residual[idx] * w).sum(axis=1) / w.sum(axis=1)
        z[blend] += offset * _ease(1 - d[:, 0] / 48)
        z[pins] = ground[valid] - (1 - weight) * delta
        z[: len(rim)] = rim[:, 2]
        return {
            "sheets": self.sheets,
            "fitted_vertices": len(pins),
            "pinned_vertices": int(np.sum(weight == 1)),
            "abs_delta_m_p50_p95_max": np.percentile(np.abs(delta), [50, 95, 100])
            .round(3)
            .tolist(),
        }


def load(folder: Path, sheets, rim, origin):
    """Use only named FY2019 ground sheets already required by the stage."""
    cache = folder.parent / "terrain-cache" / "halfmetre-v1"
    area = sh.Polygon(rim[:, :2] + origin)
    band = area.buffer(149).difference(area.buffer(-5))
    sh.prepare(band)
    samples, reserved = [], []
    for code in sorted(sheets):
        ground = terrain._thin_sheet(survey.fetch(code, "Ground"), cache)
        ground = ground[sh.contains_xy(band, *ground[:, :2].T)]
        # Disjoint 1 m squares. Keep a sparse same-survey check set out of
        # the new fits. The existing rim uses the unmodified collision data.
        i, j = np.floor(ground[:, :2]).astype(np.int64).T
        test = (i % 4 == 0) & (j % 4 == 0)
        local = ground - np.r_[origin, 0]
        samples.append(local[~test])
        reserved.append(local[test])
    return Survey(np.vstack(samples), sorted(sheets)), np.vstack(reserved)
