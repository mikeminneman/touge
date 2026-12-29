"""Compare resolved trough centres with prepared GRS+ triangles, offline."""

import argparse
import json
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from touge import acr, terrain_ir, width
from touge.acr import _require
from touge.terrain import perimeter


def heights(xz, ground, faces):
    """Query actual triangle planes. Shared-edge hits must agree."""
    lower = np.full(len(xz), np.inf)
    upper = -lower
    tree = cKDTree(xz)
    for start in range(0, len(faces), 65536):
        xyz = ground[faces[start : start + 65536]].astype(float)
        plan = xyz[:, :, [0, 2]]
        centers = plan.mean(axis=1)
        radius = np.linalg.norm(plan - centers[:, None], axis=2).max(axis=1)
        # Bounding circles are only a broad phase. Never extrapolate across gaps.
        hits = tree.query_ball_point(centers, radius + 1e-8)
        pairs = [(i, j) for i, ids in enumerate(hits) for j in ids]
        if not pairs:
            continue
        i, j = np.array(pairs).T
        tri = plan[i]
        uv = np.linalg.solve(
            (tri[:, 1:] - tri[:, :1]).transpose(0, 2, 1), (xz[j] - tri[:, 0])[..., None]
        )[..., 0]
        weights = np.c_[1 - uv.sum(1), uv]
        inside = (weights >= -1e-9).all(1)
        z = (weights[inside] * xyz[i[inside], :, 1]).sum(1)
        np.minimum.at(lower, j[inside], z)
        np.maximum.at(upper, j[inside], z)
    _require(np.all(upper - lower < 1e-5), "Conflicting ground triangle heights")
    return np.where(np.isfinite(lower), lower, np.nan)


def check(prepared, processed):
    stage, doc, data = terrain_ir._read(prepared)
    _require(
        stage["id"] in (processed.name, processed.name + "Reverse"), "Wrong project"
    )
    road, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    ground, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    meta = stage["validation"]
    with np.load(processed / "mesh.npz") as mesh:
        origin = mesh["origin"]
        vertices = mesh["vertices"]
        end = mesh["station"][-1]
    ref = stage["coordinates"]["origin"]
    _require(
        ref["crs"] == "EPSG:6676"
        and np.array_equal(origin[:2], [ref["easting"], ref["northing"]]),
        "Wrong origin",
    )
    if stage["id"] != processed.name:
        vertices = vertices[::-1]
    expected = acr._ir(vertices, origin[2]).astype("<f4")
    _require(
        np.array_equal(road[: len(vertices)], expected)
        and acr._position_digest(expected) == meta["position_sha256"],
        "Wrong pavement positions",
    )
    _require(
        acr._position_digest(ground) == meta["terrain"]["position_sha256"],
        "Changed ground positions",
    )
    with np.load(processed / "road.npz") as fit:
        frame = width.frame_id(fit)
    traces = []
    for feature in json.loads((processed / "scenery.geojson").read_bytes())["features"]:
        p = feature["properties"]
        if (
            p.get("category") != "drainage_channel"
            or p.get("skip")
            or not p.get("samples")
        ):
            continue
        samples = np.array(p["samples"], dtype=float)
        _require(
            p["frame"] == frame
            and p["side"] in ("left", "right")
            and samples.shape[1:] == (4,)
            and np.isfinite(samples).all()
            and np.all(np.diff(samples[:, 0]) > 0)
            and samples[0, 0] >= 0
            and samples[-1, 0] <= end + 0.001,
            "Unregistered gutter trace",
        )
        traces.append((p, samples))
    rows = np.vstack([samples for _, samples in traces]) if traces else np.empty((0, 4))
    xz = (rows[:, 1:3] - origin[:2]) * [1, -1]
    dz = heights(xz, ground, faces) - rows[:, 3] if len(rows) else np.empty(0)
    pavement = sh.Polygon(
        perimeter(expected.reshape(-1, meta["columns"], 3))[:, [0, 2]]
    )
    sh.prepare(pavement)
    on_road = sh.intersects_xy(pavement, *xz.T)
    sides = np.asarray([p["side"] for p, a in traces for _ in a], dtype=str)

    def summary(side):
        select = sides == side if side else np.ones(len(rows), bool)
        valid = select & np.isfinite(dz)
        missing = select & ~valid
        delta = dz[valid]
        runs = [p for p, _ in traces if not side or p["side"] == side]
        tested = sum(p["holdout_windows"] for p in runs)
        dips = sum(p["holdout_dips"] for p in runs)
        return {
            "traces": len(runs),
            "samples": int(select.sum()),
            "covered": len(delta),
            "coverage_fraction": round(len(delta) / int(select.sum()), 5)
            if runs
            else None,
            "outside_or_gap": int(missing.sum()),
            "of_missing_on_pavement": int((missing & on_road).sum()),
            "median_signed_m": round(float(np.median(delta)), 6)
            if len(delta)
            else None,
            "median_abs_m": round(float(np.median(abs(delta))), 6)
            if len(delta)
            else None,
            "p95_abs_m": round(float(np.percentile(abs(delta), 95)), 6)
            if len(delta)
            else None,
            "holdout_windows": tested,
            "holdout_dips": dips,
            "holdout_dip_fraction": round(dips / tested, 5) if tested else None,
        }

    return {
        "stage": stage["id"],
        "frame": frame,
        "comparison": "Prepared GRS+ triangle height minus survey trough floor in metres. Sides follow the forward survey.",
        "limits": "Holdout dips use overlapping windows from the same survey. Cooked collision and wheel response remain untested.",
        "all": summary(None),
        "left": summary("left"),
        "right": summary("right"),
        "missing_stations_m": {
            side: rows[(sides == side) & ~np.isfinite(dz), 0].tolist()
            for side in ("left", "right")
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("processed", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.prepared, args.processed), indent=2, allow_nan=False))
