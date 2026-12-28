"""Kojiri comparison only. Never applies an offset to the survey or stage."""

import argparse
import shutil
from pathlib import Path

import numpy as np
import shapely as sh

from touge import diagnostics, survey
from touge.comparison import compare
from touge.diagnostics import GREEN, INK, RED
from touge.road import smooth

FOLDER = Path("data/processed/hakone")
# FY2019 orthophoto inspection, projected XY. Keep the paved junction and south
# approach, trimming grass, both raised traffic islands and the west parking edge.
PAVEMENT = sh.Polygon(
    [
        (43573, -85213),
        (43581, -85213),
        (43578, -85222),
        (43581, -85232),
        (43584, -85240),
        (43584, -85260),
        (43580, -85260),
        (43579, -85243),
        (43576, -85231),
        (43573, -85224),
    ]
)


def draw(photo, stats, data, sections, out):
    _, axes = diagnostics.chart(
        "Kojiri Pass   /   two views of the same road",
        f"{len(data):,} common 25 cm cells   ·   Positive values mean the vehicle survey is higher   ·   No correction applied",
        2,
        2,
        9,
    )
    fig = axes[0, 0].figure
    from matplotlib import gridspec

    for a in axes.flat:
        a.remove()
    gs = gridspec.GridSpec(2, 2, width_ratios=[1, 1.6], figure=fig)
    a = fig.add_subplot(gs[:, 0])
    x, y = np.meshgrid(np.arange(43560, 43597, 0.2), np.arange(-85263, -85209, 0.2))
    image = survey.orthophoto([photo], np.dstack([x, y]))
    a.imshow(image, extent=[43560, 43597, -85263, -85209], origin="lower")
    sc = a.scatter(
        data[:, 0],
        data[:, 1],
        s=2,
        c=data[:, 5] * 100,
        cmap="coolwarm",
        vmin=-10,
        vmax=10,
    )
    a.set_title("Common survey footprint  /  north up")
    a.axis("off")
    fig.colorbar(
        sc, ax=a, fraction=0.05, pad=0.03, label="Mobile minus airborne  /  cm"
    )
    b = fig.add_subplot(gs[0, 1])
    c = fig.add_subplot(gs[1, 1])
    b.scatter(data[:, 6], data[:, 5] * 100, s=2, color=GREEN, alpha=0.44)
    b.axhline(
        stats["median_mobile_minus_air_m"] * 100, color=RED, lw=1.5, label="Median"
    )
    b.axhline(0, color=INK, lw=0.7)
    b.set(title="Height difference  /  cm", ylim=(-1, 8))
    b.legend(frameon=False, loc="upper right")
    if len(sections):
        for col, name, color in [(3, "Airborne", GREEN), (7, "Vehicle", RED)]:
            c.plot(
                sections[:, 0], sections[:, col] * 100, ".-", color=color, label=name
            )
        c.set_title("Crossfall where both sides are visible  /  %")
        c.legend(frameon=False, ncol=2)
    else:
        c.text(0.1, 0.5, "Not enough shared width for a bank estimate")
    for ax in (b, c):
        ax.set_xlim(data[:, 6].min(), data[:, 6].max())
        ax.set_xlabel("Projected route distance  /  m")
        ax.grid(alpha=0.2)
        ax.ticklabel_format(useOffset=False)
        ax.spines[["top", "right"]].set_visible(False)
    if len(sections):
        c.set_xlim(sections[0, 0] - 0.5, sections[-1, 0] + 0.5)
    diagnostics.save(fig, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", action="store_true")
    args = parser.parse_args()
    line = survey.route("routes/hakone.geojson")
    lp = FOLDER / "kojiri_lp.npz"
    photo = survey.fetch("08MF8048", "Ortho")
    if not lp.exists():
        survey.crop(
            [survey.fetch("08MF8048", "Ground")],
            survey.stations(line, np.arange(4930, 5250)),
            20,
            lp,
        )
    with np.load(lp) as pack:
        air = pack["p"][pack["cls"] == 2]
    with np.load(FOLDER / "kojiri_mms.npz") as pack:
        mobile = pack["p"]
        ground = mobile[pack["cls"] == 2]

    def pavement(p):
        near = p[
            (p[:, 0] > 43572)
            & (p[:, 0] < 43585)
            & (p[:, 1] > -85261)
            & (p[:, 1] < -85212)
        ]
        return near[sh.contains_xy(PAVEMENT, near[:, 0], near[:, 1])]

    air = pavement(air)
    mobile = pavement(mobile)
    s = np.arange(4940, 5040, 0.25)
    xy = smooth(survey.stations(line, s), 9)
    stats, data, sections = compare(air, mobile, xy, s)
    # Sensitivity to the mobile source's classification, independently of the
    # cell-median calculation on all returns inside the pavement mask.
    stats["mobile_class2_only"] = compare(air, pavement(ground), xy, s)[0]
    stats.update(air_points=len(air), mobile_points=len(mobile), mask_m2=PAVEMENT.area)
    print(stats)
    survey.write_json(FOLDER / "comparison.json", stats)
    np.savetxt(
        FOLDER / "match.csv",
        data,
        delimiter=",",
        header="x,y,z_mms,hits,z_lp,delta,station,left",
        fmt="%.6f",
    )
    np.savetxt(
        FOLDER / "sections.csv",
        sections,
        delimiter=",",
        header="station,lp_z,lp_grade,lp_bank,lp_crown,mms_z,mms_grade,mms_bank,mms_crown,lp_mad,mms_mad",
        fmt="%.7f",
    )
    draw(photo, stats, data, sections, FOLDER / "comparison.png")
    if args.site:
        Path("site/generated").mkdir(exist_ok=True, parents=True)
        for ext in ["png", "json"]:
            shutil.copy2(FOLDER / ("comparison." + ext), Path("site/generated"))


if __name__ == "__main__":
    main()
