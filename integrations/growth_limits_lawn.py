"""Preview-only contour-aligned low grass in five survey windows on R1."""

import argparse
import json
from collections import Counter

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import growth_field as field
from integrations import growth_limits as gl
from integrations import growth_limits_lawn_sites as source
from integrations import growth_limits_turf as tuft
from touge.acr import _require
from touge.project import sha

SITES = source.ROOT / "sites.npz"
PIN = "b36881b1e9f5c53096b7eb6b03001b1aa09610f9ee7f582b89858643c4ec1536"
ROW = np.dtype([*field.fit.ROW.descr, ("across", "f8")])
BATCH = 900
PAD = 0.0151
NOTICE = "Preview only. Nagao is a review exception to the timing hold, preserving the depression and view margins. Other areas follow ordinary R1 and brush guards."


def inputs():
    _require(
        sha(SITES) == PIN
        and sha(source.V4) == source.V4_PIN
        and sha(source.TURF) == source.TURF_PIN,
        "Changed lawn survey or parent",
    )
    with np.load(SITES) as doc:
        _require(doc["version"].item() == source.VERSION, "Changed lawn windows")
        data = dict(doc)
    _require(
        (data["gap"] > 0.24).all() and (abs(data["signal"][:, 1]) <= 0.24).all(),
        "Stale spacing or terrain",
    )
    return data


def scale(rot, vertices, width, across, target):
    # Reserve enough headroom for the uphill tips before scaling upright growth.
    use = vertices[:, 2] > 0
    lift = (rot[:, 2, :2] * np.c_[width, across]) @ vertices[use, :2].T
    rise = rot[:, 2, 2:3] * vertices[use, 2]
    size = ((target[:, None] - lift) / rise).min(1)
    return np.round(np.clip(size, 0.32, 0.88), 8)


def inclined(grad, seed, step, limit):
    # Long axis follows the contour to keep useful cover on steep slopes.
    grade = np.linalg.norm(grad, axis=1)
    bearing = np.arctan2(grad[:, 0], grad[:, 1])
    yaw = (
        bearing
        + (seed[:, 0] - 0.5) * np.clip(0.074 / np.maximum(grade, 0.01), 0.13, 4.5)
        + step * np.pi
    )
    width = np.minimum(0.80 + 0.45 * seed[:, 1], (limit - 0.020) / 0.68)
    width *= (0.99, 0.89, 0.73, 0.55, 0.36, 0.21)[step]
    slope = grade / np.hypot(1.0, grade)
    across = np.minimum(width, (0.16 + 0.025 * seed[:, 2]) / np.maximum(slope, 0.04))
    across *= (1.0, 0.83, 0.73, 0.70, 0.69, 0.76)[step]
    return yaw, np.round(width, 8), np.round(across, 8)


def fit(query, d, vertices, roots):
    xy = d["xy"]
    floor = d["terrain"][:, 0]
    cap = d["cap"]
    _require(
        np.allclose(query(xy, full=True), d["terrain"], atol=1e-6, rtol=0),
        "Ground registration changed",
    )
    seed = np.random.default_rng(426121).uniform(size=(len(xy), 3))
    state = np.zeros(len(xy), bool)
    out = np.zeros(len(xy), ROW)
    out["site"] = np.arange(len(xy))
    out["role"] = "mow"
    ring = np.array([[1, 0], [0, 1], [-1, 0], [0, -1]])
    for step in range(6):
        missing = np.flatnonzero(~state)
        for lo in range(0, len(missing), BATCH):
            i = missing[lo : lo + BATCH]
            p = xy[i]
            z = floor[i]
            arm = np.maximum(0.07, np.minimum(0.29, 0.38 * cap[i]) * (1 - 0.11 * step))
            probe = p[:, None] + arm[:, None, None] * ring
            heights = query(probe.reshape(-1, 2)).reshape(-1, 4)
            grad = np.nan_to_num(heights - z[:, None]) @ ring / (2 * arm[:, None])
            ok = np.isfinite(heights).all(1) & (np.linalg.norm(grad, axis=1) < 1.428)
            angle, w, a = inclined(grad, seed[i], step, cap[i])
            quat = np.round(
                Rotation.from_matrix(field.gf.tangent(grad, angle)).as_quat(), 8
            )
            rot = Rotation.from_quat(quat).as_matrix()
            sz = scale(rot, vertices, w, a, 0.140 + 0.022 * seed[i, 1])
            basis = (rot * np.c_[w, a, sz][:, None, :]).transpose(0, 2, 1) * [1, -1, 1]
            local = vertices @ basis
            radius = np.linalg.norm(local[:, :, :2], axis=2).max(1) + PAD
            top = local[:, :, 2].max(1) + PAD
            ok &= (w >= 0.115) & (a >= 0.103) & (radius < cap[i]) & (top <= 0.1798)
            depth = tuft.contacts(query, p, z, basis, roots)
            sink = np.maximum(0.002, 0.010 - depth.min(1))
            pivot = np.round(z + tuft.ORIGIN_Z - sink, 8) - tuft.ORIGIN_Z
            depth += z[:, None] - pivot[:, None]
            ok &= (
                (depth.min(1) >= 0.006)
                & (depth.max(1) <= 0.10)
                & (sink < 0.04)
                & (sink < sz * 0.08)
            )
            low = pivot + local[:, :, 2].min(1) - PAD
            for key, value in {
                "quat": quat,
                "width": w,
                "across": a,
                "scale": sz,
                "radius": radius,
                "pivot": pivot,
                "low": low,
                "high": pivot + top,
                "visible": top - sink,
                "embed_min": depth.min(1),
                "embed_max": depth.max(1),
            }.items():
                out[key][i[ok]] = value[ok]
            state[i[ok]] = True
        print("Fitted", step + 1, state.sum(), flush=True)
    return out[state]


def spacing(rows, d):
    xy = d["xy"][rows["site"]]
    # Keep crowns overlapping but no coincident bases.
    pairs = cKDTree(xy).query_pairs(0.19, output_type="ndarray")
    if not len(pairs):
        return rows
    i, j = pairs.T
    return np.delete(
        rows, np.unique(np.where(rows["radius"][i] < rows["radius"][j], i, j)), axis=0
    )


def clip(rays, box):
    """Broad phase only. A parallel line misses if it lies outside any slab."""
    lo, hi = box
    u, v = np.zeros(len(rays)), np.ones(len(rays))
    keep = np.ones(len(rays), bool)
    for i in range(3):
        start = rays[:, 0, i]
        delta = rays[:, 1, i] - start
        nz = delta != 0
        keep &= nz | ((start >= lo[i]) & (start <= hi[i]))
        a = np.divide(lo[i] - start, delta, out=np.zeros(len(start)), where=nz)
        b = np.divide(hi[i] - start, delta, out=np.ones(len(start)), where=nz)
        u = np.maximum(u, np.minimum(a, b))
        v = np.minimum(v, np.maximum(a, b))
    return keep & (u <= v + 1.0e-12)


def intersections(rays, bounds):
    affected = np.zeros(len(bounds), bool)
    cell = np.floor(bounds[:, :2] / 8).astype(int)
    for coord in np.unique(cell, axis=0):
        i = np.flatnonzero((cell == coord).all(1))
        b = bounds[i]
        reach = b[:, 4:] + 0.251
        lower = np.column_stack([b[:, :2] - reach, b[:, 2] - 0.251]).min(0)
        upper = np.column_stack([b[:, :2] + reach, b[:, 3] + 0.251]).max(0)
        visible = clip(rays, (lower, upper))
        if visible.any():
            affected[i] = tuft.sight(rays[visible], b)
    return affected


def guard(d, rows, limits):
    xy = d["xy"]
    i = rows["site"]
    r = rows["radius"]
    p = xy[i]
    allowed = limits.allowed(p, r, rows["high"] - rows["pivot"])
    ok = field.brush.guard(d["guide"][i], d["timed"][i], r, d["left"][i], [])
    start = d["zone"][i] == "nagao"
    if start.any():
        gap, sight, _ = source.start.hollow(p[start])
        inside, clear = source.start.limits(d["timed"][i][start], r[start], gap, sight)
        ok[start] = (
            inside
            & clear
            & source.start.original(
                p[start], source.start.groves.read(source.start.groves.PREVIEW)
            )
        )
    _require(allowed.all(), "Civil overlap")
    rows = rows[ok]
    state = np.full(len(xy), "trial", dtype="U12")
    bundle = source.start.review_buffer(
        {"rows": rows, "state": state}, d, limits.query(xy)
    )
    rows = bundle["rows"]
    area = float(bundle["event_m"].min())
    state = np.zeros(len(xy), np.uint8)
    rows = field.protect(d, rows, state)
    _require(sha(tuft.RAYS) == tuft.RAYS_PIN, "Changed ray registration")
    rays = np.fromfile(tuft.RAYS, "<f8").reshape(-1, 2, 3)
    _require(len(rays) == sum(tuft.BATCHES), "Missing protected rays")
    i = rows["site"]
    bounds = np.c_[
        xy[i], rows["low"] + tuft.ORIGIN_Z, rows["high"] + tuft.ORIGIN_Z, rows["radius"]
    ]
    hits = intersections(rays, bounds)
    print("Sight", len(rows), int(hits.sum()), flush=True)
    return rows[~hits], area


def records(rows, d):
    result = []
    for row in rows:
        item = field.fit.pack_row(row, d["xy"][row["site"]], tuft.ORIGIN_Z)
        item[0] = "lawn-" + item[0].removeprefix("growth-")
        item[1] = tuft.MODEL
        item[11] = float(row["across"])
        item[14:] = ["grass", "mow"]
        result.append(item)
    return result


V5 = tuft.HOME / "v5/ticket.json"
V5_PIN = "cb00bb6b2bd5e0e96e00c800b3037e1aa23fdd209b046769dd8cf438ed3c7b50"


def proximity(d):
    from pathlib import Path

    v5 = tuft.checked(V5, V5_PIN)
    earlier = tuft.checked(source.V4, source.V4_PIN)
    stored = {a["sha256"] for a in earlier["layers"]} | {source.TURF_PIN}
    xy = d["xy"]
    gap = d["gap"].copy()
    for a in v5["layers"]:
        path = Path(a["file"])
        _require(sha(path) == a["sha256"], "Changed v5 placement")
        if a["sha256"] in stored:
            continue
        nearest = cKDTree(tuft.growth_mix.positions(path)).query(xy)[0]
        gap = np.minimum(gap, nearest)
    return gap


def inspect(query, d, rows, model, vertices, roots):
    items = records(rows, d)
    names = set()
    shallow = np.inf
    deep = -np.inf
    count = 0
    for lo in range(0, len(items), BATCH):
        sub = slice(lo, lo + BATCH)
        _, _, frames, box, error = tuft.audit.field(
            items[sub], names, {tuft.MODEL: vertices}
        )
        group = rows[sub]
        _require(
            (error <= 0).all() and (box[:, 2] >= group["low"] + tuft.ORIGIN_Z).all(),
            "Understated envelope",
        )
        _require(
            np.allclose(d["xy"][group["site"]], frames[:, :2], rtol=0, atol=1.0e-8),
            "Anchor shifted",
        )
        depth = tuft.contacts(
            query,
            frames[:, :2],
            frames[:, 2] - tuft.ORIGIN_Z,
            frames[:, 3:].reshape(-1, 3, 3),
            roots,
        )
        _require(
            (depth >= 0.006).all() and (depth <= 0.10).all(), "Missing terrain contact"
        )
        shallow = min(shallow, depth.min())
        deep = max(deep, depth.max())
        count += depth.size
    i = rows["site"]
    xy = d["xy"][i]
    q = model.query(xy)
    top = rows["high"] - rows["pivot"]
    r = rows["radius"]
    _require(
        (top <= 0.18).all() and q.allowed(r, top).all(), "Height or civil conflict"
    )
    _require(((r < d["cap"][i]) & (q.pavement_m - r > 0.82)).all(), "Changed reach")
    for window, poly, _ in source.polygons(field.control.path()):
        group = d["zone"][i] == window
        if group.any():
            points = sh.points(xy[group])
            _require(
                sh.covers(poly, points).all()
                and (sh.distance(points, poly.boundary) > r[group]).all(),
                "Escaped aerial window",
            )
    parent = d["gap"][i].min()
    spacing = cKDTree(xy).query(xy, k=2)[0][:, 1].min()
    _require(parent > 0.24 and spacing >= 0.19, "Reused planting site")
    return items, {
        "count": len(items),
        "windows": dict(Counter(d["zone"][i])),
        "contact_samples": count,
        "basal_depth_m": [shallow, deep],
        "max_padded_height_m": top.max(),
        "min_hard_after_reach_m": (q.hard_m - r).min(),
        "min_pavement_after_reach_m": (q.pavement_m - r).min(),
        "min_root_spacing_m": spacing,
        "min_prior_spacing_m": parent,
        "peak_radius_m": r.max(),
        "max_abs_plane_error_m": abs(d["signal"][i, 1]).max(),
        "min_direct_ground_returns": int(d["signal"][i, 0].min()),
    }


def write(folder, tag, items, summary):
    file = folder / (tag + ".jsonl")
    receipt = folder / (tag + ".json")
    if tag == "lawn-nagao":
        summary["warning"] = NOTICE
        for item in items:
            item[0] = "lawn-nagao-" + item[0].removeprefix("lawn-")
    with file.open("x", encoding="utf8", newline="\n") as f:
        for item in items:
            f.write(json.dumps(item, separators=(",", ":"), allow_nan=False) + "\n")
    summary.update(
        name=tag,
        template=tuft.MODEL,
        layer="grass",
        role="mow",
        base=gl.VERSION,
        preview=V5_PIN,
        prior_turf=source.TURF_PIN,
        sites=PIN,
        windows_pin=source.VERSION,
        asset=tuft.KIT_PIN,
        rays=tuft.RAYS_PIN,
        sightline_counts=tuft.BATCHES,
        intersections=0,
        sha256=sha(file),
    )
    with receipt.open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    print(tag, len(items), summary["sha256"], summary["windows"], flush=True)


def generate(folder):
    tags = ("lawn", "lawn-nagao")
    _require(
        not any((folder / (a + b)).exists() for a in tags for b in (".jsonl", ".json")),
        "Refusing to replace a preview",
    )
    d = inputs()
    d["gap"] = proximity(d)
    keep = d["gap"] > 0.24
    d = {k: v[keep] for k, v in d.items() if k != "version"}
    model = gl.load()
    vertices, roots = tuft.geometry()
    print("Ready", len(keep), int(keep.sum()), flush=True)
    files = []
    with tuft.growth_surface.open_surface(directory=folder / "fit") as query:
        rows = spacing(fit(query, d, vertices, roots), d)
        rows, min_event = guard(d, rows, model)
        nagao = d["zone"][rows["site"]] == "nagao"
        for tag, mask in zip(tags, (~nagao, nagao), strict=True):
            _require(mask.any(), "Missing expected window")
            items, report = inspect(query, d, rows[mask], model, vertices, roots)
            report["all_events_and_layby_lower_bound_m"] = min_event
            files.append((tag, items, report))
    for tag, items, report in files:
        write(folder, tag, items, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="lawn")
    name = parser.parse_args().name
    _require(name.isascii() and name.replace("-", "").isalnum(), "Invalid review name")
    generate(source.ROOT.parent / name)
