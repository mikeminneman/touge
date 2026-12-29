"""Optional short cable links. Recheck a specific pair of anchors against original LP returns."""

import hashlib
import re
import tomllib
from collections import defaultdict

import numpy as np
import shapely as sh
from shapely.geometry import shape

from . import rail_evidence, road, scenery, survey, width
from .acr import _require


def _evidence(points, offset, dz):
    """Separate raised support from roads, sloping ground, hedges and long holes."""
    _, _, h, cls, _ = points.T
    tight = abs(offset) <= 0.18
    band = (cls != 2) & (h >= 0.4) & (h < 1.1)
    upper = tight & band
    ground = (cls == 2) & tight
    rear = (cls == 2) & (offset >= 0.20) & (offset <= 0.60)

    def median(x):
        return float(np.median(x)) if len(x) else None

    return (
        {
            "upper_hits": int(upper.sum()),
            "upper_m": median(h[upper]),
            "ground_m": median(h[ground]),
            "rear_m": median(h[rear]),
            "upper_sd_m": float(np.std(h[upper])) if upper.any() else None,
            "upper_max_offset_m": float(np.max(abs(offset[upper])))
            if upper.any()
            else None,
            "median_abs_to_top_m": median(abs(dz[upper])),
            "concentration": float(
                upper.sum() / max(1, (band & (abs(offset) <= 0.55)).sum())
            ),
            "tall_hits": int((tight & (h >= 1.1)).sum()),
        },
        upper,
        ground,
        rear,
    )


def _gate(points, offset, dz, start, end):
    info, upper, ground, rear = _evidence(points, offset, dz)
    s = points[:, 0]
    n = max(2, int(np.ceil((end - start) / 0.8)))

    def occupied(mask):
        return len(np.unique(np.floor(n * (s[mask] - start) / (end - start))))

    info.update(
        bins=n,
        upper_bins=occupied(upper),
        echo_stations_m=np.unique(s[upper].round(4)).tolist(),
        ground_bins=occupied(ground),
        rear_bins=occupied(rear),
        max_gap_m=float(np.diff(np.r_[start, s[upper], end]).max()),
    )
    issues = []
    if (
        info["upper_hits"] < 4
        or info["max_gap_m"] > 0.8
        or info["upper_bins"] < np.ceil(n * 2 / 3)
    ):
        issues.append("sparse_returns")
    if info["ground_bins"] < np.ceil(n * 2 / 3) or info["rear_bins"] < np.ceil(
        n * 2 / 3
    ):
        issues.append("missing_ground")
    elif info["upper_hits"] and (
        abs(info["ground_m"]) > 0.30
        or info["rear_m"] > info["upper_m"] - 0.35
        or not 0.4 <= info["upper_m"] - info["ground_m"] <= 1.0
    ):
        issues.append("raised_bank_or_height_mismatch")
    if info["upper_hits"] and (
        info["upper_sd_m"] > 0.15
        or info["median_abs_to_top_m"] > 0.15
        or info["concentration"] < 0.65
        or info["tall_hits"] > max(2, info["upper_hits"] * 0.25)
    ):
        issues.append("inconsistent_band")
    return info, issues


def measure_breaks(folder, fit, origin, features, breaks, sections):
    selected = defaultdict(list)
    for rec, chord, _ in breaks:
        name = rec["source_project"]
        if name in sections:
            selected[name].append((rec, chord))
        else:
            rec["issues"].append("unmeasured")
    for name, group in selected.items():
        _require(re.fullmatch(r"[a-zA-Z0-9_-]+", name), "Invalid local section")
        source = folder.parent / name
        with np.load(source / "road.npz") as model:
            frame = width.frame_id(model)
        lo = min(r["start_m"] for r, _ in group)
        hi = max(r["end_m"] for r, _ in group)
        points = rail_evidence._project(fit, source / "cloud.npz", lo - 1, hi + 1)
        for r, chord in group:
            if "section_boundary" in r["issues"]:
                continue
            for uid in r["anchor_ids"]:
                props = features[uid]["properties"]
                _require(
                    props.get("source_frame", props["frame"]) == frame,
                    "Wrong gap source frame",
                )
            a, b = r["start_m"], r["end_m"]
            p = rail_evidence._window(points, a + 0.001, b - 0.001)
            col = int(r["side"] == "left")
            sign = 2 * col - 1
            p = p[p[:, 1] * sign > 0]
            s, y, h, _, _ = p.T

            def at(values, station=s):
                return np.interp(station, fit["arc"], values)

            xy = np.column_stack([at(v) for v in fit["xy"].T]) + y[
                :, None
            ] * np.column_stack([at(v) for v in fit["normal"].T])
            xz = np.c_[xy[:, 0] - origin["easting"], origin["northing"] - xy[:, 1]]
            edge = at(fit["edges"][:, col])
            z = (
                h
                + at(fit["z"])
                + at(fit["bank"]) * y
                + at(fit["crown"]) * (y**2 - np.maximum(abs(y) - edge, 0) ** 2)
            )
            direction = (chord[-1, ::2] - chord[0, ::2]) / r["length_m"]
            along = (xz - chord[0, ::2]) @ direction
            offset = sign * (
                (xz - chord[0, ::2]) @ np.array([direction[1], -direction[0]])
            )
            dz = z - np.interp(along, [0, r["length_m"]], chord[[0, -1], 1])
            r["evidence"], issues = _gate(p, offset, dz, a, b)
            r["issues"].extend(issues)
    for r, _, _ in breaks:
        r["assessment"] = "review_candidate" if not r["issues"] else "hold"


def _proposal(item, features, reserved, frame):
    """Bind two exact, ordered and distinct end posts on one source section."""
    keys = {
        "source_project",
        "source_frame",
        "side",
        "anchor_ids",
        "stations_m",
        "upper_hits",
        "photo_review",
    }
    _require(
        set(item) == keys
        and item["side"] in ("left", "right")
        and isinstance(item["photo_review"], str)
        and item["photo_review"].strip()
        and type(item["upper_hits"]) is int
        and item["upper_hits"] >= 4,
        "Invalid reviewed link",
    )
    ids = item["anchor_ids"]
    _require(
        isinstance(ids, list)
        and len(ids) == 2
        and ids[0] != ids[1]
        and all(uid in features for uid in ids),
        "Missing or duplicate link anchor",
    )
    anchors = [features[k] for k in ids]
    left, right = props = [f["properties"] for f in anchors]
    _require(
        all(
            p.get("source_project") == item["source_project"]
            and p.get("source_frame") == item["source_frame"]
            and p.get("frame") == frame
            and p.get("side") == item["side"]
            and p.get("category") == "guardrail"
            and p.get("method") in ("raised_return_trace", "reviewed_elevated_band")
            and p.get("preview")
            and not p.get("partial_preview")
            and not p.get("override")
            and not p.get("skip")
            and not p.get("conflicts")
            for p in props
        ),
        "Stale, edited or withheld link anchor",
    )
    asset = scenery.choose_asset(left)
    _require(
        asset == scenery.choose_asset(right)
        and asset in ("roadside/guardrail", "roadside/cable_rail"),
        "Unsupported or mismatched cable assets",
    )
    a, b = left["end_m"], right["start_m"]
    _require(
        item["stations_m"] == [a, b] and 0.002 < b - a <= 4,
        "Wrong ordered link endpoints",
    )
    ll = np.array(
        [
            anchors[0]["geometry"]["coordinates"][-1],
            anchors[1]["geometry"]["coordinates"][0],
        ]
    )
    xy = np.column_stack(survey.FWD.transform(*ll[:, :2].T, errcheck=True))
    line = sh.LineString(xy)
    _require(1 <= line.length <= 3, "Cable link exceeds one supported post span")
    for other in reserved:
        if other["id"] in ids:
            continue
        p = other["properties"]
        if p["category"] in ("guardrail", "retaining_wall", "drainage_channel"):
            _require(
                line.distance(scenery._project(shape(other["geometry"]))) >= 0.30,
                "Competing or suppressed roadside trace",
            )
    heights = np.array([p["height_m"] for p in props])
    # The top cable on the existing four-strand visual proxy is at 91% of post height.
    # This prediction is checked again against the actual emitted endpoints.
    chord = np.c_[xy[:, 0], ll[:, 2] + heights * 0.91, -xy[:, 1]]
    rec = {
        "side": item["side"],
        "anchor_ids": ids,
        "source_project": item["source_project"],
        "start_m": a,
        "end_m": b,
        "length_m": line.length,
        "issues": [],
    }
    return rec, chord, ll


def detect(path, folder, target, existing, reserved, edits):
    spec = tomllib.loads(path.read_text(encoding="utf8"))
    frame = target["frame"]
    _require(
        set(spec) == {"frame", "link"} and spec["frame"] == frame and spec["link"],
        "Stale link review frame",
    )
    features = {f["id"]: f for f in existing}
    proposals = []
    used = set()
    for item in spec["link"]:
        rec, chord, ll = _proposal(item, features, existing + reserved, frame)
        u, v = rec["anchor_ids"]
        _require((u, 1) not in used and (v, 0) not in used, "Duplicate link endpoint")
        used.update(((u, 1), (v, 0)))
        proposals.append((rec, chord, ll))
    with np.load(folder / "road.npz") as model:
        fit = {**target, **{k: model[k] for k in ("z", "bank", "crown", "flags")}}
    fit["tangent"] = road.frame(fit["xy"])[0]
    fit["grade"] = np.gradient(fit["z"], fit["arc"])
    names = {r["source_project"] for r, _, _ in proposals}
    measure_breaks(
        folder, fit, {"easting": 0, "northing": 0}, features, proposals, names
    )
    found = []
    for item, (r, chord, ll) in zip(spec["link"], proposals, strict=True):
        info = r["evidence"]
        _require(
            not r["issues"] and info["upper_hits"] == item["upper_hits"],
            "Fresh support contradicts approved cable link",
        )
        ids = r["anchor_ids"]
        left, right = (features[k]["properties"] for k in ids)
        a, b = r["start_m"], r["end_m"]
        rows = (fit["arc"] >= a) & (fit["arc"] <= b)
        col = int(item["side"] == "left")
        edge = (
            fit["xy"][rows]
            + (2 * col - 1) * fit["normal"][rows] * fit["edges"][rows, col, None]
        )
        plan = chord[:, ::2] * [1, -1]
        _require(
            len(edge) >= 2
            and sh.LineString(plan).distance(sh.LineString(edge)) >= 0.25,
            "Insufficient link clearance",
        )

        def ends(key, first=left, last=right):
            return [first[key][-1], last[key][0]]

        dx, dy = plan[1] - plan[0]
        suffix = hashlib.sha256("\n".join(ids).encode()).hexdigest()[:16]
        uid = f"lp/roadside/{frame}/guardrail/{r['side']}/link/{suffix}"
        conflicts = ["edited_anchor"] if any(k in edits for k in ids) else []
        found.append(
            scenery.candidate(
                uid,
                "guardrail",
                sh.LineString(ll),
                scenery.LIDAR,
                min(0.25, left["confidence"], right["confidence"]),
                scenery.LIDAR_CREDIT,
                source_year=2019,
                source_project=item["source_project"],
                source_frame=item["source_frame"],
                method="measured_rail_link",
                frame=frame,
                side=r["side"],
                anchor_ids=ids,
                asset=scenery.choose_asset(left),
                preview=not conflicts,
                conflicts=conflicts,
                provisional=True,
                photo_review=item["photo_review"],
                review_warnings=[
                    "unconfirmed_structure",
                    "approximate_height",
                    "interpolated_between_posts",
                ],
                beam_evidence=info,
                echo_rows=info["upper_hits"],
                echo_stations_m=info["echo_stations_m"],
                max_spacing_m=round(info["max_gap_m"], 4),
                start_m=a,
                end_m=b,
                stations_m=[a, b],
                outward=ends("outward"),
                margin_m=ends("margin_m"),
                minimum_margin_m=round(
                    sh.LineString(plan).distance(sh.LineString(edge)), 3
                ),
                flagged_width_rows=int(np.count_nonzero(fit["flags"][rows])),
                height_m=round((left["height_m"] + right["height_m"]) * 0.5, 3),
                heights_m=[left["height_m"], right["height_m"]],
                height_basis="Varies between observed anchors",
                depth_m=0.16,
                depth_basis="Procedural thickness",
                vertical_reference="Original LP Z (m)",
                ground_z_m=ll[0, 2],
                width_m=round(r["length_m"], 3),
                heading_deg=round(float(np.degrees(np.arctan2(dx, dy)) % 360), 2) % 360,
            )
        )
    return found
