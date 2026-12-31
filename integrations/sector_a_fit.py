"""Fit measured bank openings to existing V9 meshes without changing registered layers."""

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_banks as banks
from integrations import growth_limits_lawn as lawn
from integrations import sector_a_evidence as source
from integrations import sector_a_survey as survey
from touge.acr import _require
from touge.project import sha

PIN = "c9189e3a79793b871a26ac8d95422e9d8fcbe5bf75f1510ebc75c096db145e29"
SPACING = 0.63
ROOT = 0.41
R1 = 0.13
SOFT = 0.15
PAVEMENT = 1.48


def vegetation(rgb):
    """Reject neutral or clipped samples. Colour alone cannot establish vegetation."""
    r, g, b = rgb.astype(float).transpose(2, 0, 1)
    light = (r + g + b) / 3
    return ((2 * g - r - b > 14) & (g - b > 9) & (light > 22) & (light < 148)).sum(
        1
    ) >= 3


def signals(d, u):
    near, n, quadrants, det, east, north, h, rms, low, mid = u["plane"].T
    terrain = d["terrain"]
    rel = abs(h - terrain[:, 0])
    dot = 1 + east * terrain[:, 1] + north * terrain[:, 2]
    length = np.sqrt(1 + east**2 + north**2) * np.sqrt(
        1 + np.square(terrain[:, 1:3]).sum(1)
    )
    agree = dot > np.cos(np.deg2rad(16)) * length
    direct = (
        (near < 0.42)
        & (n >= 9)
        & (quadrants >= 3)
        & (det > 0.03)
        & (rms < 0.095)
        & (rel < 0.16)
        & agree
    )
    # An invalid or contradictory earlier fit is held. A cell with no earlier
    # record can be resolved from its own newly checked survey observations.
    known = (u["cache"]["owner"] == 0) | (abs(d["residual"]) < 0.16)
    common = direct & known & vegetation(u["rgb"]) & u["multi"]
    short = common & (low >= 2) & (mid >= 3)
    tall = (
        common
        & u["strong"]
        & (mid >= 6)
        & (np.linalg.norm(terrain[:, 1:3], axis=1) < 1.0)
    )
    return short, tall


def previous_cap(xy, prior):
    """Constrain crown overlap at shrubs and grass and keep away from trunks."""
    tree = prior[:, 4] == 2
    trunks = cKDTree(prior[tree, :2]).query(xy)[0] - 0.40
    plants = prior[~tree]
    # Larger than the largest possible new padded crown.
    maximum = 2.0
    reach = SPACING * (maximum + plants[:, 2].max()) + 0.025
    prior_index = cKDTree(plants[:, :2])
    pairs = cKDTree(xy).sparse_distance_matrix(
        prior_index, reach, output_type="ndarray"
    )
    caps = np.minimum(maximum, trunks)
    margin = pairs["v"] - 0.005
    cap = margin / SPACING - plants[pairs["j"], 2] - 0.006
    np.minimum.at(caps, pairs["i"], np.where(margin > ROOT, cap, -1.0))
    return caps


def read():
    _require(sha(source.EVIDENCE) == PIN, "Unregistered local measurements")
    raw = survey.read()
    with np.load(source.EVIDENCE) as file:
        u = dict(file)
    i = u["ids"]
    _require(
        u["base"].item() == survey.PIN
        and np.array_equal(np.flatnonzero(source.openings(raw)), i),
        "New opening order",
    )
    d = {k: v[i] for k, v in raw.items() if k not in ("prior", "control")}
    d["zone"] = np.full(len(i), "a")
    d["tall_m"] = u["tall"][:, 0]
    d["short"], d["tall"] = signals(d, u)
    d["old_cap"] = previous_cap(d["xy"], raw["prior"])
    d["cap"] = np.minimum.reduce(
        [
            d["hard_m"] - R1,
            d["soft_m"] - SOFT,
            d["pavement_m"] - PAVEMENT,
            d["old_cap"],
            survey.END - d["timed"] - 0.05,
        ]
    )
    return d, u, raw["prior"]


def texture(xy):
    """World-space variation independent of which candidates are present."""
    x, y = xy.T
    patch = (
        0.5
        + 0.22 * np.sin(0.29 * x + 0.41 * y)
        + 0.17 * np.cos(0.57 * x - 0.23 * y)
        + 0.11 * np.sin(0.12 * y - 0.07 * x)
    )
    # Seed on quantised coordinates so additions cannot shift older rings.
    i, j = np.rint(xy * 1e5).astype(np.int64).T
    phases = np.c_[i * 127 + j * 479, i * 853 - j * 719, i * 631 + j * 607]
    noise = (phases % 104729) / 104729
    return patch, noise


def canopy(d, query, models):
    t = d["terrain"]
    rows = np.zeros(len(t), lawn.ROW)
    rows["site"] = np.arange(len(t))
    rows["role"] = np.where(d["habitat"] == "bamboo", "Bamboo", "Coppice")
    good = np.zeros(len(t), bool)
    patch, scatter = texture(d["xy"])
    limit = d["tall_m"]
    present = d["tall"] & (d["cap"] > 0.46) & (d["pavement_m"] > 2.1)
    # Keep lower shoulders and vary the height within a continuous stand.
    h = np.minimum.reduce(
        [
            limit - 0.09,
            1.08 + 1.39 * patch + 0.31 * scatter[:, 1],
            0.7 + 0.22 * d["pavement_m"],
        ]
    )
    width = np.minimum(0.44 + 0.29 * h + 0.18 * scatter[:, 0], d["cap"] - 0.02)
    for step, scale in enumerate((1.0, 0.86, 0.70, 0.55)):
        for name, cloud in models.items():
            i = np.flatnonzero(present & ~good & (rows["role"] == name))
            if not len(i):
                continue
            w = width[i] * scale
            target = h[i] * (1 - 0.08 * step)
            yaw = 2 * np.pi * scatter[i, 2] + step * 1.827
            ok, p, q, sz, r, low, high, shallow, deep = banks.settle(
                query, d["xy"][i], t[i, 0], t[i, 1:3], cloud, w, target, yaw
            )
            # Cover both JSON and the V9 float32/16 preview quantisation.
            r += 0.003
            high += 0.003
            low -= 0.003
            ok &= (
                (high < limit[i])
                & (r < d["cap"][i])
                & (w > 0.48)
                & (w > 0.29 * target)
                & (shallow > 0.008)
                & (deep < 0.345)
            )
            ids = i[ok]
            for k, val in {
                "pivot": p,
                "quat": q,
                "width": w,
                "across": w,
                "scale": sz,
                "radius": r,
                "low": p + low,
                "high": p + high,
                "embed_min": shallow,
                "embed_max": deep,
            }.items():
                rows[k][ids] = val[ok]
            good[ids] = True
    return rows[good]


def ground(d, query, cloud, feet):
    ids = np.flatnonzero(d["short"] & (d["cap"] > 0.20))
    if not len(ids):
        return np.empty(0, lawn.ROW)
    reduced = {k: v[ids] for k, v in d.items()}
    rows = lawn.fit(query, reduced, cloud, feet)
    rows["site"] = ids[rows["site"]]
    rows["low"] -= 0.001
    rows["high"] += 0.001
    rows["radius"] += 0.001
    return rows[
        (rows["high"] - rows["pivot"] < 0.18)
        & (rows["radius"] < d["cap"][rows["site"]])
        & (rows["embed_min"] > 0.007)
        & (rows["embed_max"] < 0.099)
    ]


def reduce_rows(d, rows):
    _require(len(rows) > 0, "No eligible plants")
    i = rows["site"]
    # Interlock crowns. Never stack a short version on the same tall plant.
    xy = d["xy"][i]
    patch, rand = texture(xy)
    priority = (rows["high"] - rows["pivot"]) * (
        0.84 + 0.22 * patch + 0.17 * rand[:, 2]
    )
    radii = np.maximum(rows["radius"], ROOT / (2 * SPACING) + 0.001)
    keep = banks.select(xy, radii, priority, SPACING)
    return np.sort(rows[keep], order="site")


def records(d, rows):
    result = []
    for r in rows:
        index = r["site"]
        row = source.field.fit.pack_row(r, d["xy"][index], source.OFFSET[2])
        row[0] = "sector-a-" + row[0].removeprefix("growth-")
        row[11] = round(float(r["across"]), 8)
        if r["role"] == "mow":
            row[1] = "touge_mat_skirt"
            row[14:] = ["grass", "mow"]
        else:
            row[1] = "touge_hedge_" + str(r["role"]).lower()
            row[14:] = ["shrub", "thicket"]
        result.append(row)
    return result
