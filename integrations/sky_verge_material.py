"""Diagnostic screen for continuous terrain colour on V9. No mask or planting output."""

import json

import numpy as np
from scipy.spatial import cKDTree

from integrations import sky_verge_banks as study
from integrations import sky_verge_survey as src
from integrations.sky_verge_response import smooth
from touge.acr import _require
from touge.project import sha

PINS = {
    7: "f0685538b97bc7ed6f2e1e5f14770136f7ee612259fb28cec12b093ad960a672",
    10: "bd60c9aaf31344dcd0e2bd0e69dd1d1a6826213f4e75c0d22f26343eb95b873b",
}


def read(i):
    path = study.ROOT / f"case{i}.npz"
    _require(sha(path) == PINS[i], "Changed bank register")
    with np.load(path) as file:
        return dict(file)


def response(normal, shares, red, slot):
    """Compare material weight before distance fade, not visibility or survey confidence."""
    old = 1 - smooth(0.08, 0.60, np.maximum(shares[:, 0], shares[:, 3]))
    fade = red * (2 - red)
    # Smoothed vertex normals avoid reproducing individual triangle outlines.
    z = np.abs(normal[:, 2]) / np.maximum(0.001, np.linalg.norm(normal, axis=1))
    face = smooth(0.075, 0.24, 1 - z)
    stone = 1 - smooth(0.34, 0.62, shares[:, 3])
    reliable = smooth(0.14, 0.60, red)
    bank = face * stone * reliable
    usable = np.isin(slot, [1, 12]) & np.isfinite(old) & (red >= 0.001)
    before = np.where(usable, old * fade, 0.0)
    candidate = np.where(usable, np.maximum(old, 0.34 * bank) * fade, 0.0)
    return before, candidate


def measurements(d):
    tri = d["terrain"]
    dist, n, q, det, east, north, z, rms, lo, hi = d["lp"].T
    slope = np.rad2deg(np.arctan(np.linalg.norm(tri[:, :2], axis=1)))
    shading = np.rad2deg(
        np.arctan2(np.linalg.norm(tri[:, 3:5], axis=1), abs(tri[:, 5]))
    )
    survey = np.rad2deg(np.arctan(np.hypot(east, north)))
    good = (dist < 0.42) & (n >= 9) & (q >= 3) & (det > 0.03) & (rms < 0.1)
    match = good & (abs(tri[:, 2] - z) < 0.16) & (abs(survey - slope) < 15)
    green = (lo >= 2) & (lo + hi >= 6)
    return slope, shading, survey, good, match, green


def roots(idx, xy):
    lower = xy.min(0) - 10
    upper = xy.max(0) + 10
    rows = []
    for k, layer in enumerate(["parent", "proposal", "habitat"]):
        for cell in idx[layer]["cells"]:
            base = np.array(cell["xy"]) * 128
            if np.any(base >= upper) or np.any(base + 128 <= lower):
                continue
            raw = src.packet(cell)
            _require(
                len(raw) == cell["n"] * src.gv.INSTANCE.size, "Short vegetation cell"
            )
            for record in src.gv.INSTANCE.iter_unpack(raw):
                x, y = record[:2]
                kind = record[13] & 3
                radius = record[10]
                _require(kind == 2 or radius < 10, "Underestimated cover halo")
                if lower[0] < x < upper[0] and lower[1] < y < upper[1]:
                    rows.append([x, y, radius, record[12], kind, k])
    return np.asarray(rows)


def opportunities(d, r, low):
    slope, _, _, _, match, green = measurements(d)
    pavement, hard, _ = d["distance"].T
    # Loose pre-fit screen for a 175 mm radius low plant. These clearances
    # can reject a candidate. None of them approves a new placement.
    possible = (
        match
        & green
        & (slope < 55)
        & (pavement > 0.995)
        & (hard > 0.20)
        & np.isin(d["terrain"][:, -1], [1, 12])
    )
    xy = d["xy"]
    near = cKDTree(r[:, :2]).query(xy)[0]
    possible &= near > 0.24
    rows = np.flatnonzero(possible)
    tree = cKDTree(xy[rows])
    open_site = possible.copy()
    for x, y, radius in r[low, :3]:
        open_site[rows[tree.query_ball_point([x, y], radius)]] = False
    return possible, open_site


def counts(d, idx, model, include_optional):
    xy = d["xy"]
    table = roots(idx, xy)
    if not include_optional:
        table = table[table[:, 5] != 2]
    u, v = ((table[:, :2] - d["centre"]) @ d["axis"].T).T
    area = (
        (u >= 0) & (u <= 27) & (v > 1) & (v < 18) & (model.pavement(table[:, :2]) < 2.5)
    )
    mats = np.array(
        [idx["models"][int(n)].startswith("touge_mat_") for n in table[:, 3]]
    )
    loose, vacant = opportunities(d, table, table[:, 4] != 2)
    grid = (np.arange(len(xy)) >= len(d["index"])) & (d["distance"][:, 0] < 2.5)
    grid &= (d["uv"][:, 0] >= 0) & (d["uv"][:, 0] <= 27)
    return {
        "all_roots": int(area.sum()),
        "mats": int((area & mats).sum()),
        "supported_before_envelopes": int((loose & grid).sum()),
        "clear_of_existing_low_bounds": int((vacant & grid).sum()),
    }


def inspect(d, idx, model):
    slope, shading, _survey, good, match, growth = measurements(d)
    tri = d["terrain"]
    red = d["field"][:, 0]
    slot = tri[:, -1]
    old, new = response(tri[:, 3:6], tri[:, 6:10], red, slot)
    y, x = divmod(d["index"], 491)
    roi = np.zeros(len(red), bool)
    roi[: len(x)] = (x < 230) & (y >= 105) & (y < 260)
    edge, hard, _ = d["distance"].T
    more = new > old
    _require(
        not (more & ((hard <= 0.025) | d["parking"])).any(),
        "Uplift reaches a hard footprint",
    )

    def stats(s):
        _require(bool(s.any()), "Empty bank comparison")
        return {
            "samples": int(s.sum()),
            "slot_1": int((s & (slot == 1)).sum()),
            "slot_12": int((s & (slot == 12)).sum()),
            "median_face_deg": np.median(slope[s]),
            "median_shading_deg": np.median(shading[s]),
            "supported": float(good[s].mean()),
            "grade_matched": float(match[s].mean()),
            "at_or_above_55": float((slope[s] >= 55).mean()),
            "low_signal": float(growth[s].mean()),
            "median_field": np.median(red[s]),
            "median_old": np.median(old[s]),
            "median_candidate": np.median(new[s]),
            "additional_1pct": int((s & (new > old + 0.01)).sum()),
        }

    bands = [(0, 0.4), (0.4, 0.8), (0.8, 1.2), (1.2, 1.8), (1.8, 2.5)]
    return {
        "roi": stats(roi),
        "face": stats(roi & (edge >= 0.8) & (edge < 2.5)),
        "edge_bins": [
            dict(limits_m=[a, b], **stats(roi & (edge >= a) & (edge < b)))
            for a, b in bands
        ],
        "initial": counts(d, idx, model, False),
        "with_habitat": counts(d, idx, model, True),
        "min_hard_m": hard[more].min(),
        "min_pavement_m": edge[more].min(),
    }


def replay():
    idx = src.registered()[0]
    model = src.gl.load()
    return {str(i): inspect(read(i), idx, model) for i in PINS}


if __name__ == "__main__":
    proof = replay()
    target = study.ROOT / "audit.json"
    with target.open("x", encoding="utf8", newline="\n") as f:
        json.dump(proof, f, indent=2, allow_nan=False)
        f.write("\n")
    print(sha(target))
