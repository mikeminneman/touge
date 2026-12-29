"""Replay selected isolated airborne returns as provisional geographic features.

Only explicitly reviewed runs on the connected road are eligible. The windows
locate evidence, never endpoints. An absent or changed observation must not
silently grow, bridge, or migrate a line. Coordinates are EPSG:6676 metres.
"""

import argparse
import json
import tomllib
from collections import defaultdict
from itertools import pairwise
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.geometry import shape

from . import rail_evidence as audit
from . import road, scenery, survey


def _window_bounds(ids, lo, hi):
    if (
        not isinstance(ids, list)
        or not ids
        or any(type(i) is not int or i < 0 for i in ids)
        or any(j != i + 1 for i, j in pairwise(ids))
    ):
        raise ValueError("Expected consecutive rail window indices")
    start, end = lo + 6 * ids[0], lo + 6 * ids[-1] + 12
    if end > hi + 1e-6:
        raise ValueError("Reviewed rail limits outside section")
    return start, end


def _bounds(item, source):
    keys = {
        "source_project",
        "source_frame",
        "side",
        "windows",
        "limits_m",
        "upper_hits",
        "photo_review",
    }
    if set(item) != keys or item["side"] not in ("right", "left"):
        raise ValueError("Expected reviewed rail fields and side")
    if not source or item["source_frame"] != source[1]:
        raise ValueError("Recheck rail review against source frame")
    if not isinstance(item["photo_review"], str) or not item["photo_review"].strip():
        raise ValueError("Record the imagery review before selecting a rail")
    start, end = _window_bounds(item["windows"], *source[2:])
    a, b = item["limits_m"]
    if (
        not start <= a < b <= end
        or b - a < 4
        or type(item["upper_hits"]) is not int
        or item["upper_hits"] < 4
    ):
        raise ValueError("Invalid reviewed rail limits or return count")
    return start, end


def _upper(p, ids, start, end):
    """Booleans count each source return only once across overlapping windows."""
    s, y, h, cls, _ = p.T
    near = np.zeros(len(p), bool)
    windows = list(audit.scan(p, start, end))
    if len(windows) != len(ids) or any(
        w["evidence"] != "isolated_band" for w in windows
    ):
        raise ValueError("Reviewed rail window lacks isolated beam support")
    for w in windows:
        ds = s - w["start_m"]
        d = y - w["offset_m"] - w["slope"] * (ds - 6)
        near |= (ds >= 0) & (ds < 12) & (abs(d) <= 0.18)
    return near & (cls != 2) & (h >= 0.4) & (h < 1.1)


def _support(p, item, start, end):
    s, y, h, cls, _ = p.T
    a, b = item["limits_m"]
    use = _upper(p, item["windows"], start, end) & (s >= a) & (s <= b)
    echo = s[use]
    if (
        len(echo) != item["upper_hits"]
        or echo[0] - a > 0.02
        or b - echo[-1] > 0.02
        or np.diff(echo).max() > 1
    ):
        raise ValueError("Recheck changed rail returns, endpoints or internal gaps")
    stations = np.linspace(echo[0], echo[-1], 1 + int(np.ceil(np.ptp(echo) / 0.8)))
    offsets, bases, heights = [], [], []
    for station in stations:
        zone = abs(s - station) <= 0.65
        beam = zone & use
        offset = np.median(y[beam])
        dy = y - offset
        ground = zone & (cls == 2)
        floor = h[ground & (abs(dy) <= 0.2)]
        rear = h[ground & (dy >= 0.2) & (dy <= 0.6)]
        if min(len(floor), len(rear)) < 2:
            raise ValueError("Missing local ground for reviewed rail")
        base = np.median(floor)
        top = np.median(h[beam])
        if (
            abs(base) > 0.3
            or not 0.4 <= top - base <= 1
            or np.median(rear) > top - 0.35
        ):
            raise ValueError("Reviewed beam is no longer isolated above ground")
        offsets.append(offset)
        bases.append(base)
        heights.append(top - base)
    a, b = np.round(stations[[0, -1]], 4)
    local = audit._window(p, a, b)
    check = audit.evidence(local, np.interp(local[:, 0], stations, offsets), a, b)
    if check["evidence"] != "isolated_band":
        raise ValueError("Recheck reviewed rail against fitted footprint")
    return stations, np.array(offsets), np.array(bases), np.array(heights), echo, check


def _feature(fit, item, support):
    s, offset, base, heights, echo, check = support
    side = item["side"]
    col = int(side == "left")
    sign = 2 * col - 1
    arc = fit["arc"]

    def at(values):
        return np.interp(s, arc, values)

    normal = sign * np.column_stack([at(v) for v in fit["normal"].T])
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    xy = np.column_stack([at(v) for v in fit["xy"].T]) + normal * offset[:, None]
    edge = fit["edges"][:, col]
    margin = offset - at(edge)
    # Restore the local tangent used in rail_evidence._project beyond the edge.
    z = (
        base
        + at(fit["z"])
        + sign * at(fit["bank"]) * offset
        + at(fit["crown"]) * (offset**2 - margin**2)
    )
    a, b = s[[0, -1]]
    rows = (arc >= a) & (arc <= b)
    clearance = np.interp(arc[rows], s, offset) - edge[rows]
    minimum = min(margin.min(), clearance.min())
    if minimum < 0.25 or not sh.LineString(xy).is_simple or not np.isfinite(z).all():
        raise ValueError("Unsafe reviewed rail geometry or pavement clearance")
    frame = fit["frame"]
    uid = f"lp/roadside/{frame}/guardrail/{side}/reviewed/{round(1000 * a)}"
    ll = np.column_stack(survey.INV.transform(*xy.T, errcheck=True)).round(8)
    dx, dy = xy[1] - xy[0]
    return scenery.candidate(
        uid,
        "guardrail",
        sh.LineString(np.c_[ll, z.round(3)]),
        scenery.LIDAR,
        0.25,
        scenery.LIDAR_CREDIT,
        source_year=2019,
        frame=frame,
        method="reviewed_elevated_band",
        provisional=True,
        side=side,
        source_project=item["source_project"],
        source_frame=item["source_frame"],
        review_windows=item["windows"],
        photo_review=item["photo_review"],
        review_warnings=["unconfirmed_structure", "approximate_height", "photo_offset"],
        preview=True,
        conflicts=check["issues"],
        beam_evidence=check,
        start_m=round(float(a), 4),
        end_m=round(float(b), 4),
        stations_m=s.round(4).tolist(),
        echo_rows=len(echo),
        echo_stations_m=np.unique(echo.round(4)).tolist(),
        max_spacing_m=round(float(np.diff(echo).max()), 4),
        flagged_width_rows=int(np.count_nonzero(fit["flags"][rows])),
        margin_m=margin.round(4).tolist(),
        minimum_margin_m=round(float(minimum), 3),
        outward=normal.round(8).tolist(),
        height_m=round(float(np.median(heights)), 3),
        heights_m=heights.round(3).tolist(),
        ground_z_m=round(float(z[0]), 3),
        heading_deg=round(float(np.degrees(np.arctan2(dx, dy)) % 360), 2) % 360,
        width_m=round(float(sh.LineString(xy).length), 3),
        depth_m=0.16,
        height_basis="Local elevated returns above class 2 ground, post top uncertain",
        depth_basis="Procedural thickness",
        vertical_reference="Original LP Z (m)",
    )


def _fit(folder, target):
    with np.load(folder / "road.npz") as saved:
        fit = {**target, **{k: saved[k] for k in ("z", "bank", "crown", "flags")}}
    fit["grade"] = np.gradient(fit["z"], fit["arc"])
    fit["tangent"] = road.frame(fit["xy"])[0]
    return fit


def _side(points, side, a, b):
    sign = 1 if side == "left" else -1
    p = audit._window(points, a, b)
    p = p[p[:, 1] * sign > 0]
    p[:, 1] *= sign
    return p


def detect(path, folder, target, sources, existing):
    """Read only the approved source projects and fail before database replacement."""
    spec = tomllib.loads(path.read_text(encoding="utf8"))
    if (
        set(spec) != {"frame", "beam"}
        or spec["frame"] != target["frame"]
        or not spec["beam"]
    ):
        raise ValueError("Expected reviewed rails on the current route frame")
    groups = defaultdict(list)
    for item in spec["beam"]:
        name = item.get("source_project")
        start, end = _bounds(item, sources.get(name))
        groups[name].append((item, start, end))
    fit = _fit(folder, target)
    reserved = [
        scenery._project(shape(f["geometry"]))
        for f in existing
        if f["properties"]["category"]
        in ("guardrail", "retaining_wall", "drainage_channel")
    ]
    found = []
    for name, group in groups.items():
        src, _, lo, hi = sources[name]
        start = max(lo, min(a for _, a, _ in group) - 1)
        end = min(hi, max(b for _, _, b in group) + 1)
        points = audit._project(fit, src / "cloud.npz", start, end)
        for item, a, b in group:
            p = _side(points, item["side"], a, b)
            f = _feature(fit, item, _support(p, item, a, b))
            geom = scenery._project(shape(f["geometry"]))
            if any(geom.distance(other) < 0.3 for other in reserved):
                raise ValueError(
                    "Review rail overlap with existing or withheld scenery"
                )
            found.append(f)
            reserved.append(geom)
    return found


def measure(folder, source, side, windows):
    """Inspect search results before recording new observations. No writes."""
    from .link_scenery import _load

    target, section = _load(folder), _load(source)
    limits = section["s"][[0, -1]]
    if (
        limits[0] < target["s"][0]
        or limits[1] > target["s"][-1]
        or side not in ("left", "right")
    ):
        raise ValueError("Choose a side and section within the connected road")
    lo, hi = np.interp(limits, target["s"], target["arc"])
    a, b = _window_bounds(windows, lo, hi)
    points = audit._project(
        _fit(folder, target), source / "cloud.npz", max(lo, a - 1), min(hi, b + 1)
    )
    p = _side(points, side, a, b)
    s = p[_upper(p, windows, a, b), 0]
    runs = []
    for run in np.split(s, np.flatnonzero(np.diff(s) > 1) + 1):
        runs.append(
            {
                "upper_hits": len(run),
                "limits_m": [
                    np.floor(run[0] * 100) / 100,
                    np.ceil(run[-1] * 100) / 100,
                ],
                "max_spacing_m": round(float(np.diff(run).max()), 4)
                if len(run) > 1
                else None,
            }
        )
    return {
        "frame": target["frame"],
        "source_frame": section["frame"],
        "source_project": source.name,
        "side": side,
        "windows": windows,
        "runs": runs,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Inspect beam support on a linked road, without changing scenery."
    )
    parser.add_argument("folder", type=Path, help="Processed connected road directory")
    parser.add_argument("source", type=Path, help="Processed source section directory")
    parser.add_argument("side", choices=["left", "right"])
    parser.add_argument(
        "windows",
        type=int,
        nargs="+",
        help="Zero-based consecutive 12 m search window indices",
    )
    print(json.dumps(measure(**vars(parser.parse_args())), indent=2))
