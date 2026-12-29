"""Draw the local comparison using the two audited face sets and the registered limits."""

import os
from html import escape

import numpy as np

BG = "#101d25"
PALE = "#f0f5f3"
MUTED = "#b5c8d1"
TEAL = "#6ee7ca"
AMBER = "#ffca7c"
BLUE = "#8bbfea"
RED = "#df7e67"


def _figure(stats, diagram):
    from matplotlib.collections import PolyCollection
    from matplotlib.figure import Figure

    row = stats["focus"]
    checks = stats["checks"]
    overall = stats["summary"]["all"]
    a, b = row["shared_start"], row["shared_end"]
    x0, x1 = a - 1.25, b + 1.25
    fig = Figure(figsize=(15, 10.4), facecolor=BG)
    left, width = 0.203, 0.752

    def text(x, y, label, size=11, c=PALE, weight="normal", align="left"):
        fig.text(
            x, y, label, ha=align, va="center", fontsize=size, color=c, weight=weight
        )

    def panel(y, h, start=x0, finish=x1, limits=(0, 1)):
        ax = fig.add_axes((left, y, width, h))
        ax.set_xlim(start, finish)
        ax.set_ylim(*limits)
        ax.set_axis_off()
        return ax

    def label(y, title, detail):
        text(0.043, y + 0.011, title, 12, PALE, "bold")
        text(0.043, y - 0.014, detail, 10, MUTED)

    text(
        0.043,
        0.952,
        "TOUGE    /    SKYLINE     +     MINAMI    /    FORWARD GUIDE METRES",
        11,
        TEAL,
        "bold",
    )
    text(0.955, 0.952, "OFFLINE GEOMETRY TRIAL", 10, AMBER, "bold", "right")
    text(0.043, 0.896, "Gap 105   /   The break in the centre stripe", 23, PALE, "bold")
    text(
        0.955,
        0.896,
        f"{row['archive_guide_m']:.2f} m  →  {row['trial_guide_m']:.2f} m",
        22,
        TEAL,
        "bold",
        "right",
    )
    text(
        0.043,
        0.846,
        "White shows existing paint. Dark triangles show asphalt. The two dashed lines bound the overlap of the photo and laser readings.",
        11,
        MUTED,
    )

    ax = panel(0.68, 0.132)
    for y, key, name, colour in (
        (0.82, "photo", "Orthophoto", BLUE),
        (0.51, "lp", "Laser intensity", AMBER),
        (0.20, "shared", "Both sources", TEAL),
    ):
        lo, hi = row[key + "_start"], row[key + "_end"]
        text(0.043, 0.68 + 0.132 * y, name, 11, colour, "bold")
        ax.barh(y, hi - lo, left=lo, height=0.095, color=colour)
        for pos, value, align in ((lo - 0.074, lo, "right"), (hi + 0.074, hi, "left")):
            ax.text(
                pos,
                y,
                f"{value:,.1f}",
                ha=align,
                va="center",
                color=colour,
                fontsize=10.5,
            )
        ax.text(
            (lo + hi) / 2,
            y,
            f"{hi - lo:.2f} m",
            ha="center",
            va="center",
            color=BG,
            fontsize=9.5,
            weight="bold",
        )

    for j, (asphalt, paint) in enumerate(diagram):
        key = "archive" if j == 0 else "trial"
        title = f"B{stats['archive']} archive" if j == 0 else "Lab proposal"
        desc = "Whole mesh rows" if j == 0 else "Split both sides"
        y = 0.524 if j == 0 else 0.360
        ax = panel(y, 0.114, limits=(-0.202, 0.202))
        label(y + 0.058, title, desc)
        ax.add_collection(
            PolyCollection(
                asphalt, facecolors="#2e414b", edgecolors="#536973", linewidths=0.62
            )
        )
        ax.add_collection(
            PolyCollection(
                paint, facecolors=PALE, edgecolors="#a8bfc3", linewidths=0.58
            )
        )
        for x in (a, b):
            ax.axvline(x, ls=(0, (4, 3)), lw=1.6, color=TEAL)
        l, r = row[key + "_start"], row[key + "_end"]
        for pos, align in ((l, "left"), (r, "right")):
            ax.plot([pos, pos], [-0.11, 0.11], color=TEAL if j else BLUE, lw=2)
            ax.text(
                pos,
                0.149,
                f"{pos:,.3f}",
                ha=align,
                va="center",
                fontsize=10,
                color=PALE,
                bbox={"fc": "#2e414b", "pad": 1, "ec": "none"},
            )
        ax.text(
            (l + r) / 2,
            0,
            f"{r - l:.3f} m",
            ha="center",
            va="center",
            color=PALE,
            fontsize=13,
            weight="bold",
            bbox={"fc": BG, "pad": 4, "ec": "none"},
        )
        if j == 0:
            for pos in checks["adjacent_rows_m"]:
                ax.text(
                    pos,
                    -0.144,
                    f"× {pos:,.3f}",
                    ha="center",
                    va="center",
                    fontsize=10,
                    color=AMBER,
                    bbox={"fc": BG, "pad": 1, "ec": "none"},
                )
        else:
            for pos in np.arange(np.ceil(x0), x1, 1.0):
                ax.text(
                    pos,
                    -0.252,
                    f"{pos:,.0f}",
                    ha="center",
                    va="top",
                    fontsize=9.5,
                    color=MUTED,
                    clip_on=False,
                )

    text(0.043, 0.288, "Panel run", 12, PALE, "bold")
    text(0.043, 0.264, "40 red panels", 10, RED)
    text(0.043, 0.242, "7 gaps kept", 10, TEAL)
    text(0.043, 0.220, "5 held", 10, AMBER)
    panel_s = stats["panels_m"]
    ax = panel(0.201, 0.105, panel_s[0] - 3, panel_s[-1] + 3)
    ax.vlines(panel_s, 0.76, 0.93, color=RED, lw=2)
    for q in stats["context"]:
        lo, hi = q["start"], q["end"]
        on = q["gap"] is not None
        colour = TEAL if on else AMBER
        ax.barh(
            0.56,
            hi - lo,
            left=lo,
            height=0.19,
            facecolor=colour if on else BG,
            edgecolor=colour,
            hatch=None if on else "////",
            lw=1.3,
        )
        ax.text(
            (lo + hi) / 2,
            0.306,
            str(q["gap"]) if on else "held",
            color=colour,
            fontsize=10,
            weight="bold" if q["gap"] == 105 else "normal",
            ha="center",
            va="center",
        )
    for x in np.arange(np.ceil(panel_s[0] / 20) * 20, panel_s[-1], 20):
        ax.text(
            x, 0.04, f"{x:,.0f}", ha="center", va="center", fontsize=9.5, color=MUTED
        )

    text(
        0.043,
        0.155,
        "×  Closest excluded rows fall outside shared support. New cuts stay at least 10 cm inside. Lateral scale enlarged for clarity.",
        10.5,
        MUTED,
    )
    text(
        0.043,
        0.112,
        f"All {overall['count']} gaps   /   {checks['paired_after']:,} paired edges   ·   {checks['open_edges']} open seams   ·   same plan area   ·   same collision   ·   {checks['flags']:,} flags kept",
        11.5,
        TEAL,
        "bold",
    )
    text(
        0.043,
        0.072,
        f"Maximum placed height residual {checks['max_placed_mm']:.3f} mm against each parent plane. The proposal exists only in this lab. Survey-year interpretation.",
        10,
        MUTED,
    )
    text(
        0.043,
        0.036,
        "Shizuoka Prefecture · Virtual Shizuoka FY2019 LP Ground and Ortho via AIGID · CC BY 4.0 · Processed by Touge. Guide © OpenStreetMap contributors · ODbL.",
        9,
        MUTED,
    )
    return fig


def render(folder, stats, rows, diagram):
    # Use the temporary report directory for Matplotlib's font cache too.
    prior = os.environ.get("MPLCONFIGDIR")
    os.environ["MPLCONFIGDIR"] = str((folder / "mpl").resolve())
    try:
        import matplotlib as mpl

        with mpl.rc_context(
            {"svg.hashsalt": "touge-gap-105", "font.family": "DejaVu Sans"}
        ):
            fig = _figure(stats, diagram)
            fig.savefig(
                folder / "gap-105.svg",
                metadata={
                    "Date": None,
                    "Creator": "Touge",
                    "Description": stats["credit"],
                },
            )
            fig.savefig(
                folder / "gap-105.png",
                dpi=130,
                metadata={"Software": "Touge", "Description": stats["credit"]},
            )
            fig.clear()
    finally:
        if prior is None:
            os.environ.pop("MPLCONFIGDIR", None)
        else:
            os.environ["MPLCONFIGDIR"] = prior
    (folder / "index.html").write_text(_page(stats, rows), encoding="utf8")


def _page(stats, rows):
    b = stats["archive"]
    q = stats["checks"]
    focus = stats["focus"]
    summary = stats["summary"]
    all_gaps = summary["all"]
    before, after = all_gaps["before"], all_gaps["after"]
    triangles = q["new_faces"] - q["old_faces"]
    held = [item for item in stats["context"] if item["gap"] is None]
    holds = "".join(
        f"<tr><th>{r['start']:,.1f}–{r['end']:,.1f}</th><td>{escape(r['reason'])}</td><td>{count}</td></tr>"
        for r, count in zip(held, q["withheld_white_faces"], strict=True)
    )
    bands = []
    for key, label in (
        ("all", "All registered"),
        ("red", "Minami panels"),
        ("other", "Other gaps"),
        ("shakushi", "Shakushi"),
        ("minami", "Minami"),
        ("hakonepass", "Hakone Pass"),
    ):
        g = summary[key]
        old, new = g["before"], g["after"]
        bands.append(f"""<tr><th>{label}</th><td>{g["count"]}</td><td>{g["shared_m"]:.2f}</td>
        <td>{old["guide_m"]:.2f}</td><td>{new["guide_m"]:.2f}</td>
        <td>{old["axis_m"]:.2f} → {new["axis_m"]:.2f}</td>
        <td>{old["mean_abs_midpoint_m"] * 100:.2f} → {new["mean_abs_midpoint_m"] * 100:.2f}</td><td>+{g["extra_faces"]:,}</td></tr>""")
    root = "../../../../"
    evidence = f"{root}dashes.html?set=south&amp;b={b}&amp;gap="
    drive = f"{root}pass.html?project=skyline&amp;map=0&amp;layer=reference&amp;pitch=-5&amp;vs={b}&amp;m="
    panel = []
    for r in rows:
        if r["minami_red"]:
            i = r["gap"]
            old, new = r["archive_guide_m"], r["trial_guide_m"]
            panel.append(f"""<tr><th><a href="{evidence}{i}">{i}</a></th>
            <td>{r["shared_start"]:,.1f}–{r["shared_end"]:,.1f}</td><td>{old:.3f}</td>
            <td>{new:.3f}</td><td>{r["archive_axis_m"]:.3f} → {r["trial_axis_m"]:.3f}</td>
            <td>{r["flags"]}</td><td>+{r["added_triangles"]}</td><td><a href="{drive}{round(r["shared_start"] - 7)}">View B{b}</a></td></tr>""")
    protected = ", ".join(
        str(k["gap"]) + (" start" if k["end"] == 0 else " end")
        for k in q["held"]
        if k["reason"] == "Protected neighbour"
    )
    close = sum(k["reason"] == "Already close" for k in q["held"])
    other = (
        len(q["held"])
        - close
        - sum(k["reason"] == "Protected neighbour" for k in q["held"])
    )
    extra_note = f" {other} other cuts were held." if other else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gap 105 · Touge geometry lab</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:{BG};color:{PALE};font:16px/1.6 system-ui,sans-serif}}
main{{max-width:1250px;margin:auto;padding:clamp(16px,3.5vw,48px)}}
a{{color:{TEAL};text-underline-offset:.21em}}a:hover,a:focus{{color:{AMBER}}}
nav{{display:flex;flex-wrap:wrap;gap:8px 26px;align-items:center;font-size:.93rem}}
small,nav strong{{font:600 .8rem/1.5 system-ui;letter-spacing:.07em;color:{AMBER}}}
h1,h2{{line-height:1.16;margin:1.2em 0 .5em}}h1{{font-size:clamp(1.9rem,4vw,3.3rem);letter-spacing:-.04em}}
p,li{{max-width:86ch;color:{MUTED};margin:.65em 0}}strong,b{{color:{PALE}}}
figure{{margin:1.8em 0}}img{{display:block;width:100%;border:1px solid #42545c;border-radius:10px}}
figcaption,footer{{font-size:.91rem;color:{MUTED};margin-top:12px}}footer{{border-top:1px solid #42545c;margin-top:2em;padding-top:1em}}
div{{overflow-x:auto}}table{{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%;font-size:.94rem}}
td,th{{border-bottom:1px solid #354752;padding:.6rem .7rem;text-align:right;white-space:nowrap}}
th:first-child{{text-align:left}}thead{{color:{MUTED};font-size:.86rem}}tbody tr:hover{{background:#1d3339}}
tbody tr:first-child{{background:#1b353a}}h2{{font-size:1.4rem;margin-top:2em}}li::marker{{color:{TEAL}}}
</style></head><body><main>
<nav><strong>TOUGE / LOCAL STUDY</strong><a href="{evidence}105">Gap evidence</a>
<a href="{drive}{round(focus["shared_start"] - 7)}">Drive B{b} in the viewer</a>
<a href="gaps.csv">All gaps · CSV</a><a href="metrics.json">Checks · JSON</a></nav>
<h1>What made gap 105 look short?</h1>
<p>Both survey channels support <b>{focus["shared_m"]:.2f} m</b> of unpainted road.
B{b} only changes complete rows of white triangles. The nearest rows outside that span
would erase paint beyond the evidence. Moving both ends inward leaves
<b>{focus["archive_guide_m"]:.2f} m</b>.</p>
<p>The lab splits the existing triangles at each end and joins the cuts to the neighbouring asphalt.
That recovers <b>{focus["trial_guide_m"] - focus["archive_guide_m"]:.2f} m</b> at gap 105.
The linked driver view still shows the archive. <b>The proposed cuts are a geometry study only.</b></p>
<figure><a href="gap-105.svg"><img src="gap-105.png" alt="The photo spans {focus["photo_start"]:,.1f} to {focus["photo_end"]:,.1f} m.
Laser intensity spans {focus["lp_start"]:,.1f} to {focus["lp_end"]:,.1f} m. The proposed gap extends
from {focus["trial_start"]:,.3f} to {focus["trial_end"]:,.3f} m inside both readings."></a>
<figcaption>Actual triangle boundaries in guide coordinates. The close-up enlarges the stripe across the road.
The overview shows photo candidates and red panel centres.
<a href="gap-105.svg">Open the vector diagram</a> · <a href="gap-105.png">PNG</a></figcaption></figure>
<h2>Which gaps change beside the panels?</h2>
<p>All distances below use metres. Guide distance follows the mapped route.
Axis length measures where the actual exposed patch intersects the fitted centre path.
The two can differ on bends. Choose a number to review the original observations.</p>
<div><table><thead><tr><th>Gap</th><th>Shared interval</th><th>B{b}</th><th>Trial</th><th>Axis, before → after</th>
<th>Flags</th><th>Triangles</th><th>Archive</th></tr></thead><tbody>{"".join(panel)}</tbody></table></div>
<h2>Five candidates stay painted</h2>
<p>The measured intervals must agree and recur at least three times in succession.
A failed check leaves the white stripe intact. For every held range, the same white faces
still cover the fitted road axis.</p>
<div><table><thead><tr><th>Photo interval</th><th>Why held</th><th>White faces retained</th>
</tr></thead><tbody>{holds}</tbody></table></div>
<p>The two channels come from the same regional survey. A previous opposite-lane sensitivity
check found dark interiors for all seven registered gaps, but only three passed its full endpoint
search. The true edges, fading and current road markings remain uncertain.</p>
<h2>What changes across the route?</h2>
<p>The {stats["groups"]} reviewed groups retain {before["guide_m"]:.2f} of {all_gaps["shared_m"]:.2f} shared guide metres in B{b}.
The trial retains <b>{after["guide_m"]:.2f} m ({100 * after["guide_m"] / all_gaps["shared_m"]:.1f}%)</b>.
The midpoint column measures mean absolute offset from the middle of the shared interval.
It does not establish real-world accuracy.</p>
<div><table><thead><tr><th>Selection</th><th>Gaps</th><th>Shared m</th><th>B{b} m</th>
<th>Trial m</th><th>Axis m</th><th>Midpoint cm</th><th>Triangles</th></tr></thead><tbody>{"".join(bands)}</tbody></table></div>
<p>The first two subsets divide the total. The last three rows regroup the same gaps by survey section.</p>
<h2>What stayed fixed?</h2>
<ul><li>The original ends snap inward with a 5 mm guard. The median adjacent row pitch here is {q["pitch_m"]:.3f} m.
Each new cut reserves half a 20 cm sample plus a rounding allowance. Tiny improvements are skipped.</li>
<li>{q["endpoints"]} endpoints move, {close} were already close and the following ends share protected geometry
({escape(protected)}).{extra_note} Earlier paint transfers, red panels and lettering stay fixed.</li>
<li>{q["paired_after"]:,} paired edges, {q["open_edges"]} interior openings and identical touched footprints
before and after placement. Maximum parent-plane residuals are {q["max_plane_mm"]:.4f} mm in the source mesh
and {q["max_placed_mm"]:.4f} mm after placement. The smallest new placed face is {q["minimum_placed_area_mm2"]:.2f} mm².</li>
<li>Collision hash unchanged. All {stats["physics"]:,} physics triangles and {q["flags"]:,} flagged samples remain.</li>
<li>{triangles:,} extra visual triangles and {q["added_vertices"]:,} new shared positions.
Projected total {stats["triangles_projected"]:,} across the same {stats["sections"]} sections.
Estimated browser mesh growth {q["webgl_bytes"]:,} bytes. Packaging and game performance are untested.</li></ul>
<footer>{escape(stats["credit"])} under ODbL for the guide.
<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> ·
<a href="https://www.openstreetmap.org/copyright">Guide credit</a></footer>
</main></body></html>"""
