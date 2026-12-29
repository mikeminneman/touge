"""Opt-in visual paving boundaries for reviewed junctions, in metres.

Keep the accepted and rejected triangles from the normal apron pass. Split
only unclassified triangles crossing the reviewed outlines. New pieces must
pass the original survey, split, obstruction and connectivity checks.
"""

from collections import Counter

import numpy as np
import shapely as sh
from scipy.sparse import coo_matrix, csgraph

from integrations import apron
from touge import acr, aprons, project, terrain_ir
from touge.acr import _require

INSET = 0.005  # Remain inside the review after float32 IR conversion.


def crossings(points, faces, rim, region, origin, accepted):
    """One index per interior edge, only beside existing side paving."""
    xy = points[:, [0, 2]].astype(float) * [1, -1] + origin
    sh.prepare(region)
    inside = sh.contains_xy(region, *xy.T)
    near = np.zeros(len(points), bool)
    near[faces[accepted]] = True
    a = faces.astype(np.int64)
    b = np.roll(a, -1, axis=1)
    keys = np.minimum(a, b) * len(points) + np.maximum(a, b)
    selected = (inside[a] ^ inside[b]) & (near[a] | near[b])
    selected &= (a >= rim) | (b >= rim)
    # Disqualify an edge on both of its incident faces if either is unstable.
    ids = np.flatnonzero(selected.any(1))
    p, q, r = points[faces[ids]].astype(float).transpose(1, 0, 2)
    normal = np.cross(q - p, r - p)
    steep = np.linalg.norm(normal[:, [0, 2]], axis=1) > 0.75 * normal[:, 1]
    skip = ids[steep | (normal[:, 1] < 1e-4)]
    edges = np.setdiff1d(keys[selected], keys[skip].ravel())
    i, j = np.divmod(edges, len(points))
    segments = sh.linestrings(np.stack([xy[i], xy[j]], axis=1))
    cuts = sh.intersection(segments, region.buffer(-INSET).boundary)
    # Multiple crossings, near-tangencies and endpoint slivers stay as before.
    unique = (sh.get_type_id(cuts) == 0) & ~sh.is_empty(cuts)
    pos = sh.get_coordinates(cuts[unique])
    i, j = i[unique], j[unique]
    start = np.linalg.norm(pos - xy[i], axis=1)
    end = np.linalg.norm(pos - xy[j], axis=1)
    keep = np.minimum(start, end) >= INSET
    fraction = start / (start + end)
    left = points[i].astype(float)
    add = left + (points[j] - left) * fraction[:, None]
    return keys, edges[unique][keep], add[keep].astype(points.dtype)


def split(points, faces, rim, region, origin, prior):
    """Preserve every old vertex and every unaffected triangle ID."""
    accepted = np.isin(prior, apron.ACCEPT)
    keys, edges, add = crossings(points, faces, rim, region, origin, accepted)
    for _ in range(8):
        if not len(edges):
            return points, faces, 0.0
        index = np.minimum(np.searchsorted(edges, keys), len(edges) - 1)
        hit = edges[index] == keys
        _require(
            np.all(np.bincount(index[hit], minlength=len(edges)) == 2),
            "Unpaired apron contour crossing",
        )
        changed = np.flatnonzero(hit.any(1))
        _require(np.all(prior[changed] == ""), "Attempt to split a reviewed face")
        mid = np.where(hit[changed], index[changed] + len(points), -1)
        children, local = aprons.subdivide(faces[changed], mid)
        parent = changed[local]
        v = np.vstack([points, add])
        base = points[faces[parent]].astype(float)
        n = np.cross(base[:, 1] - base[:, 0], base[:, 2] - base[:, 0])
        xyz = v[children].astype(float)
        twice_area = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])[:, 1]
        error = np.max(
            abs(((xyz - base[:, :1]) * n[:, None]).sum(2) / n[:, 1:2]), axis=1
        )
        # If quantisation creates a sliver remove its cuts on *both* sides.
        bad = (twice_area < 1e-5) | (error > 0.0012)
        if not bad.any():
            break
        remove = index[parent[bad]][hit[parent[bad]]]
        keep = ~np.isin(np.arange(len(edges)), remove)
        edges, add = edges[keep], add[keep]
    else:
        raise ValueError("Unstable apron contour subdivision")
    _, first = np.unique(parent, return_index=True)
    extra = np.ones(len(children), bool)
    extra[first] = False
    f = faces.copy()
    f[parent[first]] = children[first]
    f = np.vstack([f, children[extra]])
    _require(len(f) - len(faces) == 2 * len(add), "Unpaired apron contour triangles")
    acr._check_faces(v, f)
    return v, f, float(error.max())


def minimum_edge(points, faces, edge, fixed, optional):
    """Choose the shortest material boundary on eligible triangles only.

    Nodes 0 and 1 are fixed ground and fixed paving. Each optional triangle
    gets its own node. A change in material costs the shared edge length.
    A component with no path to original paving therefore stays unpaved.
    """
    _require(not np.any(fixed & optional), "Conflicting apron decisions")
    if not optional.any():
        return fixed.copy(), 0.0, 0.0
    labels = fixed.astype(np.int32)
    labels[optional] = np.arange(optional.sum()) + 2
    pairs = np.stack([faces, np.roll(faces, -1, axis=1)], axis=2).reshape(-1, 2)
    pairs.sort(axis=1)
    sides, order, count = np.unique(
        pairs, axis=0, return_inverse=True, return_counts=True
    )
    _require(np.all(count <= 2), "Non-manifold apron edges")
    first = np.cumsum(count) - count
    incident = labels[np.argsort(order) // 3]
    a, b = incident[first], np.where(count == 2, incident[first + count - 1], 0)
    # A lone edge borders fixed ground, except along the immutable road rim.
    take = ((a >= 2) | (b >= 2)) & ((count == 2) | (sides[:, 1] >= edge))
    a, b = a[take], b[take]
    i, j = sides[take].T
    length = np.linalg.norm(
        points[i][:, [0, 2]].astype(float) - points[j][:, [0, 2]], axis=1
    )
    # SciPy's sparse max-flow takes integer capacities. Ten micrometres is
    # finer than the projected vertex precision over this route.
    cost = np.maximum(1, np.rint(length * 100_000)).astype(np.int64)
    _require(cost.sum() < 2**31, "Excessive apron contour length")
    size = int(optional.sum()) + 2
    graph = coo_matrix(
        (np.r_[cost, cost], (np.r_[a, b], np.r_[b, a])), shape=(size, size)
    ).tocsr()
    residual = graph - csgraph.maximum_flow(graph, 1, 0).flow
    residual.eliminate_zeros()
    reached = csgraph.breadth_first_order(residual, 1, return_predecessors=False)
    _require(0 not in reached, "Incomplete apron material cut")
    mask = np.isin(np.arange(size), reached)
    before = length[(a == 1) != (b == 1)].sum()
    after = length[mask[a] != mask[b]].sum()
    _require(after <= before + 1e-5 * len(length), "Apron contour regressed")
    return mask[labels], float(before), float(after)


def choose(points, faces, edge, previous, status, measure):
    """Use the same evidence gates. Preserve prior rejections and warnings."""
    known = previous != ""
    fixed = np.isin(previous, apron.ACCEPT)
    # Adding neighbours may connect a previously isolated patch. Keep its
    # rejection. All other existing evidence must reproduce exactly.
    status[(previous == "isolated") & np.isin(status, apron.ACCEPT)] = "isolated"
    _require(np.array_equal(previous[known], status[known]), "Changed apron evidence")
    optional = ~known & np.isin(status, apron.ACCEPT)
    keep, before, after = minimum_edge(points, faces, edge, fixed, optional)
    _require(
        np.all(keep[fixed])
        and not np.any(keep & ~(fixed | optional))
        and aprons.connected(faces[keep], measure[keep]).all(),
        "Unsafe apron selection",
    )
    held = optional & ~keep
    stats = {
        "preserved_paving": int(fixed.sum()),
        "preserved_rejections": int((known & ~fixed).sum()),
        "new_paving": int((keep & optional).sum()),
        "added_m2": {
            key: round(float(measure[keep & optional & (status == key)].sum()), 3)
            for key in apron.ACCEPT
        },
        "withheld": dict(Counter(status[held].tolist())),
        "interface_before_m": round(before, 3),
        "interface_after_m": round(after, 3),
    }
    status[held] = "verge"
    return stats


def align(stage_dir, stage, survey, source, target, points, faces, edge, base):
    """Run within the disposable apron preparation folder, before publishing."""
    prior = np.full(len(faces), "", dtype="<U16")

    def remember(name, ids, status, measure):
        prior[ids] = status

    original, _ = apron.proposals(
        stage, survey, source, points, faces, edge, review=remember
    )
    _, _, areas = aprons.outlines(source)
    region = sh.union_all(
        [
            area["bounds"].difference(sh.union_all([p for _, p in area["cuts"]]))
            for area in areas
        ]
    )
    ref = stage["coordinates"]["origin"]
    outer = stage["validation"]["terrain"]["outer_count"]
    v, f, error = split(
        points, faces, edge + outer, region, [ref["easting"], ref["northing"]], prior
    )
    prior = np.pad(prior, (0, len(f) - len(faces)), constant_values="")
    _require(
        np.array_equal(points, v[: len(points)])
        and np.array_equal(
            f[: len(faces)][prior[: len(faces)] != ""], faces[prior[: len(faces)] != ""]
        ),
        "Moved reviewed terrain",
    )
    comparison = {}

    def filter_area(name, ids, status, measure):
        comparison[name] = choose(v, f[ids], edge, prior[ids], status, measure)

    final, regions = apron.proposals(
        stage, survey, source, v, f, edge, review=filter_area
    )
    _require(
        set(original["faces"]).issubset(final["faces"])
        and all(
            original[k] == final[k]
            for k in ("tiles", "ground_sha256", "settings_sha256")
        ),
        "Changed apron survey or lost accepted faces",
    )
    replacement = target.with_name("aligned.glb")
    apron.write_surface(target, replacement, v, f)
    check, indices = terrain_ir._arrays(*apron.glb(replacement), 1, terrain_ir.GRASS)
    _require(
        np.array_equal(v, check) and np.array_equal(f, indices),
        "Changed apron edge payload",
    )
    _, _, grid, current = apron.surface(stage_dir, stage)
    _require(all(base[k] == current[k] for k in current), "Changed apron source")
    shared, attached = terrain_ir._check_tin(grid, check, indices, outer)
    added = len(v) - len(points)
    stats = base["refinement"]
    stats["added_vertices"] += added
    stats["added_triangles"] += 2 * added
    stats["max_height_error_m"] += error
    stats.update(shared_edges=shared, attachment_edges=attached)
    base["refined_sha256"] = project.sha(replacement)
    base["edge_alignment"] = {
        "baseline": original["areas"],
        "areas": comparison,
        "inset_m": INSET,
        "added_triangles": 2 * added,
        "max_projection_error_m": error,
    }
    verify({**base, **final, "triangles": len(final["faces"])})
    replacement.replace(target)
    return v, f, final, regions


def verify(info):
    """Require the registered before/after counts and seam certificate."""
    audit = info["edge_alignment"]
    stats = info["refinement"]
    _require(
        stats["open_interior_edges"] == 0
        and stats["max_shared_gap_m"] == 0
        and 0 <= stats["max_height_error_m"] <= 0.002
        and 0 <= audit["max_projection_error_m"] <= stats["max_height_error_m"]
        and 0 <= audit["added_triangles"] <= stats["added_triangles"]
        and stats["added_triangles"] == 2 * stats["added_vertices"],
        "Invalid apron edge geometry",
    )
    before = {a["id"]: a for a in audit["baseline"]}
    after = {a["id"]: a for a in info["areas"]}
    _require(
        before.keys() == after.keys() == audit["areas"].keys()
        and sum(a["triangles"] for a in after.values()) == info["triangles"],
        "Incomplete apron edge review",
    )
    for name, area in audit["areas"].items():
        baseline = before[name]
        actual = after[name]
        _require(
            area["preserved_paving"] == baseline["triangles"]
            and area["preserved_rejections"]
            == sum(baseline["counts"].values()) - baseline["triangles"]
            and actual["triangles"] == area["preserved_paving"] + area["new_paving"]
            and all(
                actual["counts"].get(k, 0) >= n for k, n in baseline["counts"].items()
            ),
            "Lost apron evidence or warning",
        )
