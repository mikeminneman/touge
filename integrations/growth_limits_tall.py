"""Separate v6 preview of supported taller vegetation behind the two tolls."""

import argparse
import json
from collections import Counter

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_banks as banks
from integrations import growth_field as field
from integrations import growth_limits as gl
from integrations import growth_limits_lawn as lawn
from integrations import growth_limits_tall_sites as source
from integrations import growth_limits_turf as tuft
from integrations import toll_sightlines as toll
from touge.acr import _require
from touge.project import sha

SITES = source.ROOT / "sites.npz"
SITES_PIN = "991eac188b4ef62ec2211ec00062d510f99904c4a35508290d3b6dcc5779eb07"
LABEL = "tollbank"


def station_rays():
    """Use both toll model approach and chase camera paths in EN, LAS Z."""
    segments = []
    for key, value in toll.toll_survey.SITES.items():
        sample, _ = toll.sample_path(value[0], toll.registered_path(key))
        for sign, eye in ((1, 1.4), (-1, 1.5)):
            driver = sample(toll.POSITIONS, eye)
            for look in toll.LOOK:
                for offset in toll.OFFSETS:
                    target = sample(toll.POSITIONS + sign * look, 0.03, offset)
                    segments.append(np.stack((driver, target), axis=1))
            chase = sample(toll.POSITIONS - sign * 7, 2.45)
            segments.append(np.stack((chase, driver), axis=1))
    rays = np.concatenate(segments)
    _require(rays.shape == (5640, 2, 3), "Changed approach views")
    rays[:, :, :2] -= field.control.ORIGIN[:2]
    return rays


def read():
    _require(
        sha(SITES) == SITES_PIN
        and sha(source.V6) == source.CONTROL
        and sha(source.OPTION) == source.STUDY,
        "Changed taller bank review",
    )
    with np.load(SITES) as file:
        data = dict(file)
    _require(
        data["control"].item() == source.CONTROL
        and data["optional"].item() == source.STUDY
        and data["windows"].item() == source.lawn.VERSION,
        "Unregistered spacing control",
    )
    m, h, adj, soil, raised, n, sectors, z, rms = data["evidence"].T
    _require(
        (
            (m >= 1.04)
            & (m <= h)
            & (adj >= 4)
            & (soil >= 5)
            & (raised >= 6)
            & (n >= 12)
            & (sectors >= 3)
            & (abs(z) < 0.16)
            & (rms < 0.10)
        ).all(),
        "Insufficient repeated height returns",
    )
    return data


def fit(query, d, models):
    xy = d["xy"]
    t = d["terrain"]
    _require(
        np.allclose(query(xy, full=True), t, atol=1.0e-6, rtol=0), "Terrain shifted"
    )
    rows = np.zeros(len(t), dtype=field.fit.ROW)
    rows["site"] = np.arange(len(t))
    rows["role"] = np.where(d["habitat"] == "bamboo", "Bamboo", "Coppice")
    noise = np.random.default_rng(617141).uniform(size=(len(t), 3))
    angle = noise[:, 0] * 2 * np.pi
    # The lower of two direct height measurements caps the complete crown.
    z = d["evidence"][:, 0]
    score = (
        0.5
        + 0.19 * np.sin(0.45 * xy[:, 0] + 0.37 * xy[:, 1])
        + 0.18 * np.cos(0.26 * xy[:, 0] - 0.61 * xy[:, 1])
    )
    height = np.minimum(
        np.minimum(z - 0.08, 2.93), z * (0.77 + 0.13 * score + 0.072 * noise[:, 1])
    )
    height = np.minimum(height, 1.5 + 1.6 * score + 0.25 * noise[:, 2])
    width = np.minimum(
        0.45 + 0.30 * height + 0.18 * noise[:, 2], (d["cap"] - 0.09) / 0.98
    )
    keep = np.zeros(len(rows), bool)
    for step, shrink in enumerate((1.0, 0.86, 0.70, 0.56)):
        for name, cloud in models.items():
            ids = np.flatnonzero((rows["role"] == name) & ~keep)
            if not len(ids):
                continue
            w = width[ids] * shrink
            h = height[ids] * (1 - 0.015 * step)
            settled = banks.settle(
                query,
                xy[ids],
                t[ids, 0],
                t[ids, 1:3],
                cloud,
                w,
                h,
                angle[ids] + step * 1.861,
            )
            ok, pivot, q, scale, radius, low, top, shallow, deep = settled
            radius += 0.0001
            top += 0.0001
            ok &= (
                (radius < d["cap"][ids])
                & (top <= z[ids])
                & (w >= 0.48)
                & (w > 0.27 * h)
            )
            ok &= field.brush.guard(
                d["guide"][ids], d["timed"][ids], radius, d["left"][ids], []
            )
            group = ids[ok]
            for key, field_data in {
                "pivot": pivot,
                "quat": q,
                "width": w,
                "scale": scale,
                "radius": radius,
                "low": pivot + low - 0.0001,
                "high": pivot + top,
                "embed_min": shallow,
                "embed_max": deep,
            }.items():
                rows[key][group] = field_data[ok]
            keep[group] = True
    i = np.flatnonzero(keep)
    priority = (rows["high"] - rows["pivot"]) * (
        0.57 + 0.30 * score + 0.22 * noise[:, 0]
    )
    chosen = banks.select(xy[i], rows["radius"][i], priority[i], spacing=0.59)
    return rows[i[chosen]], int(keep.sum())


def station_screen(d, rows):
    i = rows["site"]
    xy = d["xy"][i]
    lower = rows["low"] + tuft.ORIGIN_Z
    upper = rows["high"] + tuft.ORIGIN_Z
    bounds = np.c_[xy, lower, upper, rows["radius"]]
    return lawn.intersections(station_rays(), bounds)


def screen(d, rows, model):
    i = rows["site"]
    xy = d["xy"][i]
    r = rows["radius"]
    height = rows["high"] - rows["pivot"]
    q = model.query(xy)
    _require(
        q.allowed(r, height).all() and model.allowed(xy, r, height).all(),
        "Civil conflict",
    )
    _require((q.pavement_m - r > 1.4).all(), "Too close to access")
    rows = rows[~station_screen(d, rows)]
    return lawn.guard(d, rows, model)


def pack(d, rows):
    out = []
    for row in rows:
        item = field.fit.pack_row(row, d["xy"][row["site"]], tuft.ORIGIN_Z)
        item[0] = LABEL + "-" + item[0].removeprefix("growth-")
        item[1] = "touge_hedge_" + str(row["role"]).lower()
        item[14:] = ["shrub", "thicket"]
        out.append(item)
    return out


def check(query, d, rows, items, models, model):
    kit = {"touge_hedge_" + key.lower(): v for key, v in models.items()}
    names, _, frames, bounds, excess = tuft.audit.field(items, set(), kit)
    _require(
        (excess <= 0).all() and (bounds[:, 2] >= rows["low"] + tuft.ORIGIN_Z).all(),
        "Understated plant reach",
    )
    ids = rows["site"]
    xy = frames[:, :2]
    _require(np.allclose(xy, d["xy"][ids], atol=1e-8, rtol=0), "Anchor moved")
    height = rows["high"] - rows["pivot"]
    radius = rows["radius"]
    q = model.query(xy)
    _require(
        (height <= d["evidence"][ids, 0]).all() and q.allowed(radius, height).all(),
        "Plant exceeds observed height or clearance",
    )
    _require(
        (radius < d["cap"][ids]).all() and (d["spacing"][ids] > 0.19).all(),
        "Insufficient free space",
    )
    _require(not station_screen(d, rows).any(), "Blocked approach or chase view")
    for name, poly, _ in source.lawn.polygons(field.control.path()):
        if name not in ("south", "hakone"):
            continue
        take = d["zone"][ids] == name
        points = sh.points(xy[take])
        _require(
            take.any()
            and sh.covers(poly, points).all()
            and (sh.distance(points, poly.boundary) > radius[take]).all(),
            "Outside toll windows",
        )
    total = 0
    shallow, deep = 1.0, 0.0
    for key, cloud in kit.items():
        take = frames[names == key]
        if not len(take):
            continue
        root = cloud[cloud[:, 2] < 0]
        _require(len(root) == 48, "Changed stem geometry")
        depths = tuft.contacts(
            query,
            take[:, :2],
            take[:, 2] - tuft.ORIGIN_Z,
            take[:, 3:].reshape(-1, 3, 3),
            root,
        )
        _require(
            (depths > 0.006).all() and (depths < 0.35).all(), "Invalid embedded roots"
        )
        total += depths.size
        shallow = min(shallow, depths.min())
        deep = max(deep, depths.max())
    return {
        "actual_foot_checks": total,
        "burial_range_m": [shallow, deep],
        "height_m": np.quantile(height, [0, 0.5, 1]).tolist(),
        "min_return_ceiling_above_top_m": (d["evidence"][ids, 0] - height).min(),
        "min_parent_and_optional_spacing_m": d["spacing"][ids].min(),
        "min_root_spacing_m": cKDTree(xy).query(xy, k=2)[0][:, 1].min(),
        "min_hard_after_reach_m": (q.hard_m - radius).min(),
        "min_soft_after_reach_m": (q.soft_m - radius).min(),
        "min_pavement_after_reach_m": (q.pavement_m - radius).min(),
    }


def generate(folder):
    dest = folder / (LABEL + ".jsonl")
    receipt = folder / (LABEL + ".json")
    _require(
        not dest.exists() and not receipt.exists(), "Refusing to replace a preview"
    )
    model = gl.load()
    models = banks.models()
    d = read()
    with tuft.growth_surface.open_surface(directory=folder / "fit") as query:
        rows, n = fit(query, d, models)
        eligible = len(rows)
        print("Fitting", len(d["xy"]), n, eligible, flush=True)
        rows, margin = screen(d, rows, model)
        _require(len(rows) > 1, "Insufficient final sites")
        items = pack(d, rows)
        checks = check(query, d, rows, items, models, model)
    with dest.open("x", encoding="utf8", newline="\n") as stream:
        for record in items:
            stream.write(
                json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n"
            )
    proof = {
        "name": LABEL,
        "control": source.CONTROL,
        "spacing_only": source.STUDY,
        "sites": SITES_PIN,
        "kit": banks.KIT_PIN,
        "civil": gl.VERSION,
        "file": sha(dest),
        "count": len(rows),
        "windows": dict(Counter(d["zone"][rows["site"]])),
        "models": dict(Counter(rows["role"])),
        "candidate_count": len(d["xy"]),
        "fitted": n,
        "after_thinning": eligible,
        "checks": checks,
        "min_event_and_apron_m": margin,
        "approach_driver_and_chase": [5076, 564],
        "sightlines": tuft.BATCHES,
        "ray_hits": 0,
    }
    text = json.dumps(proof, indent=2, allow_nan=False)
    with receipt.open("x", encoding="utf8", newline="\n") as out:
        out.write(text + "\n")
    print(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="tollbank")
    name = parser.parse_args().name
    _require(
        name.isascii() and name.replace("-", "").isalnum(), "Invalid review directory"
    )
    generate(source.ROOT.parent / name)
