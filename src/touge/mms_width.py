"""Measure the separation of two interior stripes at Kojiri independently per survey."""

import numpy as np
from scipy.ndimage import gaussian_filter1d

from .width import contrast as pilot_contrast

# Manually delimited in the FY2019 orthophoto, east/north metres in EPSG:6676.
# A single local frame avoids forcing the traces to follow each other or the OSM way.
ORIGIN = np.array([43576.95, -85232.0])
FORWARD = np.array([0.18, -1.0]) / np.hypot(0.18, 1.0)
LEFT = FORWARD[::-1] * [-1, 1]
STARTS = range(-8, 10, 2)


def pavement_cells(xy, intensity):
    """Collapse repeated observations in each 5 cm square to one mean observation."""
    along, across = ((xy - ORIGIN) @ np.column_stack((FORWARD, LEFT))).T
    keep = (
        (along >= STARTS.start)
        & (along < STARTS.stop)
        & (abs(across) < 2.5)
        & np.isfinite(intensity)
    )
    a, b = along[keep], across[keep]
    if not len(a):
        raise ValueError("No Kojiri pavement observations in search area")
    grid = np.column_stack((a - STARTS.start, b + 2.5))
    cells = np.floor(grid / 0.05).astype(int)
    _, k, counts = np.unique(cells, axis=0, return_inverse=True, return_counts=True)

    def average(x):
        return np.bincount(k, weights=x) / counts

    return np.column_stack((average(a), average(b), average(intensity[keep])))


def stripe(cells, start, side, contrast=1.3):
    """Find one narrow, locally bright stripe with pavement on both flanks."""
    s, d, intensity = cells.T
    select = (s >= start) & (s < start + 2) & (side * d > 0.5) & (side * d < 2.5)
    s, d, intensity = s[select] - start, d[select] * side, intensity[select]
    best = None
    for centre in np.linspace(0.9, 2.1, 49):
        delta = d - centre
        core = abs(delta) <= 0.10
        inner = (delta >= -0.37) & (delta <= -0.17)
        outer = (delta >= 0.17) & (delta <= 0.37)
        # Do not compare a bright return at the edge of the scan to empty space.
        if any(
            zone.sum() < 4 or s[zone].min() >= 1 or s[zone].max() < 1
            for zone in (core, inner, outer)
        ):
            continue
        background = max(np.median(intensity[inner]), np.median(intensity[outer]))
        if background <= 0:
            continue
        ratio = np.median(intensity[core]) / background
        if ratio < contrast:
            continue
        bright = core & (intensity >= contrast * background)
        if bright.sum() < 3 or s[bright].min() >= 1 or s[bright].max() < 1:
            continue
        # Flat paint can tie across nearby bands. Prefer a complete crossing.
        if best and (ratio, bright.sum()) <= (best["ratio"], best["bright_cells"]):
            continue
        best = {
            "offset_m": float(side * np.median(d[bright])),
            "ratio": float(ratio),
            "bright_cells": int(bright.sum()),
        }
    return best


def compare_stripes(air, mobile, contrast=1.3):
    """Count all attempts. Single stripes can check alignment but never give a width."""
    lines, pairs, records = [], [], []
    for start in STARTS:
        row = {"start_m": start}
        for key, cells in (("air", air), ("mobile", mobile)):
            west = stripe(cells, start, -1, contrast)
            east = stripe(cells, start, 1, contrast)
            spacing = east["offset_m"] - west["offset_m"] if east and west else None
            row[key] = {"west": west, "east": east, "spacing_m": spacing}
        for side in ("west", "east"):
            a, m = row["air"][side], row["mobile"][side]
            if a and m:
                lines.append(m["offset_m"] - a["offset_m"])
        a, m = row["air"]["spacing_m"], row["mobile"]["spacing_m"]
        delta = m - a if a is not None and m is not None else None
        if delta is not None:
            pairs.append(delta)
        row["mobile_minus_air_spacing_m"] = delta
        records.append(row)
    return {
        "min_contrast_ratio": contrast,
        "windows": len(records),
        "matched_lines": len(lines),
        "median_mobile_minus_air_offset_m": float(np.median(lines)) if lines else None,
        "paired_windows": len(pairs),
        "max_abs_spacing_delta_m": float(max(map(abs, pairs))) if pairs else None,
        "window_results": records,
    }


def check_pilot_contrast(air, reference):
    """Run the pilot's transverse contrast kernel on the same 2 m control windows.

    Search the full manually selected bands before consulting any mobile positions.
    No cross-window smoothing or photographic priors enter this component check.
    """
    offsets = np.arange(-25, 26) / 10
    edges = (np.arange(-8, 11, 2), np.arange(-25.5, 26) / 10)

    def spread(values):
        grid = np.histogram2d(*air[:, :2].T, bins=edges, weights=values)[0]
        return gaussian_filter1d(grid, 0.65, axis=1)

    hits = spread(None)
    power = np.divide(
        spread(air[:, 2]), hits, out=np.full_like(hits, np.nan), where=hits > 0.16
    )
    lines, pairs, windows = [], [], []
    for score, row in zip(
        pilot_contrast(power), reference["window_results"], strict=True
    ):
        fit = {"start_m": row["start_m"]}
        for name, sign in (("west", -1), ("east", 1)):
            search = (sign * offsets >= 0.9) & (sign * offsets <= 2.1)
            peak = np.argmax(score[search])
            value = float(score[search][peak])
            offset = float(offsets[search][peak]) if value > 0.2 else None
            fit[name] = {"score": value, "offset_m": offset}
            mobile = row["mobile"][name]
            if offset is not None and mobile:
                lines.append(mobile["offset_m"] - offset)
        west, east = fit["west"]["offset_m"], fit["east"]["offset_m"]
        spacing = east - west if west is not None and east is not None else None
        m = row["mobile"]["spacing_m"]
        delta = m - spacing if spacing is not None and m is not None else None
        if delta is not None:
            pairs.append(delta)
        fit.update(spacing_m=spacing, mobile_minus_air_spacing_m=delta)
        windows.append(fit)
    return {
        "component": "touge.width.contrast on airborne 2 m sections",
        "score_above": 0.2,
        "matched_lines": len(lines),
        "median_mobile_minus_air_offset_m": float(np.median(lines)) if lines else None,
        "max_abs_line_delta_m": float(max(map(abs, lines))) if lines else None,
        "paired_windows": len(pairs),
        "max_abs_spacing_delta_m": float(max(map(abs, pairs))) if pairs else None,
        "window_results": windows,
    }
