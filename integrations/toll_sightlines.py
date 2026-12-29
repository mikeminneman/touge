"""Test the added toll geometry against sampled Build 43 viewing segments."""

import json

import numpy as np

from integrations import civil_signs, route_signs, toll_survey
from scripts.skyline_timing import _ride
from touge import width
from touge.acr import _require
from touge.project import sha

RIDE_PIN = "2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51"
MESH_PIN = "536ec2314d36ce1d5641239aca09a2abf26b0fdf0a6f94695b465f4f68238e0c"
ROAD_PIN = "a9ea7158b9b7f76da808636f5d50a32c561fb68e5a55e68c2c9d8a6efee00593"
LOOK = (10, 20, 30)
OFFSETS = (-0.65, 0, 0.65)
POSITIONS = np.arange(-35, 35.1, 0.5)


def registered_path(name):
    """Validate viewer samples against the survey mesh, then retain the full curve."""
    _require(name in toll_survey.SITES, "Unknown toll site")
    archive = route_signs.ARCHIVE / "index.json"
    ride = route_signs.SITE / "ride/index.json"
    mesh = route_signs.SURVEY / "mesh.npz"
    road = route_signs.SURVEY / "road.npz"
    _require(
        sha(archive) == civil_signs.ARCHIVE_PIN
        and sha(ride) == RIDE_PIN
        and sha(mesh) == MESH_PIN
        and sha(road) == ROAD_PIN,
        "Unregistered B43 inputs",
    )
    index = json.loads(archive.read_bytes())
    viewer = json.loads(ride.read_bytes())
    with np.load(mesh) as m, np.load(road) as r:
        station, origin, line = m["station"], m["origin"], m["centerline"]
        guide = np.interp(station, r["arc"], r["s"])
        _ride(viewer, index, width.frame_id(r), origin, guide, station, line)
        anchor = toll_survey.SITES[name][0]
        use = abs(guide - anchor) < 75
        _require(
            index["archive"] == 43
            and index["axes"] == "ENU"
            and index["frame"] == route_signs.FRAME
            and np.min(m["widths"][use]) > 2 * max(OFFSETS),
            "Frame or lane width mismatch",
        )
        return line[use] + origin, guide[use], m["bank"][use], m["crown"][use]


def sample_path(anchor, path):
    line, guide, bank, crown = path
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line[:, :2], axis=0), axis=1))]
    s -= np.interp(anchor, guide, s)
    _require(
        np.all(np.diff(guide) > 0)
        and np.all(np.diff(s) > 0)
        and s[0] < -65
        and s[-1] > 65,
        "Incomplete view path",
    )
    tangent = np.gradient(line[:, :2], s, axis=0)
    left = tangent[:, ::-1] * [-1, 1]
    left /= np.linalg.norm(left, axis=1)[:, None]

    def sample(dist, height, offset=0):
        p = np.column_stack([np.interp(dist, s, col) for col in line.T])
        p[:, 2] += height
        if offset:
            p[:, :2] += offset * np.column_stack(
                [np.interp(dist, s, col) for col in left.T]
            )
            p[:, 2] += offset * np.interp(dist, s, bank) + offset**2 * np.interp(
                dist, s, crown
            )
        return p

    return sample, np.interp(POSITIONS, s, guide)


def _overlap(b0, b1):
    """Coplanar case. Clip t in [0,1] to the three barycentric half-planes."""
    lo, hi = 0.0, 1.0
    for start, end in zip(b0, b1, strict=True):
        start, end = start + 1e-9, end + 1e-9
        if max(start, end) < 0:
            return np.inf
        if start < 0:
            lo = max(lo, start / (start - end))
        if end < 0:
            hi = min(hi, start / (start - end))
    return lo if lo <= hi + 1e-9 else np.inf


class Segments:
    """Two-sided finite segment intersections, including shared edges."""

    def __init__(self, triangles):
        self.tri = tri = np.asarray(triangles, dtype=np.float64)
        _require(
            tri.ndim == 3
            and tri.shape[1:] == (3, 3)
            and len(tri)
            and np.isfinite(tri).all(),
            "Expected finite ENZ triangles",
        )
        self.lo = (tri.min(axis=1) - 1e-8).T.copy()
        self.hi = (tri.max(axis=1) + 1e-8).T.copy()
        a, b, c = tri.transpose(1, 0, 2)
        normal = np.cross(b - a, c - a)
        norm = np.linalg.norm(normal, axis=1)[:, None]
        _require(np.all(norm > 1e-12), "Degenerate sightline triangle")
        self.normal = normal / norm
        self.du = np.cross(c - a, self.normal) / norm
        self.dv = np.cross(self.normal, b - a) / norm

    def first(self, start, end):
        lower = np.minimum(start, end)
        upper = np.maximum(start, end)
        mask = (self.lo[2] <= upper[2]) & (self.hi[2] >= lower[2])
        for axis in (0, 1):
            mask &= (self.lo[axis] <= upper[axis]) & (self.hi[axis] >= lower[axis])
        ids = np.flatnonzero(mask)
        if not len(ids):
            return None
        a = self.tri[ids, 0]

        def project(point):
            delta = point - a
            h = (delta * self.normal[ids]).sum(axis=1)
            u = (delta * self.du[ids]).sum(axis=1)
            v = (delta * self.dv[ids]).sum(axis=1)
            return h, np.column_stack([u, v, 1 - u - v])

        h0, b0 = project(start)
        h1, b1 = project(end)
        parallel = abs(h0 - h1) < 1e-10
        t = np.divide(h0, h0 - h1, out=np.zeros_like(h0), where=~parallel)
        inside = np.all(b0 + (b1 - b0) * t[:, None] >= -1e-9, axis=1)
        t[parallel | ~inside | (t < 0) | (t > 1)] = np.inf
        for i in np.flatnonzero(parallel & (abs(h0) < 1e-10)):
            t[i] = _overlap(b0[i], b1[i])
        j = np.argmin(t)
        if np.isfinite(t[j]):
            return int(ids[j]), float(t[j] * np.linalg.norm(end - start))
        return None


def audit(name, triangles):
    """Sample the single through lane in both directions against new faces only."""
    path = registered_path(name)
    sample, guides = sample_path(toll_survey.SITES[name][0], path)
    faces = Segments(triangles)
    _require(
        np.min(np.linalg.norm(faces.tri[:, 0] - sample([0], 0), axis=1)) < 20,
        "Wrong site or ENZ origin",
    )
    directions = {}
    examples = []
    for label, sign, height in (("forward", 1, 1.4), ("reverse", -1, 1.5)):
        driver = sample(POSITIONS, height)
        counts = {
            "driver_rays": 0,
            "driver_blocked": 0,
            "replay_rays": 0,
            "replay_blocked": 0,
        }

        def check(role, starts, ends, look, offset, counts=counts, label=label):
            counts[role + "_rays"] += len(starts)
            for g, begin, end in zip(guides, starts, ends, strict=True):
                hit = faces.first(begin, end)
                if hit is not None:
                    counts[role + "_blocked"] += 1
                    if counts[role + "_blocked"] <= 3:
                        examples.append(
                            {
                                "direction": label,
                                "role": role,
                                "driver_guide_m": round(float(g), 3),
                                "look_m": look,
                                "target_left_m": offset,
                                "face": hit[0],
                                "distance_from_camera_m": round(hit[1], 4),
                            }
                        )

        for look in LOOK:
            for offset in OFFSETS:
                check(
                    "driver",
                    driver,
                    sample(POSITIONS + sign * look, 0.03, offset),
                    look,
                    offset,
                )
        check("replay", sample(POSITIONS - sign * 7, 2.45), driver, 7, 0)
        directions[label] = counts
    totals = {
        key: sum(counts[key] for counts in directions.values())
        for key in directions["forward"]
    }
    return {
        "clear": totals["driver_blocked"] == totals["replay_blocked"] == 0,
        **totals,
        "directions": directions,
        "examples": examples,
        "ride_sha256": RIDE_PIN,
    }
