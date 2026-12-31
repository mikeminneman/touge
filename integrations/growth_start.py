"""Isolated, grass-only proposal inside the original −15..55 m Nagao hold.

B43 local east,north,up metres until Stage IR serialization. Preserve the
original hold and report every exception as requiring separate review. No
editing the parent plan, survey, terrain or registered placement rules.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_fit as fit
from integrations import growth_groves as groves
from integrations import growth_limits, growth_surface
from integrations import growth_sites as sites
from integrations import growth_species as sp
from integrations.growth_groves import brush, control, gf, require
from integrations.plant_envelopes import envelopes
from touge.project import sha

HOME = Path(".work/skyline/growth-start")
BENCH = Path(".work/skyline/art/look24/bench/returns.npz")
TIMING = control.WEB / "timing.json"
R1 = "f3c7fc7c3a86657d3b277c7d075d8b3942fb55f27cb276f9045306163bfcdb71"
PINS = {
    BENCH: "ec2552dcb9ea714a957de42718763465a0e063c48ba65426561dc09f7856e8e5",
    gf.NAGAO.cloud: gf.NAGAO.digest,
    TIMING: sites.TIMING,
    **{file: pin for file, pin in groves.PINS.items() if file != groves.TOP},
}
NOTICE = (
    "All new roots are inside the legacy brush.guard start reserve. "
    "This trial is a review exception. Do not merge as ordinary eligible ground. "
    "The depression and possible crossing remain unresolved."
)
FORMS = (sp.COVER, sp.CUT, sp.FRINGE)
COMPARISON = Path(".work/skyline/growth/v2/ticket.json")
COMPARISON_PIN = "c30a1734af88a371ba3594f501cfcb779a2bd3e1d5e5804ee3865e526ae325ef"


def hollow(xy):
    """Reproduce the original shelf screen, then guard the actual approach rays."""
    with np.load(BENCH) as f:
        r, p, v, w, edge = (f[k] for k in ("r", "p", "v", "w", "z"))
    low = (r[:, 4] == 2) & (r[:, 2] < edge - 0.75) & (w < 10) & (np.abs(p - 21) < 6)
    left = low & (v > 0)
    deep = left & (r[:, 2] < edge - 2.7)
    strips, count = np.unique(r[deep, 5], return_counts=True)
    require(
        (low.sum(), left.sum(), deep.sum()) == (2377, 70, 36)
        and list(zip(strips, count, strict=True)) == [(140, 15), (141, 21)],
        "Hollow evidence changed",
    )
    path = control.path()
    timing = np.asarray(groves.read(TIMING)["samples"])
    times = np.interp(path[:, 7], *timing.T)
    span = path[(times >= -16) & (times <= 56), 1:3]
    require(len(span) >= 85, "Short approach")
    points = r[:, :2] - control.ORIGIN[:2]
    # A convex hull bounds every plan-view segment between any approach
    # camera and any low return. Allow another 1.8 m for the lateral eye.
    hull = sh.convex_hull(sh.multipoints(np.vstack((span, points[low]))))
    sight = sh.distance(sh.points(xy), hull) - 1.80
    gap = cKDTree(points[low]).query(xy)[0]
    report = {}
    for label, take in (("deep_left", deep), ("left", left), ("right", low & ~left)):
        report[label] = {
            "samples": int(take.sum()),
            "timed_m": [float(p[take].min()), float(p[take].max())],
            "outboard_m": [float(w[take].min()), float(w[take].max())],
            "convex_m2": float(sh.convex_hull(sh.multipoints(points[take])).area),
        }
    return gap, sight, report


def limits(t, r, near, sight):
    """The whole envelope must fit, including after tilt and burial."""
    within = (t - r > -15 + 0.05) & (t + r < 55 - 0.05)
    clear = (abs(t - 21) > r + 6.05) & (near > r + 4.05) & (sight > r + 0.05)
    return within, clear


def observations(xy, z, points, labels):
    """Local class 2 plane and distributed, non-flat class 1 height evidence.

    Reuse the Nagao field thresholds, reject collinear support and compute
    percentiles only for rows with observations. Count every missing fit.
    """
    ground = points[labels == 2]
    raised = points[labels == 1]
    require(len(ground) > 36 and len(raised) > 75, "Missing survey classes")
    ref = np.c_[xy, z]
    distance, index = cKDTree(ground[:, :2]).query(xy, k=36, distance_upper_bound=1.15)
    valid = np.isfinite(distance)
    offsets = (ground[np.where(valid, index, 0)] - ref[:, None]) * valid[:, :, None]
    a = np.concatenate([offsets[:, :, :2], valid[:, :, None]], axis=2)
    trans = a.transpose(0, 2, 1)
    weights = np.linalg.solve(
        trans @ a + np.eye(3) * 1.0e-7, trans @ offsets[:, :, 2:3]
    )[:, :, 0]
    count = valid.sum(1)
    error = offsets[:, :, 2] - (a @ weights[:, :, None])[:, :, 0]
    rmse = np.sqrt((error**2).sum(1) / np.maximum(count, 1))
    centre = a[:, :, :2].sum(1) / np.maximum(count, 1)[:, None]
    centred = (a[:, :, :2] - centre[:, None]) * valid[:, :, None]
    det = np.linalg.det(centred.transpose(0, 2, 1) @ centred)
    plane = (
        (count >= 8)
        & (abs(weights[:, 2]) < 0.16)
        & (rmse < 0.13)
        & (det > 1e-5)
        & (abs(centre) < 0.22).all(1)
    )
    distance, index = cKDTree(raised[:, :2]).query(xy, k=75, distance_upper_bound=0.96)
    valid = np.isfinite(distance)
    delta = raised[np.where(valid, index, 0)] - ref[:, None]
    dh = (
        delta[:, :, 2]
        - weights[:, None, 2]
        - (delta[:, :, :2] * weights[:, None, :2]).sum(2)
    )
    stems = valid & (dh > 0.23) & (dh < 3.4)
    quadrants = (delta[:, :, 0] > 0).astype(int) + 2 * (delta[:, :, 1] > 0)
    occupied = sum(((quadrants == j) & stems).sum(1) >= 2 for j in range(4))
    lo, med, hi = np.zeros((3, len(xy)))
    for i in np.flatnonzero(plane & (stems.sum(1) >= 12) & (occupied >= 3)):
        lo[i], med[i], hi[i] = np.percentile(dh[i, stems[i]], [10, 50, 90])
    ok = plane & ((hi - lo) > 0.08)
    return ok, np.c_[count, weights[:, 2], rmse, stems.sum(1), occupied, lo, med, hi]


def survey(xy, z):
    with np.load(gf.NAGAO.cloud) as f:
        cloud = f["p"]
        bounds = xy + control.ORIGIN[:2]
        local = (
            (cloud[:, :2] >= bounds.min(0) - 2) & (cloud[:, :2] <= bounds.max(0) + 2)
        ).all(1)
        pts = cloud[local] - control.ORIGIN
        labels = f["cls"][local]
    return observations(xy, z, pts, labels)


def original(xy, scene):
    trees, old = (envelopes(scene, name) for name in ("trees", "cover"))
    pilot = np.array(
        [groves.sward_field.row(i) for i in groves.read(groves.PILOT)["instances"]]
    )
    require(
        (len(trees), len(old), len(pilot)) == (3433, 1417, 21782),
        "Parent root mismatch",
    )
    # Preserve the trunk and each native brush. A few leaf tips may overlap.
    occupied = np.vstack((trees[:, :2], old[:, :2], pilot[:, :2]))
    reach = np.r_[
        np.full(len(trees), 0.45),
        np.maximum(0.24, 0.60 * old[:, 3]),
        np.maximum(0.28, 1.05 * pilot[:, 7:9].max(1)),
    ]
    return groves.separate(xy, np.full(len(xy), 0.10), occupied, reach)


def shape(data, ids, edge, soft, measurements):
    """No high panicles in scrub. Use existing grass fans for all three layers."""
    x, y = data["xy"][ids].T
    d = edge[ids]
    observed = measurements[ids, 6]
    wave = sp._clumps((0.8 * x + 0.6 * y) / 7, (0.8 * y - 0.6 * x) / 4, sites.SEED, 12)
    sample = groves.roll(data["xy"][ids], 24)
    below = (d <= 1.9 + 0.5 * wave) | (soft[ids] < 1.0)
    lower = (data["obs"][ids, 1] >= 3) & (0.62 * wave + 0.38 * sample < 0.42)
    bank = (observed > 0.74) & (d > 3.0 + wave) & (data["obs"][ids, 2] >= 4) & ~lower
    trim = (d < 1.02) | (soft[ids] < 0.55)
    goal = np.where(
        bank, 0.45 + 0.38 * wave + 0.12 * sample, 0.20 + 0.16 * wave + 0.07 * sample
    )
    goal = np.minimum(goal, observed * 0.80)
    layers = np.select([trim, below, bank], ["mow", "cut", "middle"], default="low")
    c = sp.select_many(
        x,
        y,
        d,
        data["habitat"][ids],
        layer=layers,
        height_m=goal,
        exposure=0.55,
        season=0,
        seed=sites.SEED,
    )
    forms = np.select(
        [trim, c.visible_m > 0.72, c.visible_m > 0.38],
        [sp.COVER, sp.FRINGE, sp.CUT],
        default=sp.COVER,
    )
    rows = np.zeros(len(ids), dtype=fit.ROW)
    rows["site"] = ids
    rows["type"] = np.searchsorted(fit.TYPES, forms)
    rows["role"] = np.select(
        [trim, below, bank], ["mow", "cut", "fringe"], default="low"
    )
    tips = np.array([sp.PALETTE[k].visible_m for k in fit.TYPES])
    rows["scale"] = np.clip(c.visible_m / tips[rows["type"]], 0.14, 1.12)
    rows["visible"] = rows["scale"] * tips[rows["type"]]
    width = np.where(
        trim,
        0.28 + 0.08 * sample,
        np.where(below, 0.34 + 0.11 * sample, 0.51 + 0.22 * sample + 0.08 * wave),
    )
    rows["width"] = np.minimum(
        width, np.maximum(0.17, (np.minimum(d - 0.62, soft[ids] - 0.12)) / 1.42)
    )
    return rows, c.yaw_rad


def clearance(data, rows, q, near, sight):
    idx = rows["site"]
    radius = rows["radius"]
    high = rows["high"] - rows["pivot"]
    within, clear = limits(data["timed"][idx], radius, near[idx], sight[idx])
    sub = growth_limits.Clearance(q.hard_m[idx], q.soft_m[idx], q.pavement_m[idx])
    trim = (q.pavement_m[idx] < 1.02) | (q.soft_m[idx] < 0.55)
    allowed = (
        sub.allowed(radius, high)
        & (q.pavement_m[idx] - radius > 0.60)
        & (~trim | (high < 0.18))
    )
    return within, clear, allowed


def screen(rows, data):
    xy = data["xy"][rows["site"]]
    with np.load(gf.FOLDER / "mesh.npz") as src:
        eyes = src["centerline"] + [0, 0, 1.32]
    target = np.asarray(groves.read(groves.PLAN)["plan"]["targets"]) - control.ORIGIN
    require(
        len(eyes) == 69960 and target.shape == (1, 3), "Missing driver eyes or target"
    )
    return brush.summit_clear(
        eyes, target[0], xy, rows["low"], rows["high"], rows["radius"]
    )


def water(rows, data):
    xy = data["xy"][rows["site"]]
    return gf.lake(
        xy,
        rows["radius"],
        rows["low"],
        rows["high"],
        {"frame": control.FRAME, "archive": 43, "preview": groves.PINS[groves.PREVIEW]},
    )


def read_window():
    for file, pin in PINS.items():
        require(sha(file) == pin, f"Unregistered start input {file}")
    require(growth_limits.MANIFEST == R1, "Recheck the R1 exclusions")
    with np.load(sites.SITES) as raw:
        t = raw["timed"]
        ids = np.flatnonzero((t >= -15) & (t <= 55))
        data = {k: raw[k][ids] for k in raw.files}
    require(len(ids) == 4556, "Unregistered start extent")
    data["source"] = ids
    return data


def thin(rows, xy):
    radii = np.maximum(0.135, 0.46 * rows["width"])
    tree = cKDTree(xy)
    take = np.zeros(len(rows), bool)
    block = take.copy()
    rank = rows["visible"] + 0.23 * groves.roll(xy, 14)
    for i in np.lexsort((xy[:, 0], xy[:, 1], -rank)):
        if block[i]:
            continue
        take[i] = True
        near = np.asarray(tree.query_ball_point(xy[i], radii[i] + radii.max()))
        dist = np.linalg.norm(xy[near] - xy[i], axis=1)
        block[near[dist <= radii[i] + radii[near]]] = True
    return take


def adjacent(xy):
    """Check the actual additive pilot used for comparison, separately from B43."""
    from integrations import growth_mix

    require(sha(COMPARISON) == COMPARISON_PIN, "Start comparison ticket changed")
    nearby = {}
    for layer in groves.read(COMPARISON)["layers"]:
        path = Path(layer["file"])
        require(sha(path) == layer["sha256"], "Changed comparison plant layer")
        roots = growth_mix.positions(path)
        local = roots[((roots > xy.min(0) - 6) & (roots < xy.max(0) + 6)).all(1)]
        nearby[layer["name"]] = np.minimum(6.0, cKDTree(local).query(xy)[0])
    return nearby


def build():
    print(NOTICE, flush=True)
    d = read_window()
    xy = d["xy"]
    terrain = d["terrain"]
    near, sight, report = hollow(xy)
    q = growth_limits.load().query(xy)
    old = original(xy, groves.read(groves.PREVIEW))
    t = d["timed"]
    state = np.full(len(t), "candidate", dtype="U20")

    def reject(mask, reason):
        state[(state == "candidate") & mask] = reason

    within, clear = limits(t, np.zeros(len(t)), near, sight)
    reject(~within, "boundary")
    reject(~clear, "hollow")
    reject(
        ~np.isin(terrain[:, 3], [1, 2, 3])
        | (np.hypot(*terrain[:, 1:3].T) >= np.tan(np.deg2rad(55))),
        "rock_or_steep",
    )
    reject((q.hard_m <= 0.21) | (q.pavement_m <= 0.80), "civil")
    reject(~np.isin(d["habitat"], ["scrub", "wood"]), "urban_or_unmapped")
    reject(~old, "parent")
    neighbours = adjacent(xy)
    for name, dist in neighbours.items():
        reject(dist <= (0.45 if name == "groves" else 0.32), "comparison")
    ok, evidence = survey(xy, terrain[:, 0])
    reject(~(ok & (np.abs(d["residual"]) < 0.16)), "local_survey")
    print("Evidence", Counter(state.tolist()), flush=True)
    ids = np.flatnonzero(state == "candidate")
    rows, yaw = shape(d, ids, q.pavement_m, q.soft_m, evidence)
    stem_table = fit.roots()
    with growth_surface.open_surface(directory=HOME / "sampler") as query:
        direct = query(xy[ids], full=True)
        require(
            np.allclose(direct, terrain[ids], atol=1.0e-6, rtol=0),
            "Display TIN has moved",
        )
        hit = fit.fit(query, xy[ids], direct, rows, yaw, stem_table)
        within, clear, allowed = clearance(d, rows, q, near, sight)
        retry = ~(hit & within & clear & allowed)
        if retry.any():
            # Shrink only if the new complete tilted envelope and every buried
            # foot pass. No writeback to terrain, no flattening of the hollow.
            small = rows[retry].copy()
            small["width"] = np.minimum(0.29, small["width"] * 0.76)
            small["scale"] = np.minimum(0.28, small["scale"])
            small["type"] = fit.COVER
            small["visible"] = small["scale"] * sp.PALETTE[sp.COVER].visible_m
            small["role"] = "low"
            hit[retry] = fit.fit(
                query, xy[ids[retry]], direct[retry], small, yaw[retry], stem_table
            )
            rows[retry] = small
    within, clear, allowed = clearance(d, rows, q, near, sight)
    state[ids[~hit]] = "contact"
    state[ids[hit & ~within]] = "boundary"
    state[ids[hit & within & ~clear]] = "hollow"
    state[ids[hit & within & clear & ~allowed]] = "clearance"
    rows = rows[hit & within & clear & allowed]
    for reason, condition in [
        ("summit", lambda r: screen(r, d)),
        ("spacing", lambda r: thin(r, xy[r["site"]])),
        ("lake", lambda r: water(r, d)),
    ]:
        require(len(rows) > 0, "No qualified Nagao patches")
        keep = condition(rows)
        state[rows["site"][~keep]] = reason
        rows = rows[keep]
    state[rows["site"]] = "trial"
    require(
        np.array_equal(np.flatnonzero(state == "trial"), rows["site"])
        and not (state == "candidate").any(),
        "Missing disposition",
    )
    return (
        {
            "rows": rows,
            "state": state,
            "near": near,
            "sight": sight,
            "evidence": evidence,
            **{"gap_" + k: v for k, v in neighbours.items()},
        },
        report,
        d,
        q,
    )


def review_buffer(bundle, data, q):
    """Retain the wider historical event margin as well as the R1 exclusions."""
    from integrations import art_review

    *_, holds = art_review.bind()
    rows = bundle["rows"]
    idx = rows["site"]
    xy = data["xy"][idx]
    event = np.full(len(idx), np.inf)
    for shapes, margin in holds.values():
        require(margin == 2.0, "Unexpected event or layby buffer")
        distance = sh.distance(sh.points(xy), sh.union_all(shapes))
        event = np.minimum(event, distance - rows["radius"])
    verge = q.pavement_m[idx] - rows["radius"]
    keep = (event > 2.0) & (verge > 0.78)
    bundle["state"][idx[event <= 2.0]] = "event"
    bundle["state"][idx[verge <= 0.78]] = "verge"
    bundle["rows"] = rows[keep]
    bundle["event_m"] = event[keep]
    return bundle


def records(rows, xy):
    out = []
    for r in rows:
        item = fit.pack_row(r, xy[r["site"]], control.ORIGIN[2])
        item[0] = item[0].replace("growth-", "start-", 1)
        out.append(item)
    require(
        len(out) == len({v[0] for v in out})
        and all(len(v) == 16 and v[14] == "grass" and v[1] in FORMS for v in out),
        "Unexpected form or duplicate",
    )
    return out


def audit(bundle, d, q):
    rows = bundle["rows"]
    ix = rows["site"]
    require(
        len(rows) > 0
        and np.array_equal(ix, np.flatnonzero(bundle["state"] == "trial")),
        "Missing or duplicate disposition",
    )
    require(
        all(t.all() for t in clearance(d, rows, q, bundle["near"], bundle["sight"])),
        "Start window, hollow or civil infringement",
    )
    require(
        (q.pavement_m[ix] - rows["radius"] > 0.78).all()
        and (bundle["event_m"] > 2.0).all()
        and (rows["embed_min"] >= 0.00599).all()
        and (rows["embed_max"] <= 0.23001).all(),
        "Detached roots or reserved verge",
    )
    require(
        all(
            (v[ix] > (0.45 if k == "gap_groves" else 0.32)).all()
            for k, v in bundle.items()
            if k.startswith("gap_")
        ),
        "Adjacent root",
    )
    # Report the original warning, never modify or pretend to pass the guard.
    held = ~brush.guard(
        d["guide"][ix], d["timed"][ix], rows["radius"], d["left"][ix], []
    )
    require(held.all(), "Trial outside original hold")
    require(thin(rows, d["xy"][ix]).all(), "Crowded grass")
    return int(held.sum())


def publish(bundle, report, d, q, output):
    review_buffer(bundle, d, q)
    held = audit(bundle, d, q)
    rows = bundle["rows"]
    i = rows["site"]
    t = d["timed"][i]
    r = rows["radius"]
    transformed = records(rows, d["xy"])
    output.mkdir(exist_ok=True, parents=True)
    field = output / "start.jsonl"
    table = output / "start.npz"
    with field.open("x", encoding="utf8", newline="\n") as out:
        for item in transformed:
            out.write(json.dumps(item, allow_nan=False, separators=(",", ":")) + "\n")
    require(
        [json.loads(s) for s in field.read_bytes().splitlines()] == transformed,
        "Start readback changed",
    )
    with table.open("xb") as out:
        np.savez_compressed(out, source=d["source"], **bundle)
    receipt = {
        "warning": NOTICE,
        "legacy_brush_guard_holds": held,
        "frame": control.FRAME,
        "origin": control.ORIGIN,
        "sha256": sha(field),
        "ledger_sha256": sha(table),
        "source": sha(Path(__file__)),
        "civil": R1,
        "comparison": COMPARISON_PIN,
        "inputs": {p.as_posix(): pin for p, pin in PINS.items()},
        "left": int(d["left"][i].sum()),
        "right": int((~d["left"][i]).sum()),
        "survey": report,
        "disposition": dict(Counter(bundle["state"].tolist())),
        "count": len(rows),
        "templates": dict(Counter(item[1] for item in transformed)),
        "lod0_triangles": sum(sp.PALETTE[item[1]].triangles[0] for item in transformed),
        "eyes": 69960,
        "open_lake": 30116,
        "left_11691": 29,
        "left_13793": 504,
        "nominal_visible_10_50_90_m": np.percentile(
            rows["visible"], [10, 50, 90]
        ).tolist(),
        "outer_timed_extent_m": [float(min(t - r)), float(max(t + r))],
        "min_margin_m": {
            "hollow_points": float((bundle["near"][i] - r).min()),
            "hollow_approach_hull": float((bundle["sight"][i] - r).min() + 1.8),
            "pavement": float((q.pavement_m[i] - r).min()),
            "event": float(bundle["event_m"].min()),
            "hard": float((q.hard_m[i] - r).min()),
            "soft": float((q.soft_m[i] - r).min()),
            "inside_hold": float((abs(t - 21) - r).min()),
            "min_foot_depth": float(rows["embed_min"].min()),
        },
        "v2_min_root_separation_capped_at_6m": {
            k: float(v[i].min()) for k, v in bundle.items() if k.startswith("gap_")
        },
    }
    with (output / "start.json").open("x", encoding="utf8", newline="\n") as out:
        json.dump(receipt, out, indent=2, allow_nan=False)
        out.write("\n")
    print(field, len(rows), sha(field), receipt["disposition"], flush=True)


def verify(output):
    """Recompute all dispositions from the two surveys and the exact display TIN."""
    receipt = groves.read(output / "start.json")
    field = output / "start.jsonl"
    table = output / "start.npz"
    require(
        receipt["sha256"] == sha(field)
        and receipt["ledger_sha256"] == sha(table)
        and receipt["warning"] == NOTICE
        and receipt["civil"] == R1,
        "Start receipt changed",
    )
    bundle, report, d, q = build()
    review_buffer(bundle, d, q)
    held = audit(bundle, d, q)
    require(
        held == receipt["legacy_brush_guard_holds"] == receipt["count"]
        and report == receipt["survey"],
        "Hold or observation mismatch",
    )
    with np.load(table) as archive:
        require(
            all(np.array_equal(archive[k], v) for k, v in bundle.items())
            and np.array_equal(archive["source"], d["source"]),
            "Start ledger changed",
        )
    require(
        [json.loads(s) for s in field.read_bytes().splitlines()]
        == records(bundle["rows"], d["xy"]),
        "Start transforms changed",
    )
    print("Start replay passed", held, "legacy holds still flagged", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HOME)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify(args.output)
    else:
        require(not any(args.output.glob("start.*")), "Choose a fresh start folder")
        publish(*build(), args.output)


if __name__ == "__main__":
    main()
