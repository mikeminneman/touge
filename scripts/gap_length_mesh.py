"""Offline centre-stripe subdivision. No writes, material additions or physics outputs."""

from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import flank_paint
from touge import paint_ir, road
from touge.acr import _require
from touge.preview import _rotation


def _edges(face):
    return zip(face, face[1:] + face[:1])


def _edge(a, b):
    return (a, b) if a < b else (b, a)


def _boundary(faces):
    hist = Counter(_edge(a, b) for face in faces.tolist() for a, b in _edges(face))
    _require(hist and max(hist.values()) <= 2, "Non-manifold cut")
    return {edge for edge, n in hist.items() if n == 1}


def _triangles(ring, point):
    """Choose the diagonal with maximum minimum up-facing plan area."""
    if len(ring) == 3:
        return [ring]
    _require(len(ring) == 4, "Unexpected clipped polygon")

    def score(r):
        faces = [r[:3], [r[0], r[2], r[3]]]
        a, b, c = np.array([[point(i) for i in tri] for tri in faces], float).transpose(
            1, 0, 2
        )
        return np.cross(b - a, c - a)[:, 1].min(), faces

    return max(score(ring), score(ring[1:] + ring[:1]), key=lambda s: s[0])[1]


def _plane_error_mm(points, parents, children):
    # Z-up metres, indexed by corresponding parent/child triangles.
    a, b, c = points[parents].transpose(1, 0, 2)
    n = np.cross(b - a, c - a)
    _require(np.all(n[:, 2] > 0), "Invalid parent plane")
    d = points[children] - a[:, None, :]
    return float(np.max(abs((d * n[:, None, :]).sum(axis=2) / n[:, [2]])) * 1000)


def _placed(points, placement):
    p = placement
    # Mirror production float32 centimetre rounding before inverting plan Y.
    xy = (points[:, ::2].astype(float) - [p["cx"], p["cz"]]) @ _rotation(
        -p["theta_deg"]
    )
    xy += [p["tx"], p["tz"]]
    xyz = np.column_stack((xy, points[:, 1].astype(float) + p["dy"]))
    return (xyz * 100).astype("<f4").astype(float) * [0.01, -0.01, 0.01]


def _union(plan, faces):
    pieces = sh.polygons(plan[faces].astype(float))
    _require(sh.coverage_is_valid(pieces), "Overlap or unmatched edges")
    return sh.coverage_union_all(pieces)


def _same_footprint(plan, old, new):
    a, b = _union(plan, old), _union(plan, new)
    _require(a.is_valid and b.is_valid and a.equals(b), "Changed display footprint")


def _keys(faces, size):
    _require(size**3 < 2**63, "Face index overflow")
    a, b, c = np.asarray(faces, np.int64).T
    return (a * size + b) * size + c


@dataclass
class Surface:
    """Prepared DR2 x-east, y-elevation, z-south metres plus survey registration."""

    points: np.ndarray
    asphalt: np.ndarray
    white: np.ndarray
    fixed: dict
    original_asphalt: np.ndarray
    original_white: np.ndarray
    prior_gaps: np.ndarray
    shape: tuple
    origin: np.ndarray
    fit: dict
    placement: dict
    windows: list

    def __post_init__(self):
        self.tangent, self.normal = road.frame(self.fit["xy"])
        self.tree = cKDTree(self.fit["xy"])
        self.xy = self.points[:, ::2].astype(float) * [1, -1] + self.origin
        self.station, self.offset = self.project(self.xy)
        self.limits = np.asarray([w["limits_m"] for w in self.windows])
        self.shared = np.c_[self.limits[:, ::2].max(1), self.limits[:, 1::2].min(1)]
        self.old = np.asarray([w["caps_m"] for w in self.windows])
        self.flags = np.asarray([w["flagged_samples"] for w in self.windows])
        rows, cols = self.shape
        self.rows = self.station[: rows * cols].reshape(self.shape)[:, cols // 2]
        # Contiguous centre white and untouched original asphalt only. Exclude
        # every earlier paint transfer and every remeshed accent parent.
        self.centre = np.flatnonzero((abs(self.offset[self.white]) < 0.5).all(1))
        self.mid = self.station[self.white[self.centre]].mean(1)
        idx = np.flatnonzero((abs(self.offset[self.asphalt]) < 0.12).sum(1) >= 2)
        n = len(self.points)
        raw = np.isin(_keys(self.asphalt[idx], n), _keys(self.original_asphalt, n))
        self.allowed = set(idx[raw])
        self.link = defaultdict(list)
        for i in idx:
            for a, b in _edges(self.asphalt[i].tolist()):
                if max(abs(self.offset[a]), abs(self.offset[b])) < 0.12:
                    self.link[_edge(a, b)].append(i)

    def project(self, xy):
        ix = self.tree.query(xy)[1]
        d = xy - self.fit["xy"][ix]
        return self.fit["s"][ix] + (d * self.tangent[ix]).sum(1), (
            d * self.normal[ix]
        ).sum(1)

    def row_snap(self):
        start, end = self.shared.T
        i = np.searchsorted(self.rows, start + 0.005)
        j = np.searchsorted(self.rows, end - 0.005, side="right") - 1
        _require(
            np.all((i > 0) & (i < j) & (j + 1 < len(self.rows))), "Invalid row limits"
        )
        nearest = np.column_stack((self.rows[i], self.rows[j]))
        _require(
            np.allclose(nearest, self.old, rtol=0, atol=0.01)
            and np.array_equal(
                np.array([np.argmin(abs(self.rows - s)) for s in self.old.ravel()]),
                np.c_[i, j].ravel(),
            ),
            "Row snap differs from archive",
        )
        return np.c_[self.rows[i - 1], self.rows[j + 1]]

    def cut(self, j, end, target):
        """Bisect one original stripe end and stitch both incident asphalt edges."""
        sign = 1 - 2 * end
        edge = self.shared[j, end]
        _require(
            sign * (target - edge) > 0 and sign * (self.old[j, end] - target) > 0,
            "Target outside margin",
        )
        k = int(np.argmin(abs(self.fit["s"] - target)))
        vec = self.tangent[k]
        axis = self.fit["xy"][k] + (target - self.fit["s"][k]) * vec
        ids = self.centre[abs(self.mid - edge) < 2.0]
        d = sign * ((self.xy[self.white[ids]] - axis) @ vec)
        take = d.max(1) > 0
        ids, d = ids[take], d[take]
        _require(
            len(ids) and abs(self.offset[self.white[ids]]).max() < 0.115,
            "Unexpected stripe",
        )
        inserted, counts = {}, Counter()
        points, outputs, parents, labels, caps = [], [], [], [], []
        n = len(self.points)

        def point(i):
            return self.points[i] if i < n else points[i - n]

        def add(child, parent, label):
            outputs.append(child)
            parents.append(parent)
            labels.append(label)

        for index, dist in zip(ids, d):
            face = self.white[index].tolist()
            if min(dist) >= 0:
                add(face, face, "exposed")
                continue
            rings = [[], []]
            cuts = []
            for ix, (a, b) in enumerate(_edges(face)):
                first, second = dist[ix], dist[(ix + 1) % 3]
                rings[int(first > 0)].append(a)
                if (first > 0) == (second > 0):
                    continue
                key = _edge(a, b)
                counts[key] += 1
                if key not in inserted:
                    t = first / (first - second)
                    p = (1 - t) * point(a).astype(float) + t * point(b).astype(float)
                    _require(
                        min(np.linalg.norm(p - point(a)), np.linalg.norm(p - point(b)))
                        >= 0.004,
                        "Cut within 4 mm of a vertex",
                    )
                    inserted[key] = n + len(points)
                    points.append(p.astype("<f4"))
                cuts.append(inserted[key])
                for ring in rings:
                    ring.append(inserted[key])
            _require(len(cuts) == 2, "Tangential cut")
            caps.append(cuts)
            for ring, label in zip(rings, ("white", "exposed")):
                for child in _triangles(ring, point):
                    add(child, face, label)

        paving = []
        for key, multiplicity in counts.items():
            _require(multiplicity in (1, 2), "Overlapping cut edge")
            if multiplicity == 2:
                continue
            _require(len(self.link[key]) == 1, "Unpaired tarmac neighbour")
            i = self.link[key][0]
            _require(i in self.allowed, "Protected neighbour")
            _require(i not in paving, "Repeated tarmac parent")
            paving.append(i)
            face = self.asphalt[i].tolist()
            for ix, (a, b) in enumerate(_edges(face)):
                if _edge(a, b) == key:
                    c = face[(ix + 2) % 3]
                    add([a, inserted[key], c], face, "road")
                    add([inserted[key], b, c], face, "road")
                    break

        _require(len(paving) == 2, "Expected two tarmac neighbours")
        original = np.vstack((self.white[ids], self.asphalt[paving]))
        out, labels = np.asarray(outputs), np.asarray(labels)
        _require(
            len(out) - len(original) == 2 * len(points)
            and _boundary(original) == _boundary(out),
            "Local perimeter changed",
        )
        keep, exposed = out[labels == "white"], out[labels == "exposed"]
        _require(
            {_edge(a, b) for a, b in caps} == _boundary(exposed) & _boundary(keep),
            "Incomplete cap",
        )
        indices, inverse = np.unique(
            np.r_[out.ravel(), np.ravel(parents)], return_inverse=True
        )
        sub = np.asarray([point(i) for i in indices])
        children, source = inverse.reshape(2, -1, 3)
        placed = flank_paint.check_placement(sub, children, self.placement)
        _require(
            placed["minimum_placed_area_mm2"] >= 10
            and placed["minimum_up_component"] >= 0.95,
            "Sliver or steep child",
        )
        enu = sub[:, [0, 2, 1]].astype(float) * [1, -1, 1]
        ir = _plane_error_mm(enu, source, children)
        ue = _plane_error_mm(_placed(sub, self.placement), source, children)
        _require(ir <= 0.10 and ue <= 0.20, "Excess parent-plane residual")

        points = np.asarray(points)
        stations, offsets = self.project(
            points[:, ::2].astype(float) * [1, -1] + self.origin
        )
        loc = np.r_[stations, self.station[np.unique(exposed[exposed < n])]]
        _require(
            min(loc) >= self.shared[j, 0] and max(loc) <= self.shared[j, 1],
            "Beyond evidence",
        )
        segments = points[np.asarray(caps) - n, ::2].astype(float)
        length = np.linalg.norm(np.diff(segments, axis=1), axis=2).sum()
        _require(
            0.19 <= length <= 0.21
            and offsets.min() < -0.09
            and offsets.max() > 0.09
            and abs(offsets).max() < 0.11
            and np.ptp(stations) <= 0.03,
            "Inconsistent cap",
        )
        actual = min(loc) if end == 0 else max(loc)
        _require(sign * (self.old[j, end] - actual) >= 0.04, "Insufficient gain")
        return {
            "j": j,
            "end": end,
            "points": points,
            "white_ids": ids,
            "asphalt_ids": paving,
            "asphalt": out[labels != "white"],
            "white": keep,
            "exposed": exposed,
            "margin_m": sign * (actual - edge),
            "spread_m": np.ptp(stations),
            "ir_mm": ir,
            "placed_mm": ue,
        }

    def proposals(self):
        """Retain half a 20 cm evidence sample. Retry inward in 5 mm increments."""
        applied, held = [], []
        for j in range(len(self.windows)):
            for end, sign in enumerate((1, -1)):
                edge = self.shared[j, end]
                slack = sign * (self.old[j, end] - edge)
                why = "Already close"
                for inset in np.arange(0.102, 0.19, 0.005):
                    if inset + 0.04 > slack:
                        break
                    try:
                        row = self.cut(j, end, edge + sign * inset)
                        _require(row["margin_m"] >= 0.1, "Insufficient margin")
                    except ValueError as exc:
                        why = str(exc)
                        if why == "Protected neighbour":
                            break
                        continue
                    applied.append(row)
                    why = None
                    break
                if why:
                    held.append(
                        {"gap": j + 1, "end": end, "margin_m": slack, "reason": why}
                    )
        return applied, held

    def footprint(self, xy, faces, station, offset, j):
        """Independent plan union and line intersection along the surveyed axis."""
        shape = _union(xy, faces)
        _require(
            shape.geom_type == "Polygon" and shape.is_valid and not shape.interiors,
            "Gap is disconnected or has holes",
        )
        lo, hi = self.shared[j]
        s = station[faces]
        a, b = s.min(), s.max()
        _require(
            lo <= a < b <= hi
            and np.max(abs(offset[faces])) <= 0.115
            and 0.18 <= shape.area / (b - a) <= 0.22,
            "Gap escaped the measured stripe",
        )
        fit = self.fit
        take = (fit["s"] >= lo - 3) & (fit["s"] <= hi + 3)
        axis = sh.LineString(fit["xy"][take])
        line = sh.line_merge(sh.intersection(shape, axis))
        _require(
            line.geom_type == "LineString" and not line.is_empty,
            "Fragmented on driving axis",
        )
        ends = sh.points(sh.get_coordinates(line)[[0, -1]])
        arc = fit["arc"][take][0] + np.sort(sh.line_locate_point(axis, ends))
        start, finish = np.interp(arc, fit["arc"], fit["s"])
        _require(lo - 1e-5 <= start < finish <= hi + 1e-5, "Axis outside evidence")
        return [a, b, shape.area, line.length, start, finish]

    def check_holds(self, untouched, intervals):
        """Keep every white face meeting a withheld photo range and confirm axis coverage."""
        faces = self.white[self.centre]
        values = self.station[faces]
        kept = []
        for lo, hi in intervals:
            mask = (values.max(1) >= lo) & (values.min(1) <= hi)
            ids = self.centre[mask]
            s = self.fit["s"]
            sample = np.r_[lo, s[(s > lo) & (s < hi)], hi]
            line = sh.LineString(
                np.stack([np.interp(sample, s, p) for p in self.fit["xy"].T], axis=1)
            )
            _require(
                len(ids) > 0
                and untouched[ids].all()
                and _union(self.xy, self.white[ids]).covers(line),
                "Unregistered white interruption",
            )
            kept.append(len(ids))
        return kept

    def trial(self, focus, holds=()):
        """Check all original faces once, then apply all accepted endpoints in memory."""
        adjacent = self.row_snap()
        applied, held = self.proposals()
        _require(applied, "No safe endpoint cuts")
        v, a, w = self.points, self.asphalt, self.white
        n = len(v)
        added, outputs, kept = [], [], []
        source_a, source_w = [], []
        shifted = defaultdict(list)
        size = 0
        for op in applied:
            # Each cut's new indices initially begin at n.
            def remap(ids, extra=size):
                return np.where(ids >= n, ids + extra, ids)

            outputs.append(remap(op["asphalt"]))
            kept.append(remap(op["white"]))
            shifted[op["j"]].append(remap(op["exposed"]))
            source_a.extend(op["asphalt_ids"])
            source_w.extend(op["white_ids"])
            added.append(op["points"])
            size += len(op["points"])
        _require(
            len(source_a) == len(set(source_a)) == 2 * len(applied)
            and set(source_a) <= self.allowed
            and len(source_w) == len(set(source_w)),
            "Repeated or protected source",
        )
        untouched = np.ones(len(w), bool)
        untouched[source_w] = False
        held_faces = self.check_holds(untouched, holds)
        points = np.vstack([v, *added])
        asphalt = np.vstack([np.delete(a, source_a, axis=0), *outputs])
        white = np.vstack([np.delete(w, source_w, axis=0), *kept])
        _require(
            np.array_equal(points[:n], v)
            and len(points) == n + size
            and np.isin(
                _keys(self.prior_gaps, n + size), _keys(asphalt, n + size)
            ).all()
            and not np.isin(
                _keys(self.prior_gaps, n + size), _keys(white, n + size)
            ).any(),
            "Earlier gaps or original positions changed",
        )
        old = np.vstack([a, w, *self.fixed.values()])
        new = np.vstack([asphalt, white, *self.fixed.values()])
        pairs = paint_ir.verify_edges(old, self.shape)
        revised = paint_ir.verify_edges(new, self.shape)
        _require(
            len(new) == len(old) + 2 * size and revised == pairs + 3 * size,
            "Unpaired splits",
        )
        touched = np.vstack(outputs + kept)
        parents = np.vstack((a[source_a], w[source_w]))
        placed = _placed(points, self.placement)
        _require(
            len(np.unique(placed[:, :2], axis=0)) == len(points),
            "Coincident placed points",
        )
        placement = flank_paint.check_placement(points, touched, self.placement)
        _same_footprint(points[:, ::2], parents, touched)
        _same_footprint(placed[:, :2], parents, touched)

        xy = points[:, ::2].astype(float) * [1, -1] + self.origin
        s, off = self.project(xy)
        before, after = [], []
        for j, window in enumerate(self.windows):
            original = self.original_white[window["faces"]]
            expanded = np.vstack([original, *shifted[j]])
            before.append(self.footprint(xy, original, s, off, j))
            after.append(self.footprint(xy, expanded, s, off, j))
        before, after = np.array(before), np.array(after)
        _require(
            np.array_equal(before[:, :2], self.old)
            and np.all(after[:, 0] <= before[:, 0])
            and np.all(after[:, 1:4] >= before[:, 1:4] - 1e-7),
            "Old support lost or cap mismatch",
        )

        def records(af, wf):
            return len(np.unique(af)) + len(
                np.unique(np.vstack([wf, self.fixed["letters"]]))
            )

        extra = records(asphalt, white) - records(a, w)
        extra_by_gap = np.zeros(len(self.windows), int)
        for op in applied:
            extra_by_gap[op["j"]] += 2 * len(op["points"])
        audit = dict(
            triangles_by_gap=extra_by_gap.tolist(),
            endpoints=len(applied),
            held=held,
            withheld_white_faces=held_faces,
            flags=int(self.flags.sum()),
            paired_before=pairs,
            paired_after=revised,
            open_edges=0,
            unchanged_footprint=True,
            old_faces=len(old),
            new_faces=len(new),
            added_vertices=size,
            asphalt_delta=len(asphalt) - len(a),
            white_delta=len(white) - len(w),
            webgl_bytes=extra * 32 + 2 * size * 12,
            max_plane_mm=max(op["ir_mm"] for op in applied),
            max_placed_mm=max(op["placed_mm"] for op in applied),
            min_margin_m=min(op["margin_m"] for op in applied),
            max_spread_m=max(op["spread_m"] for op in applied),
            max_axis_disagreement_m=abs(after[:, 4:] - after[:, :2]).max(),
            adjacent_rows_m=adjacent[focus].tolist(),
            pitch_m=np.median(abs(adjacent - self.old)),
            **placement,
        )
        # The diagram uses the actual before/after display faces in local guide
        # coordinates. No source triangles or measured point arrays are exported.
        lo, hi = self.shared[focus]

        def crop(faces):
            take = (
                (s[faces].max(1) > lo - 1.3)
                & (s[faces].min(1) < hi + 1.3)
                & (abs(off[faces]).min(1) < 0.16)
            )
            return np.stack([s, off], 1)[faces[take]]

        diagram = [(crop(a), crop(w)), (crop(asphalt), crop(white))]
        return before, after, audit, diagram
