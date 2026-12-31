"""Plot the two wall options against registered ground returns along the wall."""

import numpy as np

from integrations import sky_civil_edge_chart as chart
from integrations import sky_civil_edge_ground as cut
from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_survey as survey
from integrations import sky_civil_edge_toe as toe
from integrations import sky_civil_edge_verify as review
from touge.acr import _require


def draw(p, tri, new, g):
    s = cut.grade.walk(p)
    along, y, z = cut.axes(p, g)
    use = (along > 0) & (along < s[-1]) & (abs(y) < 0.08)
    lines = np.stack([p[:-1], p[1:]], axis=1)

    def edge(t):
        profile = cut.clip.Surface(t).profile(lines)
        _require(profile.ok.all(), "Open contact")
        a, b, lo, hi = profile.ends
        t = np.stack([a, b], axis=1)
        i = profile.index[:, None]
        x = (s[i] + (s[i + 1] - s[i]) * t).ravel()
        z = -np.stack([lo, hi], axis=1).ravel()
        order = np.argsort(x)
        return x[order], z[order]

    x, old = edge(tri)
    xp, after = edge(new)
    _require(np.array_equal(x, xp), "Moved station")
    fig, axes = chart.plt.subplots(2, 1, figsize=(14, 7.8))
    fig.set_facecolor("#fafbf8")
    fig.subplots_adjust(left=0.076, right=0.97, top=0.72, bottom=0.21, hspace=0.36)
    fig.text(
        0.048,
        0.93,
        "SKYLINE     /     LEFT SHOULDER                                 TIMED    1340.88 – 1430.05 m",
        fontsize=10,
        color=chart.GREEN,
        weight="bold",
    )
    fig.text(
        0.048,
        0.853,
        "Where the soil still rises above the measured foot",
        fontsize=23,
        color=chart.INK,
        weight="bold",
    )
    for panel, (ax, a, b) in enumerate(
        zip(axes, [0.0, 41.0], [41.0, s[-1]], strict=True)
    ):
        ax.set_xlim(a, b)
        ax.set_ylim(-0.86, -0.07)
        ax.grid(axis="y", lw=0.6, color="#d7e0df")
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#b5c6c3")
        ax.tick_params(length=0, pad=6, labelsize=9, colors=chart.GREY)
        ax.set_ylabel("Relative to lip (m)", fontsize=10, color=chart.GREY)
        ax.fill_between(x, old, after, color="#edd4c2", alpha=0.9)
        ax.plot(x, old, color=chart.STEEL, lw=1.35, label="Original soil")
        ax.plot(x, after, color=chart.GREEN, lw=1.7, label="Optional cut")
        ax.scatter(
            along[use],
            z[use],
            s=11,
            edgecolors="none",
            color=chart.BLUE,
            alpha=0.67,
            label="FY2019 ground within 80 mm of face",
            zorder=3,
        )
        if panel == 0:
            ax.legend(
                loc="lower left",
                frameon=False,
                ncol=3,
                bbox_to_anchor=(-0.009, 1.018),
                fontsize=10,
                labelcolor=chart.GREY,
            )
    fig.text(
        0.52,
        0.13,
        "Distance along the wall from the north end (m)",
        ha="center",
        fontsize=10,
        color=chart.GREY,
    )
    fig.text(
        0.048,
        0.077,
        "39.28 m of the 82.42 m face touches edited triangles. Shared pavement vertices and plant contacts stay fixed.",
        fontsize=11,
        color=chart.INK,
    )
    fig.text(
        0.048,
        0.036,
        "The green line covers unchanged spans. No collision adjustment. Shizuoka Prefecture, VIRTUAL SHIZUOKA via AIGID, CC BY 4.0. Processed by Touge.",
        fontsize=9,
        color=chart.GREY,
    )
    fig.savefig(toe.OUT / "profile.png", dpi=126)
    chart.plt.close(fig)


def lows(points, length):
    """A paired low needs both shoulders. Insufficient samples give no vote."""
    along, side, h = points.T
    result = {}
    for centre in (-0.55, -0.45, -0.35, -0.25, -0.15, -0.05):
        x = np.arange(1.5, length - 1.5, 1.0)
        margins = np.full(len(x), np.nan)
        for j, t in enumerate(x):
            use = abs(along - t) < 1.5
            bands = [
                h[use & (abs(side - u) < 0.055)]
                for u in (centre - 0.14, centre, centre + 0.14)
            ]
            if min(map(len, bands)) >= 4:
                a, b, c = map(np.median, bands)
                margins[j] = min(a, c) - b
        dips = margins > 0.03
        gaps = np.flatnonzero(~np.r_[False, dips, False])
        result[centre] = (
            int(np.isfinite(margins).sum()),
            int(dips.sum()),
            int(np.diff(gaps).max() - 1),
        )
    return result


def build():
    index = src.v9.registered()[0]
    _, doc = review.contents(toe.OUT, review.TOE, index)
    d = toe.packet.registered()
    _, source = review.contents(src.HOME, review.check.INDEX, index)
    (r,) = [r for r in source["runs"] if r["id"] == survey.WALL]
    p = toe.packet.lip(index, r, d)
    tri, _ = cut.control_triangles(p, index)
    xyz, f, _ = cut.lattice(tri)
    edits = {tuple(q): z for *q, z in doc["measurements"]["cuts_EN_oldU_newU"]}
    for q in xyz:
        if tuple(q) in edits:
            q[2] = edits.pop(tuple(q))
    _require(not edits, "Stale cut list")
    g, c, _ = survey.evidence.crop(p[:, :2])
    print(
        "Offset m, supported, low and longest consecutive windows",
        lows(np.stack(cut.axes(p, g[c == 2]), axis=1), cut.grade.walk(p)[-1]),
    )
    draw(p, tri, xyz[f], g[c == 2])


if __name__ == "__main__":
    build()
