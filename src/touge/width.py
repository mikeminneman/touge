"""Cross-road evidence in the signed frame of the surveyed baseline.

Distance along the pilot and its original surface model remain the reference
when either edge moves. Paired limits use positive distances [right, left].
"""

import hashlib
import json

import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, median_filter
from scipy.optimize import minimize

from . import margins, road, survey

OFFSETS = np.arange(-60, 61) / 10
SIGNS = np.array([-1, 1])


def observations(r, p, intensity, photos):
    """Sample the photographs and training points in the same 10 cm bins."""
    s = r["arc"]
    normal = road.frame(r["xy"])[1]
    positions = r["xy"][:, None] + OFFSETS[None, :, None] * normal[:, None]
    rgb = survey.orthophoto(photos, positions)
    original = r["paint"][:, ::2] - r["xy"][:, None]
    raw = SIGNS * np.sum(original * normal[:, None], axis=2)
    i, ds, lateral = road.project(r["xy"], p)
    keep = (abs(lateral) <= 6) & (abs(ds) <= 0.35) & ~road.holdout(p)
    i, ds, lateral, intensity = (a[keep] for a in (i, ds, lateral, intensity))
    expected = (
        r["z"][i]
        + ds * np.gradient(r["z"], s)[i]
        + lateral * r["bank"][i]
        + lateral**2 * r["crown"][i]
    )
    delta = p[keep, 2] - expected
    shape = (len(s), len(OFFSETS))
    cell = i * shape[1] + np.rint(lateral * 10).astype(int) + 60

    def aggregate(values, mask, sigma):
        ind = cell[mask]

        def spread(w=None):
            arr = np.bincount(ind, weights=w, minlength=np.prod(shape))
            return gaussian_filter(
                arr.reshape(shape).astype(float), sigma, mode="nearest"
            )

        count = spread()
        return np.divide(
            spread(values[mask]), count, where=count > 0.16, out=np.full(shape, np.nan)
        )

    residual = aggregate(np.clip(delta, -1, 1), abs(delta) < 1, (1.2, 0.55))
    power = aggregate(intensity, abs(delta) < 0.13, (1.8, 0.65))
    return {"raw": raw, "rgb": rgb, "power": power, "residual": residual}


def contrast(power):
    """Local stripe-to-asphalt contrast, independent of overall exposure."""
    floor = np.maximum(1, np.nan_to_num(power))
    near = gaussian_filter1d(floor, 0.55, axis=1)
    # A broad bright shoulder should not beat a thin stripe. Require two flanks.
    bg = gaussian_filter1d(floor, 1.05, axis=1)
    flank = np.maximum(np.roll(bg, 4, 1), np.roll(bg, -4, 1))
    valid = np.isfinite(power)
    enough = valid & np.roll(valid, 4, 1) & np.roll(valid, -4, 1)
    enough[:, :4] = enough[:, -4:] = False
    return np.where(enough, np.clip((near / flank - 1.15) / 0.85, 0, 1), 0)


def center_shift(o, *, photo_prior=False):
    score = contrast(o["power"])
    band = abs(OFFSETS) <= 2.2
    offset, signal = road.ridge(6 * score[:, band], OFFSETS[band], 0, 1.6)
    # Recover the centre of broad or saturated peaks instead of hugging the
    # bin nearest the prior. Restrict this to a single stripe neighbourhood.
    local = score * (abs(OFFSETS[None, :] - offset[:, None]) < 0.25)
    offset = np.divide(
        (local * OFFSETS).sum(axis=1),
        local.sum(axis=1),
        out=offset.copy(),
        where=local.sum(axis=1) > 0,
    )
    weight = np.clip(signal / 2, 0, 1)
    # Smooth the measured location, attenuating unsupported displacements.
    support = gaussian_filter1d(weight, 5)
    # Where laser paint is intermittent the hard floor creates kinks at
    # the threshold. Give missing observations a weak zero-displacement
    # photographic vote instead. Full support and the raw signals are unchanged.
    denom = support + 0.2 * (1 - support) if photo_prior else np.maximum(support, 0.25)
    shift = gaussian_filter1d(offset * weight, 5) / denom
    return shift, weight


def stripes(r, o):
    """Trace each edge independently using a registered photographic prior."""
    score = contrast(o["power"])
    shift, center_support = center_shift(o)
    normal = road.frame(r["xy"])[1]
    photo_offset = np.sum((r["paint"][:, 1] - r["xy"]) * normal, axis=1)
    photo = o["raw"] - photo_offset[:, None] * SIGNS
    line, strength = [], []
    for j, side in enumerate(SIGNS):
        d = side * OFFSETS
        band = (d >= 1.8) & (d <= 5.1)
        prior = np.clip(photo[:, j] + side * shift, 2, 4.8)
        photo_strength = np.minimum(1, r["signal"][:, 2 * j] / 1.2)
        # Reject kerbs, steep breaks and bright vegetation before tracing.
        dz = np.nan_to_num(abs(o["residual"][:, band]), nan=1.0)
        probability = score[:, band] * np.clip((0.085 - dz) / 0.04, 0, 1)
        ridge, value = road.ridge(6 * probability, d[band], prior[:, None], 0.55)
        # In gaps the photo is provisional even when it follows the same curve.
        # A detached reflection far outside the line needs independent support.
        valid = (value > 1.2) & (abs(ridge - prior) < 0.70)
        dest = np.where(valid, ridge, prior)
        w = np.where(valid, 1, 0.12 + 0.16 * photo_strength)
        line.append(gaussian_filter1d(w * dest, 4) / gaussian_filter1d(w, 4))
        strength.append(np.where(valid, value / 6, 0))
    return {
        "line": np.column_stack(line),
        "strength": np.column_stack(strength),
        "center_support": center_support,
        "photo": photo,
    }


def frame_id(r):
    # A correction belongs to an ordered sequence of geographic locations.
    mm = np.rint(r["xy"] * 1000).astype("<i8")
    return hashlib.sha256(mm.tobytes()).hexdigest()[:20]


def apply_anchors(arc, auto, file, project, frame):
    """Match the browser's nearest-station, independent cosine tapers."""
    s = np.round(arc, 4)
    edge = np.asarray(auto, dtype=float).copy()
    if (
        not isinstance(file, dict)
        or file.get("version") != 1
        or file.get("frame") != frame
        or file.get("project") != project
        or not isinstance(file.get("anchors"), list)
    ):
        raise ValueError("Width corrections do not match this project or survey frame")
    indices = []
    for a in file["anchors"]:
        if (
            not isinstance(a, dict)
            or a.get("side") not in ("right", "left")
            or not isinstance(a.get("note", ""), str)
        ):
            raise ValueError("Invalid correction side or note")
        for key, low, high in (
            ("s", 0, s[-1]),
            ("radius", 2, 50),
            ("distance", 1.8, 5.8),
        ):
            v = a.get(key)
            if type(v) not in (int, float) or not low <= v <= high:
                raise ValueError(f"Invalid correction {key}")
        index = int(abs(s - a["s"]).argmin())
        indices.append((int(a["side"] == "left"), index, a["radius"], a["distance"]))
    previous = {}
    for side, i, radius, distance in sorted(indices):
        if side in previous:
            last, extent = previous[side]
            if s[i] - last < max(extent, radius):
                raise ValueError(
                    "Move same-side anchors at least the larger radius apart"
                )
        previous[side] = (s[i], radius)
        delta = distance - auto[i, side]
        edge[:, side] += (
            delta * (1 + np.cos(np.pi * np.minimum(1, abs(s - s[i]) / radius))) / 2
        )
    if not np.isfinite(edge).all() or np.any((edge < 1.8 - 1e-9) | (edge > 5.8 + 1e-9)):
        raise ValueError("Correction moves an edge outside the supported corridor")
    return edge


def prior_limits(line, features):
    """Keep the lane plus supported, contiguous paving short of a lip or drain."""
    pavement, drain, barrier = (features[k] for k in ("pavement", "drain", "barrier"))
    # Allow for a 10 cm search bin and the start of a trough. Don't extend to posts.
    bound = np.fmin(np.fmin(pavement - 0.10, drain - 0.25), barrier - 0.20)
    known = np.isfinite(pavement) & (features["support"] >= 0.48)
    delta = np.where(known, np.clip(bound - line, -0.35, 1.45), 0.0)
    # Stabilise isolated side observations over 2 m. Keep every raw candidate for review.
    margin = gaussian_filter1d(median_filter(delta, size=(5, 1)), 4, axis=0)
    auto = line + margin
    return auto


def limits(line, features, stations=None):
    """Fit each side subject to explicit clearance at sampled roadside features."""
    prior = prior_limits(line, features)
    upper = np.fmin(
        np.fmin(features["pavement"] - 0.05, features["drain"] - 0.15),
        features["barrier"] - 0.15,
    )
    if np.any(upper < 1.8):
        locations = [
            f"{stations[i] if stations is not None else i:.1f} {'left' if j else 'right'} ({upper[i, j]:.2f} m)"
            for i, j in np.argwhere(upper < 1.8)[:12]
        ]
        unit = "guide metres" if stations is not None else "sample"
        raise ValueError(
            f"Obstruction too close to centre for automatic mesh at {unit} "
            + ", ".join(locations)
        )
    edges = []
    for j in range(2):
        target = prior[:, j]
        cap = np.fmin(upper[:, j], 5.8)

        def cost(x, target=target):
            # Penalise local changes in slope on the 0.5 m station lattice.
            bend = np.diff(x, n=2)
            diff = x - target
            grad = diff.copy()
            grad[:-2] += 64 * bend
            grad[1:-1] -= 128 * bend
            grad[2:] += 64 * bend
            return 0.5 * (diff @ diff + 64 * (bend @ bend)), grad

        result = minimize(
            cost,
            np.minimum(target, cap),
            jac=True,
            method="L-BFGS-B",
            bounds=list(zip(np.full(len(cap), 1.8), cap)),
            options={"ftol": 1e-10},
        )
        if not result.success:
            raise ValueError("Unstable width fit: " + str(result.message))
        edges.append(result.x)
    return np.column_stack(edges)


def shoulder_check(r, p):
    """Evaluate independent return subset outside paint using the same height model."""
    p = p[road.holdout(p)]
    i, ds, y = road.project(r["xy"], p)
    j = (y > 0).astype(int)
    d = r["arc"][i] + ds
    keep = (
        (abs(y) > r["line"][i, j] + 0.05)
        & (abs(y) < r["edges"][i, j] - 0.05)
        & (d >= 0)
        & (d <= r["arc"][-1])
    )
    y = y[keep]
    z, b, c = [np.interp(d[keep], r["arc"], r[k]) for k in ("z", "bank", "crown")]
    error = abs(p[keep, 2] - (z + b * y + c * y * y))
    counts = np.bincount(i[keep][error > 0.06], minlength=len(r["arc"]))
    return counts, {
        "count": len(error),
        "above_6cm": int(np.sum(error > 0.06)),
        "abs_m": np.percentile(error, [50, 95, 100]).tolist() if len(error) else [],
    }


def solve(
    trace, points, classes, intensity, photos, project, patch_path, *, photo_prior=False
):
    training_ground = classes == 2
    p = points[training_ground]
    power = intensity[training_ground]
    base = road.fit(trace, p)
    first = observations(base, p, power, photos)
    shift, quality = center_shift(first, photo_prior=photo_prior)
    xy = trace["xy"] + shift[:, None] * road.frame(trace["xy"])[1]
    aligned = {**trace, "xy": xy}
    provisional = road.fit(aligned, p)
    obs = observations(provisional, p, power, photos)
    a = stripes(provisional, obs)
    # Refit to the interior of each lane, before considering any wider shoulders.
    line = a["line"]
    model = road.fit({**aligned, "fit_edges": line, "width": line.sum(axis=1)}, p)
    obs = observations(model, p, power, photos)
    # Start inside the inferred stripe so a conflicting earlier break is visible.
    features = margins.detect(model, points, classes, intensity, line - 0.45)
    auto = limits(line, features, trace["s"])
    frame = frame_id(model)
    patch = {"version": 1, "project": project, "frame": frame, "anchors": []}
    if patch_path.is_file():
        patch = json.loads(patch_path.read_text(encoding="utf-8-sig"))
    edge = apply_anchors(model["arc"], auto, patch, project, frame)
    evidence = dict(
        **obs,
        **a,
        **features,
        auto=auto,
        edge=edge,
        shift=shift,
        base=base["width"],
        original_review=base["flags"],
        quality=quality,
    )
    flags = reasons(model, evidence)
    if photo_prior:
        flags["Sparse registration"] = quality < 0.5
    if "reviewed_guide" in trace:
        flags["Reviewed guide prior"] = trace["reviewed_guide"]
    model.update(
        edges=edge,
        width=edge.sum(axis=1),
        flags=np.logical_or.reduce(list(flags.values())),
        initial_xy=base["xy"],
        initial_width=base["width"],
        initial_arc=base["arc"],
        line=line,
        signal_lidar=a["strength"],
        center_support=quality,
        auto=auto,
    )
    high, evidence["shoulder_check"] = shoulder_check(model, p)
    flags["Shoulder height"] = high > 0
    model["flags"] |= high > 0
    return model, evidence, flags, patch


def reasons(r, e):
    discrepancy = np.abs(e["line"] - e["photo"])
    total = e["line"].sum(axis=1)
    return {
        "Weak photo": e["original_review"],
        "Geometry review": r["missing"] | (r["mad"] > 0.06) | (abs(r["bank"]) > 0.13),
        "Centre alignment": (abs(e["shift"]) > 0.5) | (e["quality"] < 0.5),
        "Stripe disagreement": (discrepancy > 0.35).any(axis=1),
        "Faint paint in both sources": (
            (e["strength"] < 0.2) & (r["signal"][:, ::2] < 0.6)
        ).any(axis=1),
        "Unusual width": (e["base"] < 5.9)
        | (e["base"] > 7.3)
        | (total < 5.6)
        | (total > 7.6),
        "Weak pavement break": (e["support"] < 0.48).any(axis=1),
        "Break inside line": (e["pavement"] < e["line"] - 0.10).any(axis=1),
        "Clearance constraint": (
            np.abs(e["auto"] - prior_limits(e["line"], e)) > 0.10
        ).any(axis=1),
        "Check clearance": (
            (e["edge"] > e["pavement"] + 0.05)
            | (e["edge"] > e["drain"] - 0.1)
            | (e["edge"] > e["barrier"] - 0.1)
        ).any(axis=1),
        "Manual change": (abs(e["edge"] - e["auto"]) > 0.0001).any(axis=1),
    }


def intervals(mask):
    return np.flatnonzero(np.diff(np.r_[0, mask, 0])).reshape(-1, 2)


def review(s, e, flags):
    """One summary per contiguous run of each trigger, including overlaps."""
    for reason, mask in flags.items():
        for lo, hi in intervals(mask):
            k = slice(lo, hi)
            line = e["line"][k].sum(axis=1)
            edge = e["edge"][k].sum(axis=1)
            pairs = (e["support"][k] >= 0.48).all(axis=1)
            count = int(pairs.sum())
            note = (
                f"Paint {line.min():.2f}–{line.max():.2f} m · mesh {edge.min():.2f}–{edge.max():.2f} m. "
                f"Both breaks supported at {count}/{hi - lo} stations. "
            )
            if reason == "Check clearance" or reason == "Break inside line":
                note += "Inspect lip and gutter before accepting the mesh edge."
            elif count == 0:
                note += "Unresolved boundary. Check the ground trace and shoulder."
            elif (e["strength"][k] >= 0.2).all(axis=1).mean() > 0.6:
                note += "Two laser stripes support a paint comparison."
            else:
                note += "Weak stripe evidence. Retain the uncertainty flag."
            yield {
                "start": float(s[lo]),
                "end": float(s[hi - 1]),
                "reason": reason,
                "note": note,
            }


def report(folder, r, e, flags, patch):
    s = np.round(r["arc"], 4)
    runs = sorted(review(s, e, flags), key=lambda row: row["start"])

    def row(i):
        def numbers(a, places):
            return [round(float(v), places) if np.isfinite(v) else None for v in a]

        return dict(
            s=s[i],
            z=round(r["z"][i], 5),
            bank=round(r["bank"][i], 7),
            crown=round(r["crown"][i], 8),
            base=round(e["base"][i], 4),
            shift=round(e["shift"][i], 4),
            rgb=e["rgb"][i].tobytes().hex(),
            intensity=numbers(e["power"][i], 0),
            residual=numbers(e["residual"][i] * 100, 2),
            flags=[name for name, mask in flags.items() if mask[i]],
            **{
                key: numbers(e[key][i], 6)
                for key in (
                    "line",
                    "raw",
                    "strength",
                    "pavement",
                    "support",
                    "drain",
                    "barrier",
                    "edge",
                    "auto",
                )
            },
        )

    data = {
        **{k: patch[k] for k in ("version", "project", "frame")},
        "rows": [row(i) for i in range(len(s))],
        "offsets": OFFSETS.tolist(),
        "runs": runs,
        "overrides": patch,
    }
    out = folder / "demo"
    out.mkdir(exist_ok=True)
    (out / "width.json").write_text(
        json.dumps(data, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )
    summary = {
        "stations": len(s),
        "rules": {
            k: {"stations": int(v.sum()), "runs": len(intervals(v))}
            for k, v in flags.items()
        },
        "max_shift_m": float(abs(e["shift"]).max()),
        "shift_at_m": s[abs(e["shift"]).argmax()],
        "paired_stripes": int((e["strength"] >= 0.2).all(axis=1).sum()),
        "paired_breaks": int((e["support"] >= 0.48).all(axis=1).sum()),
        "paint_width_m": np.percentile(e["line"].sum(axis=1), [0, 50, 100]).tolist(),
        "side_observations": {
            k: int(np.isfinite(e[k]).sum()) for k in ("pavement", "drain", "barrier")
        },
        "anchors": len(patch["anchors"]),
        "frame": patch["frame"],
        "independent_pilot_width_checks": 0,
        "shoulder_holdout": e["shoulder_check"],
    }
    survey.write_json(folder / "width-audit.json", {"summary": summary, "runs": runs})
    return summary
