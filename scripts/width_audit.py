"""Publish only aggregate width diagnostics. Never copy local correction notes."""

import csv
import json
from pathlib import Path

import numpy as np

from touge.diagnostics import GREEN, INK, RED, chart, save


def audit(path, dest):
    data = json.loads(path.read_bytes())
    rows = data["rows"]

    def values(key):
        return np.array([r[key] for r in rows], dtype=float)

    s = values("s")
    shift = values("shift")
    baseline = values("base")
    paint = values("line").sum(axis=1)
    edge = values("edge").sum(axis=1)
    support = values("support")
    paired = (support >= 0.48).all(axis=1)
    laser = (values("strength") >= 0.2).all(axis=1)
    dest.mkdir(exist_ok=True, parents=True)
    # Check each (station, reason) exactly once, preserving overlaps across reasons.
    todo = {(r["s"], flag) for r in rows for flag in r["flags"]}
    with (dest / "width-review.csv").open("w", encoding="utf8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(
            [
                "reason",
                "start_m",
                "end_m",
                "stations",
                "both_stripes",
                "both_breaks",
                "base_min_m",
                "base_max_m",
                "paint_min_m",
                "paint_max_m",
                "mesh_min_m",
                "mesh_max_m",
                "max_abs_shift_m",
                "finding",
            ]
        )
        for run in data["runs"]:
            ix = (s >= run["start"]) & (s <= run["end"])
            for station in s[ix]:
                todo.remove((station, run["reason"]))
            writer.writerow(
                [
                    run["reason"],
                    run["start"],
                    run["end"],
                    ix.sum(),
                    laser[ix].sum(),
                    paired[ix].sum(),
                    *[
                        round(x, 3)
                        for v in (baseline, paint, edge)
                        for x in (min(v[ix]), max(v[ix]))
                    ],
                    round(max(abs(shift[ix])), 3),
                    run["note"],
                ]
            )
    if todo:
        raise ValueError("Unreported station warnings")
    fig, (a, b, c) = chart(
        "From paint to pavement  /  Hakone Skyline",
        "Distance from pilot start in metres  ·  All edge and shoulder positions remain estimates.",
        3,
        1,
        9,
        ratios=[2, 1, 1.3],
    )
    a.fill_between(s, paint, edge, facecolor=GREEN, alpha=0.16)
    a.plot(s, edge, color=GREEN, label="Mesh including supported margins", lw=1.6)
    a.plot(s, paint, color=INK, label="Refined paint span", lw=1.3)
    a.plot(s, baseline, color=RED, label="Original photo fit", ls="--", lw=1)
    a.set_ylabel("Width (m)")
    a.legend(ncol=3, loc="upper left", fontsize=9, frameon=False)
    a.set_ylim(4.9, 11.7)
    b.axhline(0, color=INK, lw=0.5)
    b.plot(s, shift, color=GREEN, lw=1.4)
    i = abs(shift).argmax()
    b.scatter(s[i], shift[i], s=19, color=RED)
    b.set_title(
        "Laser centre stripe relative to the initial fit  ·  positive to driver's left",
        loc="left",
        fontsize=10,
    )
    b.annotate(
        f"{shift[i]:+.2f} m at {s[i]:.0f} m",
        (s[i], shift[i]),
        xytext=(-120, -7),
        textcoords="offset points",
        color=RED,
    )
    b.set_ylabel("Shift (m)")
    reasons = [
        "Weak photo",
        "Unusual width",
        "Weak pavement break",
        "Clearance constraint",
        "Shoulder height",
    ]
    for i, name in enumerate(reasons):
        pos = s[[name in r["flags"] for r in rows]]
        c.vlines(pos, i - 0.31, i + 0.31, lw=1, color=RED)
    c.set_yticks(range(len(reasons)), reasons, fontsize=9)
    c.invert_yaxis()
    c.set_title(
        "Review locations  ·  overlapping reasons retained", loc="left", fontsize=10
    )
    for ax in (a, b, c):
        ax.set_xlim(0, s[-1])
        ax.set_facecolor("#f7f8f4")
    fig.subplots_adjust(left=0.16, right=0.975)
    save(fig, dest / "width.png")
    print(
        f"{len(data['runs'])} review intervals cover every trigger across {len(rows)} stations"
    )


if __name__ == "__main__":
    audit(Path("data/processed/hakone/demo/width.json"), Path("site/reports"))
