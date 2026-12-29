"""Test the exported float32 visual model against the actual displayed triangles."""

import numpy as np
import shapely as sh

from integrations import route_signs as rs
from touge.acr import _require


def project(triangles):
    # Include vertical walls and edges in setback tests.
    return sh.convex_hull(sh.multipoints(triangles[:, :, :2]))


def surface_at(t, xy):
    """Interpolate Z at paired plan coordinates on non-vertical triangles."""
    v = t[:, 1:] - t[:, :1]
    delta = (xy - t[:, 0, :2])[:, :, None]
    uv = np.linalg.solve(v[:, :, :2].transpose(0, 2, 1), delta)[:, :, 0]
    return t[:, 0, 2] + (uv * v[:, :, 2]).sum(1)


def gap(triangles, road):
    """Minimum vertical separation over all overlapping plan polygons.

    Height differences are affine, hence extrema occur on clipped vertices.
    For edge-on surfaces use the lower endpoint as a conservative bound.
    """
    a, b = project(triangles), project(road)
    i, j = sh.STRtree(b).query(a, predicate="intersects")
    _require(len(i) > 0, "Canopy missed the lane")
    xy, pair = sh.get_coordinates(sh.intersection(a[i], b[j]), return_index=True)
    ia, ib = i[pair], j[pair]
    valid = sh.area(a[ia]) > 1e-8
    bottom = triangles[ia, :, 2].min(1)
    bottom[valid] = surface_at(triangles[ia[valid]], xy[valid])
    sep = bottom - surface_at(road[ib], xy)
    return float(sep.min())


def setback(triangles, road):
    minimum = float(sh.distance(project(triangles), sh.union_all(project(road))).min())
    _require(
        minimum > 0.10, "New toll geometry crosses the protected lane or paint margin"
    )
    return minimum


def patches(folder, scene, keys, base):
    parts = []
    for key in keys:
        p, f = rs.read_mesh(folder, scene, key)
        near = (np.linalg.norm(p[:, :2] - base[:2], axis=1) < 25)[f].any(1)
        parts.append(p[f[near]] - base)
    return np.vstack(parts)


def feet(g, name):
    if name == "hakone":
        return [(x, y, -0.52) for x in (-6.1, 0, 6.1) for y in (-7.76, 7.76)]
    return [(x, y, -0.175) for x in (-2.31, 2.31) for y in (-5.47, 5.32 + 0.072 * x)]


def bearing(g, name, surfaces, frame):
    faces = {key: project(t) for key, t in surfaces.items()}
    supports = project(frame)
    checks = []
    for x, y, z in feet(g, name):
        xyz = [x, y, z] @ g.basis
        point = sh.Point(*xyz[:2])
        # Check the built footing actually reaches this level. Surveyed screen
        # returns alone cannot establish the contact of a proposed support.
        actual = sh.intersects(supports, point) & (sh.area(supports) > 1e-9)
        levels = surface_at(frame[actual], xyz[None, :2])
        _require(
            len(levels) > 0 and abs(levels.min() - z) < 0.002,
            "Missing or displaced toll foot",
        )
        for delta in (0,) if name == "hakone" else (-0.71, 0.71):
            q = [x, y + delta, 0] @ g.basis
            mask = sh.intersects(supports, sh.Point(*q[:2])) & (
                sh.area(supports) > 1e-9
            )
            _require(
                mask.any() and surface_at(frame[mask], q[None, :2]).max() > 4.7,
                "Missing or displaced toll column",
            )
        hit = {}
        for key, p in faces.items():
            mask = sh.intersects(p, sh.Point(*xyz[:2])) & (sh.area(p) > 1e-9)
            if mask.any():
                h = surface_at(surfaces[key][mask], xyz[None, :2])
                hit[key] = round(float(h.max() - z), 4)
        _require(
            hit and 0.015 < max(hit.values()) < 1.0,
            "Toll foot missed its bearing surface",
        )
        checks.append(
            {"local_xyz_m": [x, y, z], "ENZ_m": (xyz + g.base).tolist(), "embed_m": hit}
        )
    return checks


def check(name, g, parts, scene, civil):
    road = patches(rs.ARCHIVE, scene, ["road"], g.base)
    alt = patches(rs.SITE / "civil", civil, ["road"], g.base)
    _require(
        np.array_equal(road, alt), "Toll study needs the same lane in both comparisons"
    )
    white = patches(
        rs.ARCHIVE,
        scene,
        ["paint", "touge_flank", "touge_vermilion", "touge_approach_paint"],
        g.base,
    )
    revised = patches(
        rs.SITE / "civil", civil, ["paint", "civil_yellow", "civil_40"], g.base
    )
    paint = np.vstack((white, revised))
    surfaces = {
        key: patches(rs.ARCHIVE, scene, [key], g.base)
        for key in ("touge_plaza_kerb", "touge_apron", "ground")
    }
    overall = np.vstack(list(parts.values()))
    _require(
        np.isfinite(overall).all() and np.linalg.norm(overall, axis=2).max() < 16,
        "Invalid toll geometry",
    )
    overhead = gap(overall, road)
    _require(overhead >= 4.50, "Visual envelope too low")
    # Include the complete plan projection of every triangle dipping below 3.50 m.
    # Covers the V-frame's upper corners as well as its foundations.
    detail = {}
    for key, tri in parts.items():
        low = tri[tri[:, :, 2].min(1) < 3.5]
        if len(low):
            detail[key] = {"lane_m": setback(low, road), "paint_m": setback(low, paint)}
            foot = sh.union_all(project(low))
            detail[key]["apron_overlap_m2"] = float(
                sh.area(
                    sh.intersection(
                        foot, sh.union_all(project(surfaces["touge_apron"]))
                    )
                )
            )
    return {
        "clearance": overhead,
        "setback": min(row["lane_m"] for row in detail.values()),
        "above_road_by_part": detail,
        "foot_checks": bearing(g, name, surfaces, parts["frame"]),
    }
