"""Audit interior paint spacing at Kojiri without applying any survey corrections."""

import argparse
import shutil
from pathlib import Path

import numpy as np

from touge import diagnostics, survey
from touge.mms_width import (
    FORWARD,
    LEFT,
    ORIGIN,
    check_pilot_contrast,
    compare_stripes,
    pavement_cells,
)

FOLDER = Path("data/processed/hakone")


def read_survey(kind):
    with np.load(FOLDER / f"kojiri_{kind}.npz") as pack:
        cls = pack["cls"] == 2
        return pavement_cells(pack["p"][cls, :2], pack["intensity"][cls])


def plot(photo, air, mobile, results):
    fig, (ortho, lp, mms, table) = diagnostics.chart(
        "Kojiri   /   How far apart are the two painted lines?",
        "Interior markings by the junction   ·   Orange circles show accepted stripe centres   ·   The outer asphalt edges lie outside this comparison",
        1,
        4,
        8,
    )
    # All three panels share the same ground coordinates. A larger photograph
    # footprint shows pavement outside both stripes, beyond the scan comparison.
    gs = ortho.get_gridspec()
    gs.set_width_ratios([1.3, 1, 1, 1.6])
    fig.subplots_adjust(left=0.064, right=0.98, wspace=0.11)
    u, v = np.meshgrid(np.arange(-4.9, 5, 0.2), np.arange(-7.9, 10, 0.2))
    pixels = ORIGIN + u[:, :, None] * LEFT + v[:, :, None] * FORWARD
    ortho.imshow(
        survey.orthophoto([photo], pixels),
        origin="upper",
        extent=[-5, 5, 10, -8],
        aspect="auto",
    )
    ortho.set_title("Orthophoto", loc="left", color=diagnostics.INK)
    ortho.set_ylabel("Local distance south along approach  /  m")
    for x in [-2.5, 2.5]:
        ortho.axvline(x, color="white", ls="--", lw=1)
    for ax, name, key, cloud in (
        (lp, "Airborne intensity", "air", air),
        (mms, "Vehicle intensity", "mobile", mobile),
    ):
        s, d, intensity = cloud.T
        ax.set_title(name, loc="left", color=diagnostics.INK)
        ax.set_facecolor("#203236")
        ax.scatter(
            d,
            s,
            c=intensity,
            cmap="gray",
            vmin=np.percentile(intensity, 10),
            vmax=np.percentile(intensity, 98),
            s=6 if key == "air" else 3.5,
            linewidths=0,
        )
        ax.set_xlim(-2.5, 2.5)
        ax.tick_params(labelleft=False)
        for row in results["window_results"]:
            for side in ["west", "east"]:
                mark = row[key][side]
                if mark:
                    ax.scatter(
                        mark["offset_m"],
                        row["start_m"] + 1,
                        edgecolors="#f68242",
                        facecolors="none",
                        s=95,
                        lw=1.8,
                    )
    for ax in (ortho, lp, mms):
        ax.set_xlabel("Offset  /  m")
        ax.set_axisbelow(False)
        ax.set_yticks(np.arange(-8, 11, 2))
        ax.grid(axis="y", color="white", alpha=0.45)
        ax.set_ylim(10, -8)
    table.set(xlim=(0, 3), ylim=(10, -8))
    table.axis("off")
    for x, title in enumerate(("Air (m)", "Vehicle (m)", "Δ (cm)")):
        table.text(
            x + 0.5, -8.35, title, ha="center", color=diagnostics.INK, weight="bold"
        )
    for row in results["window_results"]:
        y = row["start_m"]
        delta = row["mobile_minus_air_spacing_m"]
        if delta is not None:
            table.axhspan(y, y + 2, color="#d8e6de", lw=0)
        table.axhline(y, color="#dddddd", lw=0.7)
        for x, val in enumerate(
            (row["air"]["spacing_m"], row["mobile"]["spacing_m"], delta)
        ):
            label = (
                "—" if val is None else f"{val:.3f}" if x < 2 else f"{100 * val:+.1f}"
            )
            table.text(
                x + 0.5,
                y + 1,
                label,
                ha="center",
                va="center",
                color=diagnostics.INK,
                fontsize=12,
                weight="bold" if delta is not None else "normal",
            )
    table.text(
        1.5, 11, "—   Insufficient support for both stripes", ha="center", fontsize=9
    )
    diagnostics.save(fig, FOLDER / "width-mms.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", action="store_true", help="Update checked-in reports")
    args = parser.parse_args()
    air, mobile = read_survey("lp"), read_survey("mms")
    result = compare_stripes(air, mobile)
    result.update(
        sheet="08MF8048",
        location="Kojiri, south approach",
        attribution="Shizuoka Prefecture · VIRTUAL SHIZUOKA FY2019 via AIGID · CC BY 4.0 · Processed by Touge",
        measured="Interior stripe separation perpendicular to a fixed approach axis",
        pilot_overlap=False,
        outer_pavement_width_m=None,
        frame="EPSG:6676. Along positive approximately south, offset positive towards the east.",
        origin_east_north_m=ORIGIN.tolist(),
        forward_east_north=FORWARD.tolist(),
        window_length_m=2,
        pilot_contrast_check=check_pilot_contrast(air, result),
        sensitivity=[],
    )
    for contrast in (1.2, 1.4):
        variant = compare_stripes(air, mobile, contrast)
        variant.pop("window_results")
        result["sensitivity"].append(variant)
    survey.write_json(FOLDER / "width-mms.json", result)
    plot(survey.fetch("08MF8048", "Ortho"), air, mobile, result)
    if args.site:
        for ext in ("png", "json"):
            shutil.copy2(FOLDER / f"width-mms.{ext}", "site/reports")
    print(f"{result['paired_windows']} paired windows of {result['windows']}")


if __name__ == "__main__":
    main()
