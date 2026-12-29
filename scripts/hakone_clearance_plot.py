"""Optional, local-only visual check using the same samples as the numerical report."""

import os
from tempfile import TemporaryDirectory

import numpy as np

from touge import survey
from touge.acr import _require


def collect(frame, photos, q, y, dz, terrain, origin, probe, inside):
    """Keep projected samples in memory, never in the audit JSON."""
    x = np.arange(760.0, 861.05, 0.10)
    offsets = np.arange(-9.0, 5.05, 0.10)
    xy = frame.map(x[None, :], offsets[:, None])
    image = survey.orthophoto(photos, xy)
    _require((image.max(2) > 0).all(), "Incomplete departure image")
    high = inside & (q >= 761) & (q <= 861) & (dz >= 0.25) & (dz <= 3.0)
    sections = {}
    for station in (772.5, 823.0):
        off = np.arange(-8.5, -0.1, 0.02)
        s = np.full_like(off, station)
        _, h = probe(frame.map(s, off), terrain, origin)
        use = (abs(q - station) <= 0.85) & (y >= -8.5) & (y <= -0.1) & (abs(dz) < 0.42)
        sections[station] = {
            "lp": (y[use], 100 * dz[use]),
            "mesh": (off, 100 * (h - frame.deck_height(s, off))),
            "reference": frame.deck_height(station, off),
        }
    return {"photo": image, "elevated": (q[high], y[high]), "cuts": sections}


def _draw(result, data):
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    rows = result["sections"]
    station = np.array([r["station_m"] for r in rows])
    visual = np.array([r.get("visual", {}).get("centre_m", np.nan) for r in rows])
    measured = np.array(
        [r["survey"]["centre_m"] if r["survey"] else np.nan for r in rows]
    )
    hold = np.asarray([bool(r["holds"]) and bool(r["survey"]) for r in rows])
    bg = "#101d25"
    ink = "#f1f8f7"
    muted = "#aec4ce"
    mint = "#75e7d3"
    gold = "#ffcc64"
    pink = "#f686b4"
    blue = "#a6d2fe"
    fig = Figure(figsize=(16, 10.8), facecolor=bg)

    def text(x, y, label, size=11, color=ink, weight="normal"):
        fig.text(x, y, label, va="center", fontsize=size, color=color, weight=weight)

    text(
        0.06,
        0.955,
        f"TOUGE    /    B{result['archive']}    /    HAKONE TOLL EXIT    /    LOCAL SURVEY CHECK",
        11,
        mint,
        "bold",
    )
    text(0.06, 0.905, "Hakone’s modelled median and the measured rise", 22, ink, "bold")
    text(
        0.06,
        0.864,
        "Negative offsets lie to the driver’s right. The visible kerb has no rigid collision. Open circles mark local holds. Original road review flags remain.",
        11,
        muted,
    )
    axis = fig.add_axes([0.061, 0.578, 0.902, 0.246])
    axis.imshow(
        data["photo"],
        origin="lower",
        extent=(759.95, 861.05, -9.05, 5.05),
        aspect="auto",
    )
    axis.axhline(0, c=mint, lw=1.8, label="Fitted path")
    for side in ("left", "right"):
        axis.plot(
            station,
            [r[f"deck_{side}_m"] for r in rows],
            ls="--",
            color=ink,
            lw=1.2,
            label="Road edges" if side == "left" else None,
        )
    axis.plot(station, visual, color=pink, lw=2.4, label="Kerb centre")
    axis.plot(station, measured, color=gold, lw=2.4, label="LP crest centre")
    axis.scatter(
        station[hold], measured[hold], s=12, c="none", edgecolors=bg, lw=0.8, zorder=4
    )
    axis.scatter(
        *data["elevated"],
        s=24,
        facecolor=ink,
        edgecolor="#b0285a",
        lw=0.8,
        zorder=4,
        label="High returns on deck",
    )
    axis.set(
        xlim=(760, 861),
        ylim=(-9, 5),
        xticks=np.arange(760, 861, 10),
        ylabel="Left offset (m)",
        xlabel="Forward guide station (m)   ·   lateral scale enlarged",
    )
    axis.grid(alpha=0.16)
    axis.legend(loc="upper right", ncol=5, framealpha=0.93, facecolor=bg, fontsize=9.4)
    for (x, cut), panel, left in zip(
        data["cuts"].items(), "AB", (0.061, 0.548), strict=True
    ):
        axis.axvline(x, color=ink, alpha=0.75, ls=":", lw=1.5)
        axis.text(
            x,
            -8.3,
            panel,
            bbox={"fc": bg, "pad": 2, "ec": "none"},
            weight="bold",
            ha="center",
            va="center",
        )
        row = rows[int(np.argmin(abs(station - x)))]
        part = row.get("visual")
        ax = fig.add_axes([left, 0.283, 0.415, 0.18])
        edge = row["deck_right_m"]
        ax.axvspan(edge, -0.1, color=mint, alpha=0.1)
        ax.axvline(edge, color=mint, lw=1, ls="--")
        ax.scatter(*cut["lp"], s=5, alpha=0.68, color=gold, lw=0)
        ax.plot(*cut["mesh"], c=blue, lw=2)
        if part:
            mid, w = part["centre_m"], part["width_m"]
            top = 100 * (
                part["top_m"] - np.interp(mid, cut["mesh"][0], cut["reference"])
            )
            ax.add_patch(
                Rectangle((mid - w / 2, -20), w, top + 20, facecolor=pink, alpha=0.25)
            )
            ax.plot(
                [mid - w / 2, mid - w / 2, mid + w / 2, mid + w / 2],
                [-20, top, top, -20],
                color=pink,
                lw=1.5,
            )
        if row["survey"]:
            ax.axvline(row["survey"]["centre_m"], color=gold, lw=1.1, ls=":")
        ax.set(
            xlim=(-8.5, -0.1),
            ylim=(-10, 26),
            yticks=np.arange(-5, 26, 5),
            ylabel="Relative height (cm)",
            xlabel="Signed offset from fitted axis (m)",
        )
        ax.grid(alpha=0.13)
        ax.text(-0.25, 21, "TSD+", c=mint, ha="right", fontsize=10, weight="bold")
        status = (
            f"Signed kerb offset {row['offset_m']:+.2f} m"
            if "offset_m" in row
            else "No paired observation"
        )
        text(left, 0.494, f"{panel}    /    {x:g} m    ·    {status}", 12, ink, "bold")
    text(
        0.061,
        0.205,
        "Gold points are LP returns within ±0.85 m. Blue is prepared collision. Pink shows the visible section. Heights use the local road fit extended across each section.",
        10,
        muted,
    )
    margin = result["paths"]["spline"]["min_sample_body_margin_m"]
    alert = result["interior_elevated"] or {}
    text(0.061, 0.154, f"{margin:.2f} m", 17, mint, "bold")
    text(0.061, 0.124, "sampled body margin at 768–855.5 m", 10, muted)
    text(0.36, 0.154, f"{alert.get('samples', 0)} elevated returns", 16, gold, "bold")
    text(0.36, 0.124, "inside the deck  ·  identity unverified", 10, muted)
    text(
        0.66,
        0.154,
        f"{result['summary']['support']} measured sections",
        16,
        gold,
        "bold",
    )
    text(0.66, 0.124, "no interpolation across missing rises", 10, muted)
    text(
        0.061,
        0.082,
        "The diagnostic 4.5 × 2.0 m body overlaps "
        f"{alert.get('sampled_body_returns', 0)} high returns when centred and "
        f"{alert.get('right_40cm_body_returns', 0)} when moved 40 cm right. This is an offline geometry check only.",
        10,
        ink,
    )
    text(
        0.061,
        0.04,
        "Shizuoka Prefecture · Virtual Shizuoka FY2019 LP Ground and Ortho via AIGID · CC BY 4.0 · Processed by Touge. Guide © OpenStreetMap contributors · ODbL.",
        9,
        muted,
    )
    return fig


def render(file, result, data):
    # Keep the optional plotter and its font cache out of the numerical CLI path.
    with TemporaryDirectory(dir=file.parent) as tmp:
        previous = os.environ.get("MPLCONFIGDIR")
        os.environ["MPLCONFIGDIR"] = tmp
        try:
            import matplotlib as mpl

            with mpl.rc_context(
                {
                    "font.family": "DejaVu Sans",
                    "axes.facecolor": "#18303b",
                    "text.color": "#f1f8f7",
                    "axes.labelcolor": "#aec4ce",
                    "axes.edgecolor": "#436070",
                    "xtick.color": "#aec4ce",
                    "ytick.color": "#aec4ce",
                    "font.size": 10,
                }
            ):
                fig = _draw(result, data)
                with file.open("xb") as stream:
                    fig.savefig(
                        stream,
                        format="png",
                        dpi=120,
                        metadata={"Software": "Touge", "Description": result["credit"]},
                    )
                fig.clear()
        finally:
            if previous is None:
                os.environ.pop("MPLCONFIGDIR", None)
            else:
                os.environ["MPLCONFIGDIR"] = previous
