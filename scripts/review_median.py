"""Fit a private visual median study from registered, locally cached FY2019 LP."""

import argparse
import itertools
import json
import re
import zipfile
from pathlib import Path

import laspy
import numpy as np
import shapely as sh

from touge import aprons, project, road, survey
from touge.acr import _require

SCHEMA = "touge.departure.v1"
WINDOW = 0.85
CREDIT = (
    "Shizuoka Prefecture, VIRTUAL SHIZUOKA FY2019 LP Ground via AIGID "
    "(CC BY 4.0, https://creativecommons.org/licenses/by/4.0/), processed by Touge. "
    "Guide © OpenStreetMap contributors (ODbL, https://www.openstreetmap.org/copyright)."
)


def _settings(cfg):
    """Validate an ordered list of disconnected, explicitly reviewed intervals."""
    _require(
        cfg["schema"] == SCHEMA
        and re.fullmatch(r"[a-zA-Z0-9_-]+", cfg["guide"])
        and cfg["source"].strip()
        and cfg["lane"].strip()
        and cfg["ground"]
        and all(
            re.fullmatch(r"08[A-Z]{2}[0-9]{4}", k) and re.fullmatch(r"[a-f0-9]{64}", v)
            for k, v in cfg["ground"].items()
        ),
        "Missing survey registration",
    )
    search = np.asarray(cfg["search"], float)
    runs = np.asarray(cfg["runs"], float)
    _require(
        search.ndim == runs.ndim == 2
        and search.shape[1] == runs.shape[1] == 2
        and len(search) >= 2
        and len(runs) >= 1
        and np.isfinite(search).all()
        and np.isfinite(runs).all()
        and np.all(np.diff(search[:, 0]) > 0)
        and np.max(abs(search[:, 1])) <= 12
        and 0 < search[-1, 0] - search[0, 0] <= 200
        and np.all(np.diff(runs.ravel()) > 0)
        and search[0, 0] <= runs[0, 0] - WINDOW
        and search[-1, 0] >= runs[-1, 1] + WINDOW
        and 0.2 <= cfg["width_m"] <= 1.0
        and 0.2 <= cfg["step_m"] <= 1,
        "Invalid median search or run",
    )
    gaps = [[a[1], b[0]] for a, b in itertools.pairwise(runs)]
    _require(cfg["protected_gaps"] == gaps, "Missing or crossed protected gap")
    counts = cfg["counts"]
    _require(
        len(counts) == len(runs)
        and all(type(n) is int and 2 <= n <= 1001 for n in counts)
        and np.allclose(
            (runs[:, 1] - runs[:, 0]) / cfg["step_m"] + 1, counts, rtol=0, atol=1e-9
        ),
        "Run length and reviewed station count differ",
    )
    return search, [np.linspace(a, b, n) for (a, b), n in zip(runs, counts)]


def _source(recipe, routes):
    cfg = aprons.read(recipe)
    search, grids = _settings(cfg)
    path = routes / (cfg["guide"] + ".geojson")
    lanes = path.with_suffix(".lanes.toml")
    digests = {
        "routes/" + path.name: project.sha(path),
        "routes/" + lanes.name: project.sha(lanes),
        "routes/" + recipe.name: project.sha(recipe),
        "scripts/review_median.py": project.sha(Path(__file__)),
        **{
            "src/touge/" + m.__name__.split(".")[-1] + ".py": project.sha(
                Path(m.__file__)
            )
            for m in (aprons, road, survey)
        },
        **cfg["ground"],
    }
    _require(
        digests["routes/" + path.name] == cfg["guide_sha256"]
        and digests["routes/" + lanes.name] == cfg["lanes_sha256"],
        "Stale guide or lanes",
    )
    line = survey.route(path)
    selected = [x for x in aprons.read(lanes)["lane"] if x["id"] == cfg["lane"]]
    _require(
        len(selected) == 1
        and 0 <= selected[0]["start"] <= search[0, 0]
        and search[-1, 0] <= selected[0]["end"] <= line.length + 0.01,
        "Median outside the selected lane review",
    )
    return cfg, digests, aprons.frame(line), search, grids


def _extent(at, search):
    s = np.linspace(
        search[0, 0], search[-1, 0], int(np.ceil(np.ptp(search[:, 0]) * 5)) + 1
    )
    v = np.interp(s, *search.T)
    area = sh.Polygon(np.vstack([at(s, v - 3.1), at(s, v + 3.1)[::-1]]))
    _require(area.is_valid and area.area > 0, "Folded median search")
    return area


def _ground(data, area, registered):
    """Read only the pinned ground sheets. Preserve point-source IDs for strip tests."""
    _require(set(survey.tiles(area)) == set(registered), "Unregistered survey coverage")
    lower, upper = np.asarray(area.bounds).reshape(2, 2)
    sh.prepare(area)
    groups = []
    for code in sorted(registered):
        path = (
            data
            / "raw"
            / "2019"
            / "LP"
            / "Ground"
            / code[:2]
            / code[2:4]
            / code[4:6]
            / (code + ".zip")
        )
        _require(
            path.is_file() and project.sha(path) == registered[code],
            "Missing or stale LP " + code,
        )
        member = code + ".las"
        with zipfile.ZipFile(path) as archive:
            _require(
                archive.namelist().count(member) == 1, "Missing or duplicate LAS member"
            )
            with archive.open(member) as raw, laspy.open(raw) as las:
                for pts in las.chunk_iterator(350_000):
                    xy = np.column_stack([pts.x, pts.y])
                    mask = np.flatnonzero(
                        np.all((xy >= lower) & (xy <= upper), axis=1)
                        & (np.asarray(pts.classification) == 2)
                    )
                    idx = mask[sh.contains_xy(area, *xy[mask].T)]
                    if len(idx):
                        groups.append(
                            np.column_stack(
                                [xy[idx], pts.z[idx], pts.point_source_id[idx]]
                            )
                        )
    _require(groups, "No LP ground in median search")
    return np.vstack(groups)


def _locate(at, search, xy):
    """Invert the same metre stations and positive-left normals used for the apron."""
    keys = np.linspace(
        search[0, 0], search[-1, 0], int(np.ceil(np.ptp(search[:, 0]) * 20)) + 1
    )
    center = at(keys, np.zeros_like(keys))
    forward = center[-1] - center[0]
    order = (center - center[0]) @ forward
    _require(np.all(np.diff(order) > 0), "Split a reversing guide into shorter reviews")
    s = np.interp((xy - center[0]) @ forward, order, keys)
    for _ in range(8):
        origin = at(s, np.zeros_like(s))
        normal = at(s, np.ones_like(s)) - origin
        s += np.sum((xy - origin) * normal[:, ::-1] * [1, -1], axis=1)
    origin = at(s, np.zeros_like(s))
    v = np.sum((xy - origin) * (at(s, np.ones_like(s)) - origin), axis=1)
    _require(
        np.max(np.linalg.norm(at(s, v) - xy, axis=1)) < 0.002,
        "Ground did not register on guide normals",
    )
    return s, v


def _fit(ds, offset, elevation, seed):
    """Fit a local flank plane and bracket the raised strip along one section."""
    u = np.column_stack([np.ones(len(ds)), ds, offset])
    flank = (abs(offset) > 1) & (abs(offset) < 2.3)
    good = flank
    for _ in range(3):
        if (good & (offset < 0)).sum() < 3 or (good & (offset > 0)).sum() < 3:
            return None
        beta, _, rank, _ = np.linalg.lstsq(u[good], elevation[good], rcond=None)
        if rank != 3:
            return None
        h = elevation - u @ beta
        good = flank & (abs(h) < 0.08)
    high = (abs(offset) < 0.85) & (h > 0.095) & (h < 0.28)
    if (
        high.sum() < 5
        or (good & (offset < 0)).sum() < 3
        or (good & (offset > 0)).sum() < 3
    ):
        return None
    lo, hi = np.quantile(offset[high], [0.05, 0.95])
    low = (abs(offset) < 1) & (h < 0.064) & (abs(h) < 0.08)
    right = offset[low & (offset < lo)]
    left = offset[low & (offset > hi)]
    if not len(right) or not len(left):
        return None
    a = (offset[high].min() + right.max()) / 2 + seed
    b = (offset[high].max() + left.min()) / 2 + seed
    if b <= a:
        return None
    return {
        "lo": float(a),
        "hi": float(b),
        "crest_z": float(np.median(elevation[high] - ds[high] * beta[1])),
        "rise_m": float(np.median(h[high])),
        "n_ground": int(high.sum()),
        "n_flank": int(good.sum()),
        "flank_rms_m": float(np.sqrt(np.mean(h[good] ** 2))),
    }


def _station(samples, search, s, width, at):
    local = samples[abs(samples[:, 0] - s) <= WINDOW]
    position, v, z, strip = local.T
    ds = position - s
    seed = np.interp(s, *search.T)
    offset = v - np.interp(position, *search.T)
    total = _fit(ds, offset, z, seed)
    evidence = {}
    for k in np.unique(strip):
        mask = strip == k
        result = _fit(ds[mask], offset[mask], z[mask], seed)
        if result is not None and k > 0:
            evidence[int(k)] = result
    _require(total and len(evidence) >= 2, f"Insufficient strip support at {s:g} m")
    spread = float(np.ptp([(r["hi"] + r["lo"]) / 2 for r in evidence.values()]))
    mid = (total["lo"] + total["hi"]) / 2
    _require(
        spread <= 0.15
        and min(r["hi"] - r["lo"] for r in (total, *evidence.values())) >= width,
        f"Uncertain or narrow rise at {s:g} m",
    )
    # A pooled inset can extend beyond a lip on a single strip. Report those
    # stations explicitly rather than silently clamping the measured centre.
    margins = {
        k: min(mid - r["lo"], r["hi"] - mid) - width / 2 for k, r in evidence.items()
    }
    right, center, left = at(
        np.full(3, s), mid + np.array([-width / 2, 0.0, width / 2])
    )
    return dict(
        s=float(s),
        v=mid,
        center_xy=center.tolist(),
        right_xy=right.tolist(),
        left_xy=left.tolist(),
        **total,
        spread_m=spread,
        min_strip_margin_m=min(margins.values()),
        outside_strips=[k for k, margin in margins.items() if margin < 0],
        strips=sorted(evidence),
        strip_estimates={str(k): v for k, v in evidence.items()},
    )


def _runs(samples, at, search, grids, width):
    output = []
    prior = []
    for grid in grids:
        records = [_station(samples, search, s, width, at) for s in grid]
        right = [r["right_xy"] for r in records]
        left = [r["left_xy"] for r in records]
        ring = sh.Polygon(right + left[::-1])
        _require(
            ring.is_valid
            and ring.area > 0
            and not any(ring.intersects(p) for p in prior),
            "Folded or overlapping median runs",
        )
        prior.append(ring)
        output.append(
            {
                "start": float(grid[0]),
                "end": float(grid[-1]),
                "count": len(records),
                "anchors": records,
            }
        )
    return output


def review(recipe, routes=Path("routes"), data=Path("data")):
    cfg, digests, at, search, grids = _source(recipe, routes)
    ground = _ground(data, _extent(at, search), cfg["ground"])
    s, v = _locate(at, search, ground[:, :2])
    samples = np.column_stack([s, v, ground[:, 2:]])
    runs = _runs(samples, at, search, grids, cfg["width_m"])
    return {
        "schema": SCHEMA,
        "trial": True,
        "epsg": 6676,
        "axes": "east, north in metres",
        "vertical": "Original FY2019 LAS elevations in metres. No datum adjustment.",
        "guide": cfg["guide"],
        "lane": cfg["lane"],
        "width_m": cfg["width_m"],
        "step_m": cfg["step_m"],
        "count": sum(r["count"] for r in runs),
        "flagged_stations": [
            a["s"] for r in runs for a in r["anchors"] if a["outside_strips"]
        ],
        "runs": runs,
        "protected_gaps": cfg["protected_gaps"],
        "sha256": digests,
        "credit": CREDIT,
        "limits": [
            "Overlapping windows and multiple airborne strips share one campaign.",
            "Flagged stations extend beyond a lip estimate on at least one strip.",
            "The inset is a visual proposal. Ground returns cannot confirm a kerb finish or identify posts.",
            "Leave all protected gaps open. Verify any footprint against the actual stage before use.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path, help="Reviewed departure TOML")
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument(
        "--output", type=Path, required=True, help="New private JSON path"
    )
    args = parser.parse_args()
    _require(
        args.output.suffix.lower() == ".json" and not args.output.exists(),
        "Supply a new report.json path",
    )
    _require(
        not any(
            args.output.resolve().is_relative_to(p.resolve())
            for p in (
                args.routes,
                args.data / "raw",
                args.data / "processed",
                args.recipe.parent,
            )
        ),
        "Keep reports outside inputs and recipes",
    )
    report = review(args.recipe, args.routes, args.data)
    result = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf8", newline="\n") as f:
        f.write(result + "\n")


if __name__ == "__main__":
    main()
