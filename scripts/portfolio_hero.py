"""Render the Ashinoko Skyline switchbacks as a relief illustration.

Run from this checkout with uv run --frozen python -m scripts.portfolio_hero.
Requires the existing Skyline road mesh, half-metre terrain cache and the
one-metre upper return fields described in docs/ROUTE_ART.md. No network,
game files, input photography, or graphics hardware are needed. Only the
two WEBP files and their credits are intended for publication.

Ground and canopy are derived from FY2019 VIRTUAL SHIZUOKA, Shizuoka
Prefecture via AIGID, CC BY 4.0. Alignment guide © OpenStreetMap
contributors under ODbL. See DATA_SOURCES.md and keep the credits visible.
"""

import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from scripts.art_hills import origin

CREDITS = """Ashinoko Skyline, around 8.54 km along the Touge road mesh
An oblique terrain illustration by Touge. Ground contours every 2 m, vertical scale 1.18×. The road colour, schematic markings, lighting and canopy relief are illustrative.

Processed from Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 airborne LiDAR via AIGID. The terrain was filtered, resampled, contoured and shaded by Touge.
出典：静岡県 VIRTUAL SHIZUOKA（静岡県3次元点群データ）を加工して作成
Virtual Shizuoka, 3D Point Cloud Data was accessed on 2026-12-28 from https://registry.opendata.aws/virtual_shizuoka/
CC BY 4.0 https://creativecommons.org/licenses/by/4.0/

Road guide © OpenStreetMap contributors https://www.openstreetmap.org/copyright
ODbL 1.0 https://opendatacommons.org/licenses/odbl/1-0/
Guide https://github.com/mikeminneman/touge/blob/main/routes/skylines.geojson
"""
GROUND = Path("data/processed/terrain-cache/halfmetre-v1")
CROWN = Path(".work/reviews/art-pass/skyline/hills/heights")
SHEETS = (
    "08MF8099",
    "08MF9009",
    "08MF9019",
    "08MF9100",
    "08MF9101",
    "08MF9110",
    "08MF9111",
    "08MF9120",
    "08MF9121",
    "08MF9130",
)


def clamp(v):
    return np.clip(v, 0, 1)


def smooth(x):
    t = clamp(x)
    return t * t * (3 - 2 * t)


def blend(left, right, t):
    if np.ndim(t) == 2:
        t = t[..., None]
    return np.asarray(left, dtype="f") * (1 - t) + np.asarray(right, dtype="f") * t


def terrain(focus):
    """Rasterize EPSG:6676 laser returns, east and north, survey heights in metres."""
    n = 2304
    origin_xy = np.floor(focus[:2]) - n / 4
    z = np.full((n, n), np.nan, "f")
    high = np.zeros((n, n), "f")
    for tile in SHEETS:
        matches = list(GROUND.glob(tile + "-*.npy"))
        if len(matches) != 1:
            raise ValueError(f"Expected one terrain cache entry for {tile}")
        file = matches[0]
        xy = origin(tile)
        i, j = np.int32(2 * (xy - origin_xy))
        if i >= n or j >= n or i <= -800 or j <= -600:
            continue
        pts = np.load(file, mmap_mode="r")
        x, y = np.floor((pts[:, :2] - origin_xy) * 2).astype("i").T
        ok = (x >= 0) & (x < n) & (y >= 0) & (y < n)
        z[y[ok], x[ok]] = pts[ok, 2] - focus[2]
        p = CROWN / (tile + ".npz")
        if not p.is_file():
            raise FileNotFoundError(p)
        with np.load(p) as upper:
            top = upper["tops"].T.astype("f")
            top = ndi.zoom(top, 2, order=1)
            rows = slice(max(j, 0), min(j + 600, n))
            cols = slice(max(i, 0), min(i + 800, n))
            high[rows, cols] = top[
                rows.start - j : rows.stop - j, cols.start - i : cols.stop - i
            ]
    void = ~np.isfinite(z)
    dist, loc = ndi.distance_transform_edt(void, return_indices=True)
    z = z[tuple(loc)]
    z = ndi.gaussian_filter(z, 1.32)
    high = ndi.gaussian_filter(high, 1.5)
    valid = 1 - smooth((dist.astype("f") - 9) / 22)
    return z, high, valid, origin_xy


def render(out):
    """Use a 410 m plan width, 42° above horizontal and 1.18× vertical scale."""
    yaw, elev, span, zoom = 17, 42, 410, 2000
    focus_x, focus_y, vscale = 0.706, 0.51, 1.18
    with np.load("data/processed/skyline/mesh.npz") as f:
        road = f["centerline"] + f["origin"]
        width = f["widths"]
        arc = f["station"]
    focus = road[np.searchsorted(arc, 8540)]
    if np.linalg.norm(focus - [44377.003, -87420.473, 957.091]) > 0.002:
        raise ValueError("The registered Skyline mesh has changed")
    ground, tops, support, base_xy = terrain(focus)
    u = math.radians(yaw)
    a = math.radians(elev)
    c, s = math.cos(u), math.sin(u)
    width_px = zoom
    height_px = round(zoom * 0.58)
    factor = zoom / span
    start = -span * 0.67
    rows = round(-start * 2 * factor)
    wx = ((np.arange(width_px, dtype="f") + 0.5) / width_px - focus_x) * span
    wy = (np.arange(rows, dtype="f") + 0.5) / factor + start

    def sample(field):
        xx, yy = (focus[:2] - base_xy) * 2 - 0.5
        result = np.empty((rows, width_px), dtype="f")
        for off in range(0, rows, 256):
            v = wy[off : off + 256, None]
            result[off : off + 256] = ndi.map_coordinates(
                field,
                (2 * (wx * s + v * c) + yy, 2 * (wx * c - v * s) + xx),
                order=1,
                mode="nearest",
            )
        return result

    h = sample(ground)
    high = sample(tops)
    valid = sample(support)
    # Exact alignment and width from the reconstructed road. Visual schematic paint.
    local = road - focus
    tx = (local[:, 0] * c + local[:, 1] * s) * factor + width_px * focus_x - 0.5
    ty = (-local[:, 0] * s + local[:, 1] * c - start) * factor - 0.5
    inside = (tx >= 0) & (ty >= 0) & (tx < width_px - 1) & (ty < rows - 1)
    X, Y = tx[inside], ty[inside]
    labels = np.full(h.shape, -1, "i")
    labels[np.rint(Y).astype("i"), np.rint(X).astype("i")] = np.flatnonzero(inside)
    nearest = ndi.distance_transform_edt(
        labels < 0, return_distances=False, return_indices=True
    )
    near = labels[tuple(nearest)]
    del nearest, labels
    ddx, ddy = np.gradient(tx), np.gradient(ty)
    q = np.hypot(ddx, ddy)
    ddx, ddy = (ddx / q).astype("f"), (ddy / q).astype("f")
    rx = np.arange(width_px, dtype="f") - tx.astype("f")[near]
    ry = np.arange(rows, dtype="f")[:, None] - ty.astype("f")[near]
    offset = (rx * ddy[near] - ry * ddx[near]) / factor
    dist = np.hypot(rx, ry) / factor
    signed = np.where(dist < 12, np.abs(offset), dist)
    station = arc.astype("f")[near] + (rx * ddx[near] + ry * ddy[near]) / factor
    edge = signed - (width.astype("f")[near] * 0.5)
    del rx, ry, offset, dist
    rng = np.random.default_rng(1337)

    def noise(cell):
        k = max(1, cell * factor)
        src = rng.standard_normal(
            (math.ceil(rows / k) + 4, math.ceil(width_px / k) + 4), dtype="f"
        )
        return ndi.map_coordinates(
            src,
            np.broadcast_arrays(
                np.arange(rows, dtype="f")[:, None] / k + 1,
                np.arange(width_px, dtype="f") / k + 1,
            ),
            order=1,
        )

    granular = noise(0.33)
    mid = noise(2.2)
    broad = noise(8)
    wood = smooth((high + mid * 0.65 - 0.8) * 0.28) * smooth((edge - 2.7) / 8.5)
    smooth_h = ndi.gaussian_filter(h, 2.6 * factor)
    canopy = wood * (0.165 * high + 0.23 * mid + 0.071 * granular + 0.22 * broad)
    z = h * vscale + canopy
    road_h = local.astype("f")[:, 2][near]
    z = z * (smooth((edge + 0.8) / 1.2)) + (road_h * vscale + 0.14) * (
        1 - smooth((edge + 0.8) / 1.2)
    )
    slope_y, slope_x = np.gradient(z, 1 / factor)
    direct = clamp(
        (-0.84 * slope_x + 0.33 * slope_y + 0.435)
        / np.sqrt(1 + slope_x**2 + slope_y**2)
    )
    macro_y, macro_x = np.gradient(smooth_h, 1 / factor)
    hill = clamp(
        (-0.88 * macro_x + 0.34 * macro_y + 0.37) / np.sqrt(1 + macro_x**2 + macro_y**2)
    )
    ao = clamp(0.65 + 0.26 * (z - smooth_h * vscale - 0.18 * high))
    shade = direct * 0.54 + hill * 0.35 + ao * 0.14 + 0.05 * mid + 0.018 * granular
    light = clamp(shade) ** 1.51
    base = blend([11, 28, 27], [153, 173, 130], light)
    base = blend(base, [209, 212, 174], smooth((light - 0.78) * 4.0) * 0.7)
    # Survey contours projected in world metres. Retain cutbanks.
    contour = abs((h + 1.0) % 2 - 1)
    index_contour = abs((h + 5.0) % 10 - 5)
    line = 1 - smooth(
        (contour - 0.018) / (0.014 + np.hypot(macro_y, macro_x) * 1.72 / factor)
    )
    grid = (
        np.minimum(abs((wx + 10) % 20 - 10), abs((wy[:, None] + 10) % 20 - 10)) * factor
    )
    base = blend(
        base,
        [237, 228, 191],
        line * (0.165 + 0.255 * (index_contour < 0.4)) * smooth((edge - 0.2) / 2),
    )
    base = blend(base, [208, 218, 179], (1 - smooth(grid / 0.71)) * 0.083)
    crosses = (
        np.maximum(abs((wx + 10) % 20 - 10), abs((wy[:, None] + 10) % 20 - 10)) * factor
    )
    base = blend(
        base, [229, 232, 183], (1 - smooth(grid / 0.87)) * smooth(6.2 - crosses) * 0.49
    )
    base = blend(base, [18, 31, 30], (1 - smooth((edge - 0.5) / 3)) * 0.84)
    rail = 1 - smooth((abs(edge - 0.68) * factor - 0.16) / 1.05)
    base = blend(
        base, [230, 225, 191], rail * (0.51 + 0.26 * smooth((station % 3 - 2.6) * 5))
    )
    mark = 1 - smooth((abs(edge + 0.32) * factor - 0.3) / 1.52)
    asphalt = blend(
        [243, 74, 37], [255, 117, 67], clamp(0.35 + direct * 0.45 + 0.043 * granular)
    )
    asphalt = blend(asphalt, [255, 230, 181], mark * 0.97)
    centre = (1 - smooth((signed * factor - 0.25) / 1.54)) * (station % 7 < 3)
    asphalt = blend(asphalt, [255, 243, 197], centre * 0.84)
    base = blend(base, asphalt, 1 - smooth(edge * factor + 0.5))
    # Inverse orthographic scan conversion. Front to back depth occlusion per eye ray.
    projected = height_px * (1 - focus_y) + factor * (
        wy[:, None] * math.sin(a) + z * math.cos(a)
    )
    env = np.maximum.accumulate(projected, axis=0)
    yi = height_px - np.arange(height_px, dtype="f") - 0.5
    pixel_rows = np.empty((height_px, width_px), dtype="f")
    for col in range(width_px):
        vis = np.flatnonzero(np.diff(env[:, col], prepend=-1e15) > 1e-6)
        pixel_rows[:, col] = np.interp(
            yi, projected[vis, col], vis, left=0, right=rows - 1
        )
    coords = np.broadcast_arrays(pixel_rows, np.arange(width_px)[None, :])

    def screen(f):
        return ndi.map_coordinates(f, coords, order=1)

    rgb = np.stack([screen(base[:, :, i]) for i in range(3)], axis=2)
    col = np.arange(width_px, dtype="f")[None, :] / width_px
    row = np.arange(height_px, dtype="f")[:, None] / height_px
    weight = screen(valid) * smooth((col - 0.215) / 0.38)
    weight *= (
        0.99 - 0.21 * smooth((0.29 - row) / 0.33) - 0.080 * smooth((row - 0.85) / 0.15)
    )
    weight *= smooth(pixel_rows / (rows * 0.05)) * smooth(
        (rows - pixel_rows) / (rows * 0.08)
    )
    ink = blend([7, 18, 18], [13, 27, 25], clamp(0.38 + 0.35 * col - 0.22 * row))
    final = blend(ink, rgb, weight)
    final += rng.standard_normal((height_px, width_px, 1), dtype="f") * (
        1 + weight[..., None] * 1.0
    )
    img = Image.fromarray(np.clip(final, 0, 255).astype("u1"))
    out.mkdir(parents=True, exist_ok=False)
    img.save(out / "hero.webp", quality=88, method=4)
    img.resize((700, 406), Image.Resampling.LANCZOS).save(
        out / "hero-thumb.webp", quality=88, method=4
    )
    (out / "credits.txt").write_text(CREDITS, encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(".work/skyline/portfolio-hero"),
        help="Choose a new directory for the render and credits.",
    )
    render(parser.parse_args().output)
