"""Turn repeated trough detections into geographically registered review lines."""

import json

import numpy as np
from scipy.spatial import cKDTree

from . import road, survey, width


def _profile(dz, bands, mask, minimum):
    values = [dz[mask & band] for band in bands]
    if min(map(len, values)) < minimum:
        return None, None
    a, b, c = map(np.median, values)
    return float(b), float(min(a, c) - b)


def measure(fit, points, classes, offsets):
    """Revisit the original ground along the detector's candidate centre lines.

    Compare the floor to the lower of the two rims in the local road frame.
    Retain held-out returns for an independent split of this same survey.
    """
    i, side = np.nonzero(np.isfinite(offsets))
    if not len(i):
        return
    tangent, normal = road.frame(fit["xy"])
    grade = np.gradient(fit["z"], fit["arc"])
    y = offsets[i, side] * (2 * side - 1)
    xy = fit["xy"][i] + y[:, None] * normal[i]
    # Avoid a second multi-million point spatial index for sparse candidates.
    tree = cKDTree(xy)
    chunks = []
    for k in range(0, len(points), 250000):
        p = points[k : k + 250000]
        ground = p[classes[k : k + 250000] == 2]
        d, _ = tree.query(ground[:, :2], distance_upper_bound=1.4)
        chunks.append(ground[np.isfinite(d)])
    if not chunks:
        return
    p = np.vstack(chunks)
    held = road.holdout(p)
    neighbours = cKDTree(p[:, :2]).query_ball_point(xy, 1.4)
    for n, (row, col, ids) in enumerate(zip(i, side, neighbours, strict=True)):
        v = p[ids, :2] - xy[n]
        along, across = v @ tangent[row], v @ normal[row]
        local = abs(along) <= 1.25
        lateral = across + y[n]
        dz = (
            p[ids, 2]
            - fit["z"][row]
            - along * grade[row]
            - lateral * fit["bank"][row]
            - lateral**2 * fit["crown"][row]
        )
        bands = [
            (across >= a) & (across < b) & local
            for a, b in ((-0.5, -0.2), (-0.1, 0.1), (0.2, 0.5))
        ]

        floor, drop = _profile(dz, bands, ~held[ids], 5)
        if floor is None or not -0.3 < floor < -0.025 or drop < 0.04:
            continue
        _, check = _profile(dz, bands, held[ids], 2)
        z = (
            fit["z"][row]
            + y[n] * fit["bank"][row]
            + y[n] ** 2 * fit["crown"][row]
            + floor
        )
        yield int(row), int(col), [fit["arc"][row], *xy[n], z], drop, check


def runs(measurements):
    """Don't bridge sparse returns, a sudden lateral jump or a switch of side."""
    for side in (0, 1):
        current = []
        for row, col, sample, depth, check in measurements:
            if col != side:
                continue
            if current:
                previous = current[-1][1]
                ds = sample[0] - previous[0]
                jump = np.linalg.norm(np.subtract(sample[1:3], previous[1:3]))
                if row != current[-1][0] + 1 or not 0 < ds <= 0.8 or jump > ds + 0.12:
                    if len(current) >= 4:
                        yield side, current
                    current = []
            current.append((row, sample, depth, check))
        if len(current) >= 4:
            yield side, current


def detect(folder, points, classes, attribution):
    audit = folder / "demo/width.json"
    if not audit.exists() or not (folder / "road.npz").exists():
        return
    data = json.loads(audit.read_bytes())
    with np.load(folder / "road.npz") as road_file:
        fit = {k: road_file[k] for k in ("arc", "xy", "z", "bank", "crown")}
    frame = width.frame_id(fit)
    if (
        data["project"] != folder.name
        or data["frame"] != frame
        or not np.array_equal(np.round(fit["arc"], 4), [r["s"] for r in data["rows"]])
    ):
        raise ValueError("Gutter evidence does not match this fitted road")
    offsets = np.array([r["drain"] for r in data["rows"]], dtype=float)
    for col, run in runs(list(measure(fit, points, classes, offsets))):
        side = ("right", "left")[col]
        _, samples, dips, checks = zip(*run)
        samples = np.asarray(samples)
        start, end = samples[[0, -1], 0]
        lon, lat = survey.INV.transform(samples[:, 1], samples[:, 2])
        tested = [x for x in checks if x is not None]
        confirmed = sum(x >= 0.04 for x in tested)
        # Descriptive evidence score only. Adjacent 2.5 m windows overlap.
        support = 0.35 + 0.25 * min((end - start) / 5, 1) + 0.25 * confirmed / len(run)
        yield {
            "type": "Feature",
            "id": f"lp/channel/{frame}/{side}/{run[0][0]}",
            "geometry": {
                "type": "LineString",
                "coordinates": np.c_[
                    lon.round(8), lat.round(8), samples[:, 3].round(4)
                ].tolist(),
            },
            "properties": {
                "category": "drainage_channel",
                "side": side,
                "source": "Virtual Shizuoka FY2019 LP ground",
                "attribution": attribution,
                "confidence": round(support, 3),
                "method": "flanked_trough",
                "frame": frame,
                "samples": samples.round(4).tolist(),
                "length_m": round(float(end - start), 3),
                "median_dip_m": round(float(np.median(dips)), 4),
                "holdout_windows": len(tested),
                "holdout_dips": confirmed,
                "preview": False,
            },
        }
