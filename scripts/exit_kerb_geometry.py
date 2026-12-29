"""Local geometry for a bounded, noncolliding island crest trial."""

import hashlib
import itertools
from dataclasses import dataclass

import numpy as np
import shapely as sh

from integrations import stage_preview as pv
from touge.acr import _require as need

EPS = 1e-7


def hull(points):
    return sh.Polygon(points[:, ::2])


def surface(t, xy):
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    need(np.all(np.abs(n[:, 1]) > 1e-12), "Vertical or collapsed ground support")
    return t[:, 0, 1] - np.sum((xy - t[:, 0, ::2]) * n[:, ::2], axis=1) / n[:, 1]


def corners(a):
    return np.ascontiguousarray(a.astype("<f4").reshape(-1, 9)).view("V36").ravel()


def station_offsets(xz, grid, chain):
    """Return guide at the pavement rim, outward distance and absolute rim level."""
    left = grid[:, -1, ::2]
    walk = np.r_[0, np.cumsum(np.linalg.norm(np.diff(left, axis=0), axis=1))]
    loc = sh.line_locate_point(sh.LineString(left), sh.points(xz))
    s = np.interp(loc, walk, chain)
    ref = np.column_stack([np.interp(s, chain, z) for z in left.T])
    width = left - grid[:, 0, ::2]
    width /= np.linalg.norm(width, axis=1)[:, None]
    n = np.column_stack([np.interp(s, chain, z) for z in width.T])
    return np.c_[s, ((xz - ref) * n).sum(1), np.interp(s, chain, grid[:, -1, 1])]


def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


@dataclass
class Panel:
    id: int
    pts: np.ndarray
    uv: np.ndarray
    faces: np.ndarray
    top_n: int
    top_f: int
    lift: np.ndarray
    rim: np.ndarray

    @property
    def top(self):
        return self.pts[self.faces[: self.top_f]]

    @property
    def old(self):
        t = self.top.copy()
        t[:, :, 1] -= self.lift[self.faces[: self.top_f]]
        return t


def positions(cfg, parts):
    """Crest on the two registered rectangles, retaining old wall bases and plan edges."""
    lift = np.asarray(cfg["lift_mm"], float) * 0.001
    need(
        lift.shape == (5, 7)
        and np.isfinite(lift).all()
        and 0 <= lift.min() <= lift.max() <= 0.045
        and not lift[:2].any()
        and not lift[:, -1].any(),
        "Outside reviewed growth envelope",
    )
    across = np.asarray(cfg["across"], float)
    results = []
    for n, u, ds in zip((64, 66), cfg["along"], (lift[:4], lift[3:]), strict=True):
        for z in (u, across):
            need(z[0] == 0 and z[-1] == 1 and np.all(np.diff(z) > 0), "Irregular grid")
        a, b = np.meshgrid(u, across, indexing="ij")
        need(a.shape == ds.shape, "Wrong panel spacing")
        p = parts[n][:4]
        need(
            np.allclose(p[0] + p[2], p[1] + p[3], rtol=0, atol=0.000002)
            and np.allclose(p[[0, 1], 1], p[[3, 2], 1], rtol=0, atol=0.000002),
            "Expected level transverse edges",
        )
        base_xyz = p[0] + a[..., None] * (p[1] - p[0]) + b[..., None] * (p[3] - p[0])
        top = base_xyz.copy()
        top[:, :, 1] += ds
        uv = np.stack(
            [a * np.linalg.norm(parts[n + 1][1] - parts[n + 1][0]) / 1.8, b], axis=-1
        )
        points = [top.reshape(-1, 3)]
        uvs = [uv.reshape(-1, 2)]
        ij = np.arange(a.size).reshape(a.shape)
        tri = []
        for j in range(len(across) - 1):
            A, B, C, D = ij[:-1, j], ij[1:, j], ij[1:, j + 1], ij[:-1, j + 1]
            if across[j + 1] <= 0.5:
                tri.extend([np.column_stack([A, C, B]), np.column_stack([A, D, C])])
            else:
                tri.extend([np.column_stack([A, D, B]), np.column_stack([B, D, C])])
        top_f = sum(map(len, tri))
        path = [ij[:, 0], ij[-1, :], ij[::-1, -1], ij[0, ::-1]]
        edge = (
            np.r_[0, np.cumsum(np.linalg.norm(np.diff(parts[n], axis=0), axis=1))] / 1.8
        )
        floor = base_xyz.reshape(-1, 3) + [0.0, -0.56, 0.0]
        for i, row in enumerate(path):
            off = sum(map(len, points))
            points.extend([points[0][row], floor[row]])
            phase = np.interp(
                [
                    np.linalg.norm(points[0][j, ::2] - points[0][row[0], ::2])
                    for j in row
                ],
                [0, np.linalg.norm(points[0][row[-1], ::2] - points[0][row[0], ::2])],
                edge[i : i + 2],
            )
            uvs.extend(
                [np.c_[phase, np.zeros(len(row))], np.c_[phase, np.ones(len(row))]]
            )
            A = np.arange(off, off + len(row) - 1)
            B = A + 1
            C = B + len(row)
            D = A + len(row)
            tri.extend([np.column_stack([A, B, C]), np.column_stack([A, C, D])])
        results.append(
            Panel(
                n,
                np.vstack(points),
                np.vstack(uvs),
                np.vstack(tri),
                a.size,
                top_f,
                ds.ravel(),
                np.hstack([r[:-1] for r in path]),
            )
        )
    return results


def normals(t):
    cross = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    length = np.linalg.norm(cross, axis=1)
    need(np.isfinite(length).all() and length.min() > 0.0001, "Collapsed island face")
    return cross / length[:, None]


def connectivity(panel, pts):
    """Exact positional seams including hard-edge duplicates. Only the sunk underside is open."""
    f = panel.faces
    need(
        np.all(np.isfinite(pts))
        and np.all(np.isfinite(panel.uv))
        and f.min() == 0
        and f.max() + 1 == len(pts)
        and len(np.unique(f)) == len(pts),
        "Invalid island vertices",
    )
    norm = normals(pts[f])
    need(
        norm[: panel.top_f, 1].min() > 0.98
        and np.abs(norm[panel.top_f :, 1]).max() < 0.002,
        "Bad winding or tilt",
    )
    unique, rev = np.unique(pts, axis=0, return_inverse=True)
    tri = rev.reshape(-1)[f]
    edges = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    undirected = np.sort(edges, axis=1)
    pairs, count = np.unique(undirected, axis=0, return_counts=True)
    need(
        len(np.unique(edges, axis=0)) == len(edges) and count.max() == 2,
        "Folded or repeated island face",
    )
    outer = pairs[count == 1]
    need(
        len(outer) == len(panel.rim)
        and unique[outer, 1].max() < pts[: panel.top_n, 1].min() - 0.38,
        "Open top, disconnected wall or hidden hole",
    )
    return len(pairs) - len(outer)


def tin_intersections(top, other, *, full=True):
    """Every vertex of each clipped triangle pair, for exact linear extrema."""
    a = sh.polygons(top[:, :, ::2])
    b = sh.polygons(other[:, :, ::2])
    i, j = sh.STRtree(b).query(a, predicate="intersects")
    common = sh.intersection(a[i], b[j])
    area = sh.area(common)
    if full:
        total = np.bincount(i, weights=area, minlength=len(top))
        need(
            np.allclose(sh.area(a), total, atol=EPS, rtol=0)
            and abs(sh.union_all(common).area - total.sum()) < EPS,
            "Uncovered or doubled contact cells",
        )
    pts, k = sh.get_coordinates(common, return_index=True)
    need(len(pts) > 0, "No overlapping support")
    diff = surface(top[i[k]], pts) - surface(other[j[k]], pts)
    need(np.isfinite(diff).all(), "Undefined overlay height")
    return i[k], pts, diff, area.sum()


def check_ground(panel, source):
    take, pts, after, _ = tin_intersections(panel.top, source)
    delta = surface(panel.top[take], pts) - surface(panel.old[take], pts)
    before = after - delta
    changed = np.max(panel.lift[panel.faces[: panel.top_f]], axis=1) > 0
    active = changed[take]
    need(
        np.any(active) and np.any(~active) and before.min() < -0.020,
        "Missing original island exposure",
    )
    need(after.min() >= 0.010, "Top penetration or insufficient display margin")
    need(
        after[active].max() <= 0.098
        and np.abs(delta[~active]).max() < EPS
        and delta.min() > -EPS
        and delta.max() <= 0.045 + EPS,
        "Expanded unsupported shoulder gap",
    )
    need((before - 0.56).max() < -0.38, "Exposed original wall foot")
    return {
        "control_mm": [before.min() * 1000, before.max() * 1000],
        "trial_mm": [after.min() * 1000, after.max() * 1000],
        "active_mm": after[active].max() * 1000,
        "sunk_mm": 1000 * (0.56 - before.max()),
        "vertices": len(after),
    }


def joints(panels, prior):
    prior = prior[[[0, 1, 2], [0, 2, 3]]]
    out = []
    for item in panels:
        _i, _points, diff, area = tin_intersections(item.top, prior, full=False)
        need(
            0.023 < area < 0.025 and max(abs(diff)) < 0.002,
            "Open or mismatched kerb overlap",
        )
        out.append({"overlap_m2": area, "max_stagger_mm": max(abs(diff)) * 1000})
        prior = item.top
    return out


def to_ue(x, pl):
    theta = np.deg2rad(pl["theta_deg"])
    c = np.cos(theta)
    s = np.sin(theta)
    r = np.array([[c, s], [-s, c]])
    mapped = (x[..., ::2] - [pl["cx"], pl["cz"]]) @ r.T + [pl["tx"], pl["tz"]]
    ue = np.empty_like(x, dtype=float)
    ue[..., :2] = mapped
    ue[..., 2] = x[..., 1] + pl["dy"]
    encoded = (100 * ue).astype("<f4")
    back = encoded.astype(float) / 100
    decoded = np.empty_like(ue)
    decoded[..., ::2] = (back[..., :2] - [pl["tx"], pl["tz"]]) @ r + [
        pl["cx"],
        pl["cz"],
    ]
    decoded[..., 1] = back[..., 2] - pl["dy"]
    return decoded


def check_placement(panels, pl, sources):
    distances = []
    for name, source in sources.items():
        if name == "preview":
            continue
        # Placement of binary32 inputs as in the reviewed stage. This is a numerical simulation.
        placed = to_ue(source, pl)
        for item in panels:
            as_float = item.pts.astype("<f4").astype(float)
            final = to_ue(as_float, pl)
            mm = 1000 * np.linalg.norm(final - item.pts, axis=1)
            need(mm.max() < 0.5, "Excessive placement quantization")
            connectivity(item, final)
            tri = final[item.faces[: item.top_f]]
            i, _, gap, _ = tin_intersections(tri, placed)
            active = (item.lift[item.faces[: item.top_f]].max(1) > 0)[i]
            need(
                gap.min() >= 0.009 and gap[active].max() <= 0.099,
                "Quantized contact lost margin",
            )
            distances.append(
                {
                    "section": name,
                    "id": item.id,
                    "min_mm": gap.min() * 1000,
                    "max_active_mm": gap[active].max() * 1000,
                    "position_rounding_mm": mm.max(),
                }
            )
    return distances


def sample(panels, xyz):
    before = np.full(len(xyz), -np.inf)
    after = before.copy()
    for item in panels:
        triangles = sh.polygons(item.top[:, :, ::2])
        i, j = sh.STRtree(triangles).query(sh.points(xyz), predicate="intersects")
        np.maximum.at(before, i, surface(item.old[j], xyz[i]))
        np.maximum.at(after, i, surface(item.top[j], xyz[i]))
    need(
        np.all(np.isfinite(before)) and np.all(np.isfinite(after)),
        "Missing sample coverage",
    )
    return before, after


def evidence(panels, data, grid, chain):
    classified = data[data[:, 3] == 2]
    need(len(data) == 219 and len(classified) == 52, "Lost or altered local support")
    xx = classified[:, :2]
    z = classified[:, 2]
    old, new = sample(panels, xx)
    station, offset, rim = station_offsets(xx, grid, chain).T
    heights = z - rim
    flights = {}
    for flight, n in zip([141, 142, 143], [7, 26, 19], strict=True):
        selected = classified[:, 5] == flight
        need(
            selected.sum() == n and 0.190 <= np.median(heights[selected]) <= 0.215,
            "Flight support unavailable",
        )
        flights[str(flight)] = {
            "samples": n,
            "rise_mm": 1000 * np.median(heights[selected]),
            "median_control_mm": 1000 * np.median(abs(old[selected] - z[selected])),
            "median_trial_mm": 1000 * np.median(abs(new[selected] - z[selected])),
        }
    need(
        np.median(abs(new - z)) < 0.015
        and np.median(abs(new - z)) < np.median(abs(old - z)),
        "Candidate lost measured fit",
    )
    return {
        "ground": len(z),
        "unidentified": len(data) - len(z),
        "flights": flights,
        "station_m": [station.min(), station.max()],
        "offset_m": [offset.min(), offset.max()],
        "rise_iqr_mm": 1000 * np.quantile(heights, [0.25, 0.5, 0.75]),
        "control_median_p95_mm": 1000 * np.quantile(abs(old - z), [0.5, 0.95]),
        "trial_median_p95_mm": 1000 * np.quantile(abs(new - z), [0.5, 0.95]),
    }


def new_mesh(panels, z0):
    verts = []
    uv = []
    tri = []
    for p in panels:
        for face in (p.faces, p.faces[:, ::-1]):
            tri.append(face + sum(map(len, verts)))
            verts.append(pv.local(p.pts, z0))
            uv.append(p.uv)
    v, f = pv.packed(np.vstack(verts), np.vstack(tri), np.vstack(uv))
    return v, f.reshape(-1, 3)


def exact_ids(triangles, expected):
    source = corners(triangles)
    target = corners(expected)
    need(
        len(np.unique(target)) == len(target) == 40,
        "Duplicate or incorrect previous geometry",
    )
    at = np.flatnonzero(np.isin(source, target))
    need(
        len(at) == 40 and set(source[at].tolist()) == set(target.tolist()),
        "Incomplete original quads",
    )
    return at[np.argsort(source[at])[np.argsort(np.argsort(target))]]


def replace_material(v, f, old, patch, pins):
    xyz, tex = old
    ids = exact_ids(v[f, :3], xyz)
    need(np.array_equal(v[f[ids], 6:], tex), "Wrong original texture coordinates")
    mask = np.ones(len(f), bool)
    mask[ids] = False
    keep, remap = np.unique(f[mask], return_inverse=True)
    need(
        not np.isin(f[ids], keep).any() and len(v) - len(keep) == 80,
        "Shared or missing kerb vertices",
    )
    a, b = patch
    output = np.vstack([v[keep], a])
    faces = np.vstack([remap.reshape(-1, 3), b + len(keep)]).astype("<u4")
    need(
        np.array_equal(output[faces[: -len(b)]], v[f[mask]]),
        "Changed protected corners",
    )
    need(len(b) == 224 and len(faces) == len(f) + 184, "Unexpected visual cost")
    need(digest(v[f[mask]]) == pins["protected"], "Wrong protected material support")
    need(digest(a[b]) == pins["candidate"], "Unregistered candidate corners")
    return {
        "original": len(f),
        "candidate": len(faces),
        "delta": len(faces) - len(f),
        "unchanged": int(mask.sum()),
        "protected_position_normal_uv_sha256": pins["protected"],
        "candidate_vertices": len(a),
        "affected_vertices": 80,
        "candidate_sha256": pins["candidate"],
        "section_sha256": digest(output[faces]),
        "source_indices": ids.tolist(),
    }


def inspect_panels(panels, cfg, parts, grid):
    need([p.id for p in panels] == [64, 66], "Unexpected planner output")
    deck = sh.Polygon(np.vstack([grid[:, 0, ::2], grid[::-1, -1, ::2]]))
    gaps = []
    for p, expected in zip(panels, positions(cfg, parts), strict=True):
        edges = connectivity(p, p.pts)
        area = sh.union_all(sh.polygons(p.top[:, :, ::2]))
        need(
            area.symmetric_difference(hull(parts[p.id])).area < EPS
            and abs(sh.area(sh.polygons(p.top[:, :, ::2])).sum() - area.area) < EPS,
            "Changed plan coverage",
        )
        gap = deck.distance(area)
        need(gap > 0.298, "Pavement envelope moved")
        need(
            np.array_equal(p.pts, expected.pts)
            and np.array_equal(p.uv, expected.uv)
            and np.array_equal(p.faces, expected.faces)
            and np.array_equal(p.lift, expected.lift),
            "Unregistered rise, corner, triangulation or UV",
        )
        gaps.append(
            {
                "id": p.id,
                "side_gap_m": gap,
                "closed_edges": edges,
                "sunk_edges": len(p.rim),
            }
        )
    return gaps


def footprint(parts):
    return sh.union_all([hull(parts[j]) for j in (64, 66)])


def overlap(parts, tin):
    """Terrain above all original tops present at the same point."""
    original = footprint(parts)
    solid = []
    polys = sh.polygons(tin[:, :, ::2])
    tree = sh.STRtree(polys)
    for name in (64, 66):
        shape = hull(parts[name])
        for j in tree.query(shape, predicate="intersects"):
            xy = sh.get_coordinates(shape.intersection(polys[j]))
            if len(xy) < 4:
                continue
            rise = surface(
                np.repeat(parts[name][None, :3], len(xy), axis=0), xy
            ) - surface(np.repeat(tin[j][None], len(xy), axis=0), xy)
            piece = []
            for k, (a, b) in enumerate(itertools.pairwise(rise)):
                if a >= 0:
                    piece.append(xy[k])
                if (a >= 0) != (b >= 0):
                    piece.append(xy[k] + (xy[k + 1] - xy[k]) * (a / (a - b)))
            if len(piece) >= 3:
                solid.append(sh.Polygon(piece))
    return original.difference(sh.union_all(solid))
