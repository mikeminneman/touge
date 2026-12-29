"""Review low growth along one timed interval of an already registered survey.

Local proposals only. Each site uses ENU metres from the stage's EPSG:6676
survey origin, retaining original Z. Input is an augmented verge_banks pair.
Pass extra.json or either combined profile to visual_native.plan with tall=True.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from touge import scenery
from touge.acr import _require
from touge.project import sha

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import verge_banks as banks
from integrations import verge_corridor as vc
from integrations import visual_native as native


def _interval(start, end, length, side):
    # Bound work and cost for each independently reviewed slope segment.
    _require(
        side in vc.SIDES and 0 <= start < end <= length and 5 <= end - start <= 250,
        "Choose a left or right timed interval of 5 to 250 m within the stage",
    )


def _pair(folder, index, hashes, prepared, preview):
    lean, mixed = [vc._read(folder / (name + ".json")) for name in ("lean", "mixed")]
    for doc, level in [(lean, "lean"), (mixed, "mixed")]:
        native._registered(doc, index, hashes, prepared, preview)
        _require(
            doc["profile"] == level and "undergrowth" not in doc,
            "Expected original bank profiles",
        )
        native._records(doc["sites"])
    keys = (
        "hashes",
        "bank_trial",
        "runs",
        "targets",
        "windows_guide_m",
        "seed",
        "total",
    )
    _require(
        all(lean[k] == mixed[k] for k in keys)
        and set(map(tuple, lean["sites"])) <= set(map(tuple, mixed["sites"])),
        "Mismatched bank profiles or registration",
    )
    return lean, mixed


def _cloud(folder, file, centers, origin):
    """Verify the exact class and xyz of control returns at both ends and midpoint."""
    control = folder / "cloud.npz"
    headers = vc._read(file.with_suffix(".json"))
    reference = vc._read(control.with_suffix(".json"))
    _require(
        headers
        and all(header == reference.get(code) for code, header in headers.items()),
        "Cloud has a different survey inventory",
    )

    def nearby(path):
        with np.load(path) as data:
            p, cls = data["p"], data["cls"]
        _require(
            cls.ndim == 1
            and p.shape == (len(cls), 3)
            and np.isfinite(p).all()
            and np.isin(cls, [1, 2]).all(),
            "Invalid LP returns",
        )
        # Keep the entire interval even on a hairpin. Controls have 12 m reach.
        radius = np.linalg.norm(np.diff(centers, axis=0), axis=1).sum() + 50
        near = np.max(np.abs(p[:, :2] - centers[1]), axis=1) < radius
        return p[near], cls[near]

    p, cls = nearby(file)
    ref, c = nearby(control)
    for label in (1, 2):
        banks._overlap(ref[c == label], p[cls == label], centers, label)
    return p - origin, cls


def _outside(xy, radius, old, trees):
    """Protect all existing footprints, even when the nearest centre is small."""
    margins = []
    for item, col in ((old, 3), (trees, 4)):
        _require(
            len(item) > 0 and (item[:, col] > 0).all(),
            "Missing prior plant or canopy bounds",
        )
        tree = cKDTree(item[:, :2])
        # The first match gives an upper bound on the true nearest margin.
        distance, j = tree.query(xy)
        reach = distance - item[j, col] + item[:, col].max() + 1e-7
        ids = tree.query_ball_point(xy, reach)
        i = np.repeat(np.arange(len(xy)), [len(group) for group in ids])
        j = np.concatenate(ids)
        nearest = np.full(len(xy), np.inf)
        np.minimum.at(
            nearest, i, np.linalg.norm(xy[i] - item[j, :2], axis=1) - item[j, col]
        )
        margins.append(nearest - radius)
    return np.minimum(*margins)


def _slope(terrain, xy, z, r):
    """Do not fill a local hollow or straddle an unsupported outer bank."""
    angles = np.arange(8) * np.pi / 4
    ring = xy[:, None] + (r + 1.0)[:, None, None] * np.column_stack(
        [np.cos(angles), np.sin(angles)]
    )
    heights, _ = vc.verge_sites._surface(*terrain, ring.reshape(-1, 2))
    dz = heights.reshape(-1, 8) - z[:, None]
    # A closed low point or a transverse channel can still lie above the road.
    opposite = np.minimum(dz[:, :4], dz[:, 4:])
    return np.isfinite(dz).all(1) & (dz.min(1) < -0.04) & (opposite.max(1) < 0.18)


def _scatter(path, grid, start, end, side, seed):
    rng = np.random.default_rng(seed)
    n = round(70 * (end - start))
    i = np.searchsorted(path[:, 0], rng.uniform(start, end, n))
    sign = 1 if side == "left" else -1
    anchor = grid[i, -1 if sign > 0 else 0]
    across = grid[i, -1, :2] - grid[i, 0, :2]
    across /= np.linalg.norm(across, axis=1)[:, None]
    xy = (anchor[:, :2] + sign * rng.uniform(10.5, 26.5, (n, 1)) * across).round(4)
    kind = rng.choice([0, 1, 2], n, p=[0.19, 0.31, 0.50])
    r = rng.uniform(
        np.choose(kind, [0.32, 0.50, 0.82]), np.choose(kind, [0.44, 0.73, 1.5])
    ).round(4)
    h = rng.uniform(
        np.choose(kind, [0.28, 0.65, 1]), np.choose(kind, [0.46, 0.94, 1.73])
    ).round(4)
    seeds = rng.integers(1, 2**24, n)
    return xy, r, h, kind, seeds, anchor[:, 2]


def _opportunities(path, sites, height, start, end):
    """Rank by projected height on the approaches. This is a framing estimate."""
    station = np.arange(start - 65, end + 66, 5)
    station = station[(station >= path[0, 0]) & (station <= path[-1, 0])]

    def at(s):
        return np.column_stack([np.interp(s, path[:, 0], c) for c in path[:, 1:].T])

    forward = at(station + 3) - at(station - 3)
    forward /= np.linalg.norm(forward, axis=1)[:, None]
    right = np.cross(forward, [0, 0, 1])
    right /= np.linalg.norm(right, axis=1)[:, None]
    up = np.cross(right, forward)
    target = sites[:, :3].copy()
    target[:, 2] += height * 0.65
    ray = target[:, None] - at(station) - [0, 0, 1.32]
    along = np.einsum("ijk,jk->ij", ray, forward)
    depth = abs(along)
    x = np.einsum("ijk,jk->ij", ray, right)
    y = np.einsum("ijk,jk->ij", ray, up)
    width = depth * np.tan(np.radians(40))
    pixels = 640 * height[:, None] / np.maximum(width, 0.01)
    candidate = (
        (depth > 6)
        & (np.linalg.norm(ray, axis=2) <= 65)
        & (abs(x) < width)
        & (abs(y) < width * 9 / 16)
        & (pixels >= 4)
    )
    # Emphasise the first view while retaining both directions along the interval.
    weight = np.minimum(pixels / 14, 2) * candidate
    weight *= 1 + 9 * ((along > 0) & np.isclose(station, start))
    return np.hstack([weight * (along > 0), weight * (along < 0)])


def _groups(sites, weights, cost, budget, max_plants=400):
    """Choose up to three nearby clumps at a time within the LOD0 allowance."""
    allowed = (weights > 0).sum(1) >= 2
    tree = cKDTree(sites[:, :2])
    chosen = []
    hits = np.zeros(weights.shape[1], int)
    while (allowed & (cost <= budget)).any():
        score = (weights / (1 + 0.35 * hits)).sum(1) / cost**0.8
        score[~allowed | (cost > budget)] = -1
        i = int(score.argmax())
        near = np.asarray(tree.query_ball_point(sites[i, :2], 4.5))
        near = near[score[near] > 0]
        d = np.linalg.norm(sites[near, :2] - sites[i, :2], axis=1)
        for j in near[np.argsort(-score[near] / (1 + 0.43 * d), kind="stable")[:3]]:
            if cost[j] <= budget:
                budget -= int(cost[j])
                hits += weights[j] > 0
                allowed[j] = False
                chosen.append(int(j))
                if len(chosen) == max_plants:
                    return sorted(chosen)
    return sorted(chosen)


def _choose(doc, rows, path, origin, start, end, limits):
    # Use the adapter's full 1 m timed and 5 m midpoint sightline set, exact
    # asset bounds, seed priority and centre separation before allocating cost.
    rows, checks = native._select({**doc, "sites": rows}, path, origin, True)
    _require(rows, "No eligible native undergrowth")
    fitted = [native.fit(row, True) for row in rows]
    height = np.array(
        [
            native.PALETTE[row[5]][3] * fit[1] - native.SINK
            for row, fit in zip(rows, fitted, strict=True)
        ]
    )
    cost = np.array([native.REFERENCES[key][1] for key, _ in fitted], int)
    opportunities = _opportunities(path, np.asarray(rows), height, start, end)
    budget = min(int(16 * (end - start)), limits[0])
    chosen = _groups(np.asarray(rows), opportunities, cost, budget, limits[1])
    _require(chosen, "No framed placements within budget")
    return [rows[i] for i in chosen], {
        **checks,
        "budget": budget,
        "lod0_triangles": int(cost[chosen].sum()),
    }


def _extend(pair, extras, meta):
    result = {}
    for name in ("lean", "mixed", "extra"):
        source = pair[int(name == "mixed")]
        doc = {**source, "undergrowth": meta}
        doc["sites"] = sorted(
            ([] if name == "extra" else source["sites"]) + extras, key=lambda x: x[7]
        )
        doc["sources"] = list(
            dict.fromkeys(
                [*source["sources"], scenery.LIDAR_CREDIT, scenery.MOE_CREDIT]
            )
        )
        counts = np.bincount([q[5] for q in extras], minlength=3)
        bins = np.bincount(
            ((np.array([q[7] for q in extras]) - meta["first_timed_m"]) // 1000).astype(
                int
            ),
            minlength=len(source["stats"]["by_km"]),
        )
        stats = dict(source["stats"])
        for field in ("counts", "left", "right", "banks", "by_km"):
            extra = (
                bins
                if field == "by_km"
                else counts
                if field in ("counts", "banks")
                else np.bincount(
                    [
                        row[5]
                        for row in extras
                        if (meta.get("side") or source["runs"][row[8]]["side"]) == field
                    ],
                    minlength=3,
                )
            )
            stats[field] = (
                extra + (0 if name == "extra" else np.array(stats[field]))
            ).tolist()
        stats["per_km"] = round(1000 * len(doc["sites"]) / doc["total"], 1)
        stats["evidence"] = dict(
            Counter({} if name == "extra" else stats["evidence"])
            + Counter(low_cover_lp=len(extras))
        )
        for key, value in (
            ("mixed", len(extras)),
            ("proposed", meta["proposed"]),
            ("sightline_exclusions", meta["sightline_skips"]),
        ):
            stats[key] = value + (0 if name == "extra" else stats[key])
        for key in (
            "min_road_m",
            "min_cable_m",
            "min_tall_cable_m",
            "min_bank_road_m",
            "min_buried_m",
        ):
            value = meta[key]
            if name == "extra" or stats[key] is None:
                stats[key] = value
            elif value is not None:
                stats[key] = min(value, stats[key])
        doc["stats"] = stats
        result[name] = doc
    return result


def generate(
    prepared,
    folder,
    preview,
    pair,
    *,
    cloud,
    start,
    end,
    side,
    routes=Path("routes"),
    limits=(16000, 400),
):
    prepared, folder, preview, pair, cloud, routes = map(
        Path, (prepared, folder, preview, pair, cloud, routes)
    )
    index = vc._read(preview / "index.json")
    _interval(start, end, index["length"], side)
    stage, hashes, road, features, path, axis, origin, grid, terrain = vc._inputs(
        prepared, folder, preview
    )
    region, windows = vc._register_routes(stage, routes, hashes)
    zones = folder.parent / region / "vegetation.geojson"
    osm = folder.parent / region / "osm.geojson"
    hashes.update({"vegetation.geojson": sha(zones), "osm.geojson": sha(osm)})
    lean, mixed = _pair(pair, index, hashes, prepared, preview)
    mapped = list(
        scenery.mapped(vc._read(osm)["features"], vc._read(zones)["features"])
    )
    windows.extend(vc._registration_windows(mapped, road))
    _require(windows == mixed["windows_guide_m"], "Mismatched access exclusions")
    settings = routes / (stage["id"] + ".aprons.toml")
    _, boundary, rendered, _ = banks._paving(
        prepared,
        preview,
        index,
        terrain,
        origin,
        settings,
        folder / "junctions/cloud.npz",
    )
    rows = vc._read(prepared / "roadside-review.json")
    runs, lines, samples, gaps, openings = vc._cables(
        stage, rows, features, origin, axis
    )
    run = len(runs) + vc.SIDES.index(side)
    _require(
        gaps == mixed["stats"]["gaps"]
        and mixed["runs"][run]
        == {"id": side + "-bank", "side": side, "method": "uphill_bank"},
        "Unknown bank or stale cable openings",
    )
    xy, r, h, kind, seeds, anchor = _scatter(path, grid, start, end, side, 17032)
    timed = vc.verge_sites._station(path, xy)
    guide = np.interp(np.interp(timed, axis[0], axis[1]), road["arc"], road["s"])
    bank = np.ones(len(xy), bool)
    mask = vc._thresholds(
        timed, guide, r, np.full(len(xy), side == "left"), bank, openings, windows
    )
    mask &= (timed - r > start) & (timed + r < end)
    _require(mask.any(), "Protected access or junction interval")
    labels = [
        row for row in mapped if row["properties"]["category"] == "vegetation_zone"
    ]
    _, layer = vc._vegetation(labels, origin, xy, kind, ~bank)
    clear, pavement, cable = vc._clearance(
        grid, lines, features, origin, xy, r, kind, bank
    )
    mask &= (
        (layer == 1)
        & clear
        & (pavement > 10)
        & (pavement < 27)
        & vc._furniture(stage, origin, xy, r)
    )
    mask &= sh.distance(sh.points(xy + origin[:2]), boundary) > r + 4
    hit, _ = rendered.query(sh.points(xy), predicate="dwithin", distance=r + 4)
    mask[hit] = False
    gates = vc.stage_preview.local(
        [g[p] for g in stage["gates"] for p in ("crossing", "left", "right")], origin[2]
    )
    mask &= cKDTree(gates[:, :2]).query(xy)[0] + r <= 44
    outside = _outside(xy, r, np.asarray(mixed["sites"]), np.asarray(index["trees"]))
    mask &= outside > 0.5
    i = np.flatnonzero(mask)
    _require(len(i) > 0, "No mapped bank beyond existing placements")
    valid, z, terminal, _, _ = vc._attach(
        terrain, samples, xy[i], r[i], h[i], anchor[i], bank[i]
    )
    valid &= _slope(terrain, xy[i], z, r[i])
    root = np.full(len(xy), np.nan)
    root[i] = z.round(5)
    buried = np.zeros(len(xy))
    buried[i] = terminal
    i = i[valid]
    _require(len(i) > 0, "No supported upper slope")
    centers = (
        np.column_stack(
            [
                np.interp([start, (start + end) / 2, end], path[:, 0], c)
                for c in path[:, 1:3].T
            ]
        )
        + origin[:2]
    )
    evidence, obs = banks._observed(
        xy[i], root[i], *_cloud(folder, cloud, centers, origin)
    )
    positions = {}
    for j in i[np.argsort(seeds[i], kind="stable")]:
        positions.setdefault(tuple(xy[j]), int(j))
    candidates = [j for j in i[evidence] if positions[tuple(xy[j])] == j]
    candidates.sort(key=lambda j: timed[j])
    _require(candidates, "No dispersed raised returns over registered ground")
    rows = [
        [
            *xy[j].tolist(),
            float(root[j]),
            float(r[j]),
            float(h[j]),
            int(kind[j]),
            int(seeds[j]),
            round(float(timed[j]), 3),
            run,
        ]
        for j in candidates
    ]
    extras, checks = _choose(mixed, rows, path, origin, start, end, limits)
    ids = np.array([positions[tuple(row[:2])] for row in extras])
    support = obs[np.isin(i, ids)]
    tall = ids[kind[ids] == 2]
    meta = {
        **checks,
        "start_m": start,
        "end_m": end,
        "side": side,
        "first_timed_m": float(path[0, 0]),
        "proposed": len(xy),
        "supported": len(i),
        "observed": len(candidates),
        "selected": len(extras),
        "cloud_sha256": sha(cloud),
        "controls_sha256": sha(folder / "cloud.npz"),
        "baseline_sha256": {
            name: sha(pair / (name + ".json")) for name in ("lean", "mixed")
        },
        "min_road_m": float(pavement[ids].min()),
        "min_bank_road_m": float(pavement[ids].min()),
        "min_cable_m": float(cable[ids].min()),
        "min_tall_cable_m": float(cable[tall].min()) if len(tall) else None,
        "min_buried_m": float(buried[ids].min())
        if np.isfinite(buried[ids]).all()
        else None,
        "prior_margin_m": float(outside[ids].min()),
        "min_ground_returns": int(support[:, 0].min()),
        "max_ground_delta_m": float(support[:, 1].max()),
        "min_raised_returns": int(support[:, 3].min()),
        "evidence": "Procedural low clumps in mapped cover. Unclassified LP returns indicate structure only. Camera framing is approximate.",
    }
    return _extend((lean, mixed), extras, meta)


def bank_limits(spans, length, triangles=None, plants=None):
    """Normalize requests, then divide one cost allowance across both directions."""
    _require(1 <= len(spans) <= 4, "Expected one to four bank spans")
    rows = sorted((float(a), float(b), side, Path(file)) for a, b, side, file in spans)
    for i, (start, end, side, _) in enumerate(rows):
        _interval(start, end, length, side)
        _require(not i or start >= rows[i - 1][1], "Overlapping bank spans")
    n = len(rows)
    triangles = 16000 if triangles is None else triangles
    plants = 400 if plants is None else plants
    _require(
        type(triangles) is int
        and 27 * n <= triangles <= 16000
        and type(plants) is int
        and n <= plants <= 400,
        "Bank limits require 27 triangles and one plant per span, max 16000 and 400",
    )
    return rows, triangles, plants


def _shares(spans, limit, minimum):
    # Distribute the remainder by length. Integers cannot overspend the cap.
    lengths = [b - a for a, b, _, _ in spans]
    extra = limit - minimum * len(spans)
    return [minimum + int(extra * size / sum(lengths)) for size in lengths]


def _validate_span(doc, request, controls, baseline, previous, limits):
    start, end, side, cloud = request
    meta, rows = doc["undergrowth"], doc["sites"]
    _require(
        (meta["start_m"], meta["end_m"], meta["side"]) == (start, end, side)
        and meta["controls_sha256"] == controls
        and meta["baseline_sha256"] == baseline
        and meta["cloud_sha256"] == sha(cloud),
        "Stale bank survey or profile",
    )
    a = native._records(rows)
    cost = 0
    for row in rows:
        fit = native.fit(row, True)
        _require(
            fit
            and row[7] - row[3] >= start - 0.00051
            and row[7] + row[3] <= end + 0.00051
            and type(row[8]) is int
            and 0 <= row[8] < len(doc["runs"])
            and doc["runs"][row[8]]["side"] == side
            and doc["runs"][row[8]]["method"] == "uphill_bank",
            "Plant outside requested bank",
        )
        cost += native.REFERENCES[fit[0]][1]
    _require(
        len(rows) == meta["selected"] <= limits[1]
        and cost == meta["lod0_triangles"] <= limits[0],
        "Unexpected bank count or cost",
    )
    if previous:
        # A second bend can return near an earlier one even at distant stations.
        b = np.asarray(previous)
        dist = np.linalg.norm(a[:, None, :2] - b[None, :, :2], axis=2)
        _require(
            (dist > a[:, 3, None] + b[None, :, 3] + 0.5).all(),
            "Overlapping bank footprints",
        )


def generate_many(
    prepared,
    folder,
    preview,
    pair,
    *,
    spans,
    routes=Path("routes"),
    triangles=None,
    plants=None,
):
    """Build independent banks against one unchanged pair. Reject cross-span conflicts."""
    length = vc._read(preview / "index.json")["length"]
    spans, triangles, plants = bank_limits(spans, length, triangles, plants)
    files = {
        folder / "cloud.npz",
        pair / "lean.json",
        pair / "mixed.json",
        *(s[3] for s in spans),
    }
    files.update([p.with_suffix(".json") for p in files if p.suffix == ".npz"])
    pins = {p: sha(p) for p in files}
    original = [vc._read(pair / (name + ".json")) for name in ("lean", "mixed")]
    baseline = {name: pins[pair / (name + ".json")] for name in ("lean", "mixed")}
    total = sum(int(16 * (end - start)) for start, end, _, _ in spans)
    shares = (
        [int(16 * (end - start)) for start, end, _, _ in spans]
        if total <= triangles
        else _shares(spans, triangles, 27)
    )
    rows, records = [], []
    for request, cap, count in zip(
        spans, shares, _shares(spans, plants, 1), strict=True
    ):
        start, end, side, cloud = request
        result = generate(
            prepared,
            folder,
            preview,
            pair,
            cloud=cloud,
            start=start,
            end=end,
            side=side,
            routes=routes,
            limits=(cap, count),
        )
        doc = result["extra"]
        _validate_span(
            doc, request, pins[folder / "cloud.npz"], baseline, rows, (cap, count)
        )
        rows.extend(doc["sites"])
        records.append(doc["undergrowth"])
    _require(
        all(sha(p) == digest for p, digest in pins.items()),
        "Bank inputs changed during generation",
    )
    if len(spans) == 1:
        return result
    meta = {
        "spans": records,
        "first_timed_m": records[0]["first_timed_m"],
        "baseline_sha256": baseline,
        "controls_sha256": pins[folder / "cloud.npz"],
        "budget": triangles,
        "max_plants": plants,
    }
    for key in (
        "selected",
        "proposed",
        "supported",
        "observed",
        "sightline_skips",
        "lod0_triangles",
    ):
        meta[key] = sum(q[key] for q in records)
    for key in (
        "min_road_m",
        "min_bank_road_m",
        "min_cable_m",
        "min_tall_cable_m",
        "min_buried_m",
        "min_ground_returns",
        "min_raised_returns",
        "prior_margin_m",
    ):
        meta[key] = min((q[key] for q in records if q[key] is not None), default=None)
    meta["max_ground_delta_m"] = max(q["max_ground_delta_m"] for q in records)
    return _extend(original, rows, meta)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prepared", "folder", "preview", "pair", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--routes", type=Path, default=Path("routes"))
    parser.add_argument(
        "--cloud",
        type=Path,
        required=True,
        help="Matching regional cloud.npz alongside cloud.json",
    )
    parser.add_argument("--side", choices=vc.SIDES, required=True)
    for name in ("--start", "--end"):
        parser.add_argument(
            name, type=float, required=True, help="Forward timed metres"
        )
    args = vars(parser.parse_args())
    out = args.pop("output")
    if out.exists():
        parser.error("Choose a new output directory")
    try:
        result = generate(**args)
    except (ValueError, KeyError, OSError, IndexError, TypeError) as error:
        parser.error(f"Unsupported undergrowth input: {error}")
    encoded = {
        name: json.dumps(
            doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode()
        for name, doc in result.items()
    }
    out.mkdir(exist_ok=False, parents=True)
    for name, raw in encoded.items():
        (out / (name + ".json")).write_bytes(raw)
    print(json.dumps(result["extra"]["undergrowth"], indent=2))


if __name__ == "__main__":
    main()
