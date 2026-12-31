"""Section B, additive local understorey review over the fixed V9 viewer."""

import argparse
import json
import re
from collections import Counter

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_audit_bend as bend
from integrations import growth_audit_source as src
from integrations import growth_audit_summit as peak
from integrations import sector_b_audit as audit
from integrations import sector_b_fit as fit
from integrations import sector_b_surface as land
from integrations.sector_b_review import END, OUT, START, SWEEP_SHA, require
from touge.project import sha


def as_json(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


def records(s, rows):
    result = []
    for r in rows:
        i = r["site"]
        row = fit.banks.field.fit.pack_row(r, s["xy"][i], audit.Z)
        row[0] = "sector-b-" + row[0][7:]
        if r["role"] == "Leaf":
            row[1] = "touge_mat_leaf"
            row[14:] = ["grass", "understory"]
        else:
            row[1] = "touge_hedge_" + str(r["role"]).lower()
            row[14:] = ["shrub", "thicket"]
        result.append(row)
    require(len({r[0] for r in result}) == len(rows), "Duplicate sector IDs")
    return result


def protections(lines, rays, windows, xy, radius, low, high):
    i, *_ = peak.contacts(rays[:69960], xy, low, high, radius)
    water = bend.lake(rays[69960:], xy, radius, low, high)
    return {
        "summit": np.bincount(i, minlength=len(xy)) > 0,
        "lake": np.array(list(map(len, water))) > 0,
        "driver": land.road_hits(lines, xy, radius, low, high),
        "window": land.envelope_hits(windows, xy, radius),
    }


def decode(output, s, rows):
    loaded = list(map(json.loads, output.splitlines()))
    require(loaded == records(s, rows), "Mismatched pose, template or ID")
    bases = src.transforms([item[2:12] for item in loaded])
    pivot = bases[:, :3]
    radius = np.array([item[12] for item in loaded])
    top = np.array([item[13] for item in loaded])
    require(
        np.allclose(pivot[:, :2], s["xy"][rows["site"]], rtol=0, atol=1e-7),
        "Moved root",
    )
    return pivot, bases[:, 3:].reshape(-1, 3, 3), radius, top


def inspect(s, rows, output, terrain, kit):
    """Independently decode rounded JSON, recompute every LOD vertex and stem foot."""
    pivot, basis, radius, height = decode(output, s, rows)
    low, top = np.empty((2, len(rows)))
    shallow, deep = low.copy(), top.copy()
    for name, model in kit.items():
        select = rows["role"] == name
        if not select.any():
            continue
        points = model @ basis[select]
        reach = np.linalg.norm(points[:, :, :2], axis=2).max(1)
        upper = points[:, :, 2].max(1)
        require(
            np.allclose(reach + 0.015, radius[select], atol=1e-6, rtol=0)
            and np.allclose(upper + 0.015, height[select], atol=1e-6, rtol=0),
            "Changed all-LOD extents",
        )
        root = pivot[select]
        feet = points[:, model[:, 2] < 0] + root[:, None, :]
        contact = (
            terrain(feet[:, :, :2].reshape(-1, 2)).reshape(feet.shape[:2])
            + audit.Z
            - feet[:, :, 2]
        )
        shallow[select] = contact.min(1)
        deep[select] = contact.max(1)
        require(
            (contact > 0.005).all()
            and (contact < (0.173 if name == "Leaf" else 0.35)).all(),
            "Floating or buried stem foot",
        )
        low[select] = points[:, :, 2].min(1) + root[:, 2] - 0.015
        top[select] = upper + root[:, 2] + 0.015
    floor = terrain(pivot[:, :2]) + audit.Z
    ids = rows["site"]
    tall = rows["role"] != "Leaf"
    roof = s["observed"][ids, tall.astype(int)] + s["residual"][ids]
    require(
        (top - floor < roof).all() and (abs(s["floor"][ids] - floor) < 0.001).all(),
        "Shifted floor or unsupported height",
    )
    require(
        np.allclose(rows["embed_min"], shallow, rtol=0, atol=1e-5)
        and np.allclose(rows["embed_max"], deep, rtol=0, atol=1e-5),
        "Moved contacts",
    )
    return pivot, radius, low, top, shallow, deep


def verify(s, rows, output, terrain, kit, old, limits, visibility):
    pivot, radius, low, top, shallow, deep = inspect(s, rows, output, terrain, kit)
    xy = pivot[:, :2]
    ids = rows["site"]
    tall = rows["role"] != "Leaf"
    reach = radius + fit.MOTION
    q = limits.query(xy)
    safe = limits.allowed(xy, reach, top - pivot[:, 2])
    require(
        safe.all()
        and (q.soft_m > reach + 0.1).all()
        and (q.pavement_m > reach + 1).all(),
        "Civil or pavement clearance",
    )
    require(
        (s["trial"][ids] == 5).all()
        and (s["reason"][ids] == 0).all()
        and ((s["signals"][ids] & 7) == 7).all()
        and ((s["signals"][ids[tall]] & 8) != 0).all(),
        "Rejected LP or habitat site",
    )
    require(
        (s["timed"][ids] >= START + 4).all() and (s["timed"][ids] < END - 4).all(),
        "Outside reserved section",
    )
    previous = fit.previous(xy, old)
    require(fit.separation(previous, tall).all(), "Old root spacing")
    i, j = cKDTree(xy).query_pairs(2 * reach.max(), output_type="ndarray").T
    separation = np.linalg.norm(xy[i] - xy[j], axis=1)
    require((separation >= 0.83 * (reach[i] + reach[j])).all(), "New root spacing")
    holds = protections(*visibility, xy, reach, low, top)
    require(not any(v.any() for v in holds.values()), "Protected view overlap")
    counts = Counter(str(item) for item in rows["role"])
    return {
        "checked_foot_depth_m": [float(shallow.min()), float(deep.max())],
        "roots": len(rows),
        "left": int(s["left"][ids].sum()),
        "right": int((~s["left"][ids]).sum()),
        "before_10m_from_edge": int((s["offset"][ids] < 10).sum()),
        "beyond_16m_from_edge": int((s["offset"][ids] >= 16).sum()),
        "models": dict(counts),
        "minimum_root_separation_m": float(cKDTree(xy).query(xy, k=2)[0][:, 1].min()),
        "min_previous_root_m": previous.min(0).tolist(),
        "paving_hard_soft_minus_reach_m": [
            float((d - reach).min()) for d in (q.pavement_m, q.hard_m, q.soft_m)
        ],
        "peak_survey_residual_m": float(abs(s["residual"][ids]).max()),
        "min_timed_m": float(s["timed"][ids].min()),
        "max_timed_m": float(s["timed"][ids].max()),
        "overhead_returns": int((s["high_n"][ids] >= 3).sum()),
        "hits_after_roundtrip": {k: int(v.sum()) for k, v in holds.items()},
    }


def evidence(s, rows, holds):
    result = []
    for k, row in enumerate(records(s, rows)):
        i = rows["site"][k]
        result.append(
            {
                "id": row[0],
                "address": int(s["address"][i]),
                "timed_m": round(float(s["timed"][i]), 4),
                "side": "L" if s["left"][i] else "R",
                "offset_m": float(s["offset"][i]),
                "third_low_mid_m": s["observed"][i].round(4).tolist(),
                "returns": [int(s[key][i]) for key in ("low_n", "mid_n", "high_n")],
                "habitat": int(s["habitat"][i]),
                "residual_m": float(s["residual"][i]),
                "held": [key for key, v in holds.items() if v[k]],
            }
        )
    return result


def generate(folder):
    require(
        not folder.exists()
        or not any(
            (folder / name).exists()
            for name in (
                "plants.jsonl",
                "coverage.json",
                "receipt.json",
                "screen.jsonl",
            )
        ),
        "Choose a fresh preview",
    )
    all_sites, sel, s = audit.prepare()
    kit = {**fit.banks.models(), "Leaf": fit.weave.models()["Leaf"]}
    terrain = land.Terrain(*land.faces(s["xy"]))
    old = fit.archive(s["xy"])
    limits = fit.banks.gl.load()
    checked, stats = fit.placements(s, terrain, kit, old, limits)
    require(len(checked) > 0, "No supported proposals")
    xy = s["xy"][checked["site"]]
    lines = land.road_lines(np.load(audit.SOURCE / "axis.npy"), START, END)
    rays = np.fromfile(audit.SOURCE / "sight.bin", "<f8").reshape(100609, 2, 3)
    windows = land.road_envelope(xy)
    visibility = (lines, rays, windows)
    holds = protections(
        *visibility,
        xy,
        checked["radius"] + fit.MOTION,
        checked["low"] + audit.Z,
        checked["high"] + audit.Z,
    )
    rows = checked[~np.logical_or.reduce(list(holds.values()))]
    require(len(rows) > 0, "All proposals held")
    output = "".join(as_json(item) + "\n" for item in records(s, rows))
    proof = verify(s, rows, output, terrain, kit, old, limits, visibility)
    matches = audit.counts(all_sites, sel[rows["site"]])
    folder.mkdir(exist_ok=True, parents=True)
    screen = "".join(as_json(d) + "\n" for d in evidence(s, checked, holds))
    outputs = {
        "screen.jsonl": screen,
        "coverage.json": as_json(matches) + "\n",
        "plants.jsonl": output,
    }
    for name, data in outputs.items():
        with (folder / name).open("xb") as fp:
            fp.write(data.encode("utf8"))
    receipt = {
        "label": "B • optional local understorey study",
        "preview_only": True,
        "frame": audit.ac.FRAME,
        "coordinates": "Stage IR, local E / absolute FY2019 LAS Z / local S, metres",
        "inputs": {
            **audit.PINS,
            "course_mesh": land.MESH,
            "ground": audit.EVIDENCE,
            "owner": audit.LP,
            "sweep": SWEEP_SHA,
            "hedges": fit.banks.KIT_PIN,
            "mats": fit.weave.KIT,
            "civil": fit.banks.gl.MANIFEST,
        },
        "outputs": {name: sha(folder / name) for name in outputs},
        "samples": len(all_sites["xy"]),
        "query": len(sel),
        "checks": stats,
        "held": {k: int(v.sum()) for k, v in holds.items()},
        "protected_lines": {
            "summit": 69960,
            "lake": 30649,
            "driver": len(lines),
            "local_windows": len(windows.geometries),
        },
        "proof": proof,
        "caution": "Repeated LP returns can include structures and trunks. Exact species and poses are proposed. Review optional views separately.",
    }
    with (folder / "receipt.json").open("xb") as fp:
        fp.write(
            (
                json.dumps(receipt, indent=2, ensure_ascii=False, allow_nan=False)
                + "\n"
            ).encode("utf8")
        )
    print(as_json(receipt["outputs"]), as_json(proof), receipt["held"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--label", help="Fresh private scratch name. Omit for the isolated B handoff."
    )
    label = parser.parse_args().label
    require(
        label is None or re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", label),
        "Invalid review label",
    )
    generate(OUT / label if label else OUT)
