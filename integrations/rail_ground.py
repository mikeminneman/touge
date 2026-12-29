"""Check exported guardrail strips against the matching forward survey and terrain.

All lengths are metres. A report describes the private Stage IR geometry. It does
not measure real barriers, in-game camera visibility or vehicle collision.
"""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from touge import acr, terrain_ir
from touge.acr import _require
from touge.rail_review import alignment
from touge.survey import write_json
from touge.terrain import perimeter


def _decode(objects, rows):
    """Decode the actual oriented strips, retaining shared posts across features."""
    instances = {i["template"]: i["transform"] for i in objects["instances"]}
    rails, posts = [], []
    for row in rows:
        if row["category"] != "guardrail" or row["status"] != "placed":
            continue
        bands = []
        for n in range(row["strips"]):
            name = f"{row['prefix']}_{n}"
            _require(name in instances, f"Missing rail strip {name}")
            transform = instances[name]
            spec = objects["templates"][name]["acr_strip"]
            role = Path(spec["texture"]).stem.removeprefix("touge_side_")
            rot = Rotation.from_quat(transform["rotation"])
            line = rot.apply(spec["line"]) + transform["position"]
            delta = rot.apply([0, -spec["height_m"], 0])
            _require(
                transform.get("matrix") is None
                and transform["scale"] == [1, 1, 1]
                and np.linalg.norm(delta[[0, 2]]) < 1e-6
                and delta[1] < 0,
                "Expected a vertical rail extrusion at unit scale",
            )
            if role == "post":
                _require(
                    np.allclose(line[0], line[-1], atol=1e-5, rtol=0), "Open post ring"
                )
                top = line[:-1].mean(axis=0)
                posts.append((row["id"], top, top + delta))
            else:
                _require(role in ("cable", "beam"), "Unknown rail material")
                bands.append((line, line + delta))
        segments = row.get("segments", [row])
        count = 1 if row["asset"] == "roadside/w_beam" else 4
        _require(len(bands) == count * len(segments), "Missing rail bands")
        for i, segment in enumerate(segments):
            group = bands[i * count : (i + 1) * count]
            lower = group[0][1]
            for top, _ in group:
                _require(
                    np.allclose(top[:, [0, 2]], lower[:, [0, 2]], atol=1e-5, rtol=0),
                    "Rail bands diverge in plan",
                )
            rails.append((row["id"], segment, lower, group[-1][0]))
    return rails, posts


def _samples(lower, upper, step):
    """Include every strip vertex and subdivide in plan to at most step metres."""
    s = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(lower[:, [0, 2]], axis=0), axis=1))]
    _require(
        np.all(np.diff(s) > 0) and np.isfinite(step) and step > 0,
        "Invalid rail sample spacing",
    )
    q = np.concatenate(
        [
            np.linspace(a, b, int(np.ceil((b - a) / step)), endpoint=False)
            for a, b in itertools.pairwise(s)
        ]
        + [[s[-1]]]
    )
    bottom = np.column_stack([np.interp(q, s, c) for c in lower.T])
    return s, q, bottom, np.interp(q, s, upper[:, 1])


def _buried(q, clearance):
    """Estimate the length below ground, interpolating between signed samples."""
    left, right = clearance[:-1], clearance[1:]
    fraction = ((left < 0) & (right < 0)).astype(float)
    cross = (left < 0) != (right < 0)
    fraction[cross] = -np.minimum(left[cross], right[cross]) / abs(
        left[cross] - right[cross]
    )
    return float(np.diff(q) @ fraction)


def _spans(lower, s, centres, road):
    """Compare with straight chords through actual posts, including shared ends."""
    xz = lower[:, [0, 2]]
    distance, index = cKDTree(xz).query(centres)
    matches = np.flatnonzero(distance < 0.002)
    support = matches[np.argsort(index[matches])]
    hits = index[support]
    _require(
        len(hits) >= 2
        and hits[0] == 0
        and hits[-1] == len(s) - 1
        and np.all(np.diff(hits) > 0),
        "Unmatched or duplicated rail supports",
    )
    for i, (a, b) in enumerate(itertools.pairwise(hits)):
        line = lower[a : b + 1]
        t = (s[a : b + 1] - s[a]) / (s[b] - s[a])
        delta = line - (lower[a] + t[:, None] * (lower[b] - lower[a]))
        clearance = sh.LineString(xz[[a, b]]).distance(road)
        yield {
            "support_indices": support[i : i + 2].tolist(),
            "along_rail_m": [round(float(s[a]), 4), round(float(s[b]), 4)],
            "vertical_deviation_m": round(float(abs(delta[:, 1]).max()), 5),
            "plan_deviation_m": round(
                float(np.linalg.norm(delta[:, [0, 2]], axis=1).max()), 5
            ),
            "chord_clearance_m": round(clearance, 5),
            "chord_under_25cm": clearance < 0.25,
        }


def inspect_rails(rails, posts, road, terrain, faces, axis, step):
    if __package__:
        from .trees import _heights
    else:
        from trees import _heights

    time, survey, timed_length = axis
    centres = np.array([top[[0, 2]] for _, top, _ in posts])
    samples = [_samples(lo, hi, step) for _, _, lo, hi in rails]
    coords = np.concatenate([centres] + [lo[:, [0, 2]] for _, _, lo, _ in samples])
    ground = _heights(coords, terrain, faces)
    _require(np.isfinite(ground).all(), "No terrain support at a rail sample")
    supports = [
        {
            "id": uid,
            "centre_xz_m": top[[0, 2]].round(4).tolist(),
            "exposed_m": round(float(top[1] - g), 5),
            "penetration_m": round(float(g - bottom[1]), 5),
        }
        for (uid, top, bottom), g in zip(posts, ground[: len(posts)], strict=True)
    ]
    results = []
    cursor = len(posts)
    for (uid, seg, lower, _), (s, q, bottom, high) in zip(rails, samples, strict=True):
        floor = ground[cursor : cursor + len(q)]
        cursor += len(q)
        signed = bottom[:, 1] - floor
        i = int(signed.argmin())
        start, end = seg.get("start_m"), seg.get("end_m")

        def position(at, a=start, b=end, total=s[-1]):
            if a is None or b is None:
                return None
            station = a + (b - a) * at / total
            return {
                "station_m": round(float(station), 4),
                "timed_m": round(float(np.interp(station, survey, time)), 4),
            }

        spans = list(_spans(lower, s, centres, road))
        for span in spans:
            a, b = span["along_rail_m"]
            span["midpoint_estimate"] = position((a + b) * 0.5)
            span["overlaps_timed"] = (
                None
                if span["midpoint_estimate"] is None
                else bool(
                    position(a)["timed_m"] < timed_length and position(b)["timed_m"] > 0
                )
            )
            for idx, along in zip(span["support_indices"], (a, b), strict=True):
                if supports[idx]["id"] == uid:
                    supports[idx]["position_estimate"] = position(along)
        results.append(
            {
                "id": uid,
                "start_m": start,
                "end_m": end,
                "offset_max_m": seg.get("offset_max_m", 0),
                "samples": len(q),
                "lowest_edge_m": round(float(signed[i]), 5),
                "below_ground": bool(signed[i] < 0),
                "upper_edge_min_m": round(float((high - floor).min()), 5),
                "worst_estimate": position(q[i]),
                "worst_xz_m": bottom[i, [0, 2]].round(4).tolist(),
                "buried_estimate_m": round(_buried(q, signed), 4),
                "spans": spans,
            }
        )
    _require(all("position_estimate" in p for p in supports), "Unmatched post")
    spans = [span for run in results for span in run["spans"]]
    timed = [span for span in spans if span["overlaps_timed"]]
    summary = {
        "segments": len(results),
        "samples": len(coords) - len(posts),
        "posts": len(posts),
        "min_post_penetration_m": min(s["penetration_m"] for s in supports),
        "exposed_range_m": [
            min(s["exposed_m"] for s in supports),
            max(s["exposed_m"] for s in supports),
        ],
        "segments_with_buried_edge": sum(r["below_ground"] for r in results),
        "min_edge_clearance_m": min(r["lowest_edge_m"] for r in results),
        "spans": len(spans),
        "chords_under_25cm": sum(s["chord_under_25cm"] for s in spans),
        "min_chord_clearance_m": min(s["chord_clearance_m"] for s in spans),
        "spans_overlapping_timed": len(timed),
        "timed_chords_under_25cm": sum(s["chord_under_25cm"] for s in timed),
        "timed_max_vertical_deviation_m": max(
            (s["vertical_deviation_m"] for s in timed), default=None
        ),
        "timed_max_plan_deviation_m": max(
            (s["plan_deviation_m"] for s in timed), default=None
        ),
    }
    return {"summary": summary, "rails": results, "supports": supports}


def diagnose(prepared: Path, mesh: Path, step=0.1):
    stage, doc, data = terrain_ir._read(prepared)
    meta = stage["validation"]
    terrain, faces = terrain_ir._arrays(doc, data, 1, terrain_ir.GRASS)
    pavement, _ = terrain_ir._arrays(doc, data, 0, acr.CODE)
    count = (meta["gate_rows"][-1] + 1) * meta["columns"]
    grid = pavement[:count].reshape(-1, meta["columns"], 3)
    road = sh.Polygon(perimeter(grid)[:, [0, 2]])
    _require(
        road.is_valid
        and acr._position_digest(grid) == meta["position_sha256"]
        and acr._position_digest(terrain) == meta["terrain"]["position_sha256"],
        "Stale stage geometry",
    )
    with np.load(mesh) as source:
        _require(
            acr._position_digest(acr._ir(source["vertices"], source["origin"][2]))
            == meta["position_sha256"],
            "Mismatched survey mesh",
        )
        axis = alignment(stage, source)
    rows = json.loads((prepared / "roadside-review.json").read_bytes())
    rails, posts = _decode(stage["objects"], rows)
    _require(
        rails and len(posts) == meta["roadside"]["posts"],
        "Missing rails or post count mismatch",
    )
    return {
        "stage": stage["id"],
        "scenery_sha256": meta["roadside"]["scenery_sha256"],
        "max_step_m": step,
        "timed_length_m": float(axis[2]),
        "basis": "Forward Stage IR. Local X east, Z south, Y absolute survey elevation (metres). Station and timed positions interpolate along each rail. Negative timing is approach. Clearance samples include vertices and may miss intervening extrema. Chords are hypothetical.",
        **inspect_rails(rails, posts, road, terrain, faces, axis, step),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "prepared", type=Path, help="Prepared forward Stage IR directory"
    )
    parser.add_argument("mesh", type=Path, help="Matching processed mesh.npz")
    parser.add_argument(
        "--step",
        type=float,
        default=0.10,
        help="Maximum horizontal sample spacing in metres",
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="Local diagnostic JSON"
    )
    args = parser.parse_args()
    report = diagnose(args.prepared, args.mesh, args.step)
    write_json(args.output, report)
    print(json.dumps(report["summary"], indent=2))
