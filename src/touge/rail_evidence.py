"""Review isolated beam-like returns and plausible alternatives. Offline, read only.

Coordinates are EPSG:6676 east/north metres, heights are in survey metres.
Forward station is fitted arc length. Positive offsets point left. Both sides
are displayed looking out from the road, which puts the verge on the right.
"""

import argparse
import json
import re
import tomllib
from collections import Counter
from html import escape
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from . import drainage_review, project, road, scenery, survey, width


def _project(fit, cloud, start, end):
    """Stream original points. Use the tangent beyond the edge of the pavement."""
    lo, hi = np.searchsorted(fit["arc"], [start, end])
    tree = cKDTree(fit["xy"][max(0, lo - 10) : hi + 11])
    blocks = []
    for p, cls, _ in drainage_review._chunks(cloud):
        dist, index = tree.query(p[:, :2], distance_upper_bound=8.2)
        ids = np.flatnonzero(np.isfinite(dist))
        if not len(ids):
            continue
        i = index[ids] + max(0, lo - 10)
        delta = p[ids, :2] - fit["xy"][i]
        along = (delta * fit["tangent"][i]).sum(1)
        s = fit["arc"][i] + along
        y = (delta * fit["normal"][i]).sum(1)
        edge = fit["edges"][i, (y > 0).astype(int)]
        gap = abs(y) - edge
        height = p[ids, 2] - fit["z"][i] - along * fit["grade"][i] - fit["bank"][i] * y
        height -= fit["crown"][i] * (y**2 - np.maximum(0, gap) ** 2)
        ok = (
            (s >= start)
            & (s <= end)
            & (gap >= -1.2)
            & (abs(y) <= 8)
            & (height >= -1)
            & (height < 2.5)
        )
        blocks.append(np.c_[s[ok], y[ok], height[ok], cls[ids[ok]], gap[ok]])
    if not blocks:
        return np.empty((0, 5))
    points = np.vstack(blocks)
    return points[np.argsort(points[:, 0], kind="stable")]


def _window(p, a, b):
    i, j = np.searchsorted(p[:, 0], [a, b])
    return p[i:j]


def _beam(p, start):
    """Fit on alternating metres. Cast one Hough vote per occupied metre."""
    s, y, h, cls, gap = p.T
    metre = np.floor(s - start).astype(int)
    if np.any((metre < 0) | (metre >= 12)) or np.any((y < 0) | (y > 8)):
        raise ValueError("Expected a twelve-metre search window")
    use = (
        ((metre % 2) == 0)
        & (gap >= 0.12)
        & (gap <= 2.5)
        & (cls != 2)
        & (h >= 0.4)
        & (h < 1.1)
    )
    if np.unique(metre[use]).size < 3:
        return None
    slopes = np.arange(-8, 9) * 0.01
    center = y[use, None] - (s[use, None] - start - 6) * slopes
    ix = np.rint(center / 0.1).astype(int)
    votes = np.zeros((len(slopes), 96, 12), bool)
    votes[np.arange(len(slopes)), ix, metre[use, None]] = True
    count = (votes[:, 2:] | votes[:, 1:-1] | votes[:, :-2]).sum(2)
    score = 20 * count + votes[:, 1:-1].sum(2) - abs(slopes[:, None]) * 8
    i, j = np.unravel_index(np.argmax(score), score.shape)
    if count[i, j] < 3:
        return None
    return float((j + 1) * 0.1), float(slopes[i])


def evidence(p, offset, start, end):
    """Evaluate each proposed footprint against its own local ground and surroundings."""
    s, y, h, cls, _ = p.T
    d = y - offset
    slot = np.floor(s - start).astype(int)
    length = end - start
    bins = max(1, int(np.ceil(length - 1e-6)))
    if length <= 0 or np.any((s < start) | (s >= end)) or not np.isfinite(d).all():
        raise ValueError("Invalid rail review interval or position")

    def occupied(mask):
        return len(np.unique(slot[mask]))

    band = (h >= 0.4) & (h < 1.1) & (cls != 2)
    tight = abs(d) <= 0.18
    hits = tight & band
    ground = (cls == 2) & tight & (abs(h) <= 0.30)
    outer = (cls == 2) & (d >= 0.18) & (d <= 0.75)
    n = int(hits.sum())
    occupied_m = occupied(hits)
    odd = occupied(hits & (slot % 2 == 1))
    floor = float(np.median(h[ground])) if ground.any() else None
    top = float(np.median(h[hits])) if n else None
    rise = top - floor if floor is not None and top is not None else None
    above = int((tight & (h >= 1.10)).sum())
    spread = float(np.std(h[hits])) if n else None
    concentration = n / max(1, int((band & (abs(d) < 0.55)).sum()))
    back = float(np.median(h[outer])) if outer.any() else None
    bank_m = occupied(outer & (h >= 0.35))
    need = max(2, int(np.ceil(bins / 3)))
    tests = {
        "rise_behind": bank_m >= need and back is not None and back >= 0.35,
        "tall_returns": above > max(2, n * 0.25),
        "broad_band": n >= 4 and (concentration < 0.6 or spread > 0.15),
        "sparse_beam": n < max(4, 2 * bins / 3)
        or occupied_m < bins / 2
        or odd < 2
        or occupied_m - odd < 2,
        "uncertain_ground": occupied(ground) < need or occupied(outer) < need,
        "height_mismatch": rise is not None and not 0.4 <= rise <= 1.0,
    }
    issues = [k for k, v in tests.items() if v]
    if tests["rise_behind"]:
        label = "bank_or_wall"
    elif tests["tall_returns"] or tests["broad_band"]:
        label = "clutter"
    elif issues:
        label = "inconclusive"
    else:
        label = "isolated_band"
    return {
        "evidence": label,
        "issues": issues,
        "bins": bins,
        "occupied_bins": occupied_m,
        "odd_bins": odd,
        "beam_returns": n,
        "tall_returns": above,
        "ground_bins": occupied(ground),
        "outer_ground_bins": occupied(outer),
        "raised_ground_bins": bank_m,
        "outer_ground_m": back,
        "rise_m": rise,
        "height_sd_m": spread,
        "concentration": concentration,
    }


def scan(p, start, end):
    """Report support windows, never inferred rail lengths or paint overrides."""
    for a in np.arange(start, end - 12 + 1e-6, 6.0):
        w = _window(p, a, a + 12)
        line = _beam(w, a)
        if line is None:
            continue
        center, slope = line
        offset = center + slope * (w[:, 0] - a - 6)
        metrics = evidence(w, offset, a, a + 12)
        yield {
            "start_m": float(a),
            "end_m": float(a + 12),
            "offset_m": center,
            "slope": slope,
            **metrics,
        }


def _trace(fit, feature):
    p = feature["properties"]
    s = np.asarray(p["stations_m"], float)
    side = p["side"]
    margin = np.asarray(p["margin_m"], float)
    if (
        side not in ("right", "left")
        or p["frame"] != fit["frame"]
        or s.ndim != 1
        or len(s) < 2
        or margin.shape != s.shape
        or not np.isfinite([s, margin]).all()
        or np.any(np.diff(s) <= 0)
        or s[0] < 0
        or s[-1] > fit["arc"][-1] + 0.001
    ):
        raise ValueError("Stale rail frame or invalid stations")
    col = int(side == "left")
    offset = margin + np.interp(s, fit["arc"], fit["edges"][:, col])
    if np.any(offset <= 0):
        raise ValueError("Invalid rail side")
    return s, offset


def _section(fit, base, features):
    with np.load(base / "road.npz") as source:
        section_frame = width.frame_id(source)
        limits = source["s"][[0, -1]]
    if limits[0] < fit["s"][0] - 0.01 or limits[-1] > fit["s"][-1] + 0.01:
        raise ValueError("Source survey outside route")
    start, end = np.interp(limits, fit["s"], fit["arc"])
    print("Checking", base.name, flush=True)
    points = _project(fit, base / "cloud.npz", start, end)
    records, windows, plots = [], [], {}
    for sign, side in [(-1, "right"), (1, "left")]:
        p = points[sign * points[:, 1] > 0]
        p[:, 1] *= sign
        spans = []
        for feature in features:
            props = feature["properties"]
            if props["side"] != side:
                continue
            if props.get("source_frame", props["frame"]) != section_frame:
                raise ValueError("Stale source survey")
            s, offset = _trace(fit, feature)
            a, b = map(float, s[[0, -1]])
            if a < start - 0.01 or b > end + 0.01:
                raise ValueError("Rail station outside source interval")
            local = _window(p, a, b)
            y = np.interp(local[:, 0], s, offset)
            metrics = evidence(local, y, a, b)
            uid = feature["id"]
            records.append(
                {
                    "id": uid,
                    "section": base.name,
                    "side": side,
                    "start_m": a,
                    "end_m": b,
                    "method": props["method"],
                    "preview": props.get("preview", False),
                    **metrics,
                }
            )
            spans.append((a, b))
            near = abs(local[:, 1] - y) <= 1.8
            plots[uid] = np.c_[
                local[near, 0] - a, local[near, 1] - y[near], local[near, 2:4]
            ]
        hits = list(scan(p, start, end))
        isolated = [w for w in hits if w["evidence"] == "isolated_band"]
        for w in isolated:
            w["overlaps_trace"] = any(
                w["start_m"] < b and w["end_m"] > a for a, b in spans
            )
            if not w["overlaps_trace"]:
                a, b = w["start_m"], w["end_m"]
                w["id"] = f"search/{base.name}/{side}/{a:.4f}"
                w["side"], w["section"] = side, base.name
                local = _window(p, a, b)
                relative = (
                    local[:, 1] - w["offset_m"] - w["slope"] * (local[:, 0] - a - 6)
                )
                near = abs(relative) <= 1.8
                plots[w["id"]] = np.c_[
                    local[near, 0] - a, relative[near], local[near, 2:4]
                ]
        windows.append(
            {
                "section": base.name,
                "side": side,
                "start_m": float(start),
                "end_m": float(end),
                "fitted_windows": len(hits),
                "searched_windows": len(np.arange(start, end - 12 + 1e-6, 6.0)),
                "counts": dict(Counter(w["evidence"] for w in hits)),
                "isolated": isolated,
            }
        )
    return records, windows, plots


def measure(folder, sections):
    with np.load(folder / "road.npz") as model:
        fit = {k: model[k] for k in ("arc", "s", "xy", "z", "bank", "crown", "edges")}
    fit["frame"] = width.frame_id(fit)
    fit["grade"] = np.gradient(fit["z"], fit["arc"])
    fit["tangent"], fit["normal"] = road.frame(fit["xy"])
    groups = {base.name: [] for base in sections}
    ignored = []
    for feature in json.loads((folder / "scenery.geojson").read_bytes())["features"]:
        p = feature["properties"]
        if p.get("category") != "guardrail" or p.get("skip"):
            continue
        source = p.get("source_project", folder.name)
        if source not in groups or not p.get("stations_m") or not p.get("margin_m"):
            ignored.append(feature["id"])
            continue
        groups[source].append(feature)
    records, windows, plots = [], [], {}
    for base in sections:
        section, search, profiles = _section(fit, base, groups[base.name])
        records.extend(section)
        windows.extend(search)
        plots.update(profiles)
    report = {
        "project": folder.name,
        "frame": fit["frame"],
        "ignored": ignored,
        "source": "FY2019 LP Ground",
        "attribution": scenery.LIDAR_CREDIT,
        "traces": sorted(records, key=lambda r: r["start_m"]),
        "search": windows,
        "limits": "Candidate footprints use original survey positions. Placement may move or clip them. Windows overlap by 6 m. Untested gaps, sparse posts and wire barriers cannot be ruled out. No edits or placement decisions.",
        "criteria": {
            "station": "Forward fitted route arc in metres, starting at the first sampled point.",
            "search": "12 m windows in each section. Test linear offsets within 8 m of the axis. Fit to elevated non-ground echoes 12 cm to 2.5 m outside the edge on alternating metre bins. Check the remaining bins separately.",
            "isolated_band": "Beam-like echoes 40 to 110 cm above projected pavement within 18 cm of line, in at least half the bins including two odd and two even. Ground required at and outside the footprint. Nearby taller returns and diffuse bands disqualify.",
            "bank_or_wall": "Class 2 ground 18 to 75 cm behind the line rises at least 35 cm in at least a third of bins, with median rise of 35 cm or greater.",
            "clutter": "Broad elevation or lateral scatter, or many taller points at the same footprint. Material is unknown.",
            "overlap": "An existing candidate on the same side occupies any part of this station interval. It need not coincide laterally.",
        },
    }
    return report, plots


def _placements(folder, prepared, report):
    stage = json.loads((prepared / "stage.json").read_bytes())
    digest = project.sha(folder / "scenery.geojson")
    if (
        stage["id"] != folder.name
        or stage["validation"]["roadside"]["scenery_sha256"] != digest
    ):
        raise ValueError("Stale placement review")
    decisions = json.loads((prepared / "roadside-review.json").read_bytes())
    status = {r["id"]: r["status"] for r in decisions if r["category"] == "guardrail"}
    if any(r["id"] not in status for r in report["traces"]):
        raise ValueError("Missing placement decisions")
    for r in report["traces"]:
        r["placement"] = status[r["id"]]
    report["scenery_sha256"] = digest


LABELS = {
    "isolated_band": "Isolated band",
    "clutter": "Clutter",
    "bank_or_wall": "Rising ground",
    "inconclusive": "Inconclusive",
}


def _examples(report):
    """Include an isolated reference, diverse conflicts and uncovered search hits."""
    traces = report["traces"]
    cases = []
    for label in ("isolated_band", "bank_or_wall", "clutter", "inconclusive"):
        ranked = sorted(
            [r for r in traces if r["evidence"] == label],
            key=lambda r: (
                r.get("placement") == "placed",
                r["raised_ground_bins"],
                r["occupied_bins"],
            ),
            reverse=True,
        )
        chosen = set()
        for r in ranked:
            if r["section"] not in chosen:
                cases.append(r)
                chosen.add(r["section"])
            if label == "isolated_band" or len(chosen) >= 4:
                break
    extra = [
        w
        for section in report["search"]
        for w in section["isolated"]
        if not w["overlaps_trace"]
    ]
    for r in sorted(extra, key=lambda w: w["concentration"], reverse=True):
        if all(abs(r["start_m"] - case["start_m"]) >= 24 for case in cases):
            cases.append(r)
        if len(cases) >= 15:
            break
    return cases


def _plot(path, points, span):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(10.2, 3.4), dpi=110, layout="constrained")
    across, along = fig.subplots(1, 2, sharey=True)
    s, x, z, cls = points.T
    elevated = (cls != 2) & (z >= 0.4) & (z < 1.1)
    for ax, coord in ((across, x), (along, s)):
        ax.grid(alpha=0.25)
        ax.axhline(0, color="#657272", lw=0.8)
        ax.set_axisbelow(True)
        for mask, color, label in [
            ((cls != 2) & ~elevated, "#98a1a8", "Other returns"),
            (cls == 2, "#08725d", "Class 2 ground"),
            (elevated, "#b3391a", "Elevated returns"),
        ]:
            ax.scatter(
                coord[mask], z[mask], s=5, lw=0, alpha=0.65, c=color, label=label
            )
    across.axvspan(-0.18, 0.18, color="#ffbe73", alpha=0.28)
    across.set(
        xlim=(-1.8, 1.8),
        ylim=(-1, 2.5),
        ylabel="Height vs projected road (m)",
        xlabel="Offset from candidate toward verge (m)",
        title="Cross-section",
    )
    across.legend(fontsize=8, loc="upper left", markerscale=1.5)
    along.set(
        xlim=(0, span), xlabel="Distance along candidate (m)", title="Longitudinal view"
    )
    fig.savefig(path)


def _html(report, out):
    traces = report["traces"]
    project_id = escape(report["project"])
    site = (out / "../../../../pass.html").is_file()

    def location(r):
        a, b = r["start_m"], r["end_m"]
        txt = f"{a:,.1f}–{b:,.1f} m · {r['side']}"
        if not site:
            return txt
        return f'<a href="../../../../pass.html?project={project_id}&amp;s={(a + b) / 2:.3f}&amp;view=high">{txt} ↗</a>'

    def card(r):
        status = (
            "Search only"
            if "offset_m" in r
            else r.get("placement", "Survey candidate").replace("_", " ")
        )
        behind = r["outer_ground_m"]
        display = "—" if behind is None else f"{behind:+.2f} m"
        return f"""<article><div class="tag">{escape(r["section"])} &nbsp; · &nbsp; {location(r)}</div>
        <h2>{LABELS[r["evidence"]]} &nbsp; <small>{escape(status)}</small></h2>
        <a href="{r["image"]}"><img src="{r["image"]}" width="1122" height="374" loading="lazy"
        alt="Cross-section and along-road samples for {escape(r["section"])} at {r["start_m"]:.1f} m"></a>
        <p>Beam-height echoes in <b>{r["occupied_bins"]} of {r["bins"]}</b> bins · Ground level behind <b>{display}</b> ·
        Raised ground in <b>{r["raised_ground_bins"]} bins</b></p></article>"""

    rows = []
    for section in report["search"]:
        extra = sum(not w["overlaps_trace"] for w in section["isolated"])
        rows.append(f"""<tr><td>{escape(section["section"])}</td><td>{section["side"]}</td>
        <td>{section["searched_windows"]}</td><td>{section["fitted_windows"]}</td><td>{len(section["isolated"])}</td><td>{extra}</td></tr>""")
    table = "".join(
        f"""<tr><td>{location(r)}</td><td>{escape(r["section"])}</td><td>{LABELS[r["evidence"]]}</td>
        <td>{r["raised_ground_bins"]} / {r["bins"]}</td><td>{escape(r.get("placement", "—"))}</td></tr>"""
        for r in traces
    )
    counts = Counter(r["evidence"] for r in traces)
    stats = "".join(f"<div><b>{counts[k]}</b>{v}</div>" for k, v in LABELS.items())
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Touge · Barrier review</title><style>
    *{{box-sizing:border-box}} body{{max-width:1120px;margin:auto;padding:clamp(14px,3vw,34px);background:#f7f8f4;color:#142326;font:16px/1.55 "Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums}}
    a,.tag{{color:#086448}} a{{text-underline-offset:3px}} .tag{{font:700 13px/1.6 Consolas,monospace;text-transform:uppercase;letter-spacing:.055em}}
    h1,h2,p{{margin:0 0 .5rem}} h1{{font-size:clamp(30px,4vw,46px);letter-spacing:-.045em}} h2{{font-size:23px;letter-spacing:-.03em}}
    small,footer{{font-size:14px;color:#566566;font-weight:400}} p{{max-width:94ch}} header{{display:flex;gap:14px 30px;justify-content:space-between;flex-wrap:wrap;background:#142326;color:white;padding:14px 24px;margin:18px 0;border-radius:8px}}
    header b{{display:block;color:#7af0cb;font-size:30px;line-height:1.1}}article,details{{padding:clamp(10px,2vw,20px);margin:20px 0;background:white;border:1px solid #d8ddda;border-radius:8px}}
    details{{overflow:auto}}summary{{font-weight:700;cursor:pointer}}img{{display:block;width:100%;height:auto}}
    table{{margin-top:12px;width:100%;font-size:14px;text-align:left;border-collapse:collapse;white-space:nowrap}}
    th,td{{padding:6px;border-bottom:1px solid #d8ddda}}</style>
    <main><div class="tag">Touge &nbsp; / &nbsp; {project_id} &nbsp; / &nbsp; FY2019 LiDAR</div>
    <h1>Guardrail or rising ground?</h1>
    <p>Check {len(traces)} guardrail candidates against the returns beneath and behind them. A raised line may be part of a bank or a retaining wall.
    Thin cables and sparse posts can escape an airborne survey. No rails have been added or removed by this review.</p>
    <header>{stats}</header>
    <details open><summary>Search for missed barriers</summary>
    <p>Each 12 m window uses alternating metres to fit a line. The other metres check whether the echoes repeat. Windows overlap by 6 m.
    The last column counts isolated bands outside any existing candidate on that side. Gaps between source sections are excluded.</p>
    <table><thead><tr><th>Section</th><th>Side</th><th>Searched</th><th>Line fitted</th><th>Isolated</th><th>Outside traces</th></tr></thead>
    <tbody>{"".join(rows)}</tbody></table></details>
    <h2>Read the cross-sections</h2>
    <p>Orange dots show echoes 40–110 cm above the projected road. The shaded strip spans 18 cm either side of the candidate.
    Green dots rising behind it point to solid ground. Both diagrams include returns up to 1.8 m either side. Elevations remove grade and crossfall.</p>
    <p>These examples compare survey positions before any rendering adjustments. Placement refers to the private build only when a matching report was provided.</p>
    {"".join(card(r) for r in report["examples"])}
    <details><summary>All candidates in driving order</summary><table><thead><tr><th>Distance</th><th>Section</th><th>Evidence</th><th>Raised bins</th><th>Build</th></tr></thead>
    <tbody>{table}</tbody></table></details></main>
    <footer><a href="review.json">Download the evidence and methods</a> · {escape(report["attribution"])}</footer></html>"""


def write(report, plots, out):
    out.mkdir(parents=True, exist_ok=True)
    examples = []
    for i, r in enumerate(_examples(report), 1):
        name = f"profile-{i:02}.png"
        _plot(out / name, plots[r["id"]], r["end_m"] - r["start_m"])
        examples.append(dict(r, image=name))
    report["examples"] = examples
    survey.write_json(out / "review.json", report)
    (out / "index.html").write_text(_html(report, out), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="skyline")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--placements", type=Path, help="Optional prepared Stage IR directory"
    )
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]+", args.project):
        parser.error("Invalid route name")
    route = Path("routes") / (args.project + ".geojson")
    config = tomllib.loads(route.with_suffix(".toml").read_text(encoding="utf8"))
    guide = project.guide_path(route, config)
    folder = Path("data/processed") / args.project
    sections = [folder]
    # A single section may share the same guide as the connected stage.
    if "connection" in config:
        settings = tomllib.loads(
            guide.with_suffix(".stages.toml").read_text(encoding="utf8")
        )
        if settings["guide_sha256"] != project.sha(guide):
            raise ValueError("Stale survey manifest")
        names = settings["projects"]
        if (
            not names
            or len(set(names)) != len(names)
            or not all(re.fullmatch("[a-zA-Z0-9_-]+", name) for name in names)
        ):
            raise ValueError("Invalid survey section list")
        sections = [folder.parent / name for name in settings["projects"]]
    report, plots = measure(folder, sections)
    if args.placements:
        _placements(folder, args.placements, report)
    write(report, plots, args.out)
    print(
        "Rail review",
        dict(Counter(r["evidence"] for r in report["traces"])),
        len(report["examples"]),
        "examples",
    )


if __name__ == "__main__":
    main()
