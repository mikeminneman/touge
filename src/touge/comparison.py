"""Compare common pavement cells, keeping each survey in its native vertical frame."""

import numpy as np
from scipy.spatial import cKDTree

from .road import project, robust_fit


def aggregate(points, pitch=0.25, min_hits=5):
    """One representative per occupied cell, irrespective of scanner dwell time."""
    ij = np.floor(points[:, :2] / pitch).astype(np.int32)
    ij -= ij.min(0)
    key = ij[:, 0].astype(np.int64) * (int(ij[:, 1].max()) + 1) + ij[:, 1]
    order = np.argsort(key)
    split = np.r_[0, np.flatnonzero(np.diff(key[order])) + 1, len(key)]
    counts = np.diff(split)
    hits = [
        np.median(points[order[start : start + n]], axis=0)
        for start, n in zip(split, counts)
        if n >= min_hits
    ]
    if not hits:
        raise ValueError("No occupied mobile cells")
    return np.array(hits), counts[counts >= min_hits]


def at_mobile(air, centres, radius=0.60):
    """Interpolate class 2 at the median XY of each mobile cell with a local plane."""
    tree = cKDTree(air[:, :2])
    z = np.full(len(centres), np.nan)
    for i, (cell, near) in enumerate(
        zip(centres, tree.query_ball_point(centres[:, :2], r=radius))
    ):
        if len(near) < 6:
            continue
        p = air[near]
        delta = p[:, :2] - cell[:2]
        if np.any(delta.min(0) > 0) or np.any(delta.max(0) < 0):
            continue
        design = np.c_[np.ones(len(p)), delta]
        if np.linalg.cond(design) > 15:
            continue
        w = np.ones(len(p))
        for _ in range(3):
            b = np.linalg.lstsq(design * w[:, None], p[:, 2] * w, rcond=None)[0]
            w = np.minimum(1, 0.04 / np.maximum(np.abs(p[:, 2] - design @ b), 1e-8))
        z[i] = b[0]
    return z


def compare(air, mobile, xy, stations):
    """Compare local interpolation, the same road estimator and mobile medians."""
    cells, hits = aggregate(mobile)
    plane = at_mobile(air, cells)
    valid = np.isfinite(plane)
    cells, hits, plane = cells[valid], hits[valid], plane[valid]
    if len(plane) < 20:
        raise ValueError("Too little overlap for comparison")
    ai, ad, ay = project(xy, air)
    mi, md, my = project(xy, cells)
    sa, sm = stations[ai] + ad, stations[mi] + md
    dz = cells[:, 2] - plane
    # Compare two independent fits on identical transverse and longitudinal support.
    sections = []
    errors = []
    for s in np.arange(np.ceil(sm.min()), sm.max(), 2):
        ma = (abs(sm - s) < 2.5) & (abs(my) <= 2.5)
        if ma.sum() < 55 or my[ma].min() > -1.4 or my[ma].max() < 1.4:
            continue
        lo, hi = my[ma].min(), my[ma].max()
        la = (abs(sa - s) < 2.5) & (ay >= lo) & (ay <= hi)
        if la.sum() < 30:
            continue
        ba, ea = robust_fit(sa[la] - s, ay[la], air[la, 2])
        bm, em = robust_fit(sm[ma] - s, my[ma], cells[ma, 2])
        if max(ea, em) > 0.06:
            continue
        sections.append([s, *ba, *bm, ea, em])
        use = ma & (sm >= s - 1) & (sm < s + 1)
        y = my[use]
        z = ba[0] + ba[1] * (sm[use] - s) + ba[2] * y + ba[3] * y * y
        errors.extend(cells[use, 2] - z)
    sections = np.array(sections).reshape(-1, 11)
    midpoint = np.median(sm)
    train = sm < midpoint
    correction = np.median(dz[train])
    hold = dz[~train]
    stats = {
        "cells": len(cells),
        "raw_mobile_in_cells": int(hits.sum()),
        "stations_m": [float(sm.min()), float(sm.max())],
        "median_mobile_minus_air_m": float(np.median(dz)),
        "median_absolute_m": float(np.median(abs(dz))),
        "p95_absolute_m": float(np.percentile(abs(dz), 95)),
        "share_above_10cm": float(np.mean(abs(dz) > 0.1)),
        "split_station": float(midpoint),
        "first_half_offset_m": float(correction),
        "second_half_median_abs_before_m": float(np.median(abs(hold))),
        "second_half_median_abs_after_m": float(np.median(abs(hold - correction))),
        "paired_sections": len(sections),
        "median_abs_crossfall_difference_pp": float(
            100 * np.median(abs(sections[:, 7] - sections[:, 3]))
        )
        if len(sections)
        else None,
        "median_abs_grade_difference_pp": float(
            100 * np.median(abs(sections[:, 6] - sections[:, 2]))
        )
        if len(sections)
        else None,
        "mobile_vs_fitted_air_median_abs_m": float(np.median(np.abs(errors)))
        if errors
        else None,
        "mobile_vs_fitted_air_p95_abs_m": float(np.percentile(np.abs(errors), 95))
        if errors
        else None,
    }
    return stats, np.c_[cells, hits, plane, dz, sm, my], sections
