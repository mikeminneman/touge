"""Review proposed side paving against FY2019 LP Ground and Ortho.

Coordinates are east, north (EPSG:6676) and original LAS elevations, metres.
This module scores existing terrain triangles. It does not edit a road,
choose a material or infer that an additional lane can be driven.
"""

import tomllib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from . import project, road, survey
from .acr import _require

CREDIT = (
    "Shizuoka Prefecture, Virtual Shizuoka FY2019 LP Ground and Ortho via AIGID, "
    "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/ (processed by Touge). "
    "Guide © OpenStreetMap contributors https://www.openstreetmap.org/copyright"
)


def read(file):
    return tomllib.loads(file.read_text(encoding="utf-8"))


def frame(line):
    """Use the viewing normals of the local 20 cm aerial review strip."""
    n = round(line.length / 0.2)
    spacing = line.length / n
    s = (np.arange(n) + 0.5) * spacing
    xy = survey.stations(line, s)
    normal = road.frame(road.smooth(xy, 8 / spacing))[1]

    def at(stations, offsets):
        directions = np.stack([np.interp(stations, s, col) for col in normal.T], 1)
        return survey.stations(line, stations) + directions * offsets[:, None]

    return at


def polygon(profile, at, limits):
    anchors = np.asarray(profile, float)
    _require(
        anchors.ndim == 2
        and anchors.shape[1] == 3
        and len(anchors) >= 2
        and np.isfinite(anchors).all(),
        "Bad apron bounds",
    )
    s, lo, hi = anchors.T
    _require(
        limits[0] <= s[0] < s[-1] <= limits[1]
        and np.all(np.diff(s) > 0)
        and np.all(lo < hi)
        and np.max(abs(anchors[:, 1:])) <= 14,
        "Apron beyond reviewed station or survey limits",
    )
    q = np.unique(np.r_[s, np.arange(s[0], s[-1], 0.5)])
    edges = [at(q, np.interp(q, s, edge)) for edge in (lo, hi)]
    area = sh.Polygon(np.vstack([edges[0], edges[1][::-1]]))
    _require(area.is_valid and area.area > 0, "Folded apron outline")
    return area


def outlines(source: Path):
    """Retain reviewed outlines and split exclusions as separate evidence."""
    settings = read(source)
    guide = source.with_name(settings["guide"] + ".geojson")
    lanes = guide.with_suffix(".lanes.toml")
    _require(
        project.sha(guide) == settings["guide_sha256"]
        and project.sha(lanes) == settings["lanes_sha256"],
        "Stale apron guide or lanes",
    )
    line = survey.route(guide)
    at = frame(line)
    options = read(source.with_suffix("").with_suffix(".toml"))["connection"]
    results = []
    for item in settings["area"]:
        name = item["id"]
        lane = next((p for p in read(lanes)["lane"] if p["id"] == name), None)
        _require(
            lane and item["evidence"].strip() and item.get("split"), "Unreviewed apron"
        )
        lo, hi = item["bounds"][0][0], item["bounds"][-1][0]
        _require(
            any(a <= lo < hi <= b for a, b in options["single_lane"]),
            "Outside split lane",
        )
        area = polygon(item["bounds"], at, (lane["start"], lane["end"]))
        cuts = [
            (x["reason"], polygon(x["bounds"], at, (lo, hi))) for x in item["split"]
        ]
        _require(
            all(reason.strip() and c.intersects(area) for reason, c in cuts),
            "Unregistered island or split",
        )
        roof = [r for r in options["roofs"] if lo <= r[0] < r[1] <= hi]
        _require(
            len(roof) <= 1
            and all(not area.intersects(prev["bounds"]) for prev in results),
            "Overlapping aprons or roofs",
        )
        results.append(
            {
                "id": name,
                "evidence": item["evidence"],
                "bounds": area,
                "cuts": cuts,
                "roof": roof[0] if roof else None,
                "shadow_blue_excess": item.get("shadow_blue_excess", 9),
            }
        )
    return line, at, results


def photos(xy, inventory):
    """Require the original, locally cached tiles, including their TFWs."""
    rgb = np.zeros((len(xy), 3), dtype=float)
    assigned = np.zeros(len(xy), bool)
    for code, box in survey.tiles(sh.box(*xy.min(0), *xy.max(0))).items():
        x0, y0, x1, y1 = box.bounds
        x, y = xy.T
        hit = (x >= x0) & (x < x1) & (y > y0) & (y <= y1)
        if hit.any():
            tile = (
                # The package wrapper invokes us from its disposable work folder.
                Path(__file__).resolve().parents[2]
                / survey.RAW
                / "2019/LP/Ortho"
                / code[:2]
                / code[2:4]
                / code[4:6]
                / (code + ".zip")
            )
            _require(
                tile.is_file(), f"Cache FY2019 Ortho {code} before reviewing aprons"
            )
            inventory[code] = project.sha(tile)
            rgb[hit] = survey.orthophoto([tile], xy[hit])
            assigned |= hit
    _require(assigned.all(), "Ortho coverage gap")
    return rgb


def supported(tri, points, tree):
    """At the centre and each inset corner compare against ground returns."""
    centre = tri.mean(1)
    samples = np.concatenate(
        [centre[:, None], 0.60 * tri + 0.40 * centre[:, None]], axis=1
    )
    d, i = tree.query(samples[:, :, :2], k=3)
    residual = abs(np.median(points[i, 2], axis=2) - samples[:, :, 2])
    return ((d[:, :, 2] <= 0.70) & (residual <= 0.14)).all(1)


def under_roof(line, at, roof, xyz, points, tree):
    """Require ground on the same offset at *both* open ends of the canopy."""
    lo, hi = roof
    station = sh.line_locate_point(line, sh.points(xyz[:, :2]))
    base = at(station, np.zeros(len(station)))
    lateral = ((xyz[:, :2] - base) * (at(station, np.ones(len(station))) - base)).sum(1)
    left, right = lo - 3, hi + 3
    probes = np.stack(
        [at(np.full(len(xyz), s), lateral) for s in (left, right)], axis=1
    )
    d, i = tree.query(probes, k=4)
    z0, z1 = np.median(points[i, 2], axis=2).T
    z = z0 + (z1 - z0) * (station - left) / (right - left)
    inside = (station >= lo - 1.5) & (station <= hi + 1.5)
    return inside & (d.max((1, 2)) <= 0.65) & (abs(z - xyz[:, 2]) <= 0.14)


def classify(tri, rgb, ground, raised, *, roof_test=None, shadow_blue_excess=9):
    """Classify survey triangles already inside the reviewed outlines."""
    centre = tri.mean(1)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    slope = np.linalg.norm(n[:, :2], axis=1) / np.maximum(abs(n[:, 2]), 1e-12)
    tree = cKDTree(ground[:, :2])
    support = supported(tri, ground, tree)
    roof = roof_test(centre, ground, tree) if roof_test else np.zeros(len(tri), bool)
    # Use channel differences for vegetation and saturation. Tree shadows
    # can be blue on the southern sheet. Keep them flagged for inspection.
    r, g, b = rgb.astype(float).T
    shadow = rgb.mean(1) < 85
    image = (g - b < 34) & (g - r < 20) & (r - b < 45) & (rgb.max(1) > 18)
    # The local shaded asphalt on sheets NF0104/0105 has nearly equal
    # green and blue channels, often with a much lower red channel.
    _require(9 <= shadow_blue_excess <= 24, "Unreviewed shadow range")
    image |= shadow & (g - b <= 9) & (b - g <= shadow_blue_excess) & (r > 8) & (b > 30)
    obstacles = np.zeros(len(tri), bool)
    if len(raised):
        # Only low objects are candidates here. The canopy return itself is
        # higher than the measured roadside features.
        hits = cKDTree(raised[:, :2]).query_ball_point(centre[:, :2], 0.40)
        obstacles = np.array(
            [
                np.any((raised[ids, 2] > z + 0.24) & (raised[ids, 2] < z + 3))
                for ids, z in zip(hits, centre[:, 2], strict=True)
            ]
        )
    return np.select(
        [
            slope > 0.16,
            obstacles,
            ~(support | roof),
            ~(image | roof),
            ~support | (~image & roof),
            shadow,
        ],
        ["steep", "raised", "no_ground", "ortho_reject", "roof_estimate", "shadow"],
        default="supported",
    )


def connected(faces, area):
    """Reject isolated flecks smaller than two square metres."""
    if not len(faces):
        return np.empty(0, bool)
    edges = np.sort(
        np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1
    )
    order = np.lexsort(edges.T)
    pair = np.all(np.diff(edges[order], axis=0) == 0, axis=1)
    i, j = order[:-1][pair] % len(faces), order[1:][pair] % len(faces)
    graph = coo_matrix((np.ones(len(i)), (i, j)), shape=(len(faces),) * 2)
    labels = connected_components(graph, directed=False)[1]
    return np.bincount(labels, weights=area)[labels] >= 2.0


def subdivide(faces, midpoints):
    """A midpoint ID belongs to each *directed* side, -1 for unsplit sides."""
    counts = (midpoints >= 0).sum(1)
    chunks = [faces[counts == 0]]
    ids = [np.flatnonzero(counts == 0)]
    for count in (1, 2, 3):
        chosen = np.flatnonzero(counts == count)
        if not len(chosen):
            continue
        f, m = faces[chosen], midpoints[chosen]
        if count == 1:
            start = (m >= 0).argmax(1)
        elif count == 2:
            start = (m < 0).argmax(1) + 1
        else:
            start = np.zeros(len(f), int)
        order = (start[:, None] + np.arange(3)) % 3
        a, b, c = np.take_along_axis(f, order, 1).T
        p, q, r = np.take_along_axis(m, order, 1).T
        parts = {
            1: [(a, p, c), (p, b, c)],
            2: [(a, p, c), (p, b, q), (p, q, c)],
            3: [(a, p, r), (b, q, p), (c, r, q), (p, q, r)],
        }[count]
        for part in parts:
            chunks.append(np.column_stack(part))
            ids.append(chosen)
    return np.vstack(chunks).astype(faces.dtype), np.concatenate(ids)


def refine(points, faces, rim, boundaries, span=0.33):
    """Refine both incident faces of each selected interior edge in metres.

    The two original rim loops are immutable. Work only near the source
    outlines. All added samples come from the existing triangle planes.
    """
    _require(0.3 <= span <= 1 and len(boundaries) > 0, "Invalid apron refinement")
    near = np.zeros(len(points), bool)
    xy = points[:, [0, 2]]
    for geom in boundaries:
        x, y, u, v = geom.bounds
        near |= (
            (xy[:, 0] > x - 12)
            & (xy[:, 0] < u + 12)
            & (xy[:, 1] > y - 12)
            & (xy[:, 1] < v + 12)
        )
    nearby = near[faces].any(1)
    local = faces[nearby]
    parents = np.flatnonzero(nearby)
    lines = [sh.get_coordinates(curve) for g in boundaries for curve in sh.get_parts(g)]
    tree = sh.STRtree(
        np.concatenate(
            [sh.linestrings(np.stack([p[:-1], p[1:]], axis=1)) for p in lines]
        )
    )
    start = len(points)
    for _ in range(16):
        xyz = points[local].astype(float)
        xz = xyz[:, :, [0, 2]]
        ids, _ = tree.query(sh.polygons(xz), predicate="dwithin", distance=0.18)
        use = np.zeros(len(xz), bool)
        use[ids] = True
        a = local.astype(np.int64)
        b = np.roll(a, -1, axis=1)
        length = np.linalg.norm(xz - np.roll(xz, -1, axis=1), axis=2)
        key = np.minimum(a, b) * len(points) + np.maximum(a, b)
        # Protect the survey rim and avoid creating new samples on cliffs.
        normal = np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0])
        unstable = np.linalg.norm(normal[:, [0, 2]], axis=1) > 0.75 * normal[:, 1]
        # Stop before a long immutable edge can repeatedly spawn thinner
        # children. An adjacent face may still split a shared side once.
        use &= normal[:, 1] >= 0.25 * span**2
        eligible = use[:, None] & (length > span) & ((a >= rim) | (b >= rim))
        selected = np.setdiff1d(key[eligible], key[unstable].ravel())
        if not len(selected):
            break
        index = np.minimum(np.searchsorted(selected, key), len(selected) - 1)
        matched = selected[index] == key
        _require(np.all(np.bincount(index[matched]) == 2), "Unpaired apron edge")
        middle = np.where(matched, index + len(points), -1)
        i, j = np.divmod(selected, len(points))
        added = (points[i].astype(float) + points[j]) * 0.5
        points = np.vstack([points, added.astype(points.dtype)])
        local, parent = subdivide(local, middle)
        parents = parents[parent]
    else:
        raise ValueError("Apron boundary refinement failed to converge")
    # Account for float32 rounding at kilometre-scale offsets. Measure each
    # descendant against its own original plane, including new shared points.
    old = points[faces[parents]].astype(float)
    n = np.cross(old[:, 1] - old[:, 0], old[:, 2] - old[:, 0])
    _require(np.all(abs(n[:, 1]) > 0), "Degenerate apron source face")
    error = abs(((points[local] - old[:, :1]) * n[:, None]).sum(2) / n[:, 1:2]).max(
        initial=0
    )
    _require(error <= 0.002, "Apron left its source terrain plane")
    result = np.vstack([faces[~nearby], local])
    _require(
        len(result) - len(faces) == 2 * (len(points) - start),
        "Unpaired apron triangles",
    )
    return (
        points,
        result,
        {
            "added_vertices": len(points) - start,
            "added_triangles": len(result) - len(faces),
            "max_height_error_m": float(error),
            "target_span_m": span,
        },
    )


def inspect(outline, line, at, vertices, faces, p, cls, inventory):
    """Score only faces contained by the reviewed boundary, apart from all splits."""
    region = outline["bounds"]
    rectangle = np.array(region.bounds).reshape(2, 2)
    keep = ((vertices[:, :2] >= rectangle[0]) & (vertices[:, :2] <= rectangle[1])).all(
        1
    )
    ids = np.flatnonzero(keep[faces].all(1))
    footprints = sh.polygons(vertices[faces[ids], :2])
    sh.prepare(region)
    accepted = sh.covers(region, footprints)
    cuts = sh.union_all([c for _, c in outline["cuts"]])
    split = sh.intersects(cuts, footprints)
    sel = accepted & ~split
    ids = ids[sel]
    _require(ids.size, "No terrain beside the reviewed lane")
    tri = vertices[faces[ids]]
    xy = tri[:, :, :2].mean(1)
    rgb = photos(xy, inventory)
    local = ((p[:, :2] >= rectangle[0] - 5) & (p[:, :2] <= rectangle[1] + 5)).all(1)
    ground = p[local & (cls == 2)]
    raised = p[local & (cls != 2) & (cls != 7)]
    _require(len(ground) >= 4, "No airborne support for apron")
    roof = outline["roof"]

    def support(centres, points, tree):
        return under_roof(line, at, roof, centres, points, tree)

    status = classify(
        tri,
        rgb,
        ground,
        raised,
        roof_test=support if roof else None,
        shadow_blue_excess=outline["shadow_blue_excess"],
    )
    return ids, footprints[sel], status, int((accepted & split).sum())
