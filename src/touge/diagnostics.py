"""Plots and compact, local-only web previews generated from measured data."""

import json
import shutil
import tomllib
from collections import Counter
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from .survey import orthophoto, write_json

INK = "#142b30"
GREEN = "#0e7362"
RED = "#d64923"
PAPER = "#f7f8f4"
CREDIT = "Shizuoka Prefecture · VIRTUAL SHIZUOKA FY2019 via AIGID · CC BY 4.0    /    Processed by Touge"


def chart(title, sub, rows=1, columns=1, height=7, ratios=None):
    fig, axes = plt.subplots(rows, columns, figsize=(13, height), height_ratios=ratios)
    fig.subplots_adjust(
        top=0.82, bottom=0.115, left=0.08, right=0.96, hspace=0.58, wspace=0.28
    )
    fig.text(0.045, 0.919, title, size=21, color=INK, weight="bold")
    fig.text(0.045, 0.867, sub, size=11, color=GREEN)
    fig.text(0.045, 0.025, CREDIT, size=8, color="#506968")
    for a in np.atleast_1d(axes).flat:
        a.grid(axis="y", alpha=0.17)
        a.set_axisbelow(True)
        a.tick_params(length=0, pad=6)
        a.spines[["right", "top", "left"]].set_visible(False)
    return fig, axes


def save(fig, path):
    project = path.parent.parent.name
    config = Path("routes") / (project + ".toml")
    stage = (
        tomllib.loads(config.read_text(encoding="utf8")).get("stage", {})
        if config.is_file()
        else {}
    )
    if project == "hakone" or "OpenStreetMap" in stage.get("route_credit", ""):
        fig.text(
            0.96,
            0.025,
            "© OpenStreetMap contributors (ODbL)",
            size=8,
            ha="right",
            color="#506968",
        )
    fig.savefig(path, dpi=135, facecolor=PAPER)
    plt.close(fig)


def coverage(out, line, index, r):
    fig, (a, b) = chart(
        "Survey coverage",
        "Projected metres  /  North up  /  Tile presence is an index check. An archive can contain a different road.",
        1,
        2,
        8,
    )
    for entry in index.values():
        x, y, _, _ = entry["bounds"]
        mms = any("/MMS/" in obj["key"] for obj in entry["sources"])
        lp = any("/LP/" in obj["key"] for obj in entry["sources"])
        a.add_patch(
            Rectangle(
                (x, y),
                400,
                300,
                facecolor="#ffbc8d" if mms else "#99ceba" if lp else "#ddd",
                edgecolor=PAPER,
            )
        )
    a.plot(*line.xy, color=INK, lw=1.8)
    a.plot(*r["xy"].T, color=RED, lw=3)
    a.set_aspect("equal")
    a.autoscale()
    a.set_title("Airborne tiles in green  ·  MMS overlap in orange", fontsize=10)
    a.axis("off")
    for label, s in [("Start", 0), ("End", line.length)]:
        if s > line.length:
            continue
        loc = line.interpolate(s)
        a.annotate(
            label,
            (loc.x, loc.y),
            xytext=(20, 0),
            textcoords="offset points",
            fontsize=10,
            weight="bold",
        )
    b.set_title("Stage survey  /  400 × 300 m sheets", fontsize=11)
    boxes = json.loads((out.parent / "cloud.json").read_bytes())
    for k, v in boxes.items():
        x, y, _ = v["min"]
        b.add_patch(
            Rectangle((x, y), 400, 300, facecolor="#d8e6de", edgecolor=PAPER, lw=2)
        )
        b.text(x + 380, y + 270, k, color=INK, fontsize=10, weight="bold", ha="right")
        b.text(x + 380, y + 240, f"{v['points'] / 1e6:.2f} M returns", ha="right")
    b.plot(*r["xy"].T, color=RED, lw=2)
    b.scatter(*r["xy"][[0, -1]].T, c=INK, s=20)
    b.axis("equal")
    b.axis("off")
    b.text(
        0.5,
        0.06,
        "Red line shows the reconstructed road",
        ha="center",
        transform=b.transAxes,
        color=RED,
    )
    save(fig, out / "coverage.png")


def plan(out, photos, m):
    xy = m["centerline"][:, :2] + m["origin"][:2]
    grid = m["vertices"].reshape(len(xy), -1, 3) + m["origin"]
    k = abs(m["curvature"]).argmax()
    fig, (a, b) = chart(
        "How tight is the turn?",
        f"North up  /  Equal horizontal and vertical map scales  /  Sharpest fitted radius ≈ {1 / abs(m['curvature'][k]):.1f} m at {m['station'][k]:.0f} m",
        1,
        2,
        7,
    )
    extent = max(565, float(np.ptp(xy, axis=0).max()) * 1.12)
    for ax, center, span, step in (
        (a, (xy.max(0) + xy.min(0)) / 2, extent, max(0.45, extent / 1280)),
        (b, xy[k], 105, 0.2),
    ):
        u = np.arange(-span / 2, span / 2, step)
        q = np.stack(np.meshgrid(u, u[::-1]), axis=-1) + center
        rgb = orthophoto(photos, q)
        rgb[~rgb.any(axis=2)] = [219, 228, 221]
        ax.imshow(
            rgb,
            extent=[
                center[0] - span / 2,
                center[0] + span / 2,
                center[1] - span / 2,
                center[1] + span / 2,
            ],
        )
        ax.set_autoscale_on(False)
        for side in [0, -1]:
            ax.plot(*grid[:, side, :2].T, c="#4af6dd", lw=1, alpha=0.9)
        ax.plot(*xy.T, color="#ff6132", lw=1, alpha=0.94)
        ax.axis("off")
        scale = 100 if step > 0.3 else 20
        x, y = center - span * 0.445
        ax.plot([x, x + scale], [y, y], color="white", lw=3)
        ax.text(x, y + 0.02 * span, f"{scale} m", color="white", weight="bold")
    a.set_title(
        f"{len(photos)} orthophotos  /  grey outside the downloaded area", fontsize=10
    )
    b.set_title("Tightest bend  /  orange centre and cyan width estimates", fontsize=10)
    save(fig, out / "overhead.png")


def plots(out, r, m, error):
    plt.rcParams.update(
        {
            "axes.facecolor": PAPER,
            "text.color": INK,
            "axes.labelcolor": INK,
            "xtick.color": INK,
            "ytick.color": INK,
            "axes.edgecolor": "#c7d6d1",
            "font.size": 10,
        }
    )
    s = r["arc"]
    fig = plt.figure(figsize=(13, 7))
    fig.text(0.055, 0.915, "From ridge to pass", fontsize=22, weight="bold")
    fig.text(
        0.055,
        0.857,
        "Road elevation in survey metres  /  Cross-sections face forward, positive offsets point left.",
        color=GREEN,
        fontsize=11,
    )
    fig.text(0.055, 0.024, CREDIT, fontsize=8)
    axes = fig.add_gridspec(
        2, 3, left=0.075, right=0.97, top=0.79, bottom=0.12, hspace=0.56, wspace=0.32
    )
    a = fig.add_subplot(axes[0, :])
    a.plot(s, r["z"], color=GREEN, lw=2)
    a.fill_between(s, r["z"].min() - 5, r["z"], color="#cde4d8")
    a.set(xlim=(0, s[-1]), ylabel="Elevation  /  m", xlabel="Station  /  m")
    for col, idx in enumerate(
        sorted(
            [
                np.argmin(r["bank"]),
                np.argmin(abs(s - 0.52 * s[-1])),
                np.argmax(r["bank"]),
            ]
        )
    ):
        ax = fig.add_subplot(axes[1, col])
        d = s[idx]
        a.scatter(d, r["z"][idx], color=RED, s=32, zorder=3)
        keep = abs(r["distance"] - d) < 0.5
        obs = r["ground"][keep, 2] - np.interp(r["distance"][keep], s, r["z"])
        ax.scatter(r["offset"][keep], obs * 100, s=5, color=GREEN, alpha=0.5)
        x = (
            np.linspace(-r["edges"][idx, 0], r["edges"][idx, 1])
            if "edges" in r
            else np.linspace(-0.5, 0.5) * r["width"][idx]
        )
        ax.plot(x, 100 * (r["bank"][idx] * x + r["crown"][idx] * x * x), c=RED, lw=2)
        ax.set(
            title=f"{d:.0f} m     /     {r['bank'][idx]:+.1%} crossfall",
            xlabel="Offset  /  m",
            ylim=(-47, 47),
        )
        ax.grid(alpha=0.16)
        if not col:
            ax.set_ylabel("Relative height  /  cm")
    save(fig, out / "profile.png")
    fig, axes = chart(
        "Surface checks",
        "Station in metres  /  Orange marks sections for review. Estimated mesh width includes supported shoulder margins.",
        4,
        2,
        10,
    )
    for a, key, title, scale in zip(
        axes.flat,
        ["widths", "bank", "grade", "curvature"],
        [
            "Estimated width  /  m",
            "Crossfall  /  %",
            "Grade  /  %",
            "Signed curvature  /  1/m",
        ],
        [1, 100, 100, 1],
    ):
        a.plot(m["station"], m[key] * scale, color=GREEN, lw=1.3)
        a.set_title(title, loc="left", fontsize=11)
        a.set_xlim(0, s[-1])
    flags = r["flags"]
    axes[0, 0].scatter(s[flags], r["width"][flags], s=2, c=RED, zorder=3)
    a, b = axes[2]
    a.plot(s, r["samples"], c=GREEN)
    a.set_title("Class 2 training returns per fit window", loc="left", fontsize=11)
    b.scatter(r["distance"][r["test"]], error * 100, c=GREEN, alpha=0.18, s=0.35)
    b.set(ylim=(-12, 12))
    b.set_title(
        "Held-out height difference  /  cm  ·  ±12 cm view", loc="left", fontsize=11
    )
    a, b = axes[3]
    ncol = len(m["vertices"]) // len(m["station"])
    grid = m["vertices"].reshape(-1, ncol, 3)
    normal = np.cross(np.diff(grid, axis=0)[:, :-1], np.diff(grid, axis=1)[:-1])
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    a.plot(m["station"][:-1], normal[:, :, 2].min(1), c=GREEN)
    a.set_title("Lowest upward normal component", loc="left", fontsize=11)
    density = 2 * np.diff(m["station"]) ** -1 * (ncol - 1) / m["widths"][:-1]
    b.plot(m["station"][:-1], density, c=GREEN)
    b.set_title("Mesh density  /  triangles per m²", loc="left", fontsize=11)
    save(fig, out / "quality.png")


def preview(out, folder, r, m, metrics):
    # Each point is a little-endian float32 xyz followed by four bytes of RGB/class.
    with np.load(folder / "cloud.npz") as cloud:
        cls = cloud["cls"]
        rng = np.random.default_rng(1977)
        idx = np.sort(rng.choice(len(cls), size=min(580000, len(cls)), replace=False))
        pts = cloud["p"][idx] - m["origin"]
        rgb = cloud["rgb"][idx]
        packed = np.empty((len(idx), 4), dtype="<f4")
        packed[:, :3] = pts
        packed.view("u1")[:, 12:15] = rgb
        packed.view("u1")[:, 15] = cls[idx]
        packed.tofile(out / "cloud.bin")
    n = len(m["station"])
    grid = m["vertices"].reshape(n, -1, 3)
    # Downsample only for the viewer. Preserve both measured borders.
    strips = grid[::2, ::2]
    if grid.shape[1] % 2 == 0:
        strips = np.concatenate([strips, grid[::2, -1:]], axis=1)
    if n % 2 == 0:
        strips = np.concatenate([strips, grid[-1:, ::2]], axis=0)
    strips.astype("<f4").tofile(out / "surface.bin")
    key = np.r_[np.arange(0, n - 1, 2), n - 1]
    profiles = np.column_stack(
        [
            m["station"],
            m["widths"],
            m["grade"],
            m["bank"],
            m["curvature"],
            np.interp(m["station"], r["arc"], r["flags"].astype(float)),
        ]
    )
    write_json(
        out / "scene.json",
        {
            "rows": len(strips),
            "cols": strips.shape[1],
            "origin": m["origin"].tolist(),
            "profile": profiles[key].round(5).tolist(),
            "ir": metrics["ir"],
            "returns": len(cls),
        },
    )
    np.savetxt(
        folder / "review.csv",
        np.c_[r["arc"], r["xy"], r["width"], r["signal"], r["flags"], r["missing"]],
        fmt="%.5f",
        delimiter=",",
        header="s,east,north,width,right,centre,left,review,interpolated",
        comments="",
    )


def seam_plot(out, road, mesh, checks):
    if not checks:
        return
    cols = min(3, len(checks))
    rows = (len(checks) + cols - 1) // cols
    fig, axes = chart(
        "Where survey tiles meet",
        "Dots show ground returns within 30 cm of the centre, adjusted for crossfall. The dark line follows the fitted surface.",
        rows,
        cols,
        3 + 3 * rows,
    )
    axes = np.atleast_1d(axes).ravel()
    for extra in axes[len(checks) :]:
        extra.set_visible(False)
    s = mesh["station"]
    z = np.interp(s, road["arc"], road["z"])
    for ax, edge in zip(np.atleast_1d(axes), checks):
        at = edge["station_m"]
        level = np.interp(at, s, z)
        d = road["distance"]
        near = (abs(d - at) < 2.5) & (abs(road["offset"]) < 0.3)
        offset = road["offset"][near]
        corrected = (
            road["ground"][near, 2]
            - np.interp(d[near], road["arc"], road["bank"]) * offset
            - np.interp(d[near], s, mesh["crown"]) * offset**2
        )
        for side, color, title in ((-1, GREEN, "Approach"), (1, RED, "Exit")):
            select = (d[near] - at) * side >= 0
            ax.scatter(
                (d[near] - at)[select],
                (corrected[select] - level) * 100,
                s=20,
                color=color,
                alpha=0.65,
                label=title,
            )
        select = abs(s - at) < 2.8
        ax.plot(s[select] - at, (z[select] - level) * 100, color=INK, lw=2.4)
        ax.axvline(0, color=INK, ls=":", lw=1)
        ax.set(
            xlim=(-2.5, 2.5),
            title=f"Tile boundary at {at:.2f} m",
            xlabel="Distance from crossing  /  m",
            ylabel="Relative height  /  cm",
        )
        ax.legend(frameon=False)
    save(fig, out / "seams.png")


def produce(folder, photos, line, index, r, m, error, metrics, collection, dest):
    out = folder / "demo"
    out.mkdir(exist_ok=True)
    plots(out, r, m, error)
    seam_plot(out, r, m, metrics["sheet_crossings"])
    coverage(out, line, index, r)
    plan(out, photos, m)
    preview(out, folder, r, m, metrics)
    shutil.copy2(folder / "scenery.geojson", out / "scenery.geojson")
    stages = json.loads((dest / "stage.json").read_bytes())
    write_json(out / "timing.json", stages["timing"])
    counts = Counter(f["properties"]["category"] for f in collection["features"])
    write_json(out / "summary.json", {"objects": dict(counts), "metrics": metrics})
