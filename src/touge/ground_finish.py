"""Portable appearance-only masks on a registered pair of terrain materials.

Geometry stays in local metres E,N,U. Evidence uses the matching absolute ENU
origin. One mask per welded position, including material and UV duplicates.
The geometry is read-only. The only output for rendering is normalized RGBA8.
"""

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from . import art_boundary as ab
from . import ground_art as ga


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def safe_section(s, ranges, fade=5.0):
    y = np.ones_like(s, dtype=float)
    for lo, hi in ranges:
        if not np.isfinite([lo, hi]).all() or lo >= hi or fade <= 0:
            raise ValueError("Invalid hold interval")
        y = np.minimum(y, smooth(0, fade, np.maximum(lo - s, s - hi)))
    return y


def season(s, left, setback, rules):
    """Reach-specific field colour suggestion, centre and broad edge independently."""
    result = np.zeros(len(s))
    for row in rules:
        a, b = row["guide"]
        c, d = row["cut"]
        near, far = row["width"]
        fade = row["fade"]
        side = row["side"]
        if not (
            a < c < d < b
            and 0.78 < near < far <= 10
            and 0 < fade <= (b - a) * 0.5
            and side in {"left", "right"}
            and row["reference"].strip()
        ):
            raise ValueError("Unregistered seasonal treatment")
        weight = smooth(0, fade, np.minimum(s - a, b - s))
        wide = smooth(a, c, s) * (1 - smooth(d, b, s))
        reach = near + (far - near) * wide
        skirt = smooth(0.78, near, setback) * (1 - smooth(reach * 0.68, reach, setback))
        result = np.maximum(
            result, (left > 0 if side == "left" else left < 0) * weight * skirt
        )
    return result


def protected_faces(xyz, faces, guards, metres):
    """Conservative XY test against the whole triangle including degenerate spans."""
    if not np.isfinite(metres) or metres < 0:
        raise ValueError("Invalid exclusion distance")
    found = np.zeros(len(faces), bool)
    if not len(guards):
        return found
    guards = np.asarray(guards, dtype=object)
    if np.any(sh.is_empty(guards) | ~sh.is_valid(guards)):
        raise ValueError("Empty or invalid exclusion")
    # Filter the many bank triangles against a few local bounds first.
    index = sh.STRtree(guards)
    for start in range(0, len(faces), 32768):
        tri = xyz[faces[start : start + 32768], :2]
        lo, hi = tri.min(1) - metres, tri.max(1) + metres
        ii, jj = index.query(sh.box(*lo.T, *hi.T))
        if not len(ii):
            continue
        rows, back = np.unique(ii, return_inverse=True)
        hull = sh.convex_hull(sh.multipoints(tri[rows]))
        hit = sh.dwithin(hull[back.ravel()], guards[jj], metres)
        found[start + ii[hit]] = True
    return found


def normals(xyz, triangles):
    acc = np.zeros_like(xyz, dtype=np.float64)
    for start in range(0, len(triangles), 65536):
        f = triangles[start : start + 65536]
        a, b, c = xyz[f].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        n *= np.where(n[:, 2:] < 0, -1, 1)
        for ids in f.T:
            np.add.at(acc, ids, n)
    return acc / np.maximum(1.0e-10, np.linalg.norm(acc, axis=1)[:, None])


def canopy(grid, data, xy):
    """Blend repeated raised returns over a small neighbourhood.

    Several cells must agree. Missing local support is still a veto outside
    this filter. No species, individual plant, mowing date or exclusion is inferred.
    """
    hi = np.zeros(len(xy))
    mid = np.zeros(len(xy))
    weight = np.zeros(len(xy))
    centre = np.floor(xy) + 0.5
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            at = centre + [i, j]
            q = ga.sample(grid, data, at)
            k = np.prod(np.maximum(0, 1.5 - np.abs(at - xy)), axis=1) * q["ok"]
            hi += k * (q["upper"] >= 3)
            mid += k * (q["middle"] >= 3)
            weight += k
    # The theoretical kernel sum is at least four at each point.
    return hi / np.maximum(3, weight), mid / np.maximum(3, weight)


def weights(xyz, edge, road, grid, data, origin, rules):
    """Channels: living ground, overhead cover, dry mat, common stone edge."""
    xyz = np.asarray(xyz)
    origin = np.asarray(origin)
    if origin.shape != (3,) or not np.isfinite(origin).all():
        raise ValueError("Expected finite metric origin")
    xy = xyz[:, :2] + origin[:2]
    _, s, left, setback = ga.project(road, xy)
    permitted = safe_section(s, rules.get("hold", []))
    near = 1 - smooth(13.0, 22.0, setback)
    limit = permitted * near
    obs = ga.sample(grid, data, xy)
    pos = xy - (np.floor(xy) + 0.5)
    height = obs["height"] + pos[:, 0] * obs["u"] + pos[:, 1] * obs["v"]
    dz = np.abs(height - (xyz[:, 2] + origin[2]))
    # A short fade between the protected shoulder and bank avoids a dark line.
    quality = obs["ok"] * (1 - smooth(0.30, 0.90, dz))
    q = limit * quality * smooth(0.72, 1.32, setback)
    high, middle = canopy(grid, data, xy)
    overhead = smooth(0.30, 0.85, high)
    understory = smooth(0.25, 0.85, middle)
    living = understory * q
    forest = q * overhead
    straw = season(s, left, setback, rules.get("mowing", [])) * q * (1 - overhead)
    # This is purely a common material transition. It needs the known shared
    # stone boundary, not a vegetation classification. Never displace a point.
    rim = np.zeros(len(xyz))
    if len(edge):
        # Use actual 3D separation on steep banks. Restrict this to a narrow
        # zone, even where two unrelated banks have similar EN coordinates.
        points = xyz[np.unique(edge)]
        distances = cKDTree(points).query(xyz, distance_upper_bound=0.54)[0]
        rim = (1 - smooth(0, 0.54, distances)) * permitted
    return np.column_stack((living, forest, straw, rim)), s, quality


def paint(meshes, road, grid, data, origin, rules, exclusions):
    """Compute a reversible buffer against the registered mesh, no surface edits."""
    b, mapping = ab._boundary(meshes["mixed"], meshes["rock"])
    if b.audit["same_direction"]:
        raise ValueError("Inconsistent shared edge winding")
    rows = {key: ids[meshes[key][1]] for key, ids in mapping.items()}
    xyz = b.xyz
    values, station, quality = weights(xyz, b.edges, road, grid, data, origin, rules)
    # No incident face of a protected position may drag a changed corner
    # across it, even if its other endpoint lies outside the buffered zone.
    locks = np.zeros(len(xyz), dtype=bool)
    hard = safe_section(station, rules.get("hold", [])) == 0
    locked = {}
    for key, faces in rows.items():
        reject = hard[faces].any(1)
        locked[key] = {}
        for group, (shapes, radius) in exclusions.items():
            take = protected_faces(xyz, faces, shapes, radius)
            reject |= take
            locked[key][group] = int(take.sum())
        locks[faces[reject].ravel()] = True
    values[locks] = 0
    if not np.isfinite(values).all() or np.min(values) < 0 or np.max(values) > 1.000001:
        raise ValueError("Invalid material coefficients")
    rgba = np.rint(values * 255).astype("u1")
    if rgba[quality == 0, :3].any():
        raise ValueError("Unsupported growth")
    all_faces = np.concatenate(list(rows.values()))
    smooth_normals = normals(xyz, all_faces)
    masks = {}
    summary = {
        "welded": len(xyz),
        "seam": b.audit,
        "locked": int(locks.sum()),
        "exclusions": locked,
        "treatment_vertices": dict(
            zip(
                ("living", "canopy", "mat", "rim"),
                (rgba > 0).sum(0).tolist(),
                strict=True,
            )
        ),
    }
    for key, ids in mapping.items():
        _, faces = meshes[key]
        used = np.zeros(len(ids), bool)
        used[faces.ravel()] = True
        mask = rgba[ids]
        mask[~used] = 0
        mask.setflags(write=False)
        normal = smooth_normals[ids]
        normal[~used] = [0, 0, 1]
        masks[key] = (mask, normal)
        active = mask.any(1)
        summary[key] = {
            "vertices": len(mask),
            "faces": len(faces),
            "touched": int(active[faces].any(1).sum()),
            "bytes": mask.nbytes,
        }
    ids, angle = ab.bends(xyz, b.edges)
    summary["over60"] = int((angle > 60).sum())
    summary["full_blend_over60"] = int(((angle > 60) & (rgba[ids, 3] == 255)).sum())
    summary["protected_on_rim"] = int(locks[np.unique(b.edges)].sum())
    return masks, summary
