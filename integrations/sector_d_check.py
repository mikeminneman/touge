"""Read back an isolated D planting in Stage IR. No producer fit file is used."""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from integrations import growth_audit_plants as audit
from integrations import sector_d as d
from integrations import sector_d_levels as levels
from integrations import sector_d_review as review
from integrations.growth_audit_habitat import alpha_hits
from integrations.growth_sites import require
from integrations.growth_surface import open_surface
from touge import art_boundary
from touge.project import sha


def models():
    """Read the previous three detail levels for all five proposed templates."""
    mats = d.weave.models()
    hedges = d.banks.models()
    return {
        ("touge_mat_" if name in mats else "touge_hedge_") + name.lower(): cloud
        for name, cloud in (mats | hedges).items()
    }


def parse(rows, mesh):
    names, _, frame, box, error = audit.field(rows, set(), mesh)
    require(np.max(abs(error)) < 1e-7, "Envelope or unit mismatch")
    for row, pos in zip(rows, frame, strict=True):
        require(
            row[0] == f"sector-d-{round(pos[0] * 1e5)}_{round(pos[1] * 1e5)}"
            and row[15] == "sector-d",
            "Wrong section key or role",
        )
    return names, frame, box, float(np.abs(error).max())


def feet(query, names, frame, mesh):
    """Reproject every LOD's feet from the packed east/up/south frame."""
    result = np.zeros((len(names), 2))
    for key in np.unique(names):
        ids = np.flatnonzero(names == key)
        p = mesh[key]
        ends = p[p[:, 2] < 0]
        require(len(ends) > 0, "Missing support vertices")
        transforms = frame[ids, 3:].reshape(-1, 3, 3)
        q = ends @ transforms + frame[ids, None, :3]
        z = query(q[:, :, :2].reshape(-1, 2)).reshape(len(q), len(ends)) + d.ORIGIN[2]
        depth = z - q[:, :, 2]
        shrubs = key in audit.HEDGE
        lower, upper = (0.006, 0.35) if shrubs else (0.005, 0.173)
        require(
            (depth > lower).all() and (depth < upper).all(),
            "Floating or overburied foot",
        )
        result[ids] = np.c_[depth.min(1), depth.max(1)]
    return result


def separations(xy, radius, old):
    """Independent double-sided tests. Check all prior roots in range."""
    own = cKDTree(xy)
    roots = cKDTree(old[:, :2])
    trunk = np.where(old[:, 4] > 4.0, 1.36, old[:, 3])
    prior = roots.query(xy)[0]
    require((prior > 0.322).all(), "Old root exclusion failure")
    pairs = own.sparse_distance_matrix(
        roots, 0.5 * (radius.max() + trunk.max()) + 0.01, output_type="ndarray"
    )
    gap = pairs["v"] - 0.5 * (radius[pairs["i"]] + trunk[pairs["j"]])
    require((gap > 0.00099).all(), "Old canopy spacing failure")
    own_min = own.query(xy, 2)[0][:, 1]
    i, j = own.query_pairs(
        1.18 * max(radius.max(), 0.31) + 0.01, output_type="ndarray"
    ).T
    threshold = 0.59 * (np.maximum(radius[i], 0.31) + np.maximum(radius[j], 0.31))
    require(
        (np.linalg.norm(xy[i] - xy[j], axis=1) + 1e-7 >= threshold).all(),
        "New spacing failure",
    )
    return {
        "prior_nearest_m": float(prior.min()),
        "within_nearest_m": float(own_min.min()),
        "prior_radius_margin_m": float(gap.min(initial=1)),
    }


def survey(xy, t):
    """Independent eligibility and direct support checks from the packed pivots."""
    en = xy + d.ORIGIN[:2]
    grid, records = d.sites.read_evidence()
    idx = grid.index(en)
    low, mid = d.levels_at(idx)
    residual, counts = d.sites.observations(en, t[:, 0] + d.ORIGIN[2], grid, records)
    require(
        (idx >= 0).all()
        and np.all(records["rms"][idx] < 0.2)
        and np.all(abs(residual) < 0.24)
        and np.all(counts[:, 0] >= 5)
        and np.all(counts[:, 1:3].max(1) >= 3)
        and np.all(np.maximum(low, mid) > 0),
        "Insufficient repeated support",
    )
    zones = d.field.gf.ZONES
    require(sha(zones) == d.sites.brush_survey.MOE, "Habitat registration")
    names = d.sites.brush_survey.labels(json.loads(zones.read_bytes()), en)
    habitat = d.field.palette.habitat_groups(names)
    require(np.all(~np.isin(habitat, ["managed", "unknown"])), "Unexpected habitat")
    return {
        "max_z_residual_m": float(abs(residual).max()),
        "survey_cells": len(np.unique(idx)),
        "under_upper_returns": int((records["upper"][idx] >= 3).sum()),
        "habitat": dict(Counter(habitat.tolist())),
        "low_support": int((low > 0).sum()),
        "mid_support": int((mid > 0).sum()),
    }, np.maximum(low, mid)


def road(frame, box, t):
    marks = art_boundary.station(np.c_[frame[:, :2], t[:, 0]], d.field.control.path())
    timing = d.field.control.WEB / "timing.json"
    require(sha(timing) == d.sites.TIMING, "Timing registration")
    m = np.interp(
        marks.guide, *np.asarray(json.loads(timing.read_bytes())["samples"]).T
    )
    require(review.interval(m).all() and np.all(marks.distance < 30), "Wrong section")
    r = box[:, 4]
    h = box[:, 3] - frame[:, 2]
    left = marks.left > 0
    q = d.limits.load().query(frame[:, :2])
    require(
        q.allowed(r, h).all()
        and d.field.brush.guard(marks.guide, m, r, left, []).all(),
        "Civil or manual protection failure",
    )
    top = box[:, 3] - d.ORIGIN[2] - t[:, 0]
    min_edge = np.where(top > 0.74, 1.75, np.where(top > 0.36, 1.21, 0.73))
    require(
        (
            (q.pavement_m > 1.07)
            & (q.pavement_m < 24.5)
            & (q.pavement_m - r > min_edge)
        ).all(),
        "Pavement margin failure",
    )
    hard, soft = d.limits._radii(r, h)
    return (
        {
            "hard_margin_m": float((q.hard_m - hard).min()),
            "soft_margin_m": float((q.soft_m - soft).min()),
            "pavement_clear_m": float((q.pavement_m - r).min()),
            "timed_span_m": [float(m.min()), float(m.max())],
            "offset_counts": np.histogram(q.pavement_m, [0, 1, 4, 8, 16, 25])[
                0
            ].tolist(),
            "left": int(left.sum()),
            "right": int((~left).sum()),
        },
        m,
        left,
        top,
    )


def protected(box):
    rows = np.zeros(len(box), dtype=d.field.fit.ROW)
    rows["site"] = np.arange(len(box))
    rows["low"] = box[:, 2] - d.ORIGIN[2]
    rows["high"] = box[:, 3] - d.ORIGIN[2]
    rows["radius"] = box[:, 4]
    sky, water, screened = d.viewshed.registered_rays()
    holds = d.viewshed.classify(d.ORIGIN[2], box[:, :2], rows, sky, water, screened)
    require((holds == 0).all(), "Summit or lake intersection")
    passed, n = d.road_clear({"xy": box[:, :2]}, rows)
    require(passed.all(), "Road intersection")
    return {"summit": len(sky), "lake": len(water), "road": n, "contacts": 0}


def reach(samples, names, frame, box):
    """Project the LOD0 alpha-tested cards vertically at the frozen transects.

    Intersections start 245 mm below ground. alpha_hits rejects the first
    250 mm, so a successful sample lies more than 5 mm above the surface.
    """
    xy = samples["xy"].reshape(-1, 2)
    surface = samples["surface"].ravel()
    pair = cKDTree(box[:, :2]).sparse_distance_matrix(
        cKDTree(xy), box[:, 4].max(), output_type="ndarray"
    )
    keep = (pair["v"] <= box[pair["i"], 4]) & (surface["slot"][pair["j"]] != 0)
    i = pair["i"][keep]
    j = pair["j"][keep]
    start = np.c_[xy[j], surface["z"][j].astype(float) - 0.245]
    inv = np.linalg.inv(frame[:, 3:].reshape(-1, 3, 3))
    local = np.einsum("ni,nij->nj", start - frame[i, :3], inv[i])
    levels = np.zeros(len(xy), dtype=np.uint8)
    for root, group in ((audit.MAT_KIT, audit.MAT), (audit.KIT, audit.HEDGE)):
        with Image.open(root / "color.dds") as im:
            alpha = np.asarray(im)[:, :, 3].copy()
        for key in group:
            use = names[i] == key
            if not np.any(use):
                continue
            lod = json.loads(
                (root / key.split("_")[-1].title() / "grass-0.json").read_bytes()
            )
            values = alpha_hits(lod, alpha, local[use], inv[i[use], 2, :])
            np.maximum.at(levels, j[use], values)
    return levels.reshape(samples["surface"].shape)


def compare(samples, levels):
    """Count only viewed, defensible locations. Preserve both baselines."""
    include = review.evidence(samples)["visible_reference"]
    main = (samples["main"]["flags"] & 514) == 0
    paired = (samples["pair"]["flags"] & 514) == 0
    result = {}
    inside = review.interval(samples["axis"][:, 2])
    for a, b in ((0, 4), (4, 8), (8, 16), (16, 32)):
        band = (inside, slice(None), slice(2 * a, 2 * b))
        active = include[band]
        added = active & (levels[band] > 0)
        result[f"{a}-{b}"] = {
            "visible_reference": int(active.sum()),
            "new_alpha": int(added.sum()),
            "new_alpha_inset": int((active & (levels[band] == 2)).sum()),
            "previously_no_main_alpha_or_stock_low": int((active & main[band]).sum()),
            "change_main": int((added & main[band]).sum()),
            "change_paired": int((added & paired[band]).sum()),
        }
    return result


def crossing(xy, radius, other):
    """Read only adjacent proposals. Enforce the same D spacing across the join."""
    roots = np.asarray([[r[2], -r[4]] for r in other], float)
    sizes = np.asarray([r[12] for r in other], float)
    require(
        len(sizes) > 0 and np.isfinite(sizes).all() and (sizes > 0).all(),
        "Invalid neighbour",
    )
    tree = cKDTree(roots)
    pairs = cKDTree(xy).sparse_distance_matrix(
        tree,
        max(4.0, 0.59 * (max(radius.max(), 0.31) + max(sizes.max(), 0.31))),
        output_type="ndarray",
    )
    i, j = pairs["i"], pairs["j"]
    threshold = 0.59 * (np.maximum(radius[i], 0.31) + np.maximum(sizes[j], 0.31))
    require((pairs["v"] >= threshold).all(), "Boundary spacing failure")
    return {"pairs_checked": len(i), "nearest_m": float(tree.query(xy)[0].min())}


def check(folder, boundaries=()):
    require(
        folder.resolve().is_relative_to(review.OUT.resolve()),
        "Private section review only",
    )
    file = folder / "plants.jsonl"
    pin = sha(file)
    source = [json.loads(line) for line in file.read_bytes().splitlines()]
    require(len(source) > 1, "No candidate")
    mesh = models()
    names, frame, box, error = parse(source, mesh)
    xy = frame[:, :2]
    radius = box[:, 4]
    summary = {
        "layer": pin,
        "rows": len(source),
        "frame": d.field.control.FRAME,
        "registrations": {
            "old": d.REGISTER,
            "review": review.INPUTS,
            "survey_meta": levels.METADATA,
            "survey": d.sites.EVIDENCE,
            "heights": d.LEVELS,
            "habitat": d.sites.brush_survey.MOE,
            "timing": d.sites.TIMING,
            "road": d.bend.DRIVE,
            "civil": d.limits.MANIFEST,
            "visible": d.viewshed.peak.SIGHT_PIN,
            "scene": d.viewshed.SCENE,
            "mat": d.weave.KIT,
            "hedge": d.banks.KIT_PIN,
            "preview": d.field.PREVIEW,
            "prior_grass": d.field.PILOTS,
        },
        "max_envelope_error_m": error,
        "templates": dict(Counter(names.tolist())),
    }
    old = d.registered((xy.min(0), xy.max(0)))
    summary["spacing"] = separations(xy, radius, old)
    summary["neighbours"] = {}
    for adjacent in boundaries:
        require(
            adjacent.resolve().is_relative_to(review.OUT.parent.resolve())
            and adjacent.name == "plants.jsonl"
            and adjacent.resolve() != file.resolve(),
            "Unexpected adjoining register",
        )
        stamp = sha(adjacent)
        other = [json.loads(line) for line in adjacent.read_bytes().splitlines()]
        require(stamp == sha(adjacent), "Adjacent planting changed")
        summary["neighbours"][stamp] = crossing(xy, radius, other)
    with open_surface(directory=folder / "readback") as query:
        ground = query(xy, full=True)
        require(
            np.isfinite(ground).all()
            and (ground[:, 3] <= 2).all()
            and (np.linalg.norm(ground[:, 1:3], axis=1) < 1.30).all(),
            "Unsuitable surface",
        )
        contact = feet(query, names, frame, mesh)
    summary["contact_m"] = {}
    for layer, types in (("mat", audit.MAT), ("hedge", audit.HEDGE)):
        k = np.isin(names, types)
        if k.any():
            summary["contact_m"][layer] = [
                float(contact[k, 0].min()),
                float(contact[k, 1].max()),
            ]
    summary["road"], m, left, top = road(frame, box, ground)
    summary["survey"], limit = survey(xy, ground)
    require(
        ((top > 0.085) & (top <= np.minimum(limit, 1.78))).all(),
        "Plant height exceeded cap",
    )
    print(
        "Contacts, margins and survey",
        summary["contact_m"],
        summary["road"],
        summary["survey"],
        flush=True,
    )
    summary["sightlines"] = protected(box)
    samples = review.source()
    projected = reach(samples, names, frame, box)
    summary["vertical"] = compare(samples, projected)
    summary["bins"] = []
    for station, side in review.stations():
        k = review.interval(m, station, station + review.WIDTH) & (
            left == (side == "L")
        )
        ii = review.interval(samples["axis"][:, 2], station, station + review.WIDTH)
        summary["bins"].append(
            {
                "m": station,
                "side": side,
                "roots": int(k.sum()),
                "min_height_m": float(top[k].min()) if k.any() else None,
                "max_height_m": float(top[k].max()) if k.any() else None,
                "vertical_hits": int((projected[ii, int(side == "R")] > 0).sum()),
            }
        )
    summary["overlap"] = [
        {
            "id": source[i][0],
            "m": float(m[i]),
            "side": "L" if left[i] else "R",
            "radius_m": float(radius[i]),
            "cap_m": float(limit[i]),
        }
        for i in np.flatnonzero((m < review.START + 4) | (m >= review.END - 4))
    ]
    require(sha(file) == pin, "Candidate changed while reviewing")
    print(
        "Sightlines", summary["sightlines"], "surface", summary["vertical"], flush=True
    )
    with (folder / "readback.json").open("x", encoding="utf8", newline="\n") as f:
        json.dump(summary, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=review.OUT)
    parser.add_argument("--adjacent", type=Path, nargs="*", default=[])
    args = parser.parse_args()
    check(args.folder, args.adjacent)
