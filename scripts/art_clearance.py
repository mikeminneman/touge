"""Replay the private native cutbank audit. Print aggregate statistics only."""

from __future__ import annotations

import json

import numpy as np

from integrations import art_control as tp
from touge import art_boundary as g
from touge.acr import _require

EXCLUSIONS = (
    "edge",
    "rock_verge",
    "grass",
    "dirt",
    "road",
    "apron",
    "gutter",
    "flank",
    "red",
    "paint",
)
BANKS = ((1194, 1250), (6653, 6683))
RADIUS = 2.0


def describe(mask, old, new, did_move, distance):
    old_sharp, sharp = old > 60, new > 60
    return {
        "assessed": int(mask.sum()),
        "moved": int((did_move & mask).sum()),
        "before_over60": int((old_sharp & mask).sum()),
        "after_over60": int((sharp & mask).sum()),
        "resolved": int((old_sharp & ~sharp & mask).sum()),
        "new_over60": int((~old_sharp & sharp & mask).sum()),
        "after_over60_further_than_m": {
            f"{cut:.2f}": int((sharp & mask & (distance > cut)).sum())
            for cut in (0, 0.1, 0.2, 0.5, 0.85, 1, 1.25, 1.5, RADIUS)
        },
    }


def pair_support(before, after):
    """Vertices, edge midpoints and centroids of all changed faces, both ways."""
    keys = ("mixed", "rock")
    rows = []
    for key in keys:
        v, f = before[key]
        x, t = after[key]
        for i in range(0, len(t), 32768):
            p = v[f[i : i + 32768]]
            q = x[t[i : i + 32768]]
            moved = np.any(p != q, axis=(1, 2))
            if moved.any():
                rows.append(np.stack((p[moved], q[moved])))
    u, v = np.concatenate(rows, axis=1)
    out = {"changed_faces": len(u)}
    for name, a, b, target in (
        ("civil_to_release", u, v, after),
        ("release_to_civil", v, u, before),
    ):
        corners = a[np.any(a != b, axis=2)]
        mids = (a + np.roll(a, 1, axis=1)).reshape(-1, 3) * 0.5
        probes = np.unique(np.concatenate([corners, mids, a.mean(1)]), axis=0)
        d = g.support(probes, [target[key] for key in keys])
        _require(np.isfinite(d).all(), f"Missing support for {name}")
        out[name] = {
            "samples": len(d),
            "p99_mm": float(np.percentile(d, 99) * 1000),
            "max_mm": float(d.max() * 1000),
        }
    return out


def prove():
    keys = ("mixed", "rock", *EXCLUSIONS)
    m = tp.load(keys)
    base = tp.load(keys, variant="civil")
    result = {
        "baseline": "Building and station trial",
        "after": "4.196 approved scenery",
        "controls": {k: v[1] for k, v in tp.RECORDS.items()},
        "registration": tp.anchors(m),
    }
    for key in EXCLUSIONS:
        _require(
            all(np.array_equal(l, r) for l, r in zip(base[key], m[key], strict=True)),
            f"Changed protected section {key}",
        )
    result["unchanged"] = {key: len(m[key].faces) for key in EXCLUSIONS}
    a, b = g.corresponding(base, m)
    _require(a.audit["same_direction"] == 0, "Inconsistent winding across bank")
    result["surface"] = pair_support(base, m)
    del base
    result["boundary"] = a.audit
    ids0, t0 = g.bends(a.xyz, a.edges)
    ids, t = g.bends(b.xyz, b.edges)
    _require(np.array_equal(ids0, ids), "Different valid corner populations")
    displacement = np.linalg.norm(a.xyz - b.xyz, axis=1)
    moved = displacement > 0
    _require(
        moved.sum() == 2239 and abs(displacement.max() - 0.24923272455432) < 1e-9,
        "Unexpected corner motion",
    )
    _require(
        moved[ids].sum() == moved.sum()
        and not moved[a.rock_open].any()
        and not moved[a.mixed_open].any(),
        "Moved outside common bends",
    )
    result["max_shift_mm"] = round(float(displacement.max()) * 1000, 6)
    result["unpaired_perimeter_vertices_moved"] = 0
    s = g.station(b.xyz[ids], tp.path())
    windows = {"stage": np.ones(len(ids), dtype=bool)}
    for low, high in BANKS:
        windows[f"{low}-{high} left"] = (
            (s.guide >= low) & (s.guide <= high) & (s.left > 0) & (s.left < 14)
        )
    dd = np.full(len(ids), np.inf)
    sampled = {}
    sweeps = np.stack((a.xyz[moved], b.xyz[moved]), axis=1)
    for key in EXCLUSIONS:
        hits = g.clearance(b.xyz[ids], m[key], radius=RADIUS)
        dd = np.minimum(dd, hits)
        swept = g.clearance(sweeps, m[key], radius=RADIUS)
        _require((swept > 0).all(), f"Moved corner intersects {key}")
        touch = np.flatnonzero(hits == 0)
        for j in touch:
            _require(
                not moved[ids[j]]
                and np.any(
                    np.all(m[key].xyz[np.unique(m[key].faces)] == b.xyz[ids[j]], axis=1)
                ),
                f"Unregistered or moved {key} contact",
            )
        sampled[key] = {
            "assessed_inside": int((hits == 0).sum()),
            "fixed_shared_vertex_guide_m": sorted(
                round(float(s.guide[j]), 3) for j in touch
            ),
            "min_swept_EN_m": round(float(swept.min()), 6)
            if np.isfinite(swept).any()
            else None,
        }
    result["clearance_radius_m"] = RADIUS
    result["clearance"] = sampled
    result["windows"] = {
        key: describe(mask, t0, t, moved[ids], dd) for key, mask in windows.items()
    }
    result["positions_on_any_protected_footprint"] = int((dd == 0).sum())
    result["nearest_guide_ties"] = int((s.ties > 1).sum())
    return result


if __name__ == "__main__":
    print(json.dumps(prove(), indent=2, allow_nan=False))
