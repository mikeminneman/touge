"""Quantify guardrail coverage along one verge, independent of camera visibility."""

import math

import numpy as np


def alignment(stage, mesh):
    """Map metres down the forward IR midpoint onto the original survey stripe."""
    if stage["id"].endswith("Reverse"):
        raise ValueError("Use the forward pilot for drive review")
    xy = mesh["centerline"][:, :2]
    midpoint = np.r_[0, np.linalg.norm(np.diff(xy, axis=0), axis=1).cumsum()]
    station = mesh["station"]
    if (
        len(station) != len(midpoint)
        or not np.all(np.diff(station) > 0)
        or not np.all(np.diff(midpoint) > 0)
        or not math.isclose(midpoint[-1], stage["total_distance_m"], abs_tol=0.001)
    ):
        raise ValueError("Survey and stage midpoint do not match")
    start, end = (stage["timing"][idx]["distance"] for idx in (0, -1))
    if not 0 <= start < end <= midpoint[-1]:
        raise ValueError("Invalid timing window")
    return midpoint - start, station, end - start


def _merge(spans):
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def coverage(rows, axis, side="right"):
    """Clip rendered segments to the timed interval, merge overlaps, include end gaps."""
    time, survey, length = axis
    spans = []
    unregistered = []
    for row in rows:
        if (
            row["category"] != "guardrail"
            or row["status"] != "placed"
            or row["side"] != side
        ):
            continue
        # Drive 03 had a single, untrimmed line per decision.
        for part in row.get("segments", [row]):
            a, b = part.get("start_m"), part.get("end_m")
            if a is None or b is None:
                unregistered.append(row["id"])
                continue
            if not math.isfinite(a) or not math.isfinite(b) or b <= a:
                raise ValueError("Invalid guardrail station ordering")
            start, end = np.clip(np.interp([a, b], survey, time), 0, length)
            if end <= start:
                continue
            spans.append(
                {
                    "from": round(float(start), 3),
                    "to": round(float(end), 3),
                    "id": row["id"],
                    "offset": part.get("offset_max_m", 0),
                    "method": row.get("method", "raised_return_trace"),
                }
            )
    spans.sort(key=lambda x: x["from"])
    union = _merge((s["from"], s["to"]) for s in spans)
    cursor = 0.0
    gaps = []
    for a, b in [*union, (length, length)]:
        if a > cursor + 0.001:
            gaps.append([round(cursor, 3), round(a, 3)])
        cursor = b
    total = sum(b - a for a, b in union)
    return {
        "length": round(length, 3),
        "covered": round(total, 2),
        "percent": round(100 * total / length, 1),
        "longest": round(max((b - a for a, b in gaps), default=0), 2),
        "gaps": gaps,
        "spans": spans,
        "unregistered": sorted(set(unregistered)),
        "side": side,
    }
