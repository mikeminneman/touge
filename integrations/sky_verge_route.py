"""Probe a proposed material response over registered V9 sites without producing textures."""

import json

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import growth_field as field
from integrations import growth_surface_tone as tone
from integrations import sky_verge as verge
from integrations import sky_verge_banks as bank
from integrations import sky_verge_material as material
from integrations import sky_verge_survey as src
from integrations.sky_verge_response import smooth
from touge.acr import _require
from touge.project import sha

RESERVES = (
    (-221, -245, -127, -145),
    (23, -471, 137, -353),
    (1880, -6798, 1912, -6776),
    (2944, -8147, 3036, -8049),
    (3588, -8365, 3612, -8330),
    (3656, -8409, 3685, -8393),
)


def reserve_fade(xy):
    distance = np.full(len(xy), np.inf)
    for box in RESERVES:
        gap = np.maximum(np.maximum(box[:2] - xy, xy - box[2:]), 0)
        distance = np.minimum(distance, np.linalg.norm(gap, axis=1))
    return smooth(0, 3, distance)


def verify_bounds(groups, pads):
    mask = sh.union_all([sh.box(*q) for q in RESERVES])
    for key in ("event", "gantry", "parking"):
        for shape in groups[key].geometries:
            x, y, a, b = shape.bounds
            _require(
                mask.covers(sh.box(x - 2, y - 2, a + 2, b + 2)), "Missing event margin"
            )
    for area in pads["areas"]:
        lo = area["origin"]
        _require(
            mask.covers(sh.box(*lo, *(lo + np.asarray(area["size"]) * pads["cell"]))),
            "Unprotected plaza footprint",
        )
    for name in verge.SAMPLES:
        d = verge.checked(name)
        lo = d["origin"]
        _require(
            mask.covers(
                sh.box(*lo, *(lo + np.asarray(d["valid"].shape[::-1]) * src.PIXEL))
            ),
            "Unprotected verge",
        )


def sample_cells(idx, xy):
    """Resolve every sampled point once across overlapping whole-face cells."""
    n = len(xy)
    result = np.full((n, 11), np.nan)
    count = np.zeros(n, np.int32)
    sites = cKDTree(xy)
    for cell in idx["terrain"]:
        if not any(row[0] in (1, 12) for row in cell["parts"]):
            continue
        x, y, _, a, b, _ = cell["box"]
        centre = [(a + x) / 2, (b + y) / 2]
        ids = np.asarray(
            sites.query_ball_point(centre, np.hypot(a - x, b - y) / 2), dtype=int
        )
        if not len(ids):
            continue
        pts = xy[ids]
        ids = ids[((pts > [x, y]) & (pts < [a, b])).all(1)]
        if not len(ids):
            continue
        parts = []
        for slot, v, f in src.triangles({"terrain": [cell]}, (x, y, a, b), {1, 12}):
            attrs = np.c_[
                v["xyz"].astype(float),
                v["normal"] / 127.0,
                v["bgra"] / 255.0,
                np.full(len(v), slot),
            ]
            parts.append(attrs[f])
        if not parts:
            continue
        q = src.interpolate(xy[ids], np.concatenate(parts))
        ok = np.isfinite(q[:, -1])
        count[ids[ok]] += 1
        result[ids[ok]] = q[ok]
    result[count != 1] = np.nan
    return result


def zones(xy):
    """Zero uplift in the full registered Nagao and Hakone data rectangles."""
    keep = np.ones(len(xy), bool)
    for name in verge.SAMPLES:
        d = verge.checked(name)
        size = np.array(d["valid"].shape[::-1]) * src.PIXEL
        keep &= ~(((xy >= d["origin"]) & (xy < d["origin"] + size)).all(1))
    return keep


def survey():
    idx, layers, pads = src.registered()
    groups = verge.holds()
    verify_bounds(groups, pads)
    site = field.read_sites()
    file = field.HOME / "limits.npz"
    _require(sha(file) == tone.CLEARANCES, "Changed clearance file")
    with np.load(file) as hard:
        _require(
            hard["version"].item() == src.gl.VERSION
            and hard["sites"].item() == field.SITE_PIN,
            "Civil sample order changed",
        )
        route, obstacles = hard["pavement_m"], hard["hard_m"]
    xy = site["xy"]
    x = sample_cells(idx, xy)
    valid = np.isfinite(x[:, -1])
    red = np.concatenate(
        [src.field_values(layers, q)[:, 0] for q in np.array_split(xy, 80)]
    )
    before, after = material.response(x[:, 3:6], x[:, 6:10], red, x[:, -1])
    ok = zones(xy) & (abs(site["timed"] - 21) > 36)
    preliminary = (after > before) & ok
    gain = reserve_fade(xy)
    candidate = (after > before) & (gain > 0)
    _require(not ((gain > 0) & ~ok).any(), "Missing start or verge reserve")
    _require(
        candidate.any() and (obstacles[candidate] > 0.025).all(),
        "Change against hard obstacle",
    )
    _require(
        not (candidate & (abs(site["timed"] - 21) <= 36)).any(), "Inside Nagao approach"
    )
    result = {
        "control": idx["id"],
        "sites": field.SITE_PIN,
        "clearances": tone.CLEARANCES,
        "total": len(xy),
        "mixed_or_grass": int(valid.sum()),
        "within_original_windows": int(((after > before) & ~ok).sum()),
        "minimum_hard_m": obstacles[candidate].min(),
        "minimum_pavement_m": route[candidate].min(),
        "changed": int(candidate.sum()),
        "over_one_percent": int((((after - before) * gain) > 0.01).sum()),
        "before_additional_reserves": int(preliminary.sum()),
        "reserves": RESERVES,
        "slot12_changes": int((candidate & (x[:, -1] == 12)).sum()),
        "outside_direct_height": int(
            (
                candidate
                & (~np.isfinite(site["residual"]) | (abs(site["residual"]) > 0.265))
            ).sum()
        ),
        "per_km": np.histogram(
            site["timed"][candidate], bins=np.arange(-1000, 16000, 1000)
        )[0].tolist(),
    }
    # Existing colour fields preserve a pointwise hard margin. A 2 m event
    # margin is separate, so report it before proposing a wider preview.
    points = sh.points(xy[candidate])
    for group in ("event", "gantry", "parking"):
        j = groups[group].query(
            sh.points(xy[preliminary]), predicate="dwithin", distance=2.0
        )[0]
        result["earlier_within_two_m_" + group] = len(np.unique(j))
        i = groups[group].query(points, predicate="dwithin", distance=2.0)[0]
        _require(not len(i), "Wider event margin reached")
        result["within_two_m_" + group] = len(np.unique(i))
    return result


if __name__ == "__main__":
    report = survey()
    with (bank.ROOT / "guarded.json").open("x", encoding="utf8", newline="\n") as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write("\n")
    print(report)
