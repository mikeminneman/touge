"""Evidence-only class-2 comparison. No terrain or geometry packet writer."""

import json
import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely as sh
from scipy.sparse import csr_matrix
from scipy.sparse.linalg import lsqr
from scipy.spatial import Delaunay

from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_grade as grade
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_survey as survey
from integrations import sky_civil_edge_wall as wall
from integrations import sky_verge, sky_verge_material
from touge.acr import _require
from touge.project import sha

REGISTER = "e022ca152484fe63768ab063d4accba04219719e5c31cdbe2d3ce202cf740ed0"
AREAS = (survey.CABLE, *survey.SOUTH)
CUT = src.HOME / "cut"
SECTORS = {
    **survey.SECTORS,
    "b": "a827f6cc998885528c23c7f6dfb481a0d893496ba8120fcc059542325e9b48cc",
    "d": "8390d882204fc86e563305c4839b4b6574e8cf63446f53bfd35608b40f60e74b",
    "e": "21f21c313ee6d745fbf9035bd647942d8e915740a5a617b68590035b53953c83",
}


def control():
    file = src.HOME / "survey.json"
    _require(
        sha(file) == REGISTER and sha(src.MESH) == src.gv.MESH,
        "Unregistered wall survey",
    )
    doc = json.loads(file.read_bytes())
    rows = {r["id"]: r for r in doc["runs"] if r["id"] in AREAS}
    mesh = {s: src.section(s)[0].reshape(-1, 8) for s in (31, 34)}
    return doc, rows, mesh


def extract(doc, rows, mesh):
    out = []
    origin = src.art_control.ORIGIN
    boxes = []
    for r in rows.values():
        p = survey.trace(mesh, r)[:, :2] + origin[:2]
        boxes.append((p.min(0) - 2, p.max(0) + 2))
    for name in ["08MF8069", "08NF0115", "08NF0116"]:
        file = (
            Path("data/raw/2019/LP/Ground/08") / name[2:4] / name[4:6] / (name + ".zip")
        )
        _require(sha(file) == doc["laser"][name], "Unregistered cut survey")
        with (
            zipfile.ZipFile(file) as archive,
            archive.open(name + ".las") as raw,
            laspy.open(raw) as las,
        ):
            for part in las.chunk_iterator(200000):
                x, y = np.asarray(part.x), np.asarray(part.y)
                active = np.zeros(len(x), bool)
                for lo, hi in boxes:
                    active |= (lo[0] <= x) & (lo[1] <= y) & (hi[0] >= x) & (hi[1] >= y)
                active &= np.asarray(part.classification) == 2
                if active.any():
                    out.append(
                        np.c_[
                            x[active],
                            y[active],
                            np.asarray(part.z)[active],
                            np.asarray(part.point_source_id)[active],
                        ]
                    )
    g = np.unique(np.vstack(out), axis=0)
    g[:, :3] -= origin
    return g


def axes(p, points):
    line = sh.LineString(p[:, :2])
    q = sh.points(points[:, :2])
    along = sh.line_locate_point(line, q)
    s = grade.walk(p)
    j = np.clip(np.searchsorted(s, along) - 1, 0, len(p) - 2)
    f = (along - s[j]) / (s[j + 1] - s[j])
    ref = p[j] + f[:, None] * (p[j + 1] - p[j])
    h = points[:, 2] - ref[:, 2]
    side = clip.cross(p[j + 1] - p[j], points - ref) / (s[j + 1] - s[j])
    return along, side, h


def samples(p, g):
    line = sh.LineString(p[:, :2])
    sample = g[sh.dwithin(sh.points(g[:, :2]), line, 0.85)]
    x, y, h = axes(p, sample[:, :3])
    take = (x > 0.1) & (x < line.length - 0.1)
    return sample[take], x[take], y[take], h[take]


def evidence(p, g):
    points, x, y, h = samples(p, g)
    road = (y >= -0.15) & (y < -0.05)
    bank = (y >= 0.05) & (y < 0.15)
    mid = abs(y) < 0.05
    source = points[:, 3].astype(int)
    bands = []
    for group in [None, *np.unique(source).tolist()]:
        take = (source == group) if group is not None else np.ones(len(points), bool)
        if not take.any():
            continue

        def centre(use, take=take):
            return float(np.median(h[take & use])) if (take & use).any() else None

        a, b = centre(road), centre(bank)
        bins = []
        for j in range(int(grade.walk(p)[-1])):
            row = take & (x >= j) & (x < j + 1)
            if (row & road).any() and (row & bank).any():
                bins.append(float(np.median(h[row & bank]) - np.median(h[row & road])))
        bands.append(
            {
                "source": group,
                "points": int(take.sum()),
                "road_side_m": a,
                "bank_side_m": b,
                "step_m": b - a if a is not None and b is not None else None,
                "near_line": int((take & mid).sum()),
                "above_low_strand": int((take & mid & (h > 0.026)).sum()),
                "paired_bins": len(bins),
                "paired_median_m": float(np.median(bins)) if bins else None,
                "over_40cm": sum(z > 0.40 for z in bins),
            }
        )
    return bands


def lattice(tri):
    xyz, inverse = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
    faces = inverse.reshape(-1, 3)
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    edges, n = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    border = np.zeros(len(xyz), bool)
    border[edges[n != 2].ravel()] = True
    return xyz, faces, border


def control_triangles(p, index):
    bounds = (*p[:, :2].min(0) - 5, *p[:, :2].max(0) + 5)
    shapes = []
    slots = []
    for slot, v, f in src.v9.triangles(index, bounds, set(src.GROUND)):
        shapes.append(v["xyz"][f].astype(float))
        slots.extend([slot] * len(f))
    return np.vstack(shapes), np.array(slots)


def roots(index, p):
    rows = [sky_verge_material.roots(index, p[:, :2])[:, :3]]
    for name, digest in SECTORS.items():
        file = src.HOME.parent / "sectors" / name / "plants.jsonl"
        _require(sha(file) == digest, "Sector changed")
        rows.append(
            np.array(
                [
                    [r[2], -r[4], r[12]]
                    for r in map(json.loads, file.read_bytes().splitlines())
                ]
            )
        )
    q = np.vstack(rows)
    return q[sh.dwithin(sh.points(q[:, :2]), sh.LineString(p[:, :2]), q[:, 2] + 2)]


def freeze(p, xyz, faces, border, slots, plants, groups):
    tri = xyz[faces, :2]
    polys = sh.polygons(tri)
    line = sh.LineString(p[:, :2])
    envelope = sh.distance(polys, line) < 0.80
    near = np.flatnonzero(envelope)
    built = np.zeros(len(tri), bool)
    for key in (
        "road",
        "deck",
        "gutter",
        "edge",
        "paint",
        "apron",
        "kerb",
        "delineator",
        "fixture",
        "service",
        "pole",
        "wall",
    ):
        i = groups[key].query(polys[near], predicate="dwithin", distance=0.07)[0]
        built[near[i]] = True
    green = np.zeros(len(tri), bool)
    pts = sh.points(plants[:, :2])
    j = sh.STRtree(polys).query(
        pts, predicate="dwithin", distance=plants[:, 2] + 0.035
    )[1]
    green[j] = True
    protected = built | green | ~np.isin(slots, [1, 12])
    active = sh.dwithin(sh.points(xyz[:, :2]), line, 0.72) & ~border
    active[faces[protected].ravel()] = False
    details = {
        "faces_in_halo": len(near),
        "protected_civil": int(built[near].sum()),
        "protected_plant": int(green[near].sum()),
        "near_plants": len(plants),
        "vertices_in_halo": int(sh.dwithin(sh.points(xyz[:, :2]), line, 0.72).sum()),
        "free_vertices": int(active.sum()),
    }
    return active, protected, details


def weights(points, tri):
    xy = sh.points(points[:, :2])
    i, f = sh.STRtree(sh.polygons(tri[:, :, :2])).query(xy, predicate="intersects")
    u, n = np.unique(i, return_counts=True)
    take = np.isin(i, u[n == 1])
    i, f = i[take], f[take]
    w = wall.bary(points[i, :2], tri[f])
    _require(np.isfinite(w).all() and w.min() > -1.0e-5, "Invalid class-2 projection")
    return i, f, w


def model(xyz, faces, active, g, along):
    """Spatial hold-out, never use cable or post heights in the fit."""
    i, f, w = weights(g, xyz[faces])
    err = g[i, 2] - (w * xyz[faces[f], 2]).sum(1)
    take = (np.floor(2 * along[i]).astype(int) % 4) != 0
    m = csr_matrix(
        (w.ravel(), (np.repeat(np.arange(len(f)), 3), faces[f].ravel())),
        shape=(len(i), len(xyz)),
    )
    free = active & (np.asarray((m[take] > 0.05).sum(0)).ravel() >= 3)
    a = m[:, free]
    dz = np.zeros(len(xyz))
    if free.any():
        z = lsqr(a[take], err[take], damp=0.60, atol=1.0e-9, btol=1.0e-9)[0]
        dz[free] = np.clip(z, -0.35, 0.35)
    _require((~take).any(), "No validation bins")
    adjusted = xyz.copy()
    adjusted[:, 2] = (xyz[:, 2] + dz).astype("f4")
    _require(np.array_equal(adjusted[~free], xyz[~free]), "Changed fixed vertex")
    v = ~take
    delta = adjusted[:, 2] - xyz[:, 2]
    after = err - m @ delta
    detail = {
        "all_points": len(g),
        "interpolated": len(i),
        "held": int(v.sum()),
        "fitted": int(free.sum()),
        "max_dz_m": float(abs(delta).max()),
        "capped": int((abs(dz) >= 0.35).sum()),
        "p90_m": [float(np.quantile(abs(r[v]), 0.90)) for r in (err, after)],
        "median_m": [float(np.median(abs(r[v]))) for r in (err, after)],
    }
    return adjusted, detail


def readout(xyz, faces, affected, r, mesh):
    a, b = r["bands"][0]
    u, t = r["bands"][-1]
    tri = xyz[faces]
    surface = clip.Surface(tri)
    low = surface.profile(mesh[31]["xyz"][a:b][:, [3, 2]])
    high = surface.profile(mesh[31]["xyz"][u:t, :2])
    post = np.vstack([mesh[34]["xyz"][j:k] for j, k in r["posts"]])
    foot = surface.profile(post[:, [3, 2]])
    _require(low.ok.all() and high.ok.all() and foot.ok.all(), "Open terrain at cable")
    changed = tri[affected]
    if len(changed):
        normal = np.cross(changed[:, 1] - changed[:, 0], changed[:, 2] - changed[:, 0])
        slope = np.degrees(
            np.arctan2(np.linalg.norm(normal[:, :2], axis=1), abs(normal[:, 2]))
        )
    else:
        slope = np.array([0.0])
    return {
        "low_contact_m": float(low.buried.sum()),
        "top_buried_m": float(high.buried.sum()),
        "min_cable_m": float(low.lo.min()),
        "foot_gap_m": float(foot.hi.max()),
        "peak_slope_deg": float(slope.max()),
        "steep_faces": int((slope > 60).sum()),
    }


def direct(r, mesh, p, g):
    """Unconstrained survey sensitivity only. A Delaunay patch is never exported."""
    line = sh.LineString(p[:, :2])
    cloud = g[sh.dwithin(sh.points(g[:, :2]), line, 1.65)]
    readings = []
    for tag in [None, *np.unique(cloud[:, 3].astype(int)).tolist()]:
        selected = cloud if tag is None else cloud[cloud[:, 3] == tag]
        tr = Delaunay(selected[:, :2])
        tri = selected[tr.simplices, :3]
        keep = (
            np.linalg.norm((tri - np.roll(tri, 1, axis=1))[:, :, :2], axis=2).max(1)
            < 1.0
        )
        surface = clip.Surface(tri[keep])
        a, b = r["bands"][0]
        u, t = r["bands"][-1]
        low = surface.profile(mesh[31]["xyz"][a:b][:, [3, 2]])
        high = surface.profile(mesh[31]["xyz"][u:t, :2])
        readings.append(
            {
                "source": tag,
                "low_contact_m": float(low.buried.sum()),
                "top_buried_m": float(high.buried.sum()),
                "min_low_m": float(low.lo.min()),
                "min_top_m": float(high.lo.min()),
                "uncertain_span_m": float(low.length[~low.ok].sum()),
            }
        )
    return readings


def inspect(r, mesh, index, groups, g):
    a, b = r["bands"][0]
    p = grade.edges(mesh[31]["xyz"][a:b][:, [3, 2]])
    tri, slots = control_triangles(p, index)
    xyz, faces, border = lattice(tri)
    plants = roots(index, p)
    full = trial(r, mesh, p, g, xyz, faces, border, slots, groups, plants)
    bare = plants.copy()
    bare[:, 2] = 0
    partial = trial(r, mesh, p, g, xyz, faces, border, slots, groups, bare)
    return {
        "id": r["id"],
        "timed_m": r["timed_m"],
        "laser": evidence(p, g),
        "envelopes": full,
        "root_only_sensitivity": partial,
        "unconstrained_surface": direct(r, mesh, p, g),
        "status": "hold_no_geometry",
    }


def trial(r, mesh, p, g, xyz, faces, border, slots, groups, plants):
    free, protected, holds = freeze(p, xyz, faces, border, slots, plants, groups)
    obs, along, _, _ = samples(p, g)
    adjusted, detail = model(xyz, faces, free, obs, along)
    moved = adjusted[:, 2] != xyz[:, 2]
    affected = moved[faces].any(1)
    _require(
        not moved[border].any() and not affected[protected].any(),
        "Unprotected seam or intrusion",
    )
    before, after = [readout(v, faces, affected, r, mesh) for v in [xyz, adjusted]]
    return {
        "holds": holds,
        "fit": detail,
        "affected": int(affected.sum()),
        "original": before,
        "diagnostic": after,
        "border_changes": 0,
        "protected_changes": 0,
    }


def build():
    doc, rows, mesh = control()
    g = extract(doc, rows, mesh)
    return report(rows, mesh, g)


def report(rows, mesh, g):
    index = src.v9.registered()[0]
    groups = sky_verge.holds()
    cases = [inspect(rows[uid], mesh, index, groups, g) for uid in AREAS]
    CUT.mkdir(exist_ok=True, parents=True)
    out = CUT / "evidence.json"
    out.write_bytes(
        src.gv.encode(
            {
                "frame": index["frame"],
                "mesh": index["mesh"],
                "register": REGISTER,
                "origin": index["origin"],
                "sectors": SECTORS,
                "cases": cases,
            }
        )
    )
    print(out, sha(out))
    return cases


if __name__ == "__main__":
    build()
