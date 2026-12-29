"""Export a local survey figure on the prepared display immediately before extension."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from integrations import apron, gutter_builder, gutter_evidence
from integrations import gutter_source as source
from scripts.check_gutters import heights
from touge import acr, project, survey, terrain_ir
from touge import drainage_review as dr
from touge.acr import _require


def sample(path, xz):
    doc, blob = apron.glb(path)
    z = np.full(len(xz), np.nan)
    for k, material in [(1, terrain_ir.GRASS), (0, acr.CODE), (2, "RoadLine")]:
        remaining = ~np.isfinite(z)
        if not remaining.any():
            break
        v, f = terrain_ir._arrays(doc, blob, k, material)
        z[remaining] = heights(
            xz[remaining], v, gutter_evidence.local_faces(v, f, xz[remaining])
        )
    _require(np.isfinite(z).all(), "Missing surface at LP observation")
    return z


def observation(series, bounds, origin):
    _, section, points = series
    a, b = bounds
    keep = (
        (section[:, 0] >= a)
        & (section[:, 0] < b)
        & (section[:, 3] == 2)
        & (abs(section[:, 1]) < 0.6)
    )
    xy = (points[keep, :2] - origin) * [1, -1]
    return section[keep], xy, points[keep, 2]


def analysis(stage_dir, folder):
    stage = json.loads((stage_dir / "stage.json").read_bytes())
    cfg, _, runs = source.settings(stage, "both")
    fit, features, origin = source._fit(folder, stage, cfg)
    parent = gutter_builder.check(stage_dir)
    _require(
        parent["collision_sha256"] == cfg["collision_sha256"], "Wrong collision control"
    )
    render = stage_dir / "render"
    control = (
        "touge_tapered"
        if (render / "touge_tapered_median.json").exists()
        else "touge_approach"
    )
    ledger = render / (
        "touge_tapered_median.json"
        if control == "touge_tapered"
        else "touge_approach_paint.json"
    )
    info = json.loads(ledger.read_bytes())
    visual = render / (control + "_surface.glb")
    _require(
        info["surface_sha256"] == project.sha(visual)
        and info["stage_sha256"] == parent["stage_sha256"]
        and info["collision_sha256"] == parent["collision_sha256"]
        and info["gutter_sha256"] == parent["sha256"],
        "Stale pre-extension display",
    )
    rows = []
    profiles = []
    for run in runs:
        props, file = source._trace(fit, features, folder, run)
        row, series = source._observations(fit, props, origin, file, run, profiles=True)
        rows.append(row)
        profiles.append(series)
    source.restore(rows, runs)
    # The next repeated block on the same connector is a comparison only.
    _require(
        runs[-1]["bins"] == [15, 16] and runs[-1]["section"] == "junctions",
        "Missing reviewed comparison range",
    )
    frame, section, _ = profiles[-1]
    a, b = frame["s"][[0, -1]]
    knots = np.linspace(a - 0.25, b + 0.25, dr._geometry(section, a, b)["bins"] + 1)
    bounds = [run["extent_m"] for run in runs] + [[knots[18], knots[22]]]
    guides = [np.interp(q, fit["arc"], fit["s"]) for q in bounds]
    selection = [
        observation(q, r, origin)
        for q, r in zip([*profiles, profiles[-1]], bounds, strict=True)
    ]
    xz = np.vstack([s[1] for s in selection])
    z = np.column_stack(
        [sample(path, xz) for path in (visual, stage_dir / "collision.glb")]
    )
    charts = []
    for i, ((p, _, elevation), limits, stations) in enumerate(
        zip(selection, bounds, guides, strict=True)
    ):
        residual = z[: len(p)] - elevation[:, None]
        z = z[len(p) :]
        held = (p[:, 5] == 1) & (p[:, 1] >= -0.1) & (p[:, 1] < 0.1)
        _require(held.sum() >= 8, "Missing held profile")
        error = np.abs(residual[held])
        median = np.median(error, axis=0)
        qualifies = bool(max(median) <= 0.10 and error.max() <= 0.15)
        _require(qualifies == (i < 2), "Unexpected floor decision, revisit the survey")
        grid = np.arange(-5, 6) * 0.10
        values = np.c_[p[:, 2], p[:, 2, None] + residual]
        profile = []
        for q in grid:
            local = values[abs(p[:, 1] - q) < 0.05]
            profile.append(
                np.median(local, axis=0).tolist() if len(local) >= 3 else [None] * 3
            )
        band = (
            (np.asarray(runs[i]["half_depth_m"]) + [0.02, -0.02]).tolist()
            if i < 2
            else None
        )
        charts.append(
            {
                "guide_m": stations.tolist(),
                "arc_m": list(map(float, limits)),
                "held": int(held.sum()),
                "median_abs_m": median.tolist(),
                "max_abs_m": error.max(axis=0).tolist(),
                "outward_m": grid.tolist(),
                "profile_m": profile,
                "material_band_m": band,
            }
        )
    traces = []
    for q in features.values():
        if (
            q.get("category") == "drainage_channel"
            and not q.get("skip")
            and not q.get("override")
        ):
            s = dr._frame(fit, q)["s"]
            traces.append(
                [float(np.interp(np.mean(s), fit["arc"], fit["s"])), q["side"]]
            )
    active = [
        [float(np.interp(row["start_m"], fit["arc"], fit["s"])), row["side"]]
        for row in parent["traces"]
    ]
    return {
        "frame": cfg["frame"],
        "guide_end_m": float(fit["s"][-1]),
        "surface_sha256": info["surface_sha256"],
        "collision_sha256": info["collision_sha256"],
        "traces": traces,
        "current": active,
        "charts": charts,
        "credit": parent["credit"],
        "limits": "Left of forward guide. Same-survey holdouts. No construction or contact claim. Profile columns are LP, display and collision relative to the road crossfall.",
    }


def draw(result, file):
    ink, green, red, orange, blue, grey = (
        "#152C38",
        "#027D71",
        "#A84747",
        "#CE652C",
        "#385DA4",
        "#749099",
    )
    paper = "#F7F6F1"
    fig = Figure(figsize=(15, 8.7), dpi=110, facecolor=paper)
    FigureCanvasAgg(fig)

    def label(x, y, value, size=11, bold=False, color=ink):
        fig.text(
            x,
            y,
            value,
            fontsize=size,
            weight="bold" if bold else "normal",
            color=color,
            va="center",
        )

    def axes(bounds):
        ax = fig.add_axes(bounds, facecolor=paper)
        ax.spines[:].set_visible(False)
        ax.tick_params(colors="#49646A", length=0, pad=5)
        return ax

    label(0.05, 0.946, "Where can the shoulder show a measured gutter?", 24, True)
    label(
        0.05,
        0.898,
        "Hakone Skyline  /  14.0 km guide   •   Prepared surface and survey holdouts   •   Left and right follow the forward drive",
        12,
    )
    ax = axes([0.065, 0.727, 0.897, 0.116])
    ax.set_xlim(-0.15, 14.15)
    ax.set_ylim(-0.95, 0.95)
    ax.set_yticks([0.44, -0.44], ["Left", "Right"])
    ax.set_xticks(np.arange(15), [*map(str, range(14)), "14 km"])
    for h in [0.44, -0.44]:
        ax.axhline(h, color="#DDE5E0", lw=10, zorder=-1)
    for a, b in [(0, 45), (535, 920), (12800, 13120), (13970, result["guide_end_m"])]:
        ax.axvspan(a / 1000, b / 1000, color="#F2D6B5", zorder=-1)
    for a, b in [(4770, 5200), (6160, 6225), (9920, 9970)]:
        ax.axvspan(a / 1000, b / 1000, color="#DBCED0", zorder=-1)
    labels = ["Registered trace", "Existing cue", "Proposed cue"]
    proposed = [
        (r["guide_m"][0], "left") for r in result["charts"] if r["material_band_m"]
    ]
    for points, shape, color, size, name in zip(
        [result["traces"], result["current"], proposed],
        ["o", "o", "D"],
        [grey, ink, green],
        [25, 88, 96],
        labels,
        strict=True,
    ):
        ax.scatter(
            [m / 1000 for m, _ in points],
            [0.44 if side == "left" else -0.44 for _, side in points],
            marker=shape,
            color=color,
            s=size,
            edgecolor="white",
            label=name,
        )
    handles = ax.get_legend_handles_labels()[0]
    handles += [
        Patch(color="#F2D6B5", label="Gap in source sections"),
        Patch(color="#DBCED0", label="Separate review area"),
    ]
    fig.legend(
        handles=handles,
        ncols=5,
        frameon=False,
        loc="center",
        bbox_to_anchor=(0.51, 0.655),
    )
    label(
        0.05, 0.576, "The displayed floor remains above the airborne returns", 16, True
    )
    label(
        0.05,
        0.538,
        "Median profiles at the same ground-return positions, after subtracting local road grade and crossfall. Errors below use held centre returns.",
        10.5,
    )
    for i, row in enumerate(result["charts"]):
        x = 0.065 + i * 0.31
        ax = axes([x, 0.239, 0.274, 0.227])
        ax.set_xlim(-54, 54)
        ax.set_ylim(-18, 16)
        ax.set_yticks(np.arange(-15, 16, 5))
        ax.set_xticks(np.arange(-50, 51, 25))
        ax.grid(axis="y", lw=0.85, color="#D7E2DE")
        if not i:
            ax.set_ylabel("Relative height (cm)")
        ax.set_xlabel("Offset from trough (cm)   → outward")
        band = row["material_band_m"]
        if band:
            ax.axvspan(*np.multiply(band, 100), color="#D9ECE5", zorder=-2)
        series = np.asarray(row["profile_m"], float).T
        for column, c, line in zip(
            series, [green, orange, blue], ["-", "-", "--"], strict=True
        ):
            ax.plot(
                np.multiply(row["outward_m"], 100),
                column * 100,
                color=c,
                lw=2.4,
                ls=line,
            )
        name = ["Minami", "connector", "deferred"][i]
        label(
            x,
            0.49,
            f"{row['guide_m'][0]:,.0f} m  /  {name}",
            12,
            True,
            green if band else red,
        )
        length = row["arc_m"][1] - row["arc_m"][0]
        label(
            x,
            0.136,
            f"{length:.2f} m {'proposed' if band else 'withheld'}   •   {row['median_abs_m'][0] * 100:.1f} cm median error",
            10.5,
            True,
            green if band else red,
        )
    keys = [
        Line2D([], [], color=c, lw=2.5, ls=ls, label=n)
        for c, ls, n in [
            (green, "-", "Airborne LP"),
            (orange, "-", "Display"),
            (blue, "--", "Wheel surface"),
        ]
    ]
    fig.legend(
        handles=keys + [Patch(color="#D9ECE5", label="Proposed material only")],
        frameon=False,
        ncols=4,
        loc="center",
        bbox_to_anchor=(0.49, 0.087),
    )
    label(
        0.05,
        0.034,
        "Held observations come from the same survey. Construction unknown.  |  Shizuoka Prefecture, Virtual Shizuoka FY2019 LP Ground via AIGID, CC BY 4.0. Processed by Touge.",
        9.3,
    )
    fig.savefig(file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--survey", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    _require(
        any(out.is_relative_to(Path(d).resolve()) for d in (".work", "site/generated"))
        and not out.is_relative_to(args.stage.resolve()),
        "Use a separate local output directory",
    )
    result = analysis(args.stage, args.survey)
    out.mkdir(parents=True, exist_ok=True)
    draw(result, out / "gutter-review.png")
    survey.write_json(out / "gutter-review.json", result)


if __name__ == "__main__":
    main()
