"""Draw Touge's draft call sheet from a prepared stage.json, without game files."""

import argparse
import json
from pathlib import Path

import numpy as np

from touge.diagnostics import GREEN, INK, PAPER, RED, chart, save


def draw(stage, output):
    line = np.array(stage["road_line"])
    xy = line[:, [0, 2]] * [1, -1]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    start, finish = (stage["timing"][i]["distance"] for i in (0, -1))
    s = s * stage["total_distance_m"] / s[-1] - start
    tokens = stage["pacenotes"]["tokens"]
    corners = [t for t in tokens if t["kind"] == "corner"]
    if not 1 <= len(corners) <= 6:
        raise ValueError("This short pilot sheet accommodates one to six corners")
    fig, (ax, table) = chart(
        "Draft pace notes  /  " + stage["name"],
        f"{finish - start:.0f} m timed   ·   North up   ·   Distances from the start line   ·   Computer-generated calls awaiting a drive",
        1,
        2,
        7.2,
    )
    for axis in (ax, table):
        axis.axis("off")
    ax.set_aspect("equal")
    ax.plot(*xy.T, lw=4, color="#b6c2bf")
    timed = (s >= 0) & (s <= finish - start)
    ax.plot(*xy[timed].T, lw=5, color=INK)
    for dist, label in [(0, "Start"), (finish - start, "Finish")]:
        x, y = xy[np.argmin(abs(s - dist))]
        ax.scatter(x, y, s=88, fc=PAPER, ec=INK, lw=2, zorder=5)
        ax.annotate(
            label,
            (x, y),
            xytext=(-10, 8),
            textcoords="offset points",
            ha="right",
            weight="bold",
            color=INK,
        )
    table.set(xlim=(0, 1), ylim=(0, 1))
    for x, h in zip([0, 0.36, 0.59, 0.79], ["Call", "Bend (m)", "Turn", "Min radius"]):
        table.text(x, 0.95, h, weight="bold", color=INK)
    for i, c in enumerate(corners, 1):
        a, b = c["corner_start_m"], c["corner_end_m"]
        color = GREEN if c["direction"] == "right" else RED
        ax.plot(*xy[(s >= a) & (s <= b)].T, color=color, lw=6, solid_capstyle="round")
        x, y = xy[np.argmin(abs(s - (a + b) / 2))]
        ax.text(
            x,
            y,
            str(i),
            ha="center",
            va="center",
            weight="bold",
            color="white",
            bbox={"boxstyle": "circle,pad=.45", "fc": color, "ec": PAPER, "lw": 2},
        )
        row = 0.95 - i * 0.108
        table.axhline(row + 0.074, color="#d7dedc", lw=0.9)
        call = f"{c['direction'].title()} {c['severity']}"
        detail = next(
            (
                t["distance_call_m"]
                for t in tokens
                if t["call"] == c["call"] and t["kind"] == "distance"
            ),
            None,
        )
        if detail:
            call += f", {detail:.0f}"
        for pos, text in zip(
            [0, 0.36, 0.59, 0.79],
            [
                f"{i}   {call}",
                f"{a:.0f}–{b:.0f}",
                f"{c['angle']:.0f}°",
                f"{c['min_radius_m']:.1f} m",
            ],
        ):
            table.text(
                pos,
                row,
                text,
                weight="bold" if pos == 0 else "normal",
                color=color if pos == 0 else INK,
                fontsize=11,
            )
    table.text(0, 0.16, "Finish call", weight="bold", color=INK)
    table.text(
        0.36, 0.16, f"{stage['pacenotes']['finish_call_distance_m']:.1f} m", color=INK
    )
    table.text(
        0,
        0.075,
        "Check call timing, severity and sight lines in Free Practice.",
        color=GREEN,
        fontsize=10,
    )
    fig.text(
        0.045,
        0.065,
        "Geometry analysis by ACR Map Generator   /   github.com/icq4ever/ACRMapGenerator",
        fontsize=9,
        color=GREEN,
    )
    save(fig, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path, help="Prepared stage.json with draft notes")
    parser.add_argument("--out", type=Path, default=Path("site/reports/pace.png"))
    args = parser.parse_args()
    draw(json.loads(args.stage.read_bytes()), args.out)
