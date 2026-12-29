"""Optional interior probes and local refinement of the compact terrain TIN.

All XYZ are east, up, south (metres). Only GRS+ faces are eligible. Compare
where edges cross in plan, since two triangulations can share every retained
vertex and still interpolate very different heights between them.
"""

import numpy as np
import shapely as sh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from . import aprons, terrain_ir
from .acr import _require
from .terrain import perimeter

BUDGET = 25_000
BAND = 2.5
GRADE = 9.5
SUPPORT_M = 0.0145
_BASE = 1 << 30


def _keys(faces):
    a = faces.ravel().astype(np.int64)
    b = np.roll(faces, -1, axis=1).ravel().astype(np.int64)
    return np.minimum(a, b) * _BASE + np.maximum(a, b)


def _edges(keys):
    return np.column_stack(np.divmod(keys, _BASE))


def _cross(a, b):
    return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


def _near_edges(tree, points, faces):
    near = tree.query(points[:, ::2])[0] <= 3.0
    return np.unique(_keys(faces[near[faces].any(1)]))


def _unpaired(source, source_faces, points, faces, tree):
    """Map retained samples, then remove edges shared by both surfaces."""
    dist, match = cKDTree(source[:, ::2]).query(points[:, ::2])
    _require(
        not dist.any() and np.array_equal(source[match], points),
        "Compact points moved before terrain guard",
    )
    full = _near_edges(tree, source, source_faces)
    edges = _edges(_near_edges(tree, points, faces))
    ids = match[edges]
    compact = ids.min(1) * _BASE + ids.max(1)
    return _edges(full[~np.isin(full, compact)]), edges[~np.isin(compact, full)], match


def _distance(tree, query):
    """Distance to the nearer of the two segments at the closest rim point."""
    dist, i = tree.query(query)
    offset = query - tree.data[i]
    for step in (-1, 1):
        delta = tree.data[(i + step) % tree.n] - tree.data[i]
        t = np.clip((delta * offset).sum(1) / (delta**2).sum(1), 0, 1)
        dist = np.minimum(dist, np.linalg.norm(offset - t[:, None] * delta, axis=1))
    return dist


def _crossings(lines, index, points, edges, tree):
    """Each compact edge may have several distinct interior hits."""
    display = points[edges].astype(float)
    i, j = index.query(sh.linestrings(display[:, :, ::2]))
    a, b = lines[j, 0], display[i, 0]
    ray, side = lines[j, 1] - a, display[i, 1] - b
    delta = (b - a)[:, ::2]
    den = _cross(ray[:, ::2], side[:, ::2])
    den[abs(den) < 1e-14] = np.nan
    u = _cross(delta, side[:, ::2]) / den
    t = _cross(delta, ray[:, ::2]) / den
    ok = (u >= 0) & (u <= 1) & (t > 0) & (t < 1)
    target = a[ok] + ray[ok] * u[ok, None]
    current = b[ok] + side[ok] * t[ok, None]
    return (
        i[ok],
        t[ok],
        target,
        abs(target[:, 1] - current[:, 1]),
        _distance(tree, target[:, ::2]),
    )


def _metrics(sample):
    errors = sample[3][sample[4] <= BAND]
    return {
        "probes": len(errors),
        "over_10cm": int((errors > 0.10).sum()),
        "over_20cm": int((errors > 0.20).sum()),
        "max_m": float(errors.max(initial=0)),
    }


def _replace(faces, selected, children, parent):
    """Preserve indices for all untouched triangles."""
    indices = np.unique(parent, return_index=True)[1]
    out = faces.copy()
    out[selected] = children[indices]
    return np.vstack([out, np.delete(children, indices, axis=0)])


def _geometry(tri):
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    span = np.linalg.norm(
        tri[:, :, ::2] - np.roll(tri[:, :, ::2], 1, axis=1), axis=2
    ).max(1)
    twice_area = n[:, 1]
    return (
        twice_area,
        twice_area / span,
        np.linalg.norm(n[:, ::2], axis=1) / np.maximum(twice_area, 1.0e-12),
    )


def _pair(keys, codes, offset):
    ids = np.minimum(np.searchsorted(codes, keys), len(codes) - 1)
    hit = codes[ids] == keys
    _require(
        np.all(np.bincount(ids[hit], minlength=len(codes)) == 2),
        "Unpaired terrain guard edge",
    )
    return hit.any(1), np.where(hit, ids + offset, -1)


def _split(points, faces, codes, extra):
    """Insert one shared position per edge. Reject slivers on either side."""
    empty = (points, faces, np.empty((0, 2), np.int64))
    if not len(codes):
        return empty
    mark = np.zeros(len(points), bool)
    mark[_edges(codes).ravel()] = True
    ids = np.flatnonzero(mark[faces].sum(1) >= 2)
    keys = _keys(faces[ids]).reshape(-1, 3)
    for attempt in range(24):
        affected, middle = _pair(keys, codes, len(points))
        selected = ids[affected]
        children, parent = aprons.subdivide(faces[selected], middle[affected])
        vertices = np.vstack([points, extra])
        area, altitude, grade = _geometry(vertices[children].astype(float))
        thin = (area < 0.0002) | (altitude < 0.003)
        bad = thin | (grade > GRADE)
        if not bad.any():
            break
        if attempt < 5 and not thin.any():
            # Limit the correction, never move an established vertex.
            factor = np.ones(len(extra))
            affected_ids = middle[affected][parent[bad]].ravel() - len(points)
            yes = affected_ids >= 0
            scale = 1 / (1.08 + np.maximum(0, grade[bad] / GRADE - 1))
            np.minimum.at(factor, affected_ids[yes], np.repeat(scale, 3)[yes])
            a, b = _edges(codes).T
            offset = extra[:, ::2].astype(float) - points[a, ::2]
            ray = (points[b] - points[a]).astype(float)
            base = points[a, 1] + ray[:, 1] * (offset * ray[:, ::2]).sum(1) / (
                ray[:, ::2] ** 2
            ).sum(1)
            extra[:, 1] = base + factor * (extra[:, 1] - base)
            continue
        remove = middle[affected][parent[thin if thin.any() else bad]].ravel() - len(
            points
        )
        use = ~np.isin(np.arange(len(codes)), remove)
        codes, extra = codes[use], extra[use]
        if not len(codes):
            return empty
    else:
        raise ValueError("Unstable terrain guard splits")
    result = _replace(faces, selected, children, parent)
    new = _edges(np.unique(_keys(children)))
    return vertices, result, new[new[:, 1] >= len(points)]


def _choose(points, edges, sample, rim, allowance):
    """Prioritize the worst interior hit per side, with an outer taper."""
    i, t, target, error, distance = sample
    step = points[edges[:, 1], ::2].astype(float) - points[edges[:, 0], ::2]
    margin = np.minimum(t, 1 - t) * np.linalg.norm(step, axis=1)[i]
    eligible = (
        (margin > 0.012)
        & (edges[i, 1] >= rim)
        & (error > 0.103 + 0.35 * np.maximum(distance - 2.65, 0))
    )
    ids = np.flatnonzero(eligible)
    ranked = ids[np.argsort(-error[ids], kind="stable")]
    first = np.unique(i[ranked], return_index=True)[1]
    take = ranked[np.sort(first)[:allowance]]
    a, b = edges[i[take]].T
    keys = a * _BASE + b
    order = np.argsort(keys)
    return keys[order], target[take[order]].astype("<f4")


def _probes(points, faces, query):
    """Measure each covered sample against its actual triangle plane."""
    triangles = points[faces].astype(float)
    index = sh.STRtree(sh.polygons(triangles[:, :, ::2]))
    i, j = index.query(sh.points(query[:, ::2]), predicate="intersects")
    tri = triangles[j]
    u = tri[:, 1, ::2] - tri[:, 0, ::2]
    v = tri[:, 2, ::2] - tri[:, 0, ::2]
    q = query[i, ::2] - tri[:, 0, ::2]
    det = _cross(u, v)
    uv = np.column_stack([_cross(q, v) / det, _cross(u, q) / det])
    weights = np.column_stack([1 - uv.sum(1), uv])
    error = abs((tri[:, :, 1] * weights).sum(1) - query[i, 1])
    return i, j, weights, abs(det), error


def _limits(d):
    return np.select(
        [d <= 2.5, d <= 8, d <= 24, d <= 58], [0.04, 0.1, 0.25, 0.5], default=1.0
    )


def _restore(points, faces, old, source, drop, tree):
    """Retest discarded points inside changed triangles after each pass."""
    restored = []
    for _ in range(16):
        ids = np.flatnonzero((faces >= old).any(1))
        if not len(ids):
            break
        i, j, w, area, error = _probes(points, faces[ids], source[drop])
        distance = tree.query(source[drop[i], ::2])[0]
        bad = error > _limits(distance)
        if not bad.any():
            break
        goal, parents = drop[i[bad]], ids[j[bad]]
        tri = points[faces[parents]].astype(float)
        lengths = np.linalg.norm(
            np.roll(tri[:, :, ::2], 1, axis=1) - np.roll(tri[:, :, ::2], -1, axis=1),
            axis=2,
        )
        heights = area[bad, None] * w[bad] / lengths
        close = heights.min(1) < 0.035
        if close.any():
            # Avoid a sliver by routing the common edge through the source point.
            idx = (heights[close].argmin(1)[:, None] + [1, 2]) % 3
            sides = np.sort(
                np.take_along_axis(faces[parents[close]], idx, axis=1), axis=1
            ).astype(np.int64)
            target, first = np.unique(goal[close], return_index=True)
            sides, first = np.unique(sides[first], axis=0, return_index=True)
            target = target[first]
            codes = sides[:, 0] * _BASE + sides[:, 1]
            chosen, mid = _pair(_keys(faces).reshape(-1, 3), codes, len(points))
            sub, parent = aprons.subdivide(faces[chosen], mid[chosen])
            faces = _replace(faces, chosen, sub, parent)
        else:
            chosen, first = np.unique(parents, return_index=True)
            target = goal[first]
            start = faces[chosen]
            centre = np.arange(len(points), len(points) + len(target))
            children = np.vstack(
                [
                    np.column_stack([start[:, k], start[:, (k + 1) % 3], centre])
                    for k in range(3)
                ]
            ).astype(faces.dtype)
            faces = _replace(
                faces, chosen, children, np.tile(np.arange(len(chosen)), 3)
            )
        points = np.vstack([points, source[target]])
        restored.extend(target.tolist())
        area, altitude, grade = _geometry(
            points[faces[(faces >= old).any(1)]].astype(float)
        )
        _require(
            np.all((area >= 0.0002) & (altitude >= 0.003) & (grade <= GRADE)),
            "Unstable restored terrain sample",
        )
    else:
        raise ValueError("Terrain guard restoration failed to converge")
    return points, faces, np.asarray(restored, dtype=np.int64)


def _audit(points, faces, source, drop, tree):
    """All discarded source samples, including those outside the repair band."""
    err = np.full(len(drop), -np.inf)
    probes = source[drop]
    index = sh.STRtree(sh.points(probes[:, ::2]))
    for start in range(0, len(faces), 50000):
        block = faces[start : start + 50000]
        xy = points[block][:, :, ::2]
        local = np.unique(index.query(sh.box(*xy.min(1).T, *xy.max(1).T))[1])
        if not len(local):
            continue
        i, _, _, _, error = _probes(points, block, probes[local])
        np.maximum.at(err, local[i], error)
    dist = tree.query(probes[:, ::2])[0]
    _require(
        np.isfinite(err).all() and np.all(err <= _limits(dist)),
        "Unsupported or changed discarded terrain sample",
    )
    return {
        "discarded": len(drop),
        "max_height_m": float(err.max(initial=0)),
        "p95_height_m": float(np.percentile(err, 95)) if len(err) else 0.0,
        "max_height_within_2_5m": float(err[dist <= 2.5].max(initial=0)),
        "max_height_within_8m": float(err[dist <= 8].max(initial=0)),
    }


def _patches(faces, edges):
    """Index connected groups along edges unique to one of the two TINs."""
    codes = edges[:, 0] * _BASE + edges[:, 1]
    all_keys = _keys(faces)
    hits = np.flatnonzero(np.isin(all_keys, codes))
    order = hits[np.argsort(all_keys[hits])]
    k = all_keys[order]
    rows, inv = np.unique(order // 3, return_inverse=True)
    joint = k[1:] == k[:-1]
    adjacency = coo_matrix(
        (np.ones(joint.sum(), np.uint8), (inv[:-1][joint], inv[1:][joint])),
        shape=(len(rows), len(rows)),
    )
    _, labels = connected_components(adjacency, directed=False)
    # Input edges are sorted. The count includes solitary boundary edges.
    first = np.r_[True, ~joint]
    _require(np.array_equal(k[first], codes), "Missing terrain patch edges")
    kinds = labels[inv[first]]
    ranked = rows[np.argsort(labels)]
    offsets = np.r_[0, np.cumsum(np.bincount(labels))]
    return kinds, lambda i: ranked[offsets[i] : offsets[i + 1]]


def _margin(faces, base):
    """All boundary segments except those on the pavement side."""
    keys, counts = np.unique(_keys(faces), return_counts=True)
    return keys[(counts == 1) & (keys % _BASE >= base)]


def _fan(source, start, end, retained, source_faces, next_id):
    """Move the omitted rim samples 14.5 mm out from the retained chord."""
    seam = source[start : end + 1].astype(float)
    slope = seam[-1] - seam[0]
    tangent = slope[::2] / np.linalg.norm(slope[::2])
    normal = np.array([-tangent[1], tangent[0]])
    support = seam[1:-1].copy()
    d = (support[:, ::2] - seam[0, ::2]) @ normal
    support[:, ::2] += normal * (SUPPORT_M - d[:, None])
    n = len(support)
    cap = retained[source_faces].copy()
    cap[cap < 0] = next_id + source_faces[cap < 0] - start - 1
    u, w = retained[[start, end]]
    mid = n // 2
    bridge = [[w, u, next_id + mid]]
    for j in range(mid):
        bridge.append([next_id + j + 1, u, next_id + j])
    for j in range(mid, n - 1):
        bridge.append([next_id + j, next_id + j + 1, w])
    return np.vstack([cap, bridge]), support.astype("<f4")


def _rim_fans(
    source,
    source_faces,
    old_edge,
    points,
    faces,
    match,
    full,
    edges,
    sample,
    budget=4_000,
):
    """Prioritize isolated, high-error changes caused by dropping road rows."""
    picked = (sample[3] > 0.25) & (sample[4] <= BAND)
    if not picked.any() or np.count_nonzero(match < old_edge) == old_edge:
        return points, faces, edges, 0
    idx, group = _patches(faces, edges)
    ref, src_group = _patches(source_faces, full)
    keys = full[:, 0] * _BASE + full[:, 1]
    reverse = np.full(len(source), -1, np.int64)
    reverse[match] = np.arange(len(match))
    ranks = np.argsort(-sample[3][picked], kind="stable")
    plans = idx[sample[0][picked]][ranks]
    todo = plans[np.sort(np.unique(plans, return_index=True)[1])]
    original = len(points)
    size = 0
    patches = []
    additions = []
    pins = []
    modified = faces.copy()
    for i in todo:
        rows = group(i)
        base = match[faces[rows]]
        kept = np.unique(base)
        rim = kept[kept < old_edge]
        if len(rim) != 2:
            continue
        start, end = rim
        if (reverse[end] - reverse[start]) != 1:
            continue
        count = end - start - 1
        if not (1 <= count <= 5 and size + count <= min(budget, BUDGET // 2 - 600)):
            continue
        seed = start * _BASE + start + 1
        j = np.searchsorted(keys, seed)
        if j == len(keys) or keys[j] != seed:
            continue
        original_faces = source_faces[src_group(ref[j])].astype(np.int64)
        if len(original_faces) != len(rows) + count:
            continue
        removed = np.arange(start + 1, end)
        if not np.all(reverse[removed] < 0):
            continue
        if not np.array_equal(np.unique(original_faces), np.union1d(kept, removed)):
            continue
        if not np.array_equal(
            _margin(base, old_edge), _margin(original_faces, old_edge)
        ):
            continue
        next_id = original + size
        local, extra = _fan(source, start, end, reverse, original_faces, next_id)
        old = local < original
        xyz = np.empty((*local.shape, 3), float)
        xyz[old] = points[local[old]]
        xyz[~old] = extra[local[~old] - next_id]
        area, height, grade = _geometry(xyz)
        if np.any((area < 0.0002) | (height < 0.003) | (grade > GRADE)):
            continue
        modified[rows] = local[: len(rows)]
        additions.append(local[len(rows) :])
        pins.append(extra)
        size += count
        patches.append(i)
    if not patches:
        return points, faces, edges, 0
    return (
        np.vstack([points, *pins]),
        np.vstack([modified, *additions]).astype(faces.dtype),
        edges[~np.isin(idx, patches)],
        len(patches),
    )


def refine(display, source, source_faces, old_edge, outer_count, points, faces, stats):
    """Return new display terrain arrays and diagnostics. All inputs stay intact."""
    rim = len(perimeter(display))
    old = len(points)
    _require(
        max(len(source), old + BUDGET) < _BASE
        and np.array_equal(points[:rim], perimeter(display))
        and np.array_equal(
            points[rim : rim + outer_count], source[old_edge : old_edge + outer_count]
        ),
        "Changed terrain guard rim",
    )
    tree = cKDTree(source[:old_edge, ::2])
    full, initial, match = _unpaired(source, source_faces, points, faces, tree)
    dropped = np.setdiff1d(np.arange(old_edge + outer_count, len(source)), match)
    _require(len(dropped) == stats["discarded"], "Stale terrain selection")
    lines = source[full].astype(float)
    index = sh.STRtree(sh.linestrings(lines[:, :, ::2]))
    edges = initial
    v, f = points, faces
    for turn in range(16):
        sample = _crossings(lines, index, v, edges, tree)
        if turn == 0:
            before = _metrics(sample)
            v, f, edges, fans = _rim_fans(
                source, source_faces, old_edge, v, f, match, full, edges, sample
            )
            if fans:
                sample = _crossings(lines, index, v, edges, tree)
        budget = max(0, BUDGET // 2 - 600 - (len(v) - old))
        codes, extra = _choose(v, edges, sample, rim, budget)
        v, f, edges = _split(v, f, codes, extra)
        if not len(edges):
            break
    v, f, restored = _restore(v, f, old, source, dropped, tree)
    _require(
        np.array_equal(v[:old], points)
        and len(f) - len(faces) == 2 * (len(v) - old) <= BUDGET,
        "Terrain guard moved existing vertices or exceeded budget",
    )
    terrain_ir._check_tin(display, v, f, outer_count)
    audit = _audit(v, f, source, np.setdiff1d(dropped, restored), tree)
    keys = np.unique(_keys(f))
    kept = initial[np.isin(initial[:, 0] * _BASE + initial[:, 1], keys)]
    all_edges = _edges(keys)
    remaining = np.vstack([kept, all_edges[all_edges[:, 1] >= old]])
    after = _metrics(_crossings(lines, index, v, remaining, tree))
    _require(
        after["over_20cm"] <= before["over_20cm"]
        and after["max_m"] <= before["max_m"] + 0.001,
        "Terrain guard worsened edge crossings",
    )
    report = {
        "added_vertices": len(v) - old,
        "fan_patches": fans,
        "added_triangles": len(f) - len(faces),
        "restored_samples": len(restored),
        "band_m": BAND,
        "before": before,
        "after": after,
        "warning": "Display versus collision only. Both can miss measured channels and wall faces.",
    }
    return v, f, {**stats, **audit, "guard": report}


def _planes(vertices, triangles, tree, query):
    from matplotlib.tri import Triangulation

    near = tree.query(vertices[:, ::2])[0] <= 3.0
    local = triangles[near[triangles].any(1)]
    _require(len(local) > 0, "Missing corridor terrain")
    ids, remap = np.unique(local, return_inverse=True)
    x, h, z = vertices[ids].astype(float).T
    # Upward-facing GLB triangles are clockwise in the east/south plane.
    tin = Triangulation(x, z, remap.reshape(-1, 3)[:, [0, 2, 1]])
    finder = tin.get_trifinder()
    planes = tin.calculate_plane_coefficients(h)
    height = np.full(len(query), np.nan)
    for start in range(0, len(query), 250_000):
        q = query[start : start + 250_000]
        idx = finder(*q.T)
        ok = idx >= 0
        coeff = planes[idx[ok]]
        height[start : start + len(q)][ok] = (coeff[:, :2] * q[ok]).sum(1) + coeff[:, 2]
    return height


def corridor(grid, source, source_faces, points, faces):
    """Independent fixed-XY audit for compact and refined surfaces.

    Probe both sides at every full-resolution road row, 5–245 cm outward
    in steps of 10 cm. Report holes separately. No mesh or metadata writes.
    """
    rim = grid[:, [0, -1], ::2].astype(float)
    delta = rim[:, 1] - rim[:, 0]
    widths = np.linalg.norm(delta, axis=1)
    _require(np.all(widths > 0), "Collapsed corridor row")
    normal = delta / widths[:, None]
    offsets = np.arange(5, 250, 10) / 100
    rays = normal[:, None, None] * np.array([-1, 1])[None, :, None, None]
    query = (rim[:, :, None] + rays * offsets[None, None, :, None]).reshape(-1, 2)
    tree = cKDTree(perimeter(grid)[:, ::2])
    ref = _planes(source, source_faces, tree, query)
    test = _planes(points, faces, tree, query)
    error = abs(test - ref)
    valid = error[np.isfinite(error)]
    _require(len(valid) > 0, "No common corridor samples")
    row, side, step = np.unravel_index(
        np.nanargmax(error), (len(grid), 2, len(offsets))
    )
    return {
        "probes": len(query),
        "missing_source": int(np.isnan(ref).sum()),
        "missing_display": int(np.isnan(test).sum()),
        "paired": len(valid),
        "over_10cm": int((valid > 0.10).sum()),
        "over_20cm": int((valid > 0.20).sum()),
        "p95_m": float(np.percentile(valid, 95)),
        "p99_m": float(np.percentile(valid, 99)),
        "max_m": float(valid.max()),
        "worst": {
            "row": int(row),
            "side": ("right", "left")[side],
            "offset_m": float(offsets[step]),
        },
    }
