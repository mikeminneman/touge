"""Find visible canopy that needs a closer chart. No dependence on a named road.

The screen counts rank work, they cannot authorise cover. The latter needs
projected survey support. Ordered triangles and their normals stay verbatim.
"""

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree


def exposure(views, guide_end, width=640, height=360, side=512, interval=25):
    """Accumulate observed 4 × 4 source blocks for a fixed, symmetric sweep."""
    expected = [*np.arange(0, guide_end, interval), guide_end]
    if len(views) != len(expected) * 3 or not np.isfinite(guide_end) or guide_end <= 0:
        raise ValueError("Incomplete camera sweep")
    hist = np.zeros(side * side)
    for i, v in enumerate(views):
        if not (
            abs(v["guide"] - expected[i // 3]) < 1e-5
            and v["yaw"] == (-27, 27, 0)[i % 3]
            and v["pitch"] == -6
        ):
            raise ValueError("Misregistered camera sweep")
        if len(v["blocks"]) == 0:
            continue
        a = np.asarray(v["blocks"])
        if a.ndim != 2 or a.shape[1] != 2 or a.dtype.kind not in "iu":
            raise ValueError("Invalid exposure reading")
        keys, counts = a.astype(np.int64).T
        if (
            np.any(np.diff(keys) <= 0)
            or keys[0] < 0
            or keys[-1] >= len(hist)
            or np.any(counts < 4)
            or np.any(counts > width * height)
            or counts.sum() > width * height
        ):
            raise ValueError("Duplicated or invalid exposure samples")
        hist[keys] += counts
    return hist.reshape(side, side)


def nominate(heat, confidence, eu, nv, span=288.0, budget=9, step=4):
    """Rank fixed-area land windows with driver exposure, ignoring unsupported bins.

    eu and nv give ascending East and descending North at parent pixel edges.
    A rectangular inset in UV does not imply a rectangular grid on the ground.
    """
    if (
        heat.shape != confidence.shape
        or heat.ndim != 2
        or (len(nv) - 1, len(eu) - 1) != tuple(np.array(heat.shape) * step)
        or span <= 0
        or not 0 < budget <= 64
        or not np.all(np.diff(eu) > 0)
        or not np.all(np.diff(nv) < 0)
        or not np.isfinite(heat + confidence).all()
        or np.any(heat < 0)
        or np.any(confidence < 0)
        or np.any(confidence > 1)
    ):
        raise ValueError("Bad region weights or texture address")
    iy, ix = np.nonzero((heat >= 4) & (confidence > 0.07))
    if not len(iy):
        return []
    x = eu[(ix * step) + step // 2]
    y = -nv[(iy * step) + step // 2]
    demand = heat[iy, ix] * confidence[iy, ix]
    # Try a grid of centres in physical space, including the observed hits.
    p = np.stack([x, y], axis=1)
    shift = np.array([[i, j] for i in [-1, 0, 1] for j in [-1, 0, 1]]) * (span * 0.22)
    grid = np.unique(
        np.round((p[:, None] + shift) / (span / 20)).reshape(-1, 2), axis=0
    ) * (span / 20)
    left = np.searchsorted(eu, grid[:, 0] - span / 2)
    right = np.searchsorted(eu, grid[:, 0] + span / 2)
    top = np.searchsorted(-nv, grid[:, 1] - span / 2)
    bottom = np.searchsorted(-nv, grid[:, 1] + span / 2)
    rects = np.unique(np.column_stack([left, top, right, bottom]), axis=0)
    x0, y0, x1, y1 = rects.T
    valid = (
        (x0 > 0)
        & (y0 > 0)
        & (x1 < len(eu))
        & (y1 < len(nv))
        & ((x1 - x0) >= 8)
        & ((y1 - y0) >= 8)
    )
    rects = rects[valid]
    if not len(rects):
        return []
    x0, y0, x1, y1 = rects.T
    centres = np.column_stack([(eu[x0] + eu[x1]) / 2, -(nv[y0] + nv[y1]) / 2])
    size = np.column_stack([eu[x1] - eu[x0], nv[y0] - nv[y1]])
    tree = cKDTree(p)
    scores = np.zeros(len(rects))
    for i, neigh in enumerate(tree.query_ball_point(centres, span * 0.83, p=np.inf)):
        if neigh:
            unit = np.abs(p[neigh] - centres[i]) / size[i]
            inner = np.clip((0.41 - unit) * 6.25, 0, 1)
            scores[i] = np.dot(demand[neigh], inner.prod(axis=1))
    selected = []
    for _ in range(budget):
        if scores.max() < 4:
            break
        k = int(scores.argmax())
        selected.append((rects[k].tolist(), round(scores[k])))
        overlaps = (x0 < x1[k]) & (x1 > x0[k]) & (y0 < y1[k]) & (y1 > y0[k])
        scores[overlaps] = 0
    return selected


def rebalance(records, *, minimum, observations, pages):
    """Allocate pixels to supported sites with high peak and sustained demand.

    First cull isolated coverage, then order by peak² × total. No budget,
    no secondary material. Pages are ordered by priority in 64ths of the map.
    """
    if not (len(records) == len(observations) and 0 < minimum <= 1):
        raise ValueError("Missing profile or invalid occupancy threshold")
    valid = []
    for i, (row, a) in enumerate(zip(records, observations, strict=True)):
        key, total, peak, e, n = a
        if not (
            key == i + 1
            and 0 <= peak <= total
            and np.isfinite([total, peak, e, n]).all()
            and np.hypot(e, n) <= 1.01
            and 0 <= row["covered"] <= row["domain"]
            and row["domain"] > 0
        ):
            raise ValueError("Malformed area observations")
        if row["covered"] >= minimum * row["domain"] and peak > 0:
            valid.append((total * peak * peak, i))
    ranked = [
        i for score, i in sorted(valid, key=lambda p: (-p[0], p[1]))[: len(pages)]
    ]
    return ranked


def validate_pages(pages):
    occupied = np.zeros((64, 64), dtype=bool)
    for rect in pages:
        if not all(type(v) is int for v in rect):
            raise ValueError("Nonintegral atlas address")
        x, y, w, h = rect
        if (
            x < 0
            or y < 0
            or min(w, h) < 8
            or x + w > 64
            or y + h > 64
            or occupied[y : y + h, x : x + w].any()
        ):
            raise ValueError("Out of bounds or overlapping replacement")
        occupied[y : y + h, x : x + w] = True
    return occupied


def partition(points, triangles, rects, parent_n, layout=3, guard=0.055, pages=None):
    """Partition by full containment and validate every UV and winding.

    A packed 3-by-3 page uses 21/64 of the width for each cell. It leaves
    additional space for filtering, including the smallest compressed blocks.
    """
    if (
        not (0 < len(rects) <= layout**2 and 1 <= layout <= 8 and 0.05 <= guard < 0.2)
        or points.ndim != 2
        or points.shape[1] != 8
        or points.dtype != np.float32
        or triangles.ndim != 2
        or triangles.shape[1] != 3
        or triangles.dtype.kind not in "iu"
        or not np.isfinite(points).all()
        or np.any(triangles < 0)
        or np.any(triangles >= len(points))
    ):
        raise ValueError("Invalid chart source or budget")
    if pages is None:
        w = 64 // layout
        pages = [[(i % layout) * w, (i // layout) * w, w, w] for i in range(len(rects))]
    if len(rects) != len(pages):
        raise ValueError("Incomplete packed replacement")
    validate_pages(pages)
    uv = points[:, 6:].astype(float)
    parent = uv * parent_n
    owners = np.full(len(triangles), -1, dtype="i4")
    groups = []
    for i, box in enumerate(rects):
        x0, y0, x1, y1 = box
        if not (0 <= x0 < x1 <= parent_n and 0 <= y0 < y1 <= parent_n) or any(
            x0 < r and x1 > left and y0 < b and y1 > t for left, t, r, b in rects[:i]
        ):
            raise ValueError("Overlapping or misplaced chart")
        start = np.array([x0, y0])
        shape = np.array([x1 - x0, y1 - y0])
        local = (parent - start) / shape
        chosen = np.all((local > guard) & (local < 1 - guard), axis=1)
        ids = np.flatnonzero(chosen[triangles].all(axis=1))
        if not len(ids) or np.any(owners[ids] != -1):
            raise ValueError("Empty or duplicate partition")
        vertex, idx = np.unique(triangles[ids], return_inverse=True)
        idx = idx.reshape(-1, 3)
        mesh = points[vertex].copy()
        st = local[vertex]
        offset = np.array(pages[i][:2]) / 64
        frac = np.array(pages[i][2:]) / 64
        mesh[:, 6:] = offset + st * frac
        check = mesh[idx, 6:].astype(float)
        det = np.linalg.det(check[:, 1:] - check[:, :1])
        expected = start + ((check - offset) / frac) * shape
        if (
            np.any(det >= 0)
            or not np.array_equal(points[triangles[ids], :6], mesh[idx, :6])
            or np.max(abs(expected - parent[triangles[ids]])) > 0.001
        ):
            raise ValueError("Chart winding, position or UV failed")
        owners[ids] = i
        groups.append((ids, mesh, idx, st, vertex))
    return groups, owners


def edges(tri):
    pairs = tri[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    _, first, n = np.unique(
        np.sort(pairs, axis=1), axis=0, return_index=True, return_counts=True
    )
    if np.any(n > 2):
        raise ValueError("Non-manifold selected face")
    return pairs[first[n == 1]]


def linear(texture, uv):
    pixels = np.moveaxis(uv * texture.shape[0] - 0.5, -1, 0)[::-1]
    return np.stack(
        [
            ndi.map_coordinates(c.astype(float), pixels, order=1, mode="nearest")
            for c in texture.transpose(2, 0, 1)
        ],
        axis=-1,
    )


def seam_error(original, from_uv, packed, to_uv, tri):
    e = edges(tri)
    if not len(e):
        raise ValueError("Inset must have a perimeter")
    t = np.linspace(0, 1, 33)[None, :, None]

    def samples(uv):
        a, b = uv[e].astype(float).transpose(1, 0, 2)
        return a[:, None] + t * (b - a)[:, None]

    err = abs(linear(original, samples(from_uv)) - linear(packed, samples(to_uv)))
    return {
        "edges": len(e),
        "mean": float(err.mean()),
        "peak": float(err.max()),
        "p99": float(np.percentile(err, 99)),
    }


def project(xy, chart, faces, size):
    """Rasterize the *triangulated* inverse map, strictly checking shared edges.

    A continuous UV function evaluated once at the pixel centre is inaccurate on
    elongated triangles, especially where the background joins the closer ground.
    """
    if (
        len(xy) != len(chart)
        or xy.shape[1] != 2
        or not np.isfinite(xy).all()
        or not np.isfinite(chart).all()
        or np.any(chart < 0)
        or np.any(chart > 1)
        or not 4 <= size <= 2048
    ):
        raise ValueError("Invalid inset mapping")
    pixels = chart.astype(float) * size - 0.5
    field = np.full((size, size, 2), np.nan)
    for ids in faces:
        t = pixels[ids]
        lo = np.ceil(t.min(axis=0)).astype(int)
        hi = np.floor(t.max(axis=0)).astype(int)
        plane = t[1:] - t[0]
        if np.linalg.det(plane) >= 0:
            raise ValueError("Folded inset face")
        if (hi < lo).any():
            continue
        y, x = np.mgrid[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1]
        uv = np.stack([x, y], axis=-1)
        ab = (uv - t[0]) @ np.linalg.inv(plane)
        interior = (ab.min(axis=-1) >= -1e-9) & (ab.sum(axis=-1) <= 1 + 1e-9)
        mapped = xy[ids[0]] + ab[interior] @ (xy[ids[1:]] - xy[ids[0]])
        ix = y[interior], x[interior]
        prev = field[ix]
        if np.any(np.isfinite(prev) & (abs(prev - mapped) > 1e-6)):
            raise ValueError("Inconsistent overlap at inset")
        field[ix] = mapped
    return field


def paint(field, lo, observed, step, seed, allow, aspect=None):
    """Measured top envelopes with stylised occlusion and branch-scale highlights.

    Input is a metre grid of heights over ground. No top is inferred across
    missing evidence. All lobe radii and tiny highlights are procedural.
    """
    valid = np.isfinite(field[:, :, 0])
    if (
        field.ndim != 3
        or field.shape[2] != 2
        or field.shape[:2] != allow.shape
        or allow.dtype != bool
        or observed.ndim != 2
        or not np.isfinite(observed).all()
        or (observed < 0).any()
        or (observed > 45).any()
        or not 0 < step < 5
    ):
        raise ValueError("Invalid canopy height field")
    lo = np.asarray(lo)
    en = np.where(valid[..., None], field, lo - 1.0)
    grid = (en - lo - 0.5).transpose(2, 0, 1)

    def sample(values, order=1):
        return ndi.map_coordinates(values, grid, order=order, mode="constant")

    def blur(values, scale):
        return ndi.gaussian_filter(values.astype(float), scale, mode="nearest")

    supported = observed >= 4
    measured = ndi.median_filter(observed, 3, mode="constant")
    support = supported & (measured >= 4)
    density = blur(support, 1.65)
    top = blur(measured * support, 0.82) / np.maximum(0.15, blur(support, 0.82))
    peaks = np.argwhere((ndi.maximum_filter(top, 5) == top) & support)
    if len(peaks) < 3:
        return np.zeros((*valid.shape, 3)), np.zeros_like(valid, dtype=float)

    def ramp(x):
        t = np.clip(x, 0.0, 1.0)
        return t * t * (3 - 2 * t)

    weight = (
        ramp((ndi.distance_transform_edt(valid & allow) * step - 6) / 19)
        * ramp((sample(density) - 0.41) / 0.44)
        * sample(support.astype(float), 0)
    )
    rng = np.random.default_rng(seed)

    def noise(m):
        side = max(4, round(step * len(field) / m))
        a = rng.standard_normal((side, side))
        return ndi.zoom(a, len(field) / side, order=3, mode="reflect")

    mass, lobes, bough, fine = [noise(s) for s in [11.0, 2.4, 1.0, 0.44]]
    centres = peaks + 0.5
    radii = rng.uniform(1.95, 3.55, len(peaks))
    lift = np.clip(0.035 * (top[tuple(peaks.T)] - 12), -0.26, 0.23)
    query = (
        en
        - lo
        + np.stack(
            [0.40 * lobes + 0.16 * bough, 0.27 * noise(2.0) + 0.22 * fine], axis=-1
        )
    )
    # Driver projections compress apparent depth. Only procedural groups are
    # elongated. Ground support, measured heights and world locations stay fixed.
    if aspect is not None:
        a = np.asarray(aspect, dtype=float)
        if a.shape != (2,) or not np.isfinite(a).all() or np.linalg.norm(a) > 1.01:
            raise ValueError("Unusable view axis")
        basis = np.eye(2) - 0.50 * np.outer(a, a)
        query = query @ basis
        centres = centres @ basis
        radii *= 0.855
    crowns = cKDTree(centres)
    bump = np.zeros_like(weight)
    for start in range(0, len(query), 64):
        rows = slice(start, start + 64)
        d, ix = crowns.query(query[rows], k=min(4, len(peaks)))
        bump[rows] = np.max(1 + lift[ix] - (d / radii[ix]) ** 1.68, axis=-1).clip(
            -0.38, 1.21
        )
    relief = (
        1.47 * bump + 0.73 * sample(top) + 0.63 * lobes + 0.47 * bough + 0.27 * fine
    )
    detail = relief - blur(relief, 3.6 / step)
    dy, dx = np.gradient(blur(relief, 0.28 / step), step, step)
    beam = (0.79 - 0.38 * dx - 0.48 * dy) / np.sqrt(1 + dx * dx + dy * dy)
    exposed = np.clip(
        0.25
        + 0.35 * beam
        + 0.139 * detail
        + 0.098 * bump
        + 0.058 * mass
        + 0.09 * bough
        + 0.129 * fine,
        0.0,
        1.0,
    )
    shade = np.array([27.0, 38.0, 45.0])
    lit = np.array([90.0, 109.0, 70.0])
    colour = shade + (lit - shade) * exposed[:, :, None] ** 1.36
    colour += np.clip(mass * 0.68 + lobes * 0.29, -1.65, 1.65)[:, :, None] * [
        5.9,
        3.0,
        -2.0,
    ]
    if aspect is not None:
        # Repeated small clearings remain unpainted. Match the shaded parent
        # near open breaks and avoid a mottled high-contrast perimeter.
        cover = sample(density)
        grain = np.clip(noise(0.65), -2.0, 2.0)
        mix = 0.72 + 0.26 * ramp((cover - 0.48) / 0.45)
        colour = (
            np.array([53.0, 65.0, 55.0])
            + (colour - [53.0, 65.0, 55.0]) * mix[..., None]
        )
        colour += grain[..., None] * [4.0, 4.0, 3.0]
        colour = colour * 0.90 + colour.mean(axis=-1, keepdims=True) * 0.10
        weight *= 0.91
    return colour, weight
