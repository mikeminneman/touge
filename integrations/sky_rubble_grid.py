"""Local breakline refinement. Retain all original plan vertices and parent edges."""

from collections import defaultdict

import numpy as np
import shapely as sh
from scipy.spatial import Delaunay

from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_wall as wall
from touge.acr import _require

LEVELS = np.array(
    [-0.515, -0.42, -0.32, -0.23, -0.16, -0.105, -0.066, -0.038, -0.005, 0.009]
)
SOIL = {1, 12, 13}


def axes(p, xyz):
    along, side, h = cut.axes(p, xyz)
    length = cut.grade.walk(p)[-1]
    for mask, row, sign in ((along == 0, 0, 1), (along == length, -1, -1)):
        direction = (p[row + sign, :2] - p[row, :2]) * sign
        a = (xyz[mask, :2] - p[row, :2]) @ direction / np.linalg.norm(direction)
        along[mask] += a
    return np.stack([along, side, h], axis=1)


def coordinates(p, x, y):
    s = cut.grade.walk(p)
    xy = np.stack([np.interp(x, s, k) for k in p.T[:2]], axis=1)
    tangent = np.diff(p[:, :2], axis=0)[
        np.clip(np.searchsorted(s, x) - 1, 0, len(s) - 2)
    ]
    return (
        xy
        + y[:, None]
        * tangent[:, [1, 0]]
        * [-1, 1]
        / np.linalg.norm(tangent, axis=1)[:, None]
    )


def cross(tri):
    a, b, c = tri.transpose(1, 0, 2)
    return clip.cross(b - a, c - a)


def knots(p, xyz, faces, slots, frozen):
    line = axes(p, xyz)
    length = cut.grade.walk(p)[-1]
    stations = np.linspace(0.04, length - 0.04, int(length / 0.145) + 1)
    tri = xyz[faces]
    edges = defaultdict(list)
    available = np.isin(slots, list(SOIL)) & ~frozen
    for j, (a, b, c) in enumerate(faces):
        for u, v in ((a, b), (b, c), (c, a)):
            edges[tuple(sorted([int(u), int(v)]))].append(j)
    extra = []
    interior = defaultdict(list)
    new_edges = {}

    def add(c, owners):
        i = len(xyz) + len(extra)
        extra.append(c)
        for owner in owners:
            interior[owner].append(i)
        return i

    # Make each edge decision once. Boundary points are part of both incident
    # parents, including where the original UVs or terrain slots differ.
    for (u, v), owners in edges.items():
        if len(owners) != 2 or not available[owners].all():
            continue
        a, b = line[[u, v], :2]
        lo = np.minimum(a, b)
        hi = np.maximum(a, b)
        if lo[0] > length or hi[0] < 0 or lo[1] > LEVELS[-1] or hi[1] < LEVELS[0]:
            continue
        points = []
        for j, levels in [(1, LEVELS), (0, stations)]:
            for z in levels[(levels > lo[j]) & (levels < hi[j])]:
                t = (z - a[j]) / (b[j] - a[j])
                x, y = a + t * (b - a)
                if x < 0.015 or x > length - 0.015 or y < -0.52 or y > 0.011:
                    continue
                q = xyz[u] + t * (xyz[v] - xyz[u])
                if (
                    min(
                        np.linalg.norm(q[:2] - old[:2])
                        for old in [xyz[u], xyz[v], *points]
                    )
                    < 0.003
                ):
                    continue
                points.append(q)
        if points:
            new_edges[u, v] = [add(q, owners) for q in points]
    xy = coordinates(p, *[a.ravel() for a in np.meshgrid(stations, LEVELS)])
    ii, jj = sh.STRtree(sh.polygons(tri[:, :, :2])).query(
        sh.points(xy), predicate="within"
    )
    w = wall.bary(xy[ii], tri[jj])
    edge = np.roll(tri[jj, :, :2], -1, axis=1) - np.roll(tri[jj, :, :2], 1, axis=1)
    alt = abs(cross(tri[jj]))[:, None] / np.linalg.norm(edge, axis=2)
    for t in np.flatnonzero(available[jj] & ((alt * w).min(1) > 0.003)):
        add(w[t] @ tri[jj[t]], [int(jj[t])])
    return np.vstack([xyz, *extra]), interior, new_edges


def partition(xyz, faces, interior):
    # Triangulate independently in the unrounded parent plane. Remove any
    # collinear boundary triples. Final tests apply to the actual float32 mesh.
    out = []
    owner = []
    signs = cross(xyz[faces])
    for i, t in enumerate(faces):
        if i not in interior:
            out.append(t[None])
            owner.append(i)
            continue
        ids = np.array([*t, *interior[i]])
        xy = xyz[ids, :2] - xyz[t[0], :2]
        tris = ids[Delaunay(xy).simplices]
        a = cross(xyz[tris])
        tris = tris[abs(a) > 1.0e-11]
        if signs[i] < 0:
            tris = tris[:, ::-1]
        out.append(tris)
        owner.extend([i] * len(tris))
    return np.vstack(out), np.array(owner)


def perimeter(faces):
    e = np.stack([faces, np.roll(faces, -1, axis=1)], axis=2).reshape(-1, 2)
    distinct, count = np.unique(np.sort(e, axis=1), axis=0, return_counts=True)
    _require(count.max() <= 2, "Nonmanifold ground")
    return distinct[count == 1]


def certify(old, faces, xyz, children, owners):
    _require(np.array_equal(xyz[: len(old), :2], old[:, :2]), "Moved original plan")
    _require(np.array_equal(perimeter(faces), perimeter(children)), "New boundary")
    _require(len(np.unique(children)) == len(xyz), "Unused split")
    before = cross(old[faces])
    after = cross(xyz[children])
    _require((before[owners] * after > 0).all(), "Reversed face")
    _require(abs(abs(before).sum() - abs(after).sum()) < 1.0e-8, "Soil area changed")
    return {
        "old_faces": len(faces),
        "new_faces": len(children),
        "points_added": len(xyz) - len(old),
        "border_edges": len(perimeter(children)),
        "minimum_split_area_m2": float(
            abs(after[np.bincount(owners)[owners] > 1]).min() * 0.5
        ),
    }


def refine(p, tri, slots, roots):
    old, faces, _border = cut.lattice(tri)
    frozen = np.zeros(len(faces), bool)
    frozen[
        sh.STRtree(sh.polygons(tri[:, :, :2])).query(
            sh.points(roots[:, :2]), predicate="dwithin", distance=0.002
        )[1]
    ] = True
    xyz, interior, _ = knots(p, old, faces, slots, frozen)
    for _ in range(12):
        children, owners = partition(xyz, faces, interior)
        area = cross(xyz.astype("f4").astype(float)[children]) * np.sign(
            cross(tri[owners])
        )
        bad = (area < 2.0e-7) & (np.bincount(owners)[owners] > 1)
        if not bad.any():
            break
        keep = np.ones(len(xyz), bool)
        keep[children[bad].ravel()] = False
        keep[: len(old)] = True
        remap = np.cumsum(keep) - 1
        xyz = xyz[keep]
        interior = {
            i: [int(remap[k]) for k in row if keep[k]]
            for i, row in interior.items()
            if any(keep[row])
        }
    else:
        raise ValueError("Unstable subdivision")
    for location in [-0.0045, 0.009]:
        xyz, children, owners = crease(p, xyz, children, owners, location, frozen)
    q = xyz.astype("f4").astype(float)
    report = certify(old, faces, q, children, owners)
    _require((np.bincount(owners)[frozen] == 1).all(), "Root parent split")
    # Re-evaluate the parent plane at the serialized XY. Shared vertices
    # get one common value, even when adjacent UV strings differ.
    z, n = np.zeros((2, len(q)))
    parent = tri[owners]
    for ids in children.T:
        a = (wall.bary(q[ids, :2], parent) * parent[:, :, 2]).sum(1)
        np.add.at(z, ids, a)
        np.add.at(n, ids, 1)
    q[len(old) :, 2] = (z[len(old) :] / n[len(old) :]).astype("f4")
    report["frozen_parents"] = int(frozen.sum())
    return q, children, owners, report, xyz


def crease(p, xyz, children, owners, location, frozen):
    """Cut long diagonal edges through the masonry core in both incident faces."""
    s, y, _ = axes(p, xyz).T
    delta = y - location
    length = cut.grade.walk(p)[-1]
    choices = defaultdict(list)
    for i, (a, b, c) in enumerate(children):
        for u, v in ((a, b), (b, c), (c, a)):
            if delta[u] * delta[v] < 0 and min(abs(delta[u]), abs(delta[v])) > 0.0015:
                choices[tuple(sorted((u, v)))].append(i)
    # Re-triangulate affected rounded triangles, pruning only those splits
    # which would turn an originally valid triangle over on the float grid.
    options = []
    for (u, v), pair in choices.items():
        if len(pair) != 2 or frozen[owners[pair]].any():
            continue
        t = delta[u] / (delta[u] - delta[v])
        if 0.035 < s[u] + t * (s[v] - s[u]) < length - 0.035:
            options.append((pair, xyz[u] + t * (xyz[v] - xyz[u])))
    for _ in range(10):
        extra = defaultdict(list)
        for j, (pair, _) in enumerate(options):
            for i in pair:
                extra[i].append(len(xyz) + j)
        x = np.vstack([xyz, *[q for pair, q in options]])
        new, take = partition(x, children, extra)
        rounded = x.astype("f4").astype(float)
        invalid = cross(rounded[new]) * np.sign(cross(x[children[take]])) < 2.0e-7
        if not invalid.any():
            return x, new, owners[take]
        remove = set(new[invalid].ravel() - len(xyz))
        options = [row for j, row in enumerate(options) if j not in remove]
    raise ValueError("Unstable breakline")
