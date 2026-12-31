"""Optional cut-bank margins and understory for the timed E interval.

Inputs are the registered viewer, ground and survey in local ENU metres.
The only serialization to Stage IR is at the boundary of this module.
"""

import json
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_banks as banks
from integrations import growth_bend_review as bend
from integrations import growth_field as field
from integrations import growth_hills_views as sight
from integrations import growth_limits as civil
from integrations import growth_openings as oc
from integrations import growth_sites as sites
from integrations import growth_weave as weave
from integrations import sector_e_mask as masks
from integrations import sector_e_review as review
from integrations import sky_bamboo_guard as guard
from integrations.growth_audit_evidence import COVER, SHAPE, VIEW, mapped
from integrations.growth_sites import require
from integrations.growth_surface import open_surface
from touge import art_boundary
from touge.project import sha

ORIGIN = np.array(field.control.ORIGIN)
ROOT = review.OUT
# Spacing is about roots. A canopy may overhang understory.
MINIMUM = {"grass": 0.285, "brush": 0.36, "trunks": 0.65, "hedges": 0.46, "mats": 0.41}
NEW_SPACING = 0.70
BORDER = 0.8
PAD = 0.004  # additional to the 15 mm geometry padding
V9 = guard.art.V9 / "index.json"
DRIVE = field.control.WEB / "art-pass/7171951259e27c59/drive.bin"


def subset(d, take):
    return {k: a[take] for k, a in d.items()}


def population():
    review.check(V9, guard.art.V9_SHA)
    doc = json.loads(V9.read_bytes())
    require(
        doc["frame"] == review.FRAME
        and np.allclose(doc["origin"], ORIGIN, atol=1e-7, rtol=0)
        and doc["id"] == "bceeb93f22d4a11d"
        and doc["stride"] == guard.DTYPE.itemsize,
        "Unregistered viewer",
    )
    require(
        doc["models"][24:]
        == [
            "touge_hedge_bamboo",
            "touge_hedge_coppice",
            "touge_mat_skirt",
            "touge_mat_leaf",
            "touge_mat_straw",
        ],
        "Changed model codes",
    )
    pieces = []
    for key, n in (("parent", 26632), ("proposal", 1216033), ("habitat", 24459)):
        count = 0
        for cell in doc[key]["cells"]:
            rows = np.frombuffer(guard.packet(cell), dtype=guard.DTYPE)
            require(
                len(rows) == cell["n"] and (rows["model"] < 29).all(), "Incomplete cell"
            )
            pieces.append(rows)
            count += len(rows)
        require(count == n, "Population drift")
    return np.concatenate(pieces)


def old_distances(xy, old):
    model = old["model"]
    all_points = old["xyz"][:, :2]
    lo = xy.min(0) - 5
    hi = xy.max(0) + 5
    local = ((all_points >= lo) & (all_points <= hi)).all(1)
    # All comparisons are below one metre. Retain a conservative 5 m ceiling.
    tags = np.searchsorted([8, 11, 24, 26], model, side="right")
    columns = []
    for index in range(len(MINIMUM)):
        p = all_points[local & (tags == index)]
        columns.append(np.minimum(5, cKDTree(p).query(xy)[0]))
    return np.stack(columns, axis=1)


def free(d):
    return (d > np.array(list(MINIMUM.values())) + PAD).all(1)


def ownership(timed):
    return (timed >= review.START) & (timed < review.END)


def select_samples(obs, trial, main, optional, eyes):
    return (
        (obs["reason"] == 0)
        & (obs["signals"] & 12 != 0)
        & (obs["protection"] == 0)
        & (trial == 5)
        & (main["flags"] & 514 == 0)
        & (optional["flags"] & 514 == 0)
        & (eyes["seen"] != 0)
    )


def probes():
    for path in review.PINS:
        review.check(path)
    src = review.SOURCE
    axis = np.load(src / "axis.npy")
    selected = ownership(axis[:, 2])
    en = np.memmap(src / "samples.bin", dtype="<f4", mode="r", shape=(*SHAPE, 2))[
        selected
    ]
    obs = np.load(src / "evidence.npy", mmap_mode="r")[selected]
    trial = np.load(src / "trial.npy", mmap_mode="r")[selected]
    eyes = mapped(review.MAIN / "view.bin", VIEW)[selected]
    allowed = select_samples(
        obs,
        trial,
        mapped(review.MAIN / "coverage.bin", COVER)[selected],
        mapped(review.PAIR / "coverage.bin", COVER)[selected],
        eyes,
    )
    i, j, k = np.where(allowed)
    pts = en[allowed].astype(float)
    # Global thirds of a metre with jitter, independent of sector or bin seams.
    # Keep only the closest third to the original sample and four neighbours.
    tile = np.floor(3 * (pts + ORIGIN[:2])).astype(int)
    offset = np.array([[0, 0], [-1, 0], [1, 0], [0, -1], [0, 1]])
    cells = np.unique((tile[:, None] + offset).reshape(-1, 2), axis=0)
    noise = banks.hills.noise
    xy = (cells + 0.12 + 0.76 * np.c_[noise(cells, 711), noise(cells, 376)]) / 3
    xy = np.round(xy - ORIGIN[:2], 5)
    distance, index = cKDTree(pts).query(xy)
    active = distance < 0.45
    hit = index[active]
    exposed = eyes["plant"][allowed] == 0
    return {
        "xy": xy[active],
        "gap_m": distance[active],
        "exposed": exposed[hit],
        "seed_guide": axis[selected, 0][i[hit]],
        "seed_left": j[hit] == 0,
        "seed_offset": k[hit] * 0.5 + 0.25,
        "seed_habitat": obs["habitat"][allowed][hit],
    }


def survey(query, seeds, limits, counts):
    xy = seeds["xy"]
    terrain = query(xy, full=True)
    grid, records = sites.read_evidence()
    absolute = xy + ORIGIN[:2]
    residual, support = sites.observations(
        absolute, terrain[:, 0] + ORIGIN[2], grid, records
    )
    key = grid.index(absolute)
    good = (key >= 0) & records["ok"][key]
    local = np.array([records[k][key] for k in ("low", "middle", "upper")]).T
    good &= (records["rms"][key] < 0.20) & (local[:, :2].max(1) >= 3)
    good &= (
        (np.abs(residual) < 0.265)
        & (support[:, 0] >= 4)
        & (support[:, 1:3].max(1) >= 2)
    )
    good &= np.isfinite(terrain).all(1) & np.isin(terrain[:, 3], [1, 2])
    good &= np.linalg.norm(terrain[:, 1:3], axis=1) < 1.40
    counts["terrain_and_direct"] = int(good.sum())
    d = subset(
        {
            **seeds,
            "terrain": terrain,
            "residual": residual,
            "local": local,
            "obs": support,
        },
        good,
    )
    xy = d["xy"]
    station = art_boundary.station(np.c_[xy, d["terrain"][:, 0]], field.control.path())
    times = np.array(json.loads(review.TIMING.read_bytes())["samples"])
    timed = np.interp(station.guide, *times.T)
    review.check(field.gf.ZONES, sites.brush_survey.MOE)
    names = sites.brush_survey.labels(
        json.loads(field.gf.ZONES.read_bytes()), xy + ORIGIN[:2]
    )
    q = limits.query(xy)
    d.update(
        habitat=field.palette.habitat_groups(names),
        guide=station.guide,
        timed=timed,
        distance=station.distance,
        left=station.left > 0,
        hard_m=q.hard_m,
        soft_m=q.soft_m,
        pavement_m=q.pavement_m,
    )
    valid = (
        ownership(timed)
        & (np.abs(station.guide - d["seed_guide"]) < 5)
        & (d["left"] == d["seed_left"])
    )
    valid &= (station.distance < 30) & (q.pavement_m > 0.78)
    valid &= ~np.isin(d["habitat"], ["managed", "unknown"])
    valid &= field.eligible(d, q.hard_m)[0] == 0
    counts["registered_and_eligible"] = int(valid.sum())
    return subset(d, valid)


def design(d, idx, step):
    """Broken lobes with high foliage inside and a short, ragged contour fringe."""
    kind, _, _, yaw = weave.shape(d, idx, 0)
    xy = d["xy"][idx]
    delta = d["pavement_m"][idx]
    guide = d["guide"][idx]
    slope = d["terrain"][idx, 1:3]
    grade = np.linalg.norm(slope, axis=1)
    u = banks.hills.noise(xy * 16, 947)
    swath = (
        0.5
        + 0.23 * np.sin(0.63 * delta + 0.54 * guide)
        + 0.17 * np.cos(0.42 * delta - 0.21 * guide)
        + 0.1 * np.sin(1.14 * delta - 0.12 * guide)
    )
    short = (delta < 1.42) | (d["soft_m"][idx] < 0.8) | (d["hard_m"][idx] < 0.73)
    mature = (d["local"][idx, 1] >= 3) & (d["obs"][idx, 2] >= 3)
    leaf = (
        (~short)
        & mature
        & (kind != "Straw")
        & ((swath + 0.46 * u > 0.50) | (d["habitat"][idx] == "wood"))
    )
    kind = np.where(leaf, "Leaf", np.where(kind == "Straw", "Straw", "Skirt"))
    # Breaks on steep lips are narrow. The broader drifts are for deeper ground.
    broad = np.clip((delta - 2) / 8, 0, 1)
    w = (0.47 + 0.19 * u + 0.16 * swath + 0.49 * broad) * (
        1 - 0.34 * np.clip(grade - 0.42, 0, 1)
    )
    w = np.where(short, 0.26 + 0.12 * u, w)
    scale = np.where(
        leaf,
        0.50 + 0.24 * swath + 0.22 * u + 0.48 * broad,
        0.68 + 0.32 * swath + 0.42 * u,
    )
    scale = np.where(short, 0.48 + 0.17 * u, scale)
    # ESU horizontal direction perpendicular to the EN uphill vector.
    yaw = np.where(
        grade > 0.55,
        np.arctan2(slope[:, 0], slope[:, 1])
        + (u - 0.5) * 1.36
        + np.pi * (banks.hills.noise(xy, 672) > 0.5),
        yaw,
    )
    return kind, w * (0.67 if step else 1), scale * (0.70 if step else 1), yaw


def fit(query, d):
    idx = np.arange(len(d["xy"]))
    kit = weave.models()
    rows = np.concatenate(
        [
            weave.fit_group(query, kit, d, idx[j : j + 6000], distribution=design)
            for j in range(0, len(idx), 6000)
        ]
    )
    return rows


def prepare():
    seeds = probes()
    counts = {"seeds": len(seeds["xy"])}
    old = population()
    dist = old_distances(seeds["xy"], old)
    del old
    seeds = subset(dict(seeds, prior=dist), free(dist))
    counts["free"] = len(seeds["xy"])
    limits = civil.load()
    with open_surface(directory=ROOT / "sampler") as query:
        d = survey(query, seeds, limits, counts)
        print(counts, flush=True)
        rows = fit(query, d)
        counts["fit"] = len(rows)
    print("All LOD contact", len(rows), flush=True)
    return counts, d, rows


def expanded_targets(path, stations=bend.APPROACHES):
    here = (np.asarray(stations)[:, None] + np.arange(-2, 2.01, 0.5)).ravel()
    m, side, h, distance = np.array(
        np.meshgrid(here, [-1.45, 0, 1.45], [0.4, 1.2], np.arange(10, 55.01, 0.5))
    ).reshape(4, -1)
    return np.stack(
        [bend.eye(path, m, -1.45, 1.4), bend.eye(path, m + distance, side, h)], axis=1
    )


def corridor(axis, xy, radius, heights=None):
    """Conservative horizontal sweep over complete road sections at every station.

    55 m of timed road spans the entire 40 m distance check here. Extend to
    include every forward centre within 47 horizontal metres, even at a bend.
    """
    from scipy.spatial import ConvexHull

    protect = np.zeros(len(xy), bool)
    if not len(xy):
        return protect
    centers = axis[:, 3:5]
    near = cKDTree(centers)
    tree = cKDTree(xy)
    pad = 0.055
    for i in np.flatnonzero(
        (axis[:, 2] >= review.START - 140) & (axis[:, 2] < review.END + 90)
    ):
        stop = (
            max(
                np.searchsorted(axis[:, 2], axis[i, 2] + 55, side="right"),
                max(near.query_ball_point(centers[i], 47.0)) + 1,
            )
            + 1
        )
        if i >= len(axis) - 1:
            break
        envelope = axis[i:stop, 6:10].reshape(-1, 2)
        reach = np.linalg.norm(envelope - centers[i], axis=1).max() + radius.max() + pad
        ids = np.array(tree.query_ball_point(centers[i], reach), int)
        ids = ids[~protect[ids]]
        if not len(ids):
            continue
        planes = ConvexHull(np.vstack([centers[i:stop], envelope])).equations
        gap = (xy[ids] @ planes[:, :2].T + planes[:, 2]).max(1) - radius[ids]
        possible = ids[gap <= pad]
        if heights is None or not len(possible):
            protect[possible] = True
            continue
        # A two-dimensional chord can pass *over* a down-bank or under
        # a raised shelf. For those cases test conservative 3D volumes.
        # Include all eyes across both lanes, bracket the documented ±1 m
        # road allowance and the 1.2 m high markers, and include the road
        # vertices between each pair of five-metre limits.
        eyes = np.vstack(
            [
                np.c_[axis[i, 6:10].reshape(2, 2), [axis[i, 5] + h] * 2]
                for h in (1.25, 1.55)
            ]
        )
        for j in range(i, min(len(axis), stop) - 1, 5):
            v = axis[j : min(j + 6, stop)]
            hull = np.vstack(
                [eyes]
                + [
                    np.c_[v[:, b : b + 2], v[:, 5] + h]
                    for b in (3, 6, 8)
                    for h in (-1.05, 1.30)
                ]
            )
            faces = ConvexHull(hull).equations
            z = faces[:, 2]
            local = xy[possible] @ faces[:, :2].T + faces[:, 3]
            local -= np.linalg.norm(faces[:, :2], axis=1) * radius[possible, None]
            local += np.minimum(
                heights[possible, 0, None] * z, heights[possible, 1, None] * z
            )
            touching = local.max(1) <= pad
            protect[possible[touching]] = True
            possible = possible[~touching]
            if not len(possible):
                break
    return protect


def clearance(d, r):
    ids = r["site"]
    radial = r["radius"] + PAD
    height = r["high"] - r["pivot"] + PAD
    q = civil.Clearance(*(d[k][ids] for k in ("hard_m", "soft_m", "pavement_m")))
    ok = q.allowed(radial, height)
    ok &= field.brush.guard(
        d["guide"][ids], d["timed"][ids], radial, d["left"][ids], []
    )
    ok &= d["distance"][ids] + radial < 30
    # Small operational buffer at shared ownership boundaries. No bin-level trim.
    ok &= (
        ownership(d["timed"][ids])
        & (d["timed"][ids] - review.START > BORDER)
        & (review.END - d["timed"][ids] > BORDER)
    )
    return ok


def screen(d, rows, counts):
    rows = rows[clearance(d, rows)]
    counts["civil_and_extent"] = len(rows)
    xy = d["xy"][rows["site"]]
    classes = oc.classify(ORIGIN[2], xy, rows, *oc.registered_rays())
    counts["ray_classes"] = np.bincount(classes, minlength=4).tolist()
    rows = rows[classes == 0]
    levels = np.c_[rows["low"], rows["high"]] + ORIGIN[2]
    mask = corridor(
        np.load(review.SOURCE / "axis.npy"),
        d["xy"][rows["site"]],
        rows["radius"],
        levels,
    )
    counts["road_hull_holds"] = int(mask.sum())
    rows = rows[~mask]
    review.check(DRIVE, bend.DRIVE)
    targets = expanded_targets(np.fromfile(DRIVE, "<f8").reshape(17491, 6))
    mask, _ = sight.cylinders(
        targets,
        d["xy"][rows["site"]],
        rows["low"] + ORIGIN[2] - 0.055,
        rows["high"] + ORIGIN[2] + 0.055,
        rows["radius"] + 0.055,
    )
    counts["raised_holds"] = int(mask.sum())
    return rows[~mask]


def choose(d, rows, counts):
    idx = rows["site"]
    xy = d["xy"][idx]
    # Bias towards supported samples with direct lines of sight. Maintain a
    # patchy transition into the low layer in front of the existing stand.
    score = (
        4 * d["exposed"][idx].astype(float)
        - 1.4 * d["gap_m"][idx]
        + 0.46 * banks.hills.noise(xy * 18, 581)
        + 0.4 * (rows["role"] == "Leaf")
        + 0.32 * np.minimum(1.0, d["prior"][idx].min(1))
        + 0.24 * np.sin(xy @ [0.73, -1.32])
    )
    probes = masks.probes()
    contacts = masks.pairs(probes, xy, rows, ORIGIN[2])
    # Break ties by the view, not just the number of opaque samples.
    ri, pi = contacts.T
    value = 1 + 7 * probes["exposed"][pi] + 2 * probes["near"][pi]
    weight = np.bincount(ri, weights=value, minlength=len(rows))
    keep = banks.select(
        xy,
        np.maximum(0.30, rows["radius"]) + 0.0015,
        score + 4.0 * weight,
        spacing=NEW_SPACING,
    )
    counts["spaced"] = int(keep.sum())
    # Deep companions which miss every clear measurement do little for the
    # field silhouette. Retain some near the driver for continuity.
    keep &= (weight > 0) | (d["pavement_m"][idx] < 8)
    counts["chosen"] = int(keep.sum())
    return rows[keep]


def execute(d, rows, counts):
    rows = choose(d, screen(d, rows, counts), counts)
    require(len(rows) > 0, "No safe roots")
    state = np.zeros(len(d["xy"]), dtype=np.uint8)
    clear = field.protect(d, rows, state)
    counts["redundant_ray_holds"] = len(rows) - len(clear)
    return clear


def encode(d, r):
    from scripts import growth_view

    records = []
    for row in r:
        item = field.fit.pack_row(row, d["xy"][row["site"]], ORIGIN[2])
        item[0] = "sector-e-" + item[0].removeprefix("growth-")
        item[1] = "touge_mat_" + row["role"].lower()
        item[14:] = ["grass", "sector-e"]
        records.append(item)
    require(len({v[0] for v in records}) == len(records), "Duplicate sector ID")
    patches = np.frombuffer(
        b"".join(map(growth_view.encode_patch, records)), guard.DTYPE
    )
    require(np.isin(patches["model"], [26, 27, 28]).all(), "Unknown viewer mesh")
    return records, patches


def contact(query, kit, r, patches):
    """Test V9 binary quantization, all feet, every material and every mesh vertex."""
    xyz = patches["xyz"].astype(float)
    matrix = guard.transforms(patches)
    low = np.empty(len(r))
    high = np.empty(len(r))
    margin = np.empty(len(r))
    footprint = np.zeros(len(r), bool)
    for key, mesh in kit.items():
        i = np.flatnonzero(r["role"] == key)
        for j in range(0, len(i), 1024):
            take = i[j : j + 1024]
            placed = mesh @ matrix[take].transpose(0, 2, 1)
            feet = placed[:, mesh[:, 2] < 0] + xyz[take, None, :]
            ground = query(feet[:, :, :2].reshape(-1, 2), full=True).reshape(
                *feet.shape[:2], 4
            )
            depth = ground[:, :, 0] - feet[:, :, 2]
            low[take] = depth.min(1)
            high[take] = depth.max(1)
            clear = np.isfinite(ground).all(2) & np.isin(ground[:, :, 3], [1, 2])
            clear &= np.linalg.norm(ground[:, :, 1:3], axis=2) < np.tan(np.deg2rad(55))
            footprint[take] = clear.all(1)
            margin[take] = np.minimum.reduce(
                [
                    patches["radius"][take]
                    - np.linalg.norm(placed[:, :, :2], axis=2).max(1),
                    patches["height"][take] - placed[:, :, 2].max(1),
                    xyz[take, 2] + placed[:, :, 2].min(1) - r["low"][take],
                    r["radius"][take] - np.linalg.norm(placed[:, :, :2], axis=2).max(1),
                    r["high"][take] - xyz[take, 2] - placed[:, :, 2].max(1),
                ]
            )
    ok = footprint & (low > 0.004) & (high < 0.174) & (margin > 0.008)
    return ok, low, high, margin


def verify(query, d, r, counts):
    from integrations.growth_audit_source import transforms

    require(len(r) > 0, "Empty option")
    records, patches = encode(d, r)
    kit = weave.models()
    ok, lo, hi, margin = contact(query, kit, r, patches)
    counts["packed_contact_holds"] = int((~ok).sum())
    r, patches = r[ok], patches[ok]
    records = [v for i, v in enumerate(records) if ok[i]]
    pos = patches["xyz"].astype(float)
    idx = r["site"]
    xy = pos[:, :2]
    shift = np.linalg.norm(xy - d["xy"][idx], axis=1)
    require(
        shift.max() < 0.0006 and np.max(np.abs(pos[:, 2] - r["pivot"])) < 0.0001,
        "Packed translation drift",
    )
    ir = transforms([v[2:12] for v in records])
    require(
        np.max(
            np.abs(
                ir[:, 3:].reshape(-1, 3, 3).transpose(0, 2, 1)
                - guard.transforms(patches)
            )
        )
        < 0.001,
        "Stage IR basis disagreement",
    )
    limits = civil.load().query(xy)
    rad = np.maximum(patches["radius"].astype(float), r["radius"])
    tops = np.maximum(r["high"] - r["pivot"], patches["height"].astype(float))
    require(limits.allowed(rad, tops).all(), "Packed civil collision")
    padded, soft = civil._radii(rad, tops)
    require(clearance(d, r).all(), "Extent or civil drift")
    prior = old_distances(xy, population())
    require(
        (prior > np.array(list(MINIMUM.values()))).all(), "Packed baseline conflict"
    )
    idx1, idx2 = cKDTree(xy).query_pairs(2 * rad.max() + 1, output_type="ndarray").T
    gap = np.linalg.norm(xy[idx1] - xy[idx2], axis=1)
    threshold = NEW_SPACING * (
        np.maximum(0.30, rad[idx1]) + np.maximum(0.30, rad[idx2])
    )
    require(np.all(gap > threshold), "Packed neighbour conflict")
    e = d["local"][idx]
    require(
        (e[:, :2].max(1) >= 3).all() and np.max(np.abs(d["residual"][idx])) < 0.265,
        "Survey drift",
    )
    require(
        (r["embed_min"] > 0.005).all() and (r["embed_max"] < 0.173).all(),
        "Floating or buried root",
    )
    require(ownership(d["timed"][idx]).all(), "Misassigned root")
    counts["accepted"] = len(r)
    checks = {
        "max_packed_horizontal_shift": float(shift.max()),
        "ir_and_packed_foot_embed_range": [
            float(min(r["embed_min"].min(), lo[ok].min())),
            float(max(r["embed_max"].max(), hi[ok].max())),
        ],
        "packed_envelope_min_padding": float(margin[ok].min()),
        "closest_prior_roots": dict(zip(MINIMUM, prior.min(0).tolist(), strict=True)),
        "min_spacing": float(gap.min()),
        "min_spacing_over_threshold": float((gap - threshold).min()),
        "min_hard_margin": float((limits.hard_m - padded).min()),
        "min_soft_margin_above_18cm": float((limits.soft_m - soft)[tops > 0.18].min()),
        "min_pavement_edge": float((limits.pavement_m - rad).min()),
        "max_centreline_including_radius": float(
            (d["distance"][idx] + rad + shift).max()
        ),
        "timed_centres": [
            float(np.min(d["timed"][idx])),
            float(np.max(d["timed"][idx])),
        ],
        "max_absolute_survey_residual": float(np.max(np.abs(d["residual"][idx]))),
        "min_ground_cells": int(d["obs"][idx, 0].min()),
        "max_grade": float(np.linalg.norm(d["terrain"][idx, 1:3], axis=1).max()),
        "templates": Counter(v[1] for v in records),
        "habitat": Counter(d["habitat"][idx].tolist()),
    }
    return records, r, checks


def report(records, d, r, counts, checks):
    idx = r["site"]
    bins = []
    for m in review.SECTIONS:
        for j, s in enumerate("LR"):
            chosen = (d["timed"][idx] // 50 == m // 50) & (d["left"][idx] == (j == 0))
            distance = d["pavement_m"][idx[chosen]]
            bins.append([m, s, *np.histogram(distance, [0, 8, 16, 30])[0].tolist()])
    require(sum(sum(b[2:]) for b in bins) == len(records), "Unassigned site")
    measures = masks.probes()
    statistics = {}
    for lod in range(3):
        pairs = masks.pairs(measures, d["xy"][idx], r, ORIGIN[2], lod)
        statistics[str(lod)] = masks.metrics(measures, pairs)
    pins = {str(p.as_posix()): h for p, h in review.PINS.items()}
    for file, pin in [
        (V9, guard.art.V9_SHA),
        (sites.CACHE, sites.EVIDENCE),
        (field.gf.FOLDER / "mesh.npz", sites.MESH),
        (DRIVE, bend.DRIVE),
        (field.gf.ZONES, sites.brush_survey.MOE),
        (civil.ROOT / "manifest.json", civil.MANIFEST),
        (weave.art.KIT / "hashes.json", weave.KIT),
        (oc.peak.src.SOURCE / "sight.bin", oc.peak.SIGHT_PIN),
        (oc.peak.ROOT / "scene.bin", oc.SCENE),
        (masks.ROAD / "mat-alpha.bin", masks.PINS["road-visibility/v9/mat-alpha.bin"]),
    ]:
        review.check(file, pin)
        pins[file.resolve().relative_to(Path.cwd()).as_posix()] = pin
    out = ROOT / "plants.jsonl"
    text = "".join(
        json.dumps(v, allow_nan=False, separators=(",", ":")) + "\n" for v in records
    )
    out.write_bytes(text.encode())
    np.savez_compressed(ROOT / "sites.npz", **subset(d, idx), rows=r)
    doc = {
        "frame": review.FRAME,
        "parent": "bceeb93f22d4a11d",
        "timed_half_open": [review.START, review.END],
        "units": "metres local east / absolute LAS height / local south",
        "preview": True,
        "counts": counts,
        "controls": checks,
        "by_timed_side_0_8_16_30_pavement": bins,
        "mask_counts_by_lod_denominator_then_new_hits": statistics,
        "mask_limit": "Visible V9 addresses, vertical masked geometry. Same addresses guided selection. No measured plant density, driver pass or frame-time claim.",
        "sight": "All 69960 summit rays held strict, all 30649 lake rays screened, 30116 open and both focus views replayed. Six raised approaches through 55 m.",
        "sources": pins,
        "plants_sha256": sha(out),
        "review_sha256": sha(ROOT / "review.json"),
    }
    (ROOT / "receipt.json").write_text(
        json.dumps(doc, indent=1, allow_nan=False) + "\n", encoding="utf8"
    )
    print(counts, checks, statistics["0"], sha(out), flush=True)


def generate():
    from integrations.sector_e_notes import review as notes

    require(
        json.loads((ROOT / "review.json").read_bytes()) == notes(),
        "Run the pinned paired review first",
    )
    counts, d, rows = prepare()
    chosen = execute(d, rows, counts)
    with open_surface(directory=ROOT / "sampler") as query:
        records, chosen, checks = verify(query, d, chosen, counts)
    report(records, d, chosen, counts, checks)


if __name__ == "__main__":
    generate()
