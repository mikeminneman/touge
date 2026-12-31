"""Local cross sections from measurements and control triangles, no image inputs."""

import json

import matplotlib
import numpy as np

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D

from integrations import sky_civil_edge_clip as clip
from integrations import sky_civil_edge_grade as grade
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_source as src
from touge.acr import _require

INK = "#183144"
GREY = "#455c6a"
STEEL = "#a83d22"
GREEN = "#007465"
GOLD = "#a36500"
BLUE = "#325f9c"


def profiles(p, tri):
    # Interpolate 20 cm station samples. Leave the ends open around joins.
    s = grade.walk(p)
    x = np.arange(0.2, s[-1] - 0.1, 0.20)
    centres = np.column_stack([np.interp(x, s, y) for y in p.T])
    d = np.gradient(centres[:, :2], axis=0)
    n = d[:, [1, 0]] * [-1, 1]
    n /= np.linalg.norm(n, axis=1)[:, None]
    offset = np.arange(-0.52, 0.521, 0.02)
    grid = np.repeat(centres[:, None, :], len(offset), axis=1)
    grid[:, :, :2] += offset[None, :, None] * n[:, None, :]
    test = clip.Surface(tri).profile(np.repeat(grid.reshape(-1, 1, 3), 2, axis=1))
    residual = np.where(test.ok, -test.lo, np.nan).reshape(len(x), -1)
    return offset, np.nanquantile(residual, [0.10, 0.50, 0.90], axis=0)


def draw(rows, mesh, g, report):
    fig, axes = plt.subplots(1, 3, figsize=(15, 8.2), sharey=True)
    fig.subplots_adjust(left=0.073, right=0.978, bottom=0.277, top=0.735, wspace=0.115)
    fig.set_facecolor("#f9faf8")

    def text(x, y, label, size=11, weight="normal", color=INK):
        fig.text(x, y, label, fontsize=size, color=color, weight=weight, va="center")

    text(
        0.043,
        0.939,
        "SKYLINE    /    CIVIL SURVEY                                      LEFT SHOULDER       •       V9 CONTROL",
        10,
        "bold",
        GREEN,
    )
    text(0.043, 0.871, "Where the cable meets the bank", 24, "bold")
    text(
        0.043,
        0.817,
        "The points pool each run along its length. Heights follow the lower edge of the bottom strand. Each dot is a classified ground return.",
        12,
        color=GREY,
    )
    index = src.v9.registered()[0]
    for j, (uid, ax, item) in enumerate(
        zip(cut.AREAS, axes, report["cases"], strict=True)
    ):
        _require(item["id"] == uid, "Unregistered cross section")
        r = rows[uid]
        a, b = r["bands"][0]
        p = grade.edges(mesh[31]["xyz"][a:b][:, [3, 2]])
        pts, _, y, h = cut.samples(p, g)
        tri, _ = cut.control_triangles(p, index)
        off, (lo, median, hi) = profiles(p, tri)
        ax.fill_between(off, lo, hi, color="#d2dde9", zorder=1)
        ax.plot(off, median, lw=2.6, c=BLUE, zorder=3)
        ax.axvline(0, ls=":", lw=1.2, c=STEEL, zorder=2)
        for k, source in enumerate(np.unique(pts[:, 3])):
            take = (pts[:, 3] == source) & (abs(y) < 0.52)
            ax.scatter(
                y[take],
                h[take],
                s=10,
                c=[GREEN, GOLD][k],
                alpha=0.68,
                edgecolors="none",
                zorder=4,
            )
        for u, t in r["bands"]:
            z = mesh[31]["xyz"][u:t, [0, 3], 2].mean(1) - p[:-1, 2]
            ax.scatter(
                0, np.median(z), s=60, c=STEEL, edgecolor="white", lw=1.3, zorder=6
            )
        ax.set(
            xlim=(-0.52, 0.52), ylim=(-0.77, 1.24), xticks=np.arange(-0.4, 0.41, 0.2)
        )
        ax.spines[:].set_visible(False)
        ax.grid(axis="y", color="#dee5e8", zorder=0)
        ax.set_axisbelow(True)
        ax.tick_params(axis="both", labelsize=10, colors=GREY, length=0, pad=5)
        title = ["Shaded bank", "Southern cut A", "Southern cut B"][j]
        a, b = r["timed_m"]
        ax.set_title(
            f"{title}    {a:,.0f}–{b:,.0f} m",
            loc="left",
            pad=13,
            fontsize=12.5,
            weight="bold",
            color=INK,
        )
        x = ax.get_position().x0
        text(
            x,
            0.207,
            f"{item['laser'][0]['step_m']:.2f} m rise across the trace",
            12,
            "bold",
        )
        text(
            x,
            0.173,
            f"Laser source IDs {item['laser'][1]['source']} and {item['laser'][2]['source']}",
            10,
            color=GREY,
        )
    axes[0].set_ylabel("Relative height (m)", fontsize=11, color=GREY, labelpad=10)
    handles = [
        Line2D([0], [0], color=BLUE, lw=2.6, label="Median displayed ground"),
        Line2D([0], [0], color="#d2dde9", lw=8, label="10th–90th percentile"),
        *[
            Line2D([0], [0], marker="o", color=c, lw=0, ms=7, label=t)
            for c, t in zip(
                (GREEN, GOLD, STEEL),
                ("First source", "Second source", "Cable"),
                strict=True,
            )
        ],
    ]
    fig.legend(
        handles=handles,
        loc="lower left",
        bbox_to_anchor=(0.057, 0.094),
        ncol=5,
        frameon=False,
        labelcolor=INK,
        fontsize=11,
    )
    text(
        0.073,
        0.075,
        "Horizontal metres from the cable, negative toward the road. Rise compares median returns 5–15 cm on either side. This does not establish barrier type.",
        10,
        color=GREY,
    )
    text(
        0.073,
        0.04,
        "Source   VIRTUAL SHIZUOKA FY2019 LP Ground, Shizuoka Prefecture (CC BY 4.0)   •   Processed by Touge   •   Timed metres from the start",
        9,
        color=GREY,
    )
    fig.savefig(cut.CUT / "cross-sections.png", dpi=132)
    plt.close(fig)


if __name__ == "__main__":
    doc, rows, mesh = cut.control()
    draw(
        rows,
        mesh,
        cut.extract(doc, rows, mesh),
        json.loads((cut.CUT / "evidence.json").read_bytes()),
    )
