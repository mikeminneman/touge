"""Map raised roadside lines and steep cuts in the forward survey frame."""

from itertools import pairwise

import numpy as np
import shapely as sh

from . import margins, road, scenery, survey, width

STEP = 0.15  # m across each profile
RADIUS = 10.0


def _profiles(arc, j, offset, height, ground):
    """Class 2 support and mean elevation in a narrow moving station window."""
    bins = int(np.ceil(RADIUS / STEP))
    shape = (len(arc), bins)
    cell = j[ground] * bins + (offset[ground] / STEP).astype(int)

    def total(weights=None):
        values = np.bincount(cell, weights, minlength=np.prod(shape))
        return margins._along(values.reshape(shape), arc, 1.0)

    count = total()
    z = total(height[ground]) / np.maximum(count, 1)
    return (np.arange(bins) + 0.5) * STEP, count, z


def _faces(axis, count, z, edge):
    """Seek a sustained, nearly planar rise immediately outside a low toe."""
    # Class 2 surface heights include cut banks, even with very steep faces.
    # Take six consecutive 15 cm bins, allowing one missing observation.
    windows = np.lib.stride_tricks.sliding_window_view
    n = 6
    x = STEP * np.arange(n)
    weight = windows(count, n, axis=1) > 0
    h = windows(z, n, axis=1)
    total = np.maximum(weight.sum(2), 1)
    xm = (weight * x).sum(2) / total
    hm = (weight * h).sum(2) / total
    dx = x - xm[..., None]
    slope = (weight * h * dx).sum(2) / np.maximum((weight * dx**2).sum(2), 1e-5)
    intercept = hm - xm * slope
    rms = np.sqrt(
        (weight * (h - hm[..., None] - dx * slope[..., None]) ** 2).sum(2) / total
    )

    # Compare the face with the immediately preceding 45 cm of ground.
    def back(values):
        return margins._across(values, -4, -1)[:, : -n + 1]

    hits = back(count)
    base = back(count * z) / np.maximum(1, hits)
    axis0 = axis[: -n + 1]
    toe = axis0 + (base - intercept) / np.maximum(0.5, slope)
    gap = toe - edge[:, None]
    valid = (
        (hits >= 5)
        & (abs(base) < 0.40)
        & (intercept - base >= -0.14)
        & (intercept - base <= 0.45)
        & (total >= 5)
        & (slope >= 1.05)
        & (slope < 4.8)
        & (rms < 0.13)
        & (gap > 0)
        & (gap < 3.5)
    )
    # Prefer a well-supported fit close to the toe. Reject isolated peaks
    # without at least one metre of persistent uphill ground.
    rows = np.arange(len(edge))
    score = slope - 4 * rms - 0.1 * gap
    k = np.where(valid, score, -np.inf).argmax(1)
    sel = (rows, k)
    foot = toe[sel]
    rise = slope[sel]
    floor = base[sel]
    depth = axis[None, :] - foot[:, None]
    fit = abs(z - floor[:, None] - depth * rise[:, None])
    # A missing observation can be tolerated. Do not extend a wall beyond a
    # crest or into an occluded area. Height is a supported lower estimate.
    fail = (count == 0) | (fit > 0.27)
    last = (fail[:, 1:] & fail[:, :-1]) & (depth[:, 1:] > 0.6)
    crest = np.min(np.where(last, axis[None, 1:], np.inf), axis=1)
    match = (~fail) & (depth >= 0.0) & (axis < crest[:, None]) & (depth <= 3.5)
    height = np.max(np.where(match, z - floor[:, None], 0), axis=1)
    ok = valid.any(1) & (height >= 1.05)
    return np.where(ok, foot, np.nan), floor, height, rise, rms[sel]


def _rails(r, side, j, offset, dz, classes, intensity):
    """Re-use margin evidence for raised returns, retaining elevation and support."""
    line = r["line"][:, side] - 0.45
    bins = np.arange(0, np.max(line) + 3.2, margins.BIN)
    near = offset < bins[-1]
    _, _, position, _ = margins._side(
        r["arc"],
        line,
        j[near],
        offset[near],
        dz[near],
        classes[near],
        intensity[near],
        bins,
    )
    # Use only the measured rail path for estimating height.
    close = abs(offset - position[j]) <= 0.24
    low = close & (classes == 2) & (abs(dz) < 0.30)
    high = close & (classes != 2) & (dz >= 0.40) & (dz <= 1.2)

    def mean(mask):
        def running(v=None):
            grid = np.bincount(j[mask], v, minlength=len(line))
            return margins._along(grid[:, None], r["arc"], 1.75)[:, 0]

        return running(dz[mask]) / np.maximum(1, running()), running()

    base, ng = mean(low)
    raised, nh = mean(high)
    height = raised - base
    ok = (ng >= 4) & (nh >= 2) & (height >= 0.35)
    return np.where(ok, position, np.nan), base, height


def _runs(arc, distance, max_gap=2.6):
    """Group nearby echoes without extrapolating through a large break or offset."""
    valid = np.flatnonzero(np.isfinite(distance))
    gap = np.diff(arc[valid])
    jump = abs(np.diff(distance[valid])) > 0.20 + 0.23 * gap
    for ids in np.split(valid, np.flatnonzero((gap > max_gap) | jump) + 1):
        if len(ids) >= 4 and arc[ids[-1]] - arc[ids[0]] >= 4:
            yield ids


def _sparse_rail(r, side, j, offset, dz, classes):
    """Find individual thin-barrier echoes with local ground, even between scans."""
    arc = r["arc"]
    paint = r["line"][:, side]
    low = (classes == 2) & (abs(dz) <= 0.30)
    above = (classes != 2) & (dz >= 0.48) & (dz <= 0.95)
    high = (classes != 2) & (dz > 0.95) & (dz < 2.5)
    hits = above & (offset > paint[j] - 0.10) & (offset < paint[j] + 1.8)
    dist = np.full(len(arc), np.nan)
    base = np.zeros_like(dist)
    height = np.zeros_like(dist)
    if not hits.any():
        return dist, base, height

    # Count only raw strikes here. Rolling windows can test the local
    # background, but must never generate a station without a return.
    bins = int(np.ceil(RADIUS / margins.BIN))
    col = (offset / margins.BIN).astype(int)
    cell = j * bins + col
    index = j[hits], col[hits]

    def local(mask, radius, weights=None):
        count = np.bincount(cell[mask], weights, minlength=len(arc) * bins)
        cross = margins._across(count.reshape(-1, bins), -radius, radius + 1)
        return margins._along(cross, arc, 1.75)[index]

    ground = local(low, 2)
    floor = local(low, 2, dz[low]) / np.maximum(ground, 1)
    rise = dz[hits] - floor
    close = local(above, 2)
    valid = (
        (ground >= 4)
        & (abs(floor) < 0.28)
        & (rise >= 0.40)
        & (rise <= 0.95)
        & (close >= 0.60 * local(above, 5))
        & (local(high, 1) <= close * 0.50)
    )
    # Choose the nearest qualifying band on this scan. A single hit is
    # not yet a rail.
    row, off = j[hits], offset[hits]
    order = np.lexsort((-close, col[hits], row))
    keep = order[valid[order]]
    rows, first = np.unique(row[keep], return_index=True)
    k = keep[first]
    dist[rows], base[rows], height[rows] = off[k], floor[k], rise[k]
    return dist, base, height


def _median(s, x, radius=1.1):
    """Suppress isolated scatter in detected structure dimensions only."""
    start = np.searchsorted(s, s - radius)
    end = np.searchsorted(s, s + radius, side="right")
    return np.array([np.median(x[a:b]) for a, b in zip(start, end)])


def _feature(
    r, frame, normal, side, ids, offset, ground, height, wall=None, anchors=None
):
    """Convert one trace into a forward geographic polyline at its base."""
    sign = (-1, 1)[side]
    label = ("right", "left")[side]
    kind = "guardrail" if wall is None else "retaining_wall"
    s = r["arc"][ids]
    spacing = np.diff(s).max()
    rows = np.arange(ids[0], ids[-1] + 1)
    dist = _median(s, offset[ids], 0.7)
    base = _median(s, ground[ids], 0.7)
    heights = _median(s, height[ids], 1.6)
    inferred = anchors is not None
    support = len(ids)
    if inferred:
        # Do not filter through an existing trace's endpoints. These have
        # already been estimated independently by the stronger detector.
        for i in [0, -1]:
            k = ids[i]
            if k in anchors:
                dist[i], base[i], heights[i] = offset[k], ground[k], height[k]
        echo_stations = [round(float(r["arc"][i]), 4) for i in ids if i not in anchors]
        support = len(echo_stations)
        # Follow the road frame, including its grade and curvature, through
        # each short interpolation. Preserve actual support separately.
        stations = r["arc"][rows]
        dist = np.interp(stations, s, dist)
        base = r["z"][rows] + np.interp(stations, s, base - r["z"][ids])
        heights = np.interp(stations, s, heights)
        ids, s = rows, stations
    pos = r["xy"][ids] + normal[ids] * (sign * dist[:, None])
    xy = np.array(survey.INV.transform(*pos.T, errcheck=True)).T.round(8)
    path = sh.LineString(np.column_stack((xy, base.round(3))))
    coverage = support / len(rows)
    margin = np.interp(r["arc"][rows], s, dist) - r["edges"][rows, side]
    conflicts = []
    if margin.min() < 0.25:
        conflicts.append("pavement_clearance")
    if not inferred and coverage < 0.60:
        conflicts.append("sparse_trace")
    if not path.is_simple:
        conflicts.append("self_intersection")
    details = {}
    if wall is not None:
        slope, rms = wall
        rise = np.median(slope[ids])
        spread = np.ptp(np.percentile(slope[ids], [25, 75]))
        error = np.median(rms[ids])
        if rise < 1.8:
            conflicts.append("possible_graded_bank")
        if spread > 0.48 or error > 0.085:
            conflicts.append("irregular_face")
        details.update(
            batter=round(float(1 / rise), 3),
            slope_iqr=round(float(spread), 3),
            plane_rms_m=round(float(error), 3),
            height_basis="Extent of supported planar rise, crest uncertain",
        )
        method = "steep_ground_profile"
        score = (
            0.22
            + 0.26 * coverage
            + 0.24 * np.clip(rise - 1.1, 0, 1)
            + 0.1 * np.clip(1 - error / 0.1, 0, 1)
        )
    else:
        method = "raised_return_trace"
        details.update(
            height_basis="Mean raised return above local ground, post top uncertain",
            outward=(sign * normal[ids]).round(8).tolist(),
            margin_m=(dist - r["edges"][ids, side]).round(4).tolist(),
        )
        # Keep the geographic conflict and line intact. The visual adapter
        # can separately check contiguous pieces, including the swept strips.
        if conflicts == ["pavement_clearance"]:
            details["partial_preview"] = True
        score = 0.23 + 0.33 * coverage + 0.20 * np.clip((s[-1] - s[0]) / 20, 0, 1)
        if inferred:
            method = "raised_return_continuation"
            score = 0.20 + 0.15 * coverage + 0.05 * len(anchors)
            details.update(
                inferred=True,
                anchor_ids=list(anchors.values()),
                echo_rows=support,
                echo_stations_m=echo_stations,
                height_basis="Sparse elevated echoes over nearby ground, inferred span",
            )
    # An opaque id combines the ordered survey, side, type and onset.
    # A changed survey or shifted start leaves an explicit unmatched override.
    prefix = f"lp/roadside/{frame}/{kind}/{label}/"
    uid = prefix + ("inferred/" if inferred else "") + str(round(1000 * s[0]))
    dx, dy = pos[1] - pos[0]
    length = np.linalg.norm(np.diff(pos, axis=0), axis=1).sum()
    return scenery.candidate(
        uid,
        kind,
        path,
        scenery.LIDAR,
        round(float(score), 3),
        scenery.LIDAR_CREDIT,
        source_year=2019,
        method=method,
        asset="roadside/" + kind,
        frame=frame,
        side=label,
        start_m=round(float(s[0]), 4),
        end_m=round(float(s[-1]), 4),
        stations_m=s.round(4).tolist(),
        ground_z_m=round(float(base[0]), 3),
        heights_m=heights.round(3).tolist(),
        height_m=round(float(np.median(heights)), 3),
        heading_deg=round(float(np.degrees(np.arctan2(dx, dy)) % 360), 2) % 360,
        width_m=round(float(length), 3),
        depth_m=0.16 if wall is None else 0.25,
        depth_basis="Procedural thickness",
        vertical_reference="Original LP Z (m)",
        minimum_margin_m=round(float(margin.min()), 3),
        support_fraction=round(float(coverage), 3),
        unsupported_rows=int(len(rows) - support),
        max_spacing_m=round(float(spacing), 3),
        flagged_width_rows=int(r["flags"][rows].astype(bool).sum())
        if "flags" in r
        else None,
        preview=not conflicts,
        conflicts=conflicts,
        **details,
    )


def _continuations(r, frame, normal, side, measured, sparse, cross):
    """Trace remaining sparse echoes only, never filling a measured interval twice."""
    arc = r["arc"]
    dist, base, height = sparse
    floor = r["z"] + cross(dist) + base
    ends = {}
    for ids, feature, offsets in measured:
        dist[ids[0] : ids[-1] + 1] = np.nan
        for i in [0, -1]:
            k = ids[i]
            ends[k] = feature["id"]
            # Same footprint and local median as the measured trace, with
            # its already published elevation and height at the shared node.
            near = ids[abs(arc[ids] - arc[k]) <= 0.7]
            dist[k] = np.median(offsets[near])
            floor[k] = feature["geometry"]["coordinates"][i][2]
            height[k] = feature["properties"]["heights_m"][i]

    possible = np.flatnonzero(np.isfinite(dist))
    gap = np.diff(arc[possible])
    jump = abs(np.diff(dist[possible])) > np.minimum(0.65, 0.18 + 0.13 * gap)
    # Break between endpoints of the same measured interval. A trace can
    # be anchored at either end, both ends or neither.
    interior = np.array(
        [i in ends and ends[i] == ends.get(j) for i, j in pairwise(possible)],
        dtype=bool,
    )
    cuts = (gap > 5.1) | jump | interior
    for ids in np.split(possible, np.flatnonzero(cuts) + 1):
        anchors = {i: ends[i] for i in ids if i in ends}
        count = len(anchors)
        n = len(ids) - count
        if n < (6, 3, 2)[count] or arc[ids[-1]] - arc[ids[0]] < (8, 4, 2.6)[count]:
            continue
        if np.std(height[ids]) > 0.12:
            continue
        yield _feature(
            r, frame, normal, side, ids, dist, floor, height, anchors=anchors
        )


def _detect_projected(r, j, y, dz, classes, intensity):
    """Resolve each side independently. No assumption of which side faces the valley."""
    arc = r["arc"]
    normal = road.frame(r["xy"])[1]
    frame = width.frame_id(r)
    result = []
    for side, sign in enumerate((-1, 1)):
        keep = y * sign > 0
        row, off, height, cls, power = (
            v[keep] for v in (j, abs(y), dz, classes, intensity)
        )
        if not len(row):
            continue
        # Use the actual pavement edge elevation, without extrapolating crown
        # into a bank. Beam detection retains the exact margin detector frame.
        edge = r["edges"][:, side]

        def cross(d, sign=sign):
            return sign * r["bank"] * d + r["crown"] * d**2

        relative = (
            height
            + sign * r["bank"][row] * off
            + r["crown"][row] * off**2
            - cross(edge)[row]
        )
        axis, count, profile = _profiles(arc, row, off, relative, cls == 2)
        toe, base, h, slope, rms = _faces(axis, count, profile, edge)
        floor = r["z"] + cross(edge) + base
        # Separate a flatter approach from an adjacent steep face.
        support = np.flatnonzero(np.isfinite(toe))
        regular = np.zeros(len(arc), bool)
        regular[support] = _median(arc[support], slope[support]) >= 1.8
        for steep in (True, False):
            trace = np.where(regular == steep, toe, np.nan)
            for ids in _runs(arc, trace):
                result.append(
                    _feature(r, frame, normal, side, ids, trace, floor, h, (slope, rms))
                )
        rail, base, h = _rails(r, side, row, off, height, cls, power)
        floor = r["z"] + cross(rail) + base
        measured = []
        for ids in _runs(arc, rail):
            feature = _feature(r, frame, normal, side, ids, rail, floor, h)
            result.append(feature)
            measured.append((ids, feature, rail))
        sparse = _sparse_rail(r, side, row, off, height, cls)
        result.extend(_continuations(r, frame, normal, side, measured, sparse, cross))
    return sorted(result, key=lambda f: f["id"])


def detect(r, points, classes, intensity):
    """Detect candidates from a fitted cross-section and the original survey crop."""
    arc = r["arc"]
    if len(arc) < 3 or not np.isfinite(arc).all() or not np.all(np.diff(arc) > 0):
        raise ValueError("Expected increasing survey stations")
    for key in ("edges", "line"):
        a = r[key]
        if a.shape != (len(arc), 2) or not np.isfinite(a).all() or np.any(a <= 0):
            raise ValueError("Expected positive right and left distances")
    for key in ("xy", "bank", "crown", "z"):
        if len(r[key]) != len(arc) or not np.isfinite(r[key]).all():
            raise ValueError("Expected finite profile values at every station")
    if len(points) != len(classes) or len(points) != len(intensity):
        raise ValueError("Each return needs class and intensity")
    take, j, y, dz = margins._project(r, points, RADIUS)
    return _detect_projected(r, j, y, dz, classes[take], intensity[take])


def generate(folder):
    """Write raw observations. The shared scenery resolver applies route overrides."""
    rfile = folder / "road.npz"
    cloud = folder / "cloud.npz"
    features = []
    if rfile.is_file() and cloud.is_file():
        with np.load(rfile) as samples, np.load(cloud) as survey_data:
            if "edges" in samples.files and "line" in samples.files:
                r = {
                    k: samples[k]
                    for k in (
                        "arc",
                        "xy",
                        "z",
                        "bank",
                        "crown",
                        "line",
                        "edges",
                        "flags",
                    )
                }
                features = detect(
                    r, survey_data["p"], survey_data["cls"], survey_data["intensity"]
                )
    collection = {"type": "FeatureCollection", "features": features}
    survey.write_json(folder / "roadside.geojson", collection)
    return collection
