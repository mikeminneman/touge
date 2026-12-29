"""Opt-in, control-bound straightening of decorative cable spans.

Keep both support nodes, every post, signed endpoint and strand order fixed.
Only remove knots from existing cable strips. IR X is east, Z is south, Y
is absolute survey height in metres. Geometry and markers must be from one
verified, unplanted control. The caller rechecks final marker selection.
"""

import hashlib
import itertools
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import rail_occlusion as rails
from touge.acr import _require

# One post radius in plan. Stay inside the original 70 cm offset budget.
MAX_SHIFT = 0.054
MAX_RISE = 0.060
MIN_EDGE = 0.251
POST_TOL = 0.0011


def _cuts(a, b, vertices, faces):
    """Clip cable paths against the projected triangle planes in bounded batches."""
    plan = np.stack((a, b), 1)
    tree = sh.STRtree(sh.linestrings(plan))
    output = []
    for start in range(0, len(faces), 40000):
        xyz = vertices[faces[start : start + 40000]].astype(float)
        xz = xyz[:, :, ::2]
        f, k = tree.query(sh.box(*xz.min(1).T, *xz.max(1).T))
        if not len(k):
            continue
        x, y, z = xz[f].transpose(1, 0, 2)
        e, g = y - x, z - x
        det = e[:, 0] * g[:, 1] - e[:, 1] * g[:, 0]
        _require((abs(det) > 1e-12).all(), "Degenerate projected ground")
        xx, zz = (plan[k] - x[:, None]).transpose(2, 0, 1)
        s = (xx * g[:, 1, None] - zz * g[:, 0, None]) / det[:, None]
        t = (zz * e[:, 0, None] - xx * e[:, 1, None]) / det[:, None]
        weights = np.stack((1 - s - t, s, t), 2)
        w = weights[:, 0]
        slope = weights[:, 1] - w
        cross = -w / np.where(abs(slope) > 1e-12, slope, 1.0)
        u = np.maximum(0, np.where(slope > 1e-12, cross, -np.inf).max(1))
        v = np.minimum(1, np.where(slope < -1e-12, cross, np.inf).min(1))
        ok = (v - u > 1e-10) & ((w >= -1e-10) | (abs(slope) > 1e-12)).all(1)
        u, v, f, k = u[ok], v[ok], f[ok], k[ok]
        y0 = np.einsum("ij,ij->i", w[ok], xyz[f, :, 1])
        dy = np.einsum("ij,ij->i", slope[ok], xyz[f, :, 1])
        output.append(np.column_stack((k, u, v, y0 + dy * u, y0 + dy * v)))
    _require(output, "No registered cable ground")
    segments = np.vstack(output)
    return segments[np.lexsort((segments[:, 2], segments[:, 1], segments[:, 0]))]


def _knots(a, b, surface):
    """Return every ground slope change. Reject gaps or inconsistent overlaps."""
    vertices, faces = map(np.asarray, surface)
    _require(
        vertices.ndim == 2
        and vertices.shape[1] == 3
        and np.isfinite(vertices).all()
        and faces.ndim == 2
        and faces.shape[1] == 3
        and faces.dtype.kind in "iu"
        and faces.size
        and faces.min() >= 0
        and faces.max() < len(vertices),
        "Invalid cable ground",
    )
    cuts = _cuts(a, b, vertices, faces)
    counts = np.bincount(cuts[:, 0].astype(int), minlength=len(a))
    _require(counts.min() > 0, "Missing cable ground")
    result = []
    row = 0
    for count in counts:
        end = 0.0
        points = []
        for _, u, v, hu, hv in cuts[row : row + count]:
            _require(u - end < 1e-7, "Gap under cable span")
            # Spans exactly along triangle edges may have two valid planes.
            if u < end - 1e-8:
                xy = np.array(points)
                query = np.r_[u, xy[(xy[:, 0] > u) & (xy[:, 0] < v), 0], min(end, v)]
                _require(
                    np.max(
                        abs(
                            np.interp(query, *xy.T) - np.interp(query, [u, v], [hu, hv])
                        )
                    )
                    < 1e-4,
                    "Conflicting cable ground planes",
                )
            if v <= end + 1e-10:
                continue
            first = hu + (hv - hu) * (end - u) / (v - u)
            if points:
                _require(
                    abs(points[-1][1] - first) < 1e-4, "Discontinuous cable ground"
                )
            else:
                points.append((0.0, first))
            points.append((v, hv))
            end = v
        _require(points and abs(1 - end) < 1e-7, "Missing ground at cable end")
        points[-1] = (1.0, points[-1][1])
        result.append(np.array(points))
        row += count
    return result


def _clear(old, new):
    """Check every edge. Allow no loss where clearance was already under 10 cm.

    For each piece the lower bound min(old, 10 cm) is itself linear on
    either side of the point where the original wire crosses 10 cm.
    """
    if np.any(new + 1e-7 < np.minimum(0.10, old)):
        return False
    i, j = np.nonzero((old[:, :-1] - 0.10) * (old[:, 1:] - 0.10) < 0)
    f = (0.10 - old[i, j]) / (old[i, j + 1] - old[i, j])
    return bool(np.all(new[i, j] * (1 - f) + new[i, j + 1] * f >= 0.10 - 1e-7))


def _buried(s, clear):
    a, b = clear[:-1], clear[1:]
    crossing = (a <= 0) != (b <= 0)
    portions = ((a <= 0) & (b <= 0)).astype(float)
    portions[crossing] = np.minimum(a, b)[crossing] / (-abs(a - b)[crossing])
    return float(portions @ np.diff(s))


def _support(bay, original, trial):
    q = []
    for i, h in enumerate(original):
        if i:
            _require(abs(h[0, 1] - q[-1][-1, 1]) < 1e-4, "Disjoint cable ground")
        u = h.copy()
        u[:, 0] = bay.axis[i] + np.diff(bay.axis)[i] * u[:, 0]
        q.append(u[1:] if i else u)
    ground = np.vstack(q)
    length = bay.axis[-1]
    dist = np.unique(np.r_[bay.axis, ground[:, 0], trial[:, 0] * length])
    ref = np.interp(dist, *ground.T)
    candidate = np.interp(dist / length, *trial.T)
    before = np.stack([np.interp(dist, bay.axis, h) for h in bay.y]) - ref
    after = (
        np.stack([np.interp(dist, [0, length], h[[0, -1]]) for h in bay.y]) - candidate
    )
    if not _clear(before, after):
        return None
    # Report physical plan lengths, including the slight change of chord length.
    return [
        _buried(dist, before[k]) - _buried(dist * bay.chord.length / length, after[k])
        for k in (0, 3)
    ]


@dataclass
class _Bay:
    uid: str
    begin: int
    end: int
    chord: object
    axis: np.ndarray
    xy: np.ndarray
    y: np.ndarray
    keys: tuple
    posts: tuple
    shift: float
    rise: float


def _span(uid, begin, end, top, bottom, keys, posts):
    paths = np.concatenate([top, bottom])[:, begin : end + 1]
    xy = paths[0, :, ::2]
    y = paths[:, :, 1]
    axis = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    _require(
        np.all(np.diff(axis) > 0.0001) and np.max(abs(paths[:, :, ::2] - xy)) < 1e-6,
        "Cable strand registration mismatch",
    )
    t = axis / axis[-1]
    offset = (
        paths[:, 0:1] * (1 - t[None, :, None])
        + paths[:, -1:] * t[None, :, None]
        - paths
    )
    shift = float(np.max(np.linalg.norm(offset[:, :, ::2], axis=2)))
    rise = float(np.max(abs(offset[:, :, 1])))
    chord = sh.LineString(xy[[0, -1]])
    return _Bay(uid, begin, end, chord, axis, xy, y, keys, posts, shift, rise)


def _gates(stage, chords):
    """Use conservative full transverse half-width along each gate chord."""
    axis = np.asarray(stage["centreline"], float)[:, ::2]
    sides = np.array([[g[k] for g in stage["gates"]] for k in ("left", "right")])[
        :, :, ::2
    ]
    width = np.linalg.norm(sides - axis[None, :, :], axis=2).max(axis=0)
    _require(
        len(axis) > 1 and np.all(width > 0) and np.isfinite(width).all(),
        "Invalid gates",
    )
    boundary = sh.linestrings(np.stack((axis[:-1], axis[1:]), axis=1))
    j, k = sh.STRtree(boundary).query(
        chords, predicate="dwithin", distance=width.max() + 0.01
    )
    near = (
        sh.distance(boundary[k], chords[j]) < np.maximum(width[k], width[k + 1]) + 0.01
    )
    return np.unique(j[near])


def utility_exclusions(roots, parts, pole_radius):
    """Reserve registered IR roots and all projected wire ribbons before attachment.

    Supply utility_spans.parts(...) and its pole radius. The common obstacle
    test adds 20 cm of separation. A wire far overhead can veto a proposal,
    never the reverse. Recheck the final furniture digest after attachment.
    """
    xyz = np.asarray(roots, float)
    _require(
        xyz.ndim == 2
        and xyz.shape[1] == 3
        and len(xyz)
        and np.isfinite(xyz).all()
        and np.isfinite(pole_radius)
        and pole_radius > 0,
        "Invalid utility roots",
    )
    # Circumscribed so chords of the buffer never cut inside the pole radius.
    reserve = list(
        sh.buffer(
            sh.points(xyz[:, ::2]), pole_radius / np.cos(np.pi / 64), quad_segs=16
        )
    )
    for _, line, delta, _ in parts:
        v = np.asarray(line, float)
        w = v + delta
        _require(len(v) >= 2 and np.isfinite(w).all(), "Invalid utility span")
        reserve.extend(
            sh.convex_hull(
                sh.multipoints(
                    np.stack([v[:-1, ::2], v[1:, ::2], w[1:, ::2], w[:-1, ::2]], axis=1)
                )
            )
        )
    return reserve


def _fixed(stage, extra):
    obstacles = list(extra)
    validation = stage["validation"]
    _require(
        not validation.get("utility", {}).get("enabled"),
        "Apply chords before utility attachment",
    )
    footprints = list(validation.get("fixtures", {}).get("items", []))
    if validation.get("island", {}).get("enabled"):
        footprints.append(validation["island"])
    for item in footprints:
        xy = np.array(item["footprint_xz"], float)
        _require(
            xy.ndim == 2
            and xy.shape[1] == 2
            and len(xy) >= 4
            and np.allclose(xy[0], xy[-1], rtol=0, atol=1e-6),
            "Unregistered fixture or island footprint",
        )
        obstacles.append(sh.Polygon(xy))
    objects = stage["objects"]
    for item in objects["instances"]:
        key = item["template"]
        _require(
            not key.startswith("touge_utility_"),
            "Apply chords before utility attachment",
        )
        if not key.startswith(("touge_plaza_", "touge_island_", "touge_landmark_")):
            continue
        _require("acr_strip" in objects["templates"][key], "Unknown obstacle geometry")
        _, top, bottom = rails._strip(objects, {key: item["transform"]}, key)
        obstacles.extend(
            sh.convex_hull(
                sh.multipoints(
                    np.stack(
                        [
                            top[:-1, ::2],
                            top[1:, ::2],
                            bottom[1:, ::2],
                            bottom[:-1, ::2],
                        ],
                        axis=1,
                    )
                )
            )
        )
    _require(
        all(o is not None and o.is_valid and not o.is_empty for o in obstacles),
        "Invalid cable obstacle",
    )
    return obstacles


def _margins(road, lines):
    _require(
        isinstance(road, sh.Polygon) and road.is_valid and not road.is_empty,
        "Invalid pavement",
    )
    edges = []
    for ring in sh.get_rings(road):
        p = np.asarray(ring.coords)
        edges.extend(sh.linestrings(np.stack((p[:-1], p[1:]), axis=1)))
    tree = sh.STRtree(edges)
    sh.prepare(road)
    return np.where(
        sh.intersects(road, lines),
        0.0,
        sh.distance(lines, tree.geometries[tree.nearest(lines)]),
    )


def _blocked(stage, bays, road, markers, radius, posts, runs, obstacles):
    """Plan-view rejection also covers an adjacent run which might itself move."""
    lines = np.array([r.chord for r in bays])
    reasons = {}

    def reject(ids, reason):
        for i in ids:
            reasons.setdefault(int(i), reason)

    margin = _margins(road, lines)
    reject(np.flatnonzero(margin < MIN_EDGE), "road")
    reject(_gates(stage, lines), "gate")
    points = np.asarray(markers, float)
    _require(
        points.ndim == 2
        and points.shape[1] == 2
        and len(points)
        and np.isfinite(points).all()
        and np.isfinite(radius)
        and radius > 0,
        "Invalid cable markers",
    )
    reject(
        sh.STRtree(sh.points(points)).query(
            lines, predicate="dwithin", distance=radius + 0.002
        )[0],
        "marker",
    )
    reject(
        sh.STRtree(obstacles).query(lines, predicate="dwithin", distance=0.201)[0],
        "obstacle",
    )
    i, j = sh.STRtree(sh.points(posts)).query(
        lines, predicate="dwithin", distance=0.056
    )
    reject(
        [a for a, b in zip(i, j, strict=True) if b not in bays[a].posts], "other-post"
    )
    paths = [sh.LineString(r[3][0, :, ::2]) for r in runs]
    i, j = sh.STRtree(paths).query(
        lines, predicate="dwithin", distance=2 * MAX_SHIFT + 0.01
    )
    reject(
        [a for a, b in zip(i, j, strict=True) if runs[b][0] != bays[a].uid], "other-run"
    )
    return reasons, margin


def _candidates(stage, runs, rows, features, posts, owners, links, rejections):
    # Keep measured connections and both parent rails completely unchanged.
    protected = {k for link in links for k in [link["id"], *link["anchor_ids"]]}
    tree = cKDTree(posts)
    bays = []
    for uid, index, span, top, bottom in runs:
        p = features[uid]["properties"]
        row = rows[uid]
        if (
            uid in protected
            or len(row["segments"]) != 1
            or len(top) != 4
            or span.get("shared_posts")
            or p.get("override")
            or p.get("skip")
            or p.get("conflicts")
            or p.get("preview") is not True
            or p.get("method")
            not in ("raised_return_trace", "raised_return_continuation")
        ):
            continue
        origin = stage["coordinates"]["origin"]
        rails._reference(features[uid], origin, span, sh.LineString(top[0, :, ::2]))
        keys = tuple(row["prefix"] + "_" + str(i) for i in range(4))
        strips = [stage["objects"]["templates"][key]["acr_strip"] for key in keys]
        _require(
            all(
                Path(m["texture"]).name == "touge_side_cable.dds"
                and len(m["line"]) == top.shape[1]
                for m in strips
            ),
            "Unexpected cable strip order",
        )
        dist, which = tree.query(top[0, :, ::2])
        ids = np.flatnonzero(dist <= POST_TOL)
        _require(
            len(ids) == row["posts"] >= 2
            and ids[0] == 0
            and ids[-1] == top.shape[1] - 1
            and len(set(which[ids])) == len(ids)
            and set(which[ids]) == owners.get(uid),
            "Cable posts do not match strip nodes",
        )
        for i, j in itertools.pairwise(ids):
            if j <= i + 1:
                continue
            bay = _span(uid, int(i), int(j), top, bottom, keys, (which[i], which[j]))
            if bay.shift > MAX_SHIFT or bay.shift + span["offset_max_m"] > 0.70:
                rejections["plan-shift"] += 1
            elif bay.rise > MAX_RISE:
                rejections["height"] += 1
            elif not 0.0001 < bay.chord.length <= 3.002:
                rejections["span-length"] += 1
            else:
                bays.append(bay)
    return bays


def _terrain(bays, reasons, display, collision):
    accepted = {}
    origin = []
    end = []
    ranges = {}
    for i, bay in enumerate(bays):
        if i in reasons:
            continue
        pos = len(origin)
        origin.extend(bay.xy[:-1])
        end.extend(bay.xy[1:])
        origin.append(bay.xy[0])
        end.append(bay.xy[-1])
        ranges[i] = (pos, len(origin) - 1)
        accepted[i] = {}
    if not ranges:
        return accepted
    for key, mesh in (("display", display), ("collision", collision)):
        levels = _knots(np.asarray(origin), np.asarray(end), mesh)
        for i, (a, b) in ranges.items():
            if i in reasons:
                continue
            values = _support(bays[i], levels[a:b], levels[b])
            if values is None:
                reasons[i] = key
                del accepted[i]
            else:
                accepted[i][key] = values
    return accepted


def _encode(value):
    return json.dumps(
        value, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def _digest(stage, strips, review, removed):
    pin = hashlib.sha256(_encode(stage))
    pin.update(_encode([strips, removed]))
    pin.update(review)
    return pin.hexdigest()


@dataclass(frozen=True)
class Edits:
    register: str
    strips: tuple
    review: bytes
    removed: int


def plan(
    stage,
    rows,
    features,
    road,
    display,
    collision,
    markers_xz,
    marker_radius,
    obstacles=(),
):
    """Plan against a single registered control. No change to any input.

    Pass road as an IR XZ pavement polygon and surfaces as (xyz, triangles)
    with all display materials present. Supply the matching final marker
    centres, the rotation-safe marker radius and any extra exclusion shapes.
    Return a bound edit and a JSON-compatible summary of original strip costs.
    """
    runs, posts, walls = rails._decode(stage, rows, features)
    links = rails._link_checks(runs, features, posts)
    copied = json.loads(_encode(rows))
    review = {r["id"]: r for r in copied}
    origin = stage["coordinates"]["origin"]
    _require(origin["crs"] == "EPSG:6676", "Unexpected cable frame")
    original = stage["validation"]["roadside"]
    centres = np.stack([p[::2] for _, p, _ in posts])
    reject = Counter()
    owners = {}
    for i, (uid, _, _) in enumerate(posts):
        owners.setdefault(uid, set()).add(i)
    bays = _candidates(stage, runs, review, features, centres, owners, links, reject)
    fixed = _fixed(stage, obstacles) + list(walls.values())
    reasons, margin = (
        _blocked(stage, bays, road, markers_xz, marker_radius, centres, runs, fixed)
        if bays
        else ({}, [])
    )
    accepted = _terrain(bays, reasons, display, collision)
    reject.update(reasons.values())
    changes = {}
    for i in accepted:
        changes.setdefault(bays[i].uid, []).append(i)
    strips = []
    applied = []
    paths = {}
    for uid, _, segment, top, _ in runs:
        if uid not in changes:
            continue
        ids = changes[uid]
        keep = np.ones(top.shape[1], dtype=bool)
        for i in ids:
            bay = bays[i]
            keep[bay.begin + 1 : bay.end] = False
        path = sh.LineString(top[0, keep, ::2])
        if not path.is_simple:
            reject["folded"] += len(ids)
            continue
        bound = segment["offset_max_m"] + max(bays[i].shift for i in ids)
        _, _, offset = rails._reference(
            features[uid], origin, {**segment, "offset_max_m": bound}, path
        )
        _require(max(offset, bound) <= 0.70, "Cable exceeds observed adjustment budget")
        r = review[uid]
        paths[uid] = path
        # Preserve the original measured clearance and record a new bound on
        # the *display* offset for subsequent registration checks.
        updated = {
            "length_m": round(path.length, 3),
            "offset_max_m": float(np.ceil(max(offset, bound) * 10000) / 10000),
        }
        r["segments"][0].update(updated)
        r.update(updated)
        for key in bays[ids[0]].keys:
            strips.append((key, tuple(np.flatnonzero(keep).tolist())))
        applied.extend(ids)
    if paths:
        final = _margins(road, np.asarray(list(paths.values())))
        _require(np.all(final >= 0.25), "Final cable enters pavement margin")
        for uid, d in zip(paths, final, strict=True):
            r = review[uid]
            r["segments"][0]["clearance_m"] = r["clearance_m"] = round(float(d), 3)
    saved = 16 * sum(bays[i].end - bays[i].begin - 1 for i in applied)
    _require(saved < original["triangles"]["cable"], "Invalid cable cost")
    result = {
        "bays": len(applied),
        "runs": len(strips) // 4,
        "two_sided_triangles_saved": saved,
        "retained_links": len(links),
        "posts": len(posts),
        "rejects": dict(reject),
        "minimum_margin_m": float(min(margin[i] for i in applied)) if applied else None,
        "max_plan_shift_m": max((bays[i].shift for i in applied), default=0.0),
        "max_height_shift_m": max((bays[i].rise for i in applied), default=0.0),
        "improved_burial_m": {
            k: {
                label: sum(accepted[i][k][j] for i in applied)
                for j, label in enumerate(("bottom", "top"))
            }
            for k in ("display", "collision")
        },
    }
    payload = _encode(copied)
    return Edits(
        _digest(stage, strips, payload, saved), tuple(strips), payload, saved
    ), result


def apply(stage, edits):
    """Edit a matching stage in memory. Return the corresponding review rows.

    The engineering integration writes both together and must re-run its
    marker, collision, material and preview checks against the final combination.
    """
    _require(
        isinstance(edits, Edits)
        and _digest(stage, edits.strips, edits.review, edits.removed) == edits.register,
        "Chord control changed",
    )
    review = json.loads(edits.review)
    pending = []
    removed = 0
    for key, keep in edits.strips:
        spec = stage["objects"]["templates"][key]["acr_strip"]
        old = spec["line"]
        _require(
            len(keep) >= 2
            and keep[0] == 0
            and keep[-1] == len(old) - 1
            and np.all(np.diff(keep) > 0)
            and Path(spec["texture"]).name == "touge_side_cable.dds",
            "Invalid cable reduction",
        )
        pending.append((spec, [old[i] for i in keep]))
        removed += 4 * (len(old) - len(keep))
    _require(removed == edits.removed, "Incorrect cable cost")
    if pending:
        new_length = round(
            sum(
                r["length_m"]
                for r in review
                if r["category"] == "guardrail" and r["status"] == "placed"
            ),
            2,
        )
        for spec, line in pending:
            spec["line"] = line
        summary = stage["validation"]["roadside"]
        summary["triangles"]["cable"] -= removed
        summary["metres"]["guardrail"] = new_length
    return review
