"""Private CPU swatches for the optional Skyline preview road material.

All coordinates in local ENU metres. Colour is display-referred, consistent
with growth-shaders.mjs. Nothing here reads the game or writes the viewer.
"""

import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from scripts import growth_view as preview
from touge.acr import _require
from touge.project import sha

HOME = Path(".work/skyline/lab/asphalt")
SHADER = Path("site/sky-asphalt.mjs")
ROAD, POSTS, WHITE, FLANK, WARNING, EDGE = 2, 3, 6, 9, 10, 11
SLOTS = {
    ROAD: ("road", "MI_SaverneAsphalt2", 586734),
    POSTS: ("posts", "MI_posts", 5020),
    WHITE: ("terrain:lining_paint", "MI_lining_paint", 238910),
    FLANK: ("terrain:lining_touge_flank", "MI_touge_flank", 7188),
    WARNING: ("terrain:lining_touge_vermilion", "MI_touge_vermilion", 1388),
    EDGE: (
        "road:edge_tarmac_alsace_dark",
        "MI_SaverneAsphalt2SideFirstChildInner",
        236670,
    ),
}
F = np.float32
LUMA = np.array([0.21, 0.72, 0.07], dtype=F)
GREY = np.array([0.266, 0.267, 0.270], dtype=F)
PIGMENT = np.array([0.755, 0.750, 0.731], dtype=F)
OLD_WHITE = np.array([0.946, 0.934, 0.849], dtype=F)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def corner(x, y):
    """Match the shared art-pass noise lattice, including negative positions."""
    u = np.multiply(x, np.uint32(1664525), dtype=np.uint32)
    v = np.multiply(y, np.uint32(22695477), dtype=np.uint32)
    v = u ^ v
    for bits, scale in ((16, 2246822519), (13, 3266489917)):
        v = np.multiply(v ^ (v >> np.uint32(bits)), np.uint32(scale), dtype=np.uint32)
    return ((v ^ (v >> np.uint32(16))) >> np.uint32(8)).astype(F) * F(1.0 / 16777216.0)


def noise(pos):
    p = np.asarray(pos, dtype=F)
    i = np.floor(p)
    u = p - i
    t = u * u * (3.0 - 2.0 * u)
    x, y = np.moveaxis(i.astype("i4").astype("u4"), -1, 0)
    s, r = np.moveaxis(t, -1, 0)
    a = corner(x, y) * (1.0 - s) + corner(x + 1, y) * s
    b = corner(x, y + 1) * (1.0 - s) + corner(x + 1, y + 1) * s
    return a * (1.0 - r) + b * r


def band(width, scale):
    return 1.0 - smooth(0.18, 0.68, width * scale)


def grain(point, width):
    """Nearest two displaced centres. Taper to the same binder between them."""
    cell = np.floor(point)
    local = point - cell
    first = np.full(point.shape[:-1], 0.97, dtype=F)
    second = first.copy()
    tint = np.full_like(first, 0.50)
    for j in range(-1, 2):
        for i in range(-1, 2):
            step = np.array([i, j], dtype=F)
            x, y = np.moveaxis((cell + step).astype("i4").astype("u4"), -1, 0)
            seed = corner(x, y)
            value = seed[..., None] * np.array([157.0, 379.0], dtype=F)
            shift = value - np.floor(value)
            dx, dy = np.moveaxis(local - step - (0.105 + 0.79 * shift), -1, 0)
            d = dx * dx + dy * dy
            tint = np.where(d < first, seed + 0.087 * dx - 0.068 * dy, tint)
            second = np.where(d < first, first, np.minimum(second, d))
            first = np.minimum(d, first)
    border = np.minimum(second - first, 0.55 + 0.17 * tint - first)
    core = smooth(0.018, 0.19 + 0.58 * width, border)
    return -0.185 + core * (1.18 * (tint - 0.5) + 0.126 + 0.185)


def detail(pos, face, width, dist, *, nz=1.0, u=0.0, rgb=None):
    """Same equations as the fragment function, sampled at the given long pixel axis."""
    p = np.asarray(pos, dtype=F)
    if rgb is None:
        rgb = OLD_WHITE if face == WHITE else GREY
    base = np.broadcast_to(np.asarray(rgb, dtype=F), (*p.shape[:-1], 3))
    if face not in (WHITE, ROAD, EDGE):
        return base
    fp = np.asarray(width, dtype=F) / np.maximum(0.50, np.abs(np.asarray(nz, dtype=F)))
    q = np.stack(
        (0.8 * p[..., 0] - 0.6 * p[..., 1], 0.6 * p[..., 0] + 0.8 * p[..., 1]), axis=-1
    )
    sector = (noise(q * 0.091) - 0.5) * band(fp, 0.091)
    fade = (noise(p * 0.77) - 0.5) * band(fp, 0.77)
    course = (noise(q * 3.63) - 0.5) * band(fp, 3.63)
    grit = (noise(p * 17.0) - 0.5) * band(fp, 17.0)
    stone = (
        grain(q * 102.0, fp * 102.0) * band(fp, 102.0) if np.min(fp) < 0.0067 else 0.0
    )
    sand = (noise(p * 191.0) - 0.5) * band(fp, 191.0) if np.min(fp) < 0.0036 else 0.0
    attenuation = 1.0 - smooth(75.0, 185.0, np.asarray(dist, dtype=F))
    if face == WHITE:
        worn = smooth(0.08, 0.42, 0.63 * fade + 0.31 * course + 0.38 * grit)
        fleck = 0.040 * course + 0.053 * grit + 0.047 * stone + 0.075 * sand
        level = 0.014 - 0.099 * worn + 0.033 * sector + fleck
        preserve = (base[..., 0] - base[..., 2] > 0.18) | (base[..., :2].min(-1) < 0.55)
        white = PIGMENT + (np.clip(level, -0.155, 0.085) * attenuation)[..., None]
        return np.where(preserve[..., None], base, white)
    binder = 0.040 * sector + 0.046 * fade + 0.045 * course + 0.061 * grit
    mineral = 0.092 * stone + 0.145 * sand
    tone = (binder + mineral)[..., None] + np.array([0.007, 0.001, -0.006], dtype=F) * (
        course - fade
    )[..., None]
    if face == EDGE:
        edge = smooth(0.023, 0.218, np.asarray(u, dtype=F)) * (
            1.0 - smooth(0.12, 0.64, fp)
        )
        fines = 0.54 + 0.55 * fade + 0.28 * course
        tone += edge[..., None] * (
            np.array([-0.017, -0.018, -0.021], dtype=F)
            + np.array([0.019, 0.013, 0.006], dtype=F) * fines[..., None]
            + (0.026 * grit + 0.39 * mineral)[..., None]
        )
    return GREY + np.clip(tone, -0.130, 0.193) * attenuation[..., None]


def film(rgb, pos, face, width, dist, *, mode, facing, beam=1.0):
    """Flat normal, after illumination, before fog and screen reflections.

    Reproduce the existing rainSurface() response on a level sample. Unit
    incidence is top-down. Zero is grazing. Deliberately no extra film in
    the asphalt proposal itself.
    """
    if face not in (WHITE, ROAD, EDGE) or mode not in (1, 3):
        return rgb
    white = face == WHITE
    p = np.asarray(pos, dtype=F)
    damp = 0.91 if mode == 3 else 0.59
    air = np.array(
        [0.634, 0.682, 0.724] if mode == 3 else [0.739, 0.793, 0.844], dtype=F
    )
    fine = 1.0 - smooth(0.023, 0.104, width)
    mid = 1.0 - smooth(0.105, 0.51, width)
    pools = noise(p * 0.47) * 0.48 + noise(p * 0.183) * 0.31 + 0.21 * noise(p * 1.4)
    aggregate = (
        0.56 * (noise(p * 6.7) - 0.5) * mid + 0.44 * (noise(p * 37.8) - 0.5) * fine
    )
    wet = smooth(0.11, 0.986, damp * 0.45 + pools * 0.67 + 0.35 * aggregate)
    fresnel = 0.023 + 0.977 * (1.0 - facing) ** 5
    exposure = 0.39 + 0.61 * beam
    reflection = (
        (0.069 + 0.61 * fresnel)
        * wet
        * (0.80 + 0.20 * mid * noise(p * 1.83))
        * (0.41 if white else 1.0)
    )
    factor = np.asarray(1.0 - damp * (0.098 if white else 0.355 + 0.104 * wet))[
        ..., None
    ]
    diffuse = rgb * factor
    sky = air * (0.28 + 0.60 * exposure + 0.11 * aggregate)[..., None]
    return rgb + (diffuse + (sky - diffuse) * reflection[..., None] - rgb) * (
        1.0 - smooth(180.0, 510.0, dist)
    )


def binding(visual):
    for index, (label, material, _) in SLOTS.items():
        _require(
            (visual["sections"][index], visual["materials"][index])
            == (label, material),
            f"Road section {index} changed",
        )


def measures(values):
    y = values @ LUMA
    return {
        "mean_rgb8": np.round(values.astype(float).mean(axis=0) * 255.0, 3).tolist(),
        "luma_sd8": round(float(y.std()) * 255.0, 4),
        "luma_percentiles8": np.round(
            np.percentile(y, [1, 10, 50, 90, 99]) * 255.0, 3
        ).tolist(),
    }


def inspect():
    """Check all source triangles and actual edge coordinates before choosing any tint."""
    _, _, _, visual, _ = preview.control._control(preview.control.RELEASE)
    binding(visual)
    path = preview.DETAILED / "visuals.bin"
    _require(sha(path) == preview.MESH, "Unexpected Detailed preview")
    report = {"mesh": preview.MESH, "shader": sha(SHADER), "sections": {}}
    at = 21
    raw = np.memmap(path, dtype="u1", mode="r")
    with memoryview(raw) as source:
        for idx in range(EDGE + 1):
            points, faces, at = preview.section(source, idx, at)
            if idx not in SLOTS:
                continue
            label, material, count = SLOTS[idx]
            _require(len(faces) == count, "Changed triangle count")
            row = {
                "name": label,
                "material": material,
                "vertices": len(points),
                "triangles": count,
            }
            report["sections"][str(idx)] = row
            if idx == ROAD:
                tree = cKDTree(points["xyz"])
            if idx == EDGE:
                u = points["uv"][:, 0]
                distance = tree.query(points["xyz"])[0]
                groups = [u < 0.001, (u >= 0.10) & (u < 0.15), (u >= 0.20) & (u < 0.24)]
                trend = [float(np.median(distance[k])) for k in groups]
                _require(
                    trend[0] < 0.001
                    and 0.18 < trend[1] < 0.32
                    and 0.39 < trend[2] < 0.51,
                    "Unverified edge fade direction",
                )
                row["median_nearest_road_vertex_m"] = trend
            if idx not in (ROAD, EDGE, WHITE):
                continue
            pts = points["xyz"][faces, :2].mean(1)
            uv = points["uv"][faces, 0].mean(1)
            nz = points["normal"][faces, 2].mean(1) / 127.0
            row["centroid_rgb_by_pixel_width_m"] = {}
            for w in (0.001, 0.008, 0.032, 0.20):
                values = detail(pts, idx, w, 5.0, nz=nz, u=uv)
                _require(np.all((values >= 0) & (values <= 1)), "Out-of-range material")
                row["centroid_rgb_by_pixel_width_m"][str(w)] = measures(values)
    return report


def response():
    """A distributed set of local points. Use no scene pixels or assets."""
    rng = np.random.default_rng(202406)
    points = rng.uniform((-400, -10400), (5560, 150), (65536, 2)).astype(F)
    result = {}
    for width in (0.001, 0.005, 0.018, 0.04, 0.18, 0.5, 1.0):
        samples = {}
        road = detail(points, ROAD, width, 5.0)
        edge = detail(points, EDGE, width, 5.0, u=0.22)
        line = detail(points, WHITE, width, 5.0)
        adjacent = points.copy()
        adjacent[:, 0] += width
        dx = detail(adjacent, ROAD, width, 5.0) - road
        samples["adjacent_mean8"] = round(float(np.abs(dx @ LUMA).mean()) * 255.0, 3)
        samples["edge_mean8"] = round(float(((edge - road) @ LUMA).mean()) * 255.0, 3)
        samples["dry_road"] = measures(road)
        samples["dry_white"] = measures(line)
        if width == 0.018:
            for angle in (0.04, 0.35, 1.0):
                for weather in (1, 3):
                    a, b = (
                        film(x, points, k, width, 5.0, mode=weather, facing=angle)
                        for x, k in [(road, ROAD), (line, WHITE)]
                    )
                    samples[f"film_{weather}_{angle}"] = {
                        "road": measures(a),
                        "white": measures(b),
                        "minimum_difference8": float(((b - a) @ LUMA).min()) * 255.0,
                    }
        result[str(width)] = samples
    return result


def main():
    report = inspect()
    report["distributed"] = response()
    HOME.mkdir(parents=True, exist_ok=True)
    path = HOME / "material.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print("Road material", report["shader"], "proof", sha(path))
    for key, c in report["distributed"].items():
        print(key, c["dry_road"], c["dry_white"], c["adjacent_mean8"], c["edge_mean8"])


if __name__ == "__main__":
    main()
