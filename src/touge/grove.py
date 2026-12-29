"""An optional, low-detail upper canopy from airborne survey returns.

Coordinates in this module are absolute east, north, elevation in metres.
The resulting surface depicts aggregated tree crowns, not individual stems.
"""

import tomllib
import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely as sh
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from . import project, scenery, survey


def read_config(path: Path):
    cfg = tomllib.loads(path.read_text(encoding="utf8"))
    bounds = np.asarray(cfg["box"], float)
    if (
        cfg["crs"] != "EPSG:6676"
        or bounds.shape != (4,)
        or not np.isfinite(bounds).all()
        or not np.all(bounds == np.floor(bounds))
        or not np.all(
            (bounds[2:] - bounds[:2] >= 32) & (bounds[2:] - bounds[:2] <= 512)
        )
        or cfg["step_m"] not in (2, 3, 4)
        or cfg.get("transition", "uniform") not in ("uniform", "crown")
        or not 100 <= cfg["clearance_m"] <= 400
        or not 0 < cfg["max_triangles"] <= 100_000
    ):
        raise ValueError("Invalid far canopy configuration")
    if set(survey.tiles(sh.box(*bounds).buffer(6))) != set(cfg["sheets"]):
        raise ValueError("Canopy survey inventory does not cover the review area")
    return cfg


def read_grid(cfg):
    """Filter in source coordinates then calculate one common cross-sheet grid."""
    lo, hi = np.array(cfg["box"]).reshape(2, 2)
    points, classes = [], []
    for code, pin in sorted(cfg["sheets"].items()):
        path = survey.fetch(code, "Ground")
        if project.sha(path) != pin:
            raise ValueError(f"Changed canopy source {code}")
        with (
            zipfile.ZipFile(path) as z,
            z.open(path.stem + ".las") as raw,
            laspy.open(raw) as las,
        ):
            for batch in las.chunk_iterator(350000):
                p = np.column_stack([batch.x, batch.y, batch.z])
                keep = np.all((p[:, :2] >= lo - 6) & (p[:, :2] < hi + 6), axis=1)
                if keep.any():
                    points.append(p[keep])
                    classes.append(np.asarray(batch.classification)[keep])
    if not points:
        raise ValueError("Missing forest samples")
    grid = scenery.canopy_grid(np.vstack(points), np.concatenate(classes))
    if grid is None:
        raise ValueError("Missing ground or upper returns")
    return grid


def _sample(grid, xy):
    cell0, ground, dist, crown, obs = grid
    ij = (xy - cell0 - 0.5).T

    def pick(a, order=1):
        return ndi.map_coordinates(
            a.astype(float), ij, order=order, mode="constant", cval=0
        )

    valid = (dist <= 4) & (crown >= 4) & obs
    return (
        pick(ground),
        pick(crown),
        pick(valid, 0) > 0,
        pick(ndi.uniform_filter(valid.astype(float), size=5)),
    )


def _vertices(cfg):
    """Keep vertices on surveyed cell centres. Stagger rows to break regular diagonals."""
    a, b, c, d = cfg["box"]
    step = cfg["step_m"]
    x, y = np.mgrid[a : c - step : step, b : d - step : step]
    x += ((y - b) // step % 2) * (step // 2)
    q = np.column_stack([x.ravel(), y.ravel()]) + 0.5
    ii = np.arange(x.size).reshape(x.shape)
    a = ii[:-1, :-1].ravel()
    b = ii[1:, :-1].ravel()
    c = ii[1:, 1:].ravel()
    d = ii[:-1, 1:].ravel()
    # Each quad uses its shorter diagonal.
    use = (q[c, 0] - q[a, 0]) < (q[b, 0] - q[d, 0])
    tri = np.vstack(
        [np.c_[a, b, np.where(use, c, d)], np.c_[c, d, np.where(use, a, b)]]
    )
    return q, tri, x.shape


def crown_edge(grid, q, d, soil, top, base, step):
    """Vary the edge using the measured variation above the local crown mean.

    The edge reaches from sunk display ground up to the upper returns. A
    height-dependent approach limits stretching where tall stands begin.
    Keep the full measured canopy once clear of the transition.
    """

    def mean(width):
        field = ndi.gaussian_filter(grid[3], width)
        return ndi.map_coordinates(field, (q - grid[0] - 0.5).T, order=1)

    delta = soil + top - base + 1.4
    detail = np.clip((mean(1) - mean(6)) / 2, -1, 1)
    mixed = np.clip((top - mean(2)) * 0.24, -1, 1)
    slope = np.maximum(0.50, 0.80 - 0.18 * detail - 0.10 * mixed)
    setback = (1 - detail) * (1 - np.minimum(1, d / 17))
    distance = np.maximum(0, d - setback)
    power = 0.5 * (0.45 * detail + 0.55 * mixed)
    fade = np.clip(distance / np.maximum(step * 1.8, slope * delta), 0, 1)
    variation = power * 4 * fade * (1 - fade)
    return np.clip(fade * delta + variation, 0, delta) + base - 1.4


def envelope(cfg, grid, road_en, terrain):
    """Opaque crown surface. Fade unsupported edges into the actual display mesh."""
    q, tri, shape = _vertices(cfg)
    soil, top, valid, density = _sample(grid, q)
    base = terrain(q)
    step = cfg["step_m"]
    # The input road is sampled at most every metre. Allow for a full face.
    steps = np.linalg.norm(np.diff(road_en, axis=0), axis=1)
    if not len(steps) or steps.max() > 1.01:
        raise ValueError("Expected a metre or finer road guide")
    to_road = cKDTree(road_en).query(q)[0]
    legal = to_road >= cfg["clearance_m"] + 2 * step + 1
    ok = legal & valid & (density >= 0.6) & np.isfinite(base)
    # Reject tiny isolated clumps and high surfaces underneath regional terrain.
    ok &= (soil + top > base + 1) & (abs(soil - base) <= 3)
    labels, _ = ndi.label(ok.reshape(shape))
    counts = np.bincount(labels.ravel())
    ok &= counts[labels.ravel()] >= int(np.ceil(100 / step**2))
    # Avoid a rectangular seam at the observation limit.
    q0 = q - q.min(axis=0)
    pad = np.min(np.minimum(q0, q0.max(axis=0) - q0), axis=1)
    wiggle = 4 * np.sin(q0[:, 0] / 6 + q0[:, 1] / 9) + 3 * np.sin(
        q0[:, 1] / 5 - q0[:, 0] / 11
    )
    ok &= pad >= 8 + wiggle
    tri = tri[ok[tri].all(axis=1)]
    if not len(tri) or len(tri) > cfg["max_triangles"]:
        raise ValueError("Empty or excessive distant canopy")
    # Every remaining face uses supported vertices. Pin every exposed edge
    # under the display surface so that holes and borders have no open lip.
    edges = np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    edge, count = np.unique(edges, axis=0, return_counts=True)
    boundary = np.unique(edge[count == 1])
    d = cKDTree(q[boundary]).query(q)[0]
    if cfg.get("transition") == "crown":
        height = crown_edge(grid, q, d, soil, top, base, step)
    else:
        mix = np.clip(d / (step * 1.8), 0, 1)
        mix *= np.clip(pad / (15 + wiggle), 0, 1)
        height = (1 - mix) * (base - 1.4) + mix * (soil + top)
    exposed = edge[count == 1]
    # Check intermediate points too. A curved ridge can drop away below an
    # edge even when both ends are underneath it.
    for t in (0.25, 0.5, 0.75):
        probe = q[exposed[:, 0]] * (1 - t) + q[exposed[:, 1]] * t
        h = height[exposed[:, 0]] * (1 - t) + height[exposed[:, 1]] * t
        if not np.all(terrain(probe) > h):
            raise ValueError("Grove edge above display ground or crossing survey rim")
    use, flip = np.unique(tri.ravel(), return_inverse=True)
    delta = (soil - base)[use]
    corners = q[use]
    stats = {
        "cells_above_4m": int(valid.sum()),
        "vertices": len(use),
        "triangles": len(tri),
        "boundary_vertices": len(boundary),
        "nearest_guide_vertex_m": round(float(to_road[use].min()), 3),
        "surface_error_p50_p95_max_m": np.percentile(abs(delta), [50, 95, 100])
        .round(3)
        .tolist(),
        "canopy_height_p05_p50_p95_m": np.percentile(top[use], [5, 50, 95])
        .round(3)
        .tolist(),
    }
    return np.c_[corners, height[use]], flip.reshape(-1, 3), stats


def surface(vertices, faces, rim, box):
    """Interpolate only the outer terrain, never over the inner driving mesh."""
    from matplotlib.tri import LinearTriInterpolator, Triangulation

    p = vertices[faces, :2]
    lo, hi = np.asarray(box).reshape(2, 2)
    overlap = (p.max(1) >= lo).all(1) & (p.min(1) <= hi).all(1)
    f = faces[overlap]
    flat = vertices[f, :2]
    u, v = flat[:, 1] - flat[:, 0], flat[:, 2] - flat[:, 0]
    f = f[u[:, 0] * v[:, 1] > u[:, 1] * v[:, 0]]
    if not len(f):
        raise ValueError("Grove lies beyond the horizon")
    index, remap = np.unique(f.ravel(), return_inverse=True)
    pos = vertices[index]
    interpolator = LinearTriInterpolator(
        Triangulation(*pos[:, :2].T, triangles=remap.reshape(-1, 3)), pos[:, 2]
    )
    inner = sh.Polygon(rim[:, :2])
    sh.prepare(inner)

    def sample(xy):
        z = interpolator(*xy.T).filled(np.nan)
        z[sh.contains_xy(inner, *xy.T)] = np.nan
        return z

    return sample


def uv(en, box):
    lo, hi = np.array(box).reshape(2, 2)
    return ((en - lo) / (hi - lo) * [1, -1] + [0, 1]).astype("<f4")


def albedo(grid, box, sampler, size=512):
    """Grade the regional image, with local crown hollows and fine leaf breakup."""
    from .visual import ridge

    lo, hi = np.array(box).reshape(2, 2)
    axis = (np.arange(size) + 0.5) / size
    en = np.stack(np.meshgrid(axis, 1 - axis), -1).reshape(-1, 2) * (hi - lo) + lo
    source = ridge(sampler(en)).astype(float).reshape(size, size, 3)
    cell0, ground, _, top, _ = grid
    canopy = ndi.map_coordinates(
        ground + top, (en - cell0 - 0.5).T, order=1, mode="nearest"
    ).reshape(size, size)
    # Neutral occlusion. Keep sun direction and atmospheric scatter dynamic.
    hollow = np.clip((canopy - ndi.gaussian_filter(canopy, 6)) * 0.034, -0.24, 0.13)
    rng = np.random.default_rng(2019)
    small = rng.standard_normal((size, size))
    fine = 0.072 * small + 0.12 * ndi.gaussian_filter(small, 1)
    light = np.clip(0.97 + hollow + fine, 0.57, 1.3)
    return np.clip(np.rint(source * light[:, :, None]), 0, 255).astype("u1")
