"""Offline source-ID check for partly buried, unshifted LP guardrails.

uv run --frozen python integrations/rail_faces.py data/processed/skyline \
  .work/skyline/occlusion.json --out .work/skyline/faces

Input comes from rail_occlusion.py. This report only proposes manual review.
It never modifies the stage, measured features, warnings or route overrides.
Uses Virtual Shizuoka FY2019 LP Ground and Ortho, Shizuoka Prefecture via
AIGID, CC BY 4.0. Credits and access terms are in DATA_SOURCES.md.
"""

import argparse
import itertools
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import laspy
import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import theilslopes

from touge import drainage_review, project, road, scenery, survey, width
from touge.acr import _require


def _frame(feature, row, model):
    """Interpolate the original unshifted trace by length in EPSG:6676 metres."""
    p = feature["properties"]
    s = np.asarray(p["stations_m"])
    line = np.asarray(feature["geometry"]["coordinates"], float)
    _require(
        p["frame"] == model["frame"]
        and p["side"] == row["side"]
        and p["method"] == row["method"]
        and p["asset"] == row["asset"]
        and line.shape == (len(s), 3)
        and np.isfinite(line).all()
        and len(s) >= 2
        and np.all(np.diff(s) > 0)
        and 0
        <= s[0]
        == row["start_m"]
        < row["end_m"]
        == s[-1]
        <= model["arc"][-1] + 0.001,
        "Stale or partial rail observation",
    )
    en = np.column_stack(survey.FWD.transform(*line[:, :2].T, errcheck=True))
    dist = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(en, axis=0), axis=1))]
    _require(
        np.all(np.diff(dist) > 0) and abs(dist[-1] - row["length_m"]) < 0.002,
        "Observation and placed length differ",
    )
    n = int(np.ceil(dist[-1] / 0.05))
    at = (np.arange(n) + 0.5) * dist[-1] / n
    station = np.interp(at, dist, s)
    xy = np.column_stack([np.interp(at, dist, k) for k in en.T])
    normal = np.column_stack(
        [np.interp(station, model["arc"], k) for k in model["normal"].T]
    )
    sign = 1 if p["side"] == "left" else -1
    normal *= sign / np.linalg.norm(normal, axis=1)[:, None]
    return {
        "xy": xy,
        "normal": normal,
        "along": at,
        "base": np.interp(at, dist, line[:, 2]),
        "sign": sign,
        "length": dist[-1],
    }


def _sheets(xy):
    # Include neighbours at sheet boundaries, even if only the shoulder crosses.
    box = xy[:, None, :] + np.array([[-1, -1], [-1, 1], [1, -1], [1, 1]])
    return sorted(
        {
            survey.sheet(int(i), int(j))
            for i, j in np.unique(np.floor(box.reshape(-1, 2) / [400, -300]), axis=0)
        }
    )


def _read_sheet(path, xy):
    """Stream only nearby observations. Processed section clouds omit LAS source IDs."""
    tree = cKDTree(xy)
    rows = []
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith(".las")]
        _require(
            len(names) == 1 and Path(names[0]).stem == path.stem, "Wrong LP Ground tile"
        )
        with archive.open(names[0]) as raw, laspy.open(raw) as src:
            lo, hi = (
                np.array([tree.mins - 1, tree.maxes + 1]) - src.header.offsets[:2]
            ) / src.header.scales[:2]
            for chunk in src.chunk_iterator(250000):
                k = np.flatnonzero(
                    (chunk.X >= lo[0])
                    & (chunk.Y >= lo[1])
                    & (chunk.X <= hi[0])
                    & (chunk.Y <= hi[1])
                )
                if not len(k):
                    continue
                local = chunk[k]
                near = tree.query(np.c_[local.x, local.y], distance_upper_bound=1.0)[0]
                k = k[np.isfinite(near)]
                if len(k):
                    selected = chunk[k]
                    rows.append(
                        np.c_[
                            selected.x,
                            selected.y,
                            selected.z,
                            selected.classification,
                            selected.point_source_id,
                        ]
                    )
    return np.vstack(rows) if rows else np.empty((0, 5))


def _local(frame, points):
    dist, j = cKDTree(frame["xy"]).query(points[:, :2])
    n = frame["normal"][j]
    delta = points[:, :2] - frame["xy"][j]
    d = (delta * n).sum(1)
    x = frame["along"][j] + (delta * n[:, ::-1] * [1, -1]).sum(1) * frame["sign"]
    h = points[:, 2] - frame["base"][j]
    return np.c_[x, d, h, points[:, 3:]][(dist < 1) & (x >= 0) & (x < frame["length"])]


def _fit(x, h, d):
    """Estimate outward distance as a function of height using class 2 alone.

    Hold out each metre in turn. This checks spatial repetition within one
    LAS source ID. It does not establish independent survey accuracy.
    """
    if not 12 <= len(h) <= 2000 or np.ptp(h) < 0.8:
        return None  # Theil-Sen is quadratic. Keep dense or sparse cases on hold.
    fit = theilslopes(d, h, method="joint")
    median, p90 = np.quantile(abs(d - fit.intercept - fit.slope * h), [0.5, 0.9])
    if not (0.05 <= fit.slope <= 0.55 and median <= 0.05 and p90 <= 0.12):
        return None
    metre = np.floor(x)
    errors = []
    for i in np.unique(metre):
        train = metre != i
        if train.sum() < 8 or np.ptp(h[train]) < 0.8:
            continue
        check = theilslopes(d[train], h[train], method="joint")
        errors.extend(abs(d[~train] - check.intercept - check.slope * h[~train]))
    if len(errors) < 0.8 * len(h) or np.quantile(errors, 0.9) > 0.12:
        return None
    return {
        "intercept_m": fit.intercept,
        "run_per_rise": fit.slope,
        "offset_at_60cm_m": fit.intercept + 0.6 * fit.slope,
        "median_m": median,
        "p90_m": p90,
        "held_points": len(errors),
        "held_p90_m": float(np.quantile(errors, 0.9)),
    }


def _evidence(points, length):
    """Test the elevated returns separately against matching ground surfaces."""
    x, d, h, cls, ids = points.T
    upper = (cls != 2) & (abs(d) <= 0.18) & (h >= 0.35) & (h <= 1.35)
    ground = (cls == 2) & (abs(d) <= 0.65) & (h >= 0.08) & (h < 1.6)
    bed = (cls == 2) & (abs(h) <= 0.22)
    scaled = np.c_[x / 0.45, d / 0.12]
    # An ellipse of radii 45 cm along and 12 cm across the trace.
    combined = cKDTree(scaled[bed])
    sources = []
    for source in np.unique(ids):
        k = source == ids
        u = k & upper
        g = k & ground
        fit = _fit(x[g], h[g], d[g])
        aligned = 0
        if fit:
            aligned = int(
                (
                    abs(d[u] - fit["intercept_m"] - fit["run_per_rise"] * h[u]) <= 0.08
                ).sum()
            )
        same = cKDTree(scaled[k & bed])
        sources.append(
            {
                "id": int(source),
                "ground": int(g.sum()),
                "upper": int(u.sum()),
                "same_source_bed": int((same.query(scaled[u])[0] <= 1).sum()),
                "any_source_bed": int((combined.query(scaled[u])[0] <= 1).sum()),
                "fit": fit,
                "aligned": aligned,
            }
        )
    edges = np.linspace(0, length, max(2, 1 + round(length / 2)))
    raised = isolated = 0
    for a, b in itertools.pairwise(edges):
        block = (x >= a) & (x < b)
        foot = block & (cls == 2) & (d > -0.45) & (d < -0.2)
        rear = block & (cls == 2) & (d > 0.2) & (d < 0.6)
        band = block & upper
        if not (foot.any() and rear.any() and band.any()):
            continue
        top = np.median(h[band])
        back = np.median(h[rear])
        rise = back - np.median(h[foot])
        raised += int(rise > 0.5 and back >= top - 0.12)
        under = block & bed & (abs(d - np.median(d[band])) <= 0.12)
        isolated += int(under.sum() >= 2 and rise < 0.3 and back <= top - 0.35)
    return {
        "sources": sources,
        "upper": int(upper.sum()),
        "aligned": sum(r["aligned"] for r in sources),
        "covered_metres": len(np.unique(np.floor(x[upper]))),
        "bins": len(edges) - 1,
        "raised_bins": raised,
        "isolated_bins": isolated,
    }


def _image(raw, frame):
    """A nearby narrow bright streak or poor visibility keeps the case on hold."""
    cols = np.arange(-4, 5) * 0.2
    strip = frame["xy"][::4, None] + frame["normal"][::4, None] * cols[None, :, None]
    rgb, tiles = drainage_review._ortho(raw, strip)
    gray = rgb @ [0.299, 0.587, 0.114]
    lit = (gray[:, :-4] >= 45) & (gray[:, 4:] >= 45) & (gray[:, 2:-2] > 0)
    bright = lit & ((gray[:, 2:-2] - np.maximum(gray[:, :-4], gray[:, 4:])) >= 15)
    return {
        "tiles": tiles,
        "lit": float(lit[:, 2].mean()),
        "bright": float(bright[:, 2].mean()),
        "nearby_bright": float(bright.mean(0).max()),
    }


def _mobile(raw, sheets):
    """Return the local catalogue checks only. A tile hit requires separate review."""
    result = {}
    for code in sheets:
        index = raw / "index"
        files = sorted(index.glob(f"*_MMS_Ground_08_{code[2:4]}_{code[4:6]}.json"))
        result[code] = {f.name[:4]: code in json.loads(f.read_bytes()) for f in files}
    return result


def _holds(r):
    stats = r["evidence"]
    sources = stats["sources"]
    n = stats["upper"]
    photo = r["ortho"]
    tests = {
        "manual_edit_or_link": not r["protected"],
        "not_completely_obscured": r["hidden_m"] > 0,
        "insufficient_upper_support": n >= 10
        and stats["covered_metres"] >= 0.6 * r["length_m"],
        "no_repeated_source_faces": sum(
            s["id"] > 0 and s["aligned"] >= 2 for s in sources
        )
        >= 2,
        "face_does_not_explain_echoes": stats["aligned"] >= 0.9 * n,
        "separate_support_possible": sum(s["same_source_bed"] for s in sources) <= n / 3
        and stats["isolated_bins"] == 0,
        "weak_rear_rise": stats["raised_bins"] >= 0.75 * stats["bins"],
        "poor_photo": photo["lit"] >= 0.7,
        "possible_photo_stripe": photo["bright"] < 0.1
        and photo["nearby_bright"] < 0.35,
        "mobile_review_needed": bool(r["mobile_catalogue"])
        and all(
            "2019" in index and not any(index.values())
            for index in r["mobile_catalogue"].values()
        ),
    }
    return [reason for reason, ok in tests.items() if not ok]


def _proposal(r):
    """A suggestion for the human reviewer, never a decision to edit the route."""
    if _holds(r):
        return None
    ev = r["evidence"]
    return {
        "preview": False,
        "note": (
            f"{r['start_m']:.1f}-{r['end_m']:.1f} m {r['side']}. "
            f"{ev['aligned']}/{ev['upper']} raised returns follow steep ground faces within 8 cm "
            "when checked by LAS source ID. A separate rail is unconfirmed. Retain the observation and warnings."
        ),
    }


def _register(folder, audit):
    path = folder / "scenery.geojson"
    with np.load(folder / "road.npz") as fit:
        model = {
            "arc": fit["arc"],
            "normal": road.frame(fit["xy"])[1],
            "frame": width.frame_id(fit),
        }
    _require(
        audit["stage"] == folder.name
        and audit["frame"] == model["frame"]
        and audit["scenery_sha256"] == project.sha(path)
        and audit["source"] == scenery.LIDAR,
        "Mismatched rail audit, survey or scenery",
    )
    features = {f["id"]: f for f in json.loads(path.read_bytes())["features"]}
    linked = {k for r in audit["measured_links"] for k in r["anchor_ids"]}
    counts = Counter(r["id"] for r in audit["segments"])
    pending = []
    excluded = []
    for r in audit["segments"]:
        if r["display"]["fully_clear_m"] >= r["length_m"] - 1e-5:
            continue
        uid = r["id"]
        feature = features[uid]
        props = feature["properties"]
        if (
            counts[uid] != 1
            or r["offset_max_m"] > 0
            or r["plan_deviation_m"] > 0.002
            or props["source"] != scenery.LIDAR
            or props["category"] != "guardrail"
            or props["method"]
            not in ("raised_return_trace", "raised_return_continuation")
            or props["start_m"] != r["start_m"]
            or props["end_m"] != r["end_m"]
        ):
            excluded.append(uid)
            continue
        protected = bool(
            props.get("override")
            or r.get("override")
            or uid in linked
            or props.get("anchor_ids")
        )
        frame = _frame(feature, r, model)
        pending.append((r, frame, protected, _sheets(frame["xy"])))
    return pending, excluded


def review(folder, report, raw=survey.RAW):
    audit = json.loads(report.read_bytes())
    pending, excluded = _register(folder, audit)
    regions = defaultdict(list)
    for _, frame, _, codes in pending:
        for code in codes:
            regions[code].append(frame["xy"])
    clouds = {}
    hashes = {}
    for code, traces in sorted(regions.items()):
        path = raw / "2019/LP/Ground/08" / code[2:4] / code[4:6] / (code + ".zip")
        clouds[code] = _read_sheet(path, np.vstack(traces))
        hashes[code] = project.sha(path)
    rows = []
    for row, frame, protected, codes in pending:
        local = _local(frame, np.vstack([clouds[c] for c in codes]))
        values = {
            key: row[key]
            for key in (
                "id",
                "side",
                "start_m",
                "end_m",
                "length_m",
                "confidence",
                "flagged_width_rows",
                "warnings",
            )
        }
        values.update(
            protected=protected,
            hidden_m=row["display"]["all_hidden_m"],
            physical_hidden_m=row["collision"]["all_hidden_m"],
            buried_posts=[
                p
                for p in audit["posts"]
                if p["id"] == row["id"] and p["display"]["visible_m"] == 0
            ],
            evidence=_evidence(local, frame["length"]),
            ortho=_image(raw, frame),
            mobile_catalogue=_mobile(raw, codes),
        )
        values["hold_reasons"] = _holds(values)
        rows.append(values)
    return {
        "source": scenery.LIDAR + " Ground and Ortho",
        "attribution": scenery.LIDAR_CREDIT,
        "purpose": "Review potential sloping faces. No geometry, warnings, overrides or measurements changed.",
        "limits": "Exploratory checks calibrated on this route. LAS source IDs can share systematic error. Aerial contrast is a veto only. Catalogue entries indicate possible mobile coverage.",
        "coordinates": "EPSG:6676 metres, outward across the observed line, elevation above its original LP base. Offsets fitted separately by LAS source ID.",
        "stage": audit["stage"],
        "frame": audit["frame"],
        "scenery_sha256": audit["scenery_sha256"],
        "audit_sha256": project.sha(report),
        "ground_sha256": hashes,
        "excluded": excluded,
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("report", type=Path, help="Matching rail_occlusion JSON report")
    parser.add_argument("--raw", type=Path, default=survey.RAW)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = review(args.folder, args.report, args.raw)
    proposals = {r["id"]: change for r in result["rows"] if (change := _proposal(r))}
    survey.write_json(args.out / "rail-faces.json", result)
    survey.write_json(args.out / "review-proposal.json", proposals)
    print(
        f"{len(result['rows'])} inspected, {len(proposals)} proposed for manual review"
    )


if __name__ == "__main__":
    main()
