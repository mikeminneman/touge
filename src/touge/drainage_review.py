"""Offline evidence review for flanked troughs. Never writes scenery or geometry.

Use complete local FY2019 LP clouds for the measurements. East and
north are EPSG:6676 metres, heights use the survey's vertical reference. Local
cross-sections increase outwards, so traffic is on the left of every plot.
"""

import argparse
import itertools
import json
import re
import zipfile
from collections import Counter, defaultdict
from contextlib import ExitStack
from html import escape
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from . import road, scenery, survey, width


def _chunks(path, batch=250_000):
    """Read aligned NPY rows from a local crop without materializing the archive."""
    with zipfile.ZipFile(path) as archive, ExitStack() as stack:
        streams = []
        for key in ("p", "cls", "intensity"):
            member = stack.enter_context(archive.open(key + ".npy"))
            if np.lib.format.read_magic(member) != (1, 0):
                raise ValueError("Unsupported survey array format")
            shape, fortran, dtype = np.lib.format.read_array_header_1_0(member)
            if (
                fortran
                or dtype.kind not in "iuf"
                or shape[1:] != ((3,) if key == "p" else ())
            ):
                raise ValueError("Invalid survey array")
            streams.append((member, shape, dtype))
        rows = streams[0][1][0]
        if any(shape[0] != rows for _, shape, _ in streams):
            raise ValueError("Misaligned survey arrays")
        for start in range(0, rows, batch):
            n = min(rows - start, batch)
            result = []
            for stream, shape, dtype in streams:
                count = n * (3 if len(shape) == 2 else 1)
                result.append(
                    np.frombuffer(stream.read(count * dtype.itemsize), dtype).reshape(
                        n, *shape[1:]
                    )
                )
            yield result


def _near(path, xy):
    """Select points within 1.7 m of a trace, retaining ground and other classes."""
    tree = cKDTree(xy)
    selected = []
    # Gate the spatial query by occupied 8 m cells and their eight neighbours.
    # The largest source section contains tens of millions of unrelated points.
    span = np.ceil((tree.maxes - tree.mins) / 8).astype(int) + 4
    occupied = np.zeros(span, dtype=bool)
    centers = np.floor((xy - tree.mins) / 8).astype(int) + 1
    for x in (-1, 0, 1):
        for y in (-1, 0, 1):
            occupied[centers[:, 0] + x, centers[:, 1] + y] = True
    for p, cls, signal in _chunks(path):
        ix = np.flatnonzero(
            ((p[:, :2] >= tree.mins - 2) & (p[:, :2] <= tree.maxes + 2)).all(1)
        )
        ij = np.floor((p[ix, :2] - tree.mins) / 8).astype(int) + 1
        ix = ix[occupied[ij[:, 0], ij[:, 1]]]
        ids = ix[np.isfinite(tree.query(p[ix, :2], distance_upper_bound=1.7)[0])]
        if len(ids):
            selected.append(np.c_[p[ids], cls[ids], signal[ids]])
    return np.vstack(selected) if selected else np.empty((0, 5))


def _frame(fit, props):
    points = np.asarray(props["samples"], float)
    if (
        props["frame"] != fit["frame"]
        or props["side"] not in ("left", "right")
        or points.ndim != 2
        or points.shape[1] != 4
        or len(points) < 2
        or not np.isfinite(points).all()
        or np.any(np.diff(points[:, 0]) <= 0)
        or points[0, 0] < 0
        or points[-1, 0] > fit["arc"][-1] + 0.001
    ):
        raise ValueError("Invalid gutter samples or stale frame")
    col = int(props["side"] == "left")
    sign = 2 * col - 1
    s = points[:, 0]
    rows = np.searchsorted(fit["arc"], s).clip(1, len(fit["arc"]) - 1)
    rows -= abs(fit["arc"][rows] - s) > abs(fit["arc"][rows - 1] - s)
    xy = points[:, 1:3]
    delta = xy - fit["xy"][rows]
    normal = fit["normal"][rows] * sign
    along = fit["tangent"][rows]
    distance = (delta * normal).sum(axis=1)
    if (
        np.any(distance <= 0)
        or np.any(abs(fit["arc"][rows] - s) > 0.01)
        or np.any(abs((delta * along).sum(1)) > 0.15)
    ):
        raise ValueError("Gutter does not match side or station")
    edge = fit["edges"][rows, col]
    return {
        "s": s,
        "xy": xy,
        "out": normal,
        "sign": sign,
        "distance": distance,
        "edge": edge - distance,
        "stripe": fit["line"][rows, col] - distance,
        "cross": sign * fit["bank"][rows] + 2 * fit["crown"][rows] * edge,
        "grade": fit["grade"][rows],
        "flagged": fit["flags"][rows],
        "guide": fit["s"][rows],
    }


def _section(fit, frame, cloud):
    """Remove local grade and crossfall using the edge tangent beyond pavement."""
    i, ds, lateral = road.project(fit["xy"], cloud)
    s = fit["arc"][i] + ds
    outward = frame["sign"]
    side = int(outward > 0)
    edge = fit["edges"][i, side]
    outside = np.maximum(0, outward * lateral - edge)
    height = (
        fit["z"][i]
        + fit["grade"][i] * ds
        + fit["bank"][i] * lateral
        + fit["crown"][i] * (lateral**2 - outside**2)
    )
    x = outward * lateral - np.interp(s, frame["s"], frame["distance"])
    ok = (s >= frame["s"][0] - 0.25) & (s <= frame["s"][-1] + 0.25) & (abs(x) <= 1.3)
    return np.c_[
        s[ok], x[ok], cloud[ok, 2] - height[ok], cloud[ok, 3:5], road.holdout(cloud[ok])
    ]


def _dip(p, minimum):
    """Depth below the lower of two locally measured flanks."""
    x = p[:, 1]
    bands = [
        p[(x >= a) & (x < b), 2] for a, b in [(-0.48, -0.2), (-0.1, 0.1), (0.2, 0.48)]
    ]
    if min(map(len, bands)) < minimum:
        return None
    inner, floor, outer = map(np.median, bands)
    return float(min(inner, outer) - floor)


def _profile(p):
    """Estimate the two half-depth crossings only across sampled neighbours."""
    grid = np.arange(-6, 7) * 0.1
    y = np.full(len(grid), np.nan)
    for i, x in enumerate(grid):
        local = p[abs(p[:, 1] - x) < 0.05, 2]
        if len(local) >= 3:
            y[i] = np.median(local)
    depth = _dip(p, 5)
    if depth is None or depth < 0.04 or not np.isfinite(y[6]):
        return None
    level = y[6] + depth / 2
    sides = []
    for direction in [-1, 1]:
        for i in range(6, 6 + 6 * direction, direction):
            j = i + direction
            if not np.isfinite(y[j]):
                return None
            if y[j] >= level:
                sides.append(grid[i] + 0.1 * direction * (level - y[i]) / (y[j] - y[i]))
                break
    return sides if len(sides) == 2 else None


def _geometry(p, start, end):
    """Test disjoint longitudinal bins so overlapping windows cannot vote twice."""
    ground = p[p[:, 3] == 2]
    train = ground[ground[:, 5] == 0]
    test = ground[ground[:, 5] == 1]
    bins = max(1, int((end - start + 0.5) // 1.5))
    edges = np.linspace(start - 0.25, end + 0.25, bins + 1)
    valid = confirmed = mixed = 0
    for a, b in itertools.pairwise(edges):
        local = p[(p[:, 0] >= a) & (p[:, 0] < b)]
        g = local[local[:, 3] == 2]
        observed = _dip(g[g[:, 5] == 0], 5)
        held = _dip(g[g[:, 5] == 1], 2)
        if observed is not None and held is not None:
            valid += 1
            confirmed += int(min(observed, held) >= 0.04)
        # Two elevation populations at nearly the same footprint can indicate a
        # grate, leaf litter, an obstacle or a sloping lip. Never infer a lid.
        center = local[abs(local[:, 1]) < 0.10]
        low = center[(center[:, 3] == 2) & (center[:, 2] < -0.07)]
        high = center[abs(center[:, 2]) <= 0.025]
        if len(low) >= 3 and len(high) >= 2:
            d = cKDTree(low[:, :2]).query(high[:, :2])[0]
            mixed += int(np.count_nonzero(d <= 0.08) >= 2)
    half = _profile(train)
    inner = train[(train[:, 1] >= -0.48) & (train[:, 1] < -0.2), 4]
    floor = train[abs(train[:, 1]) < 0.1, 4]
    ratio = None
    if len(inner) >= 5 and len(floor) >= 5 and np.median(inner) > 0:
        ratio = float(np.median(floor) / np.median(inner))
    return {
        "ground_returns": len(ground),
        "held_returns": len(test),
        "fit_dip_m": _dip(train, 5),
        "held_dip_m": _dip(test, 3),
        "bins": bins,
        "tested_bins": valid,
        "confirmed_bins": confirmed,
        "mixed_bins": mixed,
        "half_depth_width_m": float(half[1] - half[0]) if half else None,
        "half_depth_inner_m": float(half[0]) if half else None,
        "intensity_ratio": ratio,
    }


def _ribbon(frame):
    """Sample a four-metre swath at native spacing along the candidate line."""
    s = frame["s"]
    stations = np.arange(s[0], s[-1] + 0.001, 0.2)

    def at(key):
        return np.column_stack([np.interp(stations, s, v) for v in frame[key].T])

    return (
        at("xy")[:, None] + at("out")[:, None] * np.arange(-10, 11)[None, :, None] * 0.2
    )


def _ortho(raw, locations):
    """Look up TIFFs on disk only. An absent tile stays unobserved."""
    flat = locations.reshape(-1, 2)
    rgb = np.zeros((len(flat), 3), "u1")
    tiles = np.floor(flat / [400, -300]).astype(int)
    found = []
    for i, j in np.unique(tiles, axis=0):
        code = survey.sheet(int(i), int(j))
        path = raw / "2019/LP/Ortho/08" / code[2:4] / code[4:6] / (code + ".zip")
        if path.is_file():
            found.append(code)
            select = (tiles == [i, j]).all(1)
            rgb[select] = survey.orthophoto([path], flat[select])
    return rgb.reshape(*locations.shape[:-1], 3), found


def _photo(rgb):
    """Use only lit rows with visible pixels on both sides of the trough."""
    gray = rgb.astype(float) @ np.array([0.299, 0.587, 0.114])
    inner, center, outer = gray[:, 8], gray[:, 10], gray[:, 12]
    valid = (inner >= 45) & (outer >= 45) & (center > 0)
    contrast = (np.minimum(inner, outer) - center)[valid]
    return {
        "photo_rows": len(gray),
        "lit_rows": int(valid.sum()),
        "median_darkening": float(np.median(contrast)) if len(contrast) else None,
        "dark_fraction": float(np.mean(contrast >= 15)) if len(contrast) else None,
        "bright_fraction": float(
            np.mean((center - np.maximum(inner, outer))[valid] >= 15)
        )
        if len(contrast)
        else None,
    }


def classify(item):
    """Evidence tiers, never an assertion about construction or a probability."""
    if item["tested_bins"] == 0 or item["held_dip_m"] is None:
        return "insufficient"
    if item["mixed_bins"] >= 2:
        return "mixed_heights"
    if (
        item["fit_dip_m"] is None
        or min(item["held_dip_m"], item["fit_dip_m"]) < 0.04
        or item["confirmed_bins"] < 0.6 * item["tested_bins"]
    ):
        return "inconsistent"
    if (
        item["confirmed_bins"] >= 2
        and item["confirmed_bins"] >= 0.6 * item["bins"]
        and item["half_depth_width_m"] is not None
        and item["held_dip_m"] >= 0.07
        and item["lit_rows"] >= max(10, 0.6 * item["photo_rows"])
        and item["dark_fraction"] >= 0.6
        and not item["mixed_bins"]
    ):
        return "open_candidate"
    return "trough_only"


def _measure(folder, raw):
    with np.load(folder / "road.npz") as r:
        fit = {
            k: r[k]
            for k in ("arc", "s", "xy", "z", "bank", "crown", "edges", "line", "flags")
        }
    fit["frame"] = width.frame_id(fit)
    fit["grade"] = np.gradient(fit["z"], fit["arc"])
    fit["tangent"], fit["normal"] = road.frame(fit["xy"])
    groups = defaultdict(list)
    seen = set()
    for feature in json.loads((folder / "scenery.geojson").read_bytes())["features"]:
        p = feature["properties"]
        if (
            p.get("category") != "drainage_channel"
            or p.get("skip")
            or not p.get("samples")
        ):
            continue
        source = p.get("source_project", folder.name)
        if not re.fullmatch("[a-zA-Z0-9_-]+", source):
            raise ValueError("Invalid survey project")
        if feature["id"] in seen:
            raise ValueError("Duplicate gutter trace")
        seen.add(feature["id"])
        groups[source].append((feature["id"], p, _frame(fit, p)))
    if not groups:
        raise ValueError("No registered gutter traces")
    records = []
    cards = {}
    for source, entries in sorted(groups.items()):
        base = folder.parent / source
        with np.load(base / "road.npz") as original:
            source_frame = width.frame_id(original)
            if any(
                p.get("source_frame", p["frame"]) != source_frame for _, p, _ in entries
            ):
                raise ValueError("Stale source survey")
        print("Reviewing", source, len(entries), "traces", flush=True)
        cloud = _near(base / "cloud.npz", np.vstack([f["xy"] for _, _, f in entries]))
        tree = cKDTree(cloud[:, :2])
        for uid, p, f in entries:
            ids = np.unique(
                np.concatenate(tree.query_ball_point(f["xy"], 1.7)).astype(int)
            )
            local = _section(fit, f, cloud[ids])
            start, end = f["s"][[0, -1]]
            geometry = _geometry(local, start, end)
            shoulder = f["edge"] - f["stripe"] - 0.075
            record = {
                "id": uid,
                "section": source,
                "side": p["side"],
                "samples": len(f["s"]),
                "start_m": float(start),
                "end_m": float(end),
                "station_m": float((start + end) / 2),
                "guide_m": float(np.mean(f["guide"][[0, -1]])),
                "detector_confidence": p["confidence"],
                "edge_review_samples": int(f["flagged"].sum()),
                "trough_beyond_edge_m": float(-np.median(f["edge"])),
                "stripe_margin_m": float(np.median(shoulder)),
                "stripe_overhang_samples": int((shoulder < 0).sum()),
                "stripe_center_outside_samples": int((f["stripe"] > f["edge"]).sum()),
                "stripe_beyond_trough_samples": int((f["stripe"] > 0).sum()),
                "lip_clearance_m": float(
                    geometry["half_depth_inner_m"] - np.median(f["edge"])
                )
                if geometry["half_depth_inner_m"] is not None
                else None,
                "grade": float(np.median(f["grade"])),
                "outward_slope": float(np.median(f["cross"])),
                **geometry,
            }
            records.append(record)
            cards[uid] = (f, local, _ribbon(f))
    locations = np.vstack([cards[r["id"]][2] for r in records])
    photos, tiles = _ortho(raw, locations)
    first = 0
    for r in records:
        f, local, xy = cards[r["id"]]
        rgb = photos[first : first + len(xy)]
        first += len(xy)
        cards[r["id"]] = (f, local, rgb)
        r.update(_photo(rgb))
        r["evidence"] = classify(r)
    return fit["frame"], sorted(records, key=lambda x: x["station_m"]), cards, tiles


def _mobile(path, cards):
    """Only claim non-overlap if the entire mobile bounding box clears the samples."""
    if path is None or not path.is_file():
        return None
    lo, hi = np.full(2, np.inf), np.full(2, -np.inf)
    for p, _, _ in _chunks(path):
        lo = np.minimum(lo, p[:, :2].min(0))
        hi = np.maximum(hi, p[:, :2].max(0))
    if not np.isfinite([lo, hi]).all():
        raise ValueError("Missing mobile extent")
    samples = np.vstack([c[0]["xy"] for c in cards.values()])
    gap = np.linalg.norm(samples - np.clip(samples, lo, hi), axis=1)
    return {
        "crop": path.name,
        "min_bbox_distance_m": float(gap.min()),
        "within_2m_of_bbox": int((gap <= 2).sum()),
    }


LABELS = {
    "trough_only": "Supported trough",
    "open_candidate": "Possible open channel",
    "mixed_heights": "Mixed heights",
    "inconsistent": "Conflicting returns",
    "insufficient": "Sparse checks",
}


def _references(rows):
    """Show contrasts and failures across both sides, then fill any missing sections."""
    picks = {}

    def add(reason, items, score):
        available = [r for r in items if r["id"] not in picks]
        if available:
            best = max(available, key=score)
            picks[best["id"]] = (best, reason)

    repeat = [r for r in rows if r["confirmed_bins"] >= 2]
    add(
        "High and low returns close together",
        [r for r in rows if r["mixed_bins"] >= 2],
        lambda r: r["mixed_bins"],
    )
    add(
        "Dark strip and repeated depth",
        [r for r in repeat if r["dark_fraction"]],
        lambda r: r["dark_fraction"],
    )
    add(
        "Nominal stripe outside the shoulder",
        [r for r in rows if r["stripe_margin_m"] < 0],
        lambda r: -r["stripe_margin_m"],
    )
    add(
        "Half-depth crossing inside the modeled edge",
        [r for r in rows if (r["lip_clearance_m"] or 0) < 0],
        lambda r: -r["lip_clearance_m"],
    )
    add(
        "Weak check on a dark strip",
        [r for r in rows if r["evidence"] == "insufficient" and r["dark_fraction"]],
        lambda r: (r["dark_fraction"] or 0) * r["lit_rows"],
    )
    add(
        "Conflicting depth estimates",
        [r for r in rows if r["evidence"] == "inconsistent"],
        lambda r: abs((r["fit_dip_m"] or 0) - r["held_dip_m"]),
    )
    for side in ("left", "right"):
        add(
            "Deep trough on the " + side,
            [r for r in repeat if r["side"] == side],
            lambda r: r["held_dip_m"] or 0,
        )
    for section in sorted(
        {r["section"] for r in rows} - {p[0]["section"] for p in picks.values()}
    ):
        add(
            "Local cross-section",
            [r for r in rows if r["section"] == section],
            lambda r: r["confirmed_bins"],
        )
    return sorted(picks.values(), key=lambda item: item[0]["station_m"])[:12]


def _plot(path, frame, p, rgb):
    """Two georeferenced ortho strips beside the detrended returns."""
    from matplotlib.figure import Figure

    fig = Figure(figsize=(10.8, 3.5), dpi=110, layout="constrained")
    photo, overlay, profile = fig.subplots(1, 3, width_ratios=[1, 1, 2.65])
    distance = frame["s"] - frame["s"][0]
    for ax, title in [(photo, "FY2019 ortho"), (overlay, "Estimated edges")]:
        ax.imshow(
            rgb,
            extent=(-2.1, 2.1, 0.2 * (len(rgb) - 1) + 0.1, -0.1),
            aspect="auto",
            interpolation="nearest",
        )
        ax.set_title(title, fontsize=11)
        ax.set_xticks([-1, 0, 1])
        ax.set_xlabel("Across (m)")
        ax.tick_params(labelsize=9)
    photo.set_ylabel("Along trace (m)")
    overlay.set_yticks([])
    overlay.plot(frame["edge"], distance, color="#62ffd2", lw=1.6)
    overlay.plot(frame["stripe"], distance, color="white", lw=1.5, ls="--")
    overlay.axvline(0, color="#ff835e", lw=1.6)
    overlay.set_xlim(photo.get_xlim())
    overlay.set_ylim(photo.get_ylim())
    if not rgb.any():
        photo.text(
            0.5,
            0.5,
            "No local image",
            color="white",
            transform=photo.transAxes,
            ha="center",
        )
    profile.set_axisbelow(True)
    profile.grid(color="#e2e6e4", lw=0.6)
    profile.axvline(0, color="#ee6134", lw=1.4)
    profile.axvline(np.median(frame["edge"]), color="#117154", lw=1.4)
    profile.axvline(np.median(frame["stripe"]), color="#364349", ls="--", lw=1.2)
    profile.axhline(0, color="#697576", lw=0.8)
    for mask, color, label in [
        (p[:, 3] != 2, "#a5adab", "Other classes"),
        ((p[:, 3] == 2) & (p[:, 5] == 0), "#287799", "Ground"),
        ((p[:, 3] == 2) & (p[:, 5] == 1), "#973768", "Held out"),
    ]:
        profile.scatter(
            p[mask, 1],
            p[mask, 2] * 100,
            c=color,
            label=label,
            s=8,
            alpha=0.75,
            linewidths=0,
        )
    profile.set(
        xlim=(-1.25, 1.25),
        ylim=(-36, 26),
        xlabel="Cross-section from lane toward verge (m)",
        ylabel="Relative height (cm)",
    )
    profile.tick_params(labelsize=9)
    profile.set_title("Grade and edge crossfall removed", fontsize=11)
    profile.legend(loc="lower center", ncol=3, fontsize=8, markerscale=1.8)
    fig.savefig(path)


def _cm(value):
    return f"{value * 100:.1f} cm" if value is not None else "—"


def _html(result, out):
    summary = result["summary"]
    refs = result["references"]
    project = escape(result["project"])
    site = (out / "../../../../pass.html").is_file()

    def link(row):
        station = row["station_m"]
        text = f"{station:,.1f} m · {row['side']}"
        if not site:
            return text
        return f'<a href="../../../../pass.html?project={project}&amp;s={station:.3f}&amp;gutters=1&amp;view=high">{text} ↗</a>'

    def card(r):
        title = escape(r["reason"])
        photo = f"{r['dark_fraction']:.0%}" if r["dark_fraction"] is not None else "—"
        return f"""<article>
        <div class="eyebrow">{escape(r["section"])} &nbsp; / &nbsp; {link(r)} &nbsp; / &nbsp; {LABELS[r["evidence"]]}</div>
        <h2>{title}</h2>
        <a href="{r["image"]}"><img loading="lazy" width="1188" height="385" src="{r["image"]}" alt="{title}, aerial view and cross-section at {r["station_m"]:.1f} metres"></a>
        <div class="facts">
        <div>Fit / held dip<b>{_cm(r["fit_dip_m"])} / {_cm(r["held_dip_m"])}</b></div>
        <div>Repeated / tested / all bins<b>{r["confirmed_bins"]} / {r["tested_bins"]} / {r["bins"]}</b></div>
        <div>Width at half depth<b>{_cm(r["half_depth_width_m"])}</b></div>
        <div>Paint to edge<b>{_cm(r["stripe_margin_m"])}</b></div>
        <div>Dark rows<b>{photo}</b></div>
        <div>Detector score<b>{r["detector_confidence"]:.2f}</b></div>
        </div></article>"""

    counts = "".join(
        f"<div><b>{summary['counts'][key]}</b>{label}</div>"
        for key, label in LABELS.items()
    )
    table = "".join(
        f"""<tr><td>{link(r)}</td><td>{escape(r["section"])}</td><td>{LABELS[r["evidence"]]}</td>
        <td>{_cm(r["held_dip_m"])}</td><td>{_cm(r["stripe_margin_m"])}</td></tr>"""
        for r in result["traces"]
    )
    mobile = result["mobile"]
    coverage = (
        f"The closest trace is at least {mobile['min_bbox_distance_m']:.1f} m from the available mobile survey crop."
        if mobile and not mobile["within_2m_of_bbox"]
        else "No mobile measurements are used here."
    )
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Touge · Drainage review</title>
    <style>
    *{{box-sizing:border-box}} body{{margin:auto;padding:clamp(14px,3vw,36px);max-width:1140px;font:16px/1.55 "Segoe UI",Arial,sans-serif;background:#f7f8f4;color:#142326;font-variant-numeric:tabular-nums}}
    h1,h2,p{{margin:0 0 .5rem}} h1{{font-size:clamp(30px,4vw,48px);line-height:1.16;letter-spacing:-.04em}}
    .eyebrow{{font:bold 13px/1.6 Consolas,monospace;letter-spacing:.04em;text-transform:uppercase;color:#117154;margin-bottom:.3rem}}
    a{{color:#0a6248;text-underline-offset:3px}} h2{{font-size:clamp(18px,2.1vw,24px);letter-spacing:-.03em}}
    .facts,.counts{{display:flex;flex-wrap:wrap;gap:10px 18px;justify-content:space-between;font-size:13px;color:#536665}}
    b{{display:block;font-size:15px;color:#142326}} .counts{{color:#d2e6df;background:#142326;padding:18px 24px;border-radius:8px;margin:18px 0}}
    .counts b{{font-size:30px;line-height:1.15;color:#7af0cb}} p{{max-width:93ch}}
    article,details{{padding:clamp(12px,2vw,22px);background:white;border:1px solid #d8ddda;border-radius:8px;margin:18px 0}}
    img{{width:100%;height:auto;display:block;margin:12px 0}} summary{{font-weight:700;cursor:pointer}}
    details p{{margin-top:12px}} details{{overflow:auto}} table{{width:100%;border-collapse:collapse;text-align:left;white-space:nowrap;font-size:14px}}
    th,td{{padding:8px;border-bottom:1px solid #d8ddda}} footer{{font-size:13px;color:#566566}}
    </style><main><div class="eyebrow">Touge &nbsp; / &nbsp; {project} &nbsp; / &nbsp; Field review</div>
    <h1>Roadside drainage</h1>
    <p>{summary["samples"]:,} samples along {summary["traces"]} candidate channels. The airborne survey can show a dip.
    A grate, an open channel and a shadow may look similar in a 20 cm aerial photo. Cover status remains unresolved.</p>
    <div class="counts">{counts}</div>
    <p>{summary["confirmed_bins"]} of {summary["tested_bins"]} testable bins showed a dip of at least 4 cm in both splits.
    {summary["bins"] - summary["tested_bins"]} more bins lacked enough observations. {coverage}</p>
    <p>At {summary["stripe_overhang_samples"]} sample positions, part of the nominal stripe falls beyond the modeled pavement.
    A negative paint margin flags these disagreements before clipping. It does not establish more drivable width.</p>
    <p><strong>Orange</strong> marks the trough, <strong style="color:#117154">green</strong> the pavement edge and a dashed line the estimated paint. The lane is always to the left of the image.</p>
    <details><summary>How to read the {len(refs)} selected cases</summary>
    <p>Each swath runs down the page in the driving direction. The plot combines points across the trace and shows median line positions. Tap a plot to enlarge it.</p>
    <p>Depth compares the central 20 cm strip with the lower flank. The measured road gradient and crossfall are removed, continuing the pavement tangent beyond its edge. Half-depth width describes profile shape, not a channel specification. Dark rows require the centre pixel to be at least 15 brightness levels darker than both lit flanks.</p>
    <p>Each trace is split into disjoint bins about 1.5 m long. Held-out points come from the same flight. The detector score refers only to the original trough candidate.
    A possible opening needs repeat depth, a measurable width and sustained dark contrast. Mixed heights can also come from debris or a lip. These examples were chosen for contrasts and failure cases.</p>
    </details>
    {"".join(card(r) for r in refs)}
    <details><summary>All {summary["traces"]} candidates in driving order</summary>
    <table><thead><tr><th>Survey distance</th><th>Section</th><th>Evidence</th><th>Held dip</th><th>Paint margin</th></tr></thead>
    <tbody>{table}</tbody></table></details></main>
    <footer><a href="review.json">Download evidence and thresholds</a> · FY2019 LP Ground and Ortho · {escape(scenery.LIDAR_CREDIT)}</footer></html>"""


def review(folder, out, *, raw=survey.RAW, mobile=None):
    frame, records, cards, tiles = _measure(folder, raw)
    out.mkdir(parents=True, exist_ok=True)
    refs = []
    for index, (r, reason) in enumerate(_references(records), 1):
        image = f"section-{index:02}.png"
        _plot(out / image, *cards[r["id"]])
        refs.append(dict(r, image=image, reason=reason))
    counts = Counter(r["evidence"] for r in records)
    summary = {
        "traces": len(records),
        "counts": {k: counts[k] for k in LABELS},
        **{
            k: sum(r[k] for r in records)
            for k in (
                "samples",
                "bins",
                "tested_bins",
                "confirmed_bins",
                "stripe_overhang_samples",
                "stripe_center_outside_samples",
                "stripe_beyond_trough_samples",
                "edge_review_samples",
            )
        },
    }
    widths = [
        r["half_depth_width_m"] for r in records if r["half_depth_width_m"] is not None
    ]
    summary.update(
        widths_measured=len(widths),
        median_half_depth_width_m=float(np.median(widths)) if widths else None,
    )
    result = {
        "project": folder.name,
        "frame": frame,
        "summary": summary,
        "source": "Virtual Shizuoka FY2019 LP Ground and Ortho",
        "attribution": scenery.LIDAR_CREDIT,
        "ortho_sheets": tiles,
        "mobile": _mobile(mobile, cards),
        "station": "Metres along the fitted forward survey. Guide station is stored separately.",
        "limits": "No cover classification or independent confirmation. Disjoint bins within each trace use the original XY holdout split. Score describes the original detector.",
        "criteria": {
            "dip": "Lower of two median class 2 flank heights minus the median height in the central 20 cm. Flanks are 0.20 to 0.48 m from centre. Grade and edge crossfall removed.",
            "support": "At least 5 training and 2 held returns per band per bin. Aggregate requires 3 held per band. Both splits must show a 4 cm dip and repeat in 60% of tested bins.",
            "open_candidate": "Supported with half-depth width, 7 cm held dip, 2 confirmations spanning 60% of all bins, no mixed bins and 60% dark rows among at least 10 lit rows covering 60% of the trace.",
            "mixed_heights": "At least 2 bins with close pairs within 8 cm. Low ground below -7 cm and other returns within 2.5 cm of projected pavement.",
            "dark": "Centre 15 luminance levels darker than both flanks 0.4 m away. Flanks must each reach 45/255.",
            "stripe_margin_m": "From outer limit of nominal 15 cm paint to model edge before clipping. Negative means overhang.",
            "lip_clearance_m": "From model edge to inner half-depth crossing. Negative means the crossing falls within pavement.",
        },
        "references": refs,
        "traces": records,
    }
    survey.write_json(out / "review.json", result)
    (out / "index.html").write_text(_html(result, out), encoding="utf8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="skyline")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mobile", type=Path)
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]+", args.project):
        parser.error("Invalid project name")
    mobile = args.mobile
    if mobile is None and args.project == "skyline":
        mobile = Path("data/processed/hakone/kojiri_mms.npz")
    print(
        json.dumps(
            review(Path("data/processed") / args.project, args.out, mobile=mobile),
            indent=2,
        )
    )
