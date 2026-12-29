"""Distant, visual-only ground and inland water. Geometry uses E,N,U metres."""

import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import shapely as sh
from PIL import Image
from scipy.ndimage import map_coordinates, zoom
from scipy.spatial import Delaunay, cKDTree
from shapely.affinity import translate

from .survey import FWD, INV

CREDIT = "SRTM data courtesy of the U.S. Geological Survey, via Mapzen Terrain Tiles (https://registry.opendata.aws/terrain-tiles/)"
ZOOM = 12
BASE = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium"


def _check(ok, msg):
    if not ok:
        raise ValueError(msg)


def read_lake(path: Path, origin):
    feature = json.loads(path.read_bytes())
    fields = feature["properties"]
    lake = sh.geometry.shape(feature["geometry"])
    _check(
        lake.geom_type == "Polygon" and lake.is_valid and not lake.is_empty,
        "Invalid lake polygon",
    )
    _check(
        fields.get("water") == "lake"
        and fields.get("attribution")
        and fields.get("source")
        and fields.get("license"),
        "Lake needs source and attribution",
    )
    level = float(fields["elevation_m"])
    _check(np.isfinite(level), "Invalid lake level")
    projected = sh.transform(lake, FWD.transform, interleaved=False)
    return translate(projected, xoff=-origin[0], yoff=-origin[1]), level, fields


def tile_xy(absolute):
    """Mercator tile coordinates from JGD2011 Zone VIII survey metres."""
    lon, lat = INV.transform(*absolute.T, errcheck=True)
    _check(np.all(np.abs(lat) < 85), "Outside terrain coverage")
    return (
        np.c_[(lon + 180) / 360, (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2]
        * 2**ZOOM
    )


def _tile(cache, i, j, fetch):
    path = cache / f"{i}_{j}.png"
    if not path.exists():
        if not fetch:
            raise FileNotFoundError(
                f"Missing Mapzen terrarium/{ZOOM}/{i}/{j}.png in {cache}"
            )
        cache.mkdir(parents=True, exist_ok=True)
        with urlopen(f"{BASE}/{ZOOM}/{i}/{j}.png", timeout=25) as response:
            body = response.read()
        from io import BytesIO

        with Image.open(BytesIO(body)) as image:
            _check(
                image.size == (256, 256) and image.format == "PNG", "Bad Mapzen tile"
            )
            image.verify()
        path.write_bytes(body)
    with Image.open(path) as image:
        _check(image.size == (256, 256) and image.format == "PNG", "Bad Mapzen tile")
        red, green, blue = np.asarray(image.convert("RGB"), dtype=float).transpose(
            2, 0, 1
        )
    return red * 256 + green + blue / 256 - 32768, hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def regional_heights(cache, absolute, fetch=True):
    """Read the same zoom-12 Terrarium tile cache as site/relief.py."""
    px = tile_xy(absolute) * 256 - 0.5
    x0, y0 = np.floor(px.min(axis=0) / 256).astype(int)
    x1, y1 = np.floor(np.ceil(px.max(axis=0)) / 256).astype(int)
    _check(
        (x1 - x0 + 1) * (y1 - y0 + 1) <= 25, "Expected no more than 25 regional tiles"
    )
    grid = np.empty(((y1 - y0 + 1) * 256, (x1 - x0 + 1) * 256))
    tiles = {}
    for i in range(x0, x1 + 1):
        for j in range(y0, y1 + 1):
            data, digest = _tile(cache, i, j, fetch)
            tiles[f"{ZOOM}/{i}/{j}"] = digest
            x, y = (i - x0) * 256, (j - y0) * 256
            grid[y : y + 256, x : x + 256] = data
    z = map_coordinates(
        grid, (px - [x0 * 256, y0 * 256]).T[::-1], order=1, mode="constant", cval=np.nan
    )
    _check(np.isfinite(z).all() and np.all(z > -30000), "Missing terrain heights")
    return z, tiles


def _samples(center, shell, lake, extent):
    """One lattice at each detail level. No duplicated tile meshes."""
    samples = []
    inner = 0
    for radius, step in [(512, 8), (1024, 16), (4096, 32), (extent, 96)]:
        x, y = np.mgrid[-radius : radius + 1 : step, -radius : radius + 1 : step]
        keep = np.maximum(np.abs(x), np.abs(y)) > inner
        samples.append(np.c_[x[keep], y[keep]] + center)
        inner = radius
    rim = sh.segmentize(shell.buffer(-6), 4)
    _check(rim.geom_type == "Polygon" and not rim.is_empty, "Unsuitable survey rim")
    samples.append(sh.get_coordinates(rim.exterior)[:-1])
    xy = np.vstack(samples)
    sh.prepare(shell)
    xy = xy[~sh.contains_xy(shell, *xy.T)]
    tree = cKDTree(sh.get_coordinates(shell.exterior))
    xy = xy[tree.query(xy)[0] > 4]
    xy = np.vstack([xy, sh.get_coordinates(rim.exterior)[:-1]])
    if lake is not None:
        for gap in (-8, 0, 8):
            band = lake.buffer(gap).simplify(2.5)
            samples = sh.get_coordinates(sh.segmentize(band, 12))
            if len(samples):
                xy = np.vstack([xy, samples])
    return np.unique(xy.astype("<f4"), axis=0).astype(float)


def _waterbed(z, xy, lake, level):
    """Carve a shallow visual basin below mapped water, fading to the DEM on land."""
    shore = sh.get_coordinates(sh.segmentize(lake, 2))
    d = cKDTree(shore).query(xy, distance_upper_bound=95)[0]
    sh.prepare(lake)
    inside = sh.contains_xy(lake, *xy.T)
    z[inside] = level - np.clip(d[inside] * 0.35, 0.1, 4)
    near = (~inside) & np.isfinite(d)
    a = np.clip(d[near] / 90, 0, 1)
    slope = level + np.minimum(3, d[near] * 0.3)
    z[near] = np.maximum(level + 0.15, slope + (z[near] - slope) * a)


def water_slabs(lake, height=24):
    """Horizontal strips cover the lake, their straight ends hidden in the banks."""
    west, south, east, north = lake.bounds
    result = []
    for bottom in np.arange(np.floor(south / height) * height, north, height):
        crop = lake.intersection(sh.box(west - 1, bottom, east + 1, bottom + height))
        pieces = sorted(
            (part.bounds[0], part.bounds[2])
            for part in sh.get_parts(crop)
            if part.area > 0
        )
        for left, right in pieces:
            if result and result[-1][2] == bottom and result[-1][1] >= left - 1:
                result[-1][1] = max(result[-1][1], right + 0.5)
            else:
                result.append([left - 0.5, right + 0.5, float(bottom), height])
    return result


def _join(xy, z, rim):
    """Blend only the coarser regional DEM. Preserve every original rim coordinate."""
    n = len(rim)
    residual = rim[:, 2] - z[:n]
    d, idx = cKDTree(rim[:, :2]).query(xy, k=4)
    w = 1 / np.maximum(d, 0.05) ** 2
    correction = (residual[idx] * w).sum(axis=1) / w.sum(axis=1)
    fade = np.clip(1 - d[:, 0] / 120, 0, 1)
    z += correction * fade**2 * (3 - 2 * fade)
    z[:n] = rim[:, 2]
    return np.percentile(residual, [5, 50, 95]).round(3).tolist()


def _skirts(vertices, faces, center, extent):
    """Hang the distant outer border downward. Order faces for inside views."""
    outer = np.where(np.max(np.abs(vertices[:, :2] - center), axis=1) == extent)[0]
    rel = vertices[outer, :2] - center
    top = outer[np.argsort(np.arctan2(rel[:, 1], rel[:, 0]))]
    low = np.arange(len(top)) + len(vertices)
    skirt = vertices[top].copy()
    skirt[:, 2] -= 500
    t, l = np.roll(top, -1), np.roll(low, -1)
    return np.vstack([vertices, skirt]), np.vstack(
        [faces, np.c_[top, low, t], np.c_[t, low, l]]
    )


def build(
    rim, origin, heights, lake=None, level=None, extent=12288, *, survey_band=None
):
    """Visual ring inset 6 m below the edge for the builder's cover/settle pass."""
    rim = np.asarray(rim, dtype="<f4").astype(float)
    shell = sh.Polygon(rim[:, :2])
    _check(
        np.isfinite(rim).all() and shell.is_valid and shell.area > 0,
        "Bad survey boundary",
    )
    _check(
        extent > 4096 and extent % 96 == 0,
        "Expected an extent over 4 km on the outer grid",
    )
    center = np.rint(np.asarray(shell.centroid.coords[0]))
    domain = sh.box(*(center - extent), *(center + extent))
    _check(domain.contains(shell.buffer(150)), "Survey outside vista")
    if lake is not None:
        _check(
            domain.contains(lake.buffer(100)) and shell.distance(lake) > 250,
            "Lake outside distant terrain or too near surveyed ground",
        )
    xy = np.vstack([rim[:, :2], _samples(center, shell, lake, extent)])
    detail = {}
    if survey_band is not None:
        from .foothills import lattice

        extra = lattice(rim, shell, center, xy)
        _check(domain.contains(shell.buffer(194)), "No room for survey transition")
        xy = np.vstack([xy, extra])
    z, tiles = heights(xy + origin)
    _check(
        z.shape == (len(xy),) and np.isfinite(z).all(), "Unsupported regional sample"
    )
    mismatch = _join(xy, z, rim)
    if survey_band is not None:
        detail["foothills"] = {
            **survey_band.apply(xy, z, rim),
            "extra_vertices": len(extra),
        }
    if lake is not None:
        _waterbed(z, xy, lake, level)
    mesh = Delaunay(xy)
    f = mesh.simplices
    mid = xy[f].mean(axis=1)
    hole = shell.buffer(-4)
    f = f[~sh.contains_xy(hole, *mid.T)]
    _check(0 < len(f) < 590_000, "Outside the vista triangle budget")
    vertices = np.c_[xy, z]
    validate_rim(vertices, f, rim)
    vertices, f = _skirts(vertices, f, center, extent)
    stats = {
        **detail,
        "source_tiles": tiles,
        "rim_vertices": len(rim),
        "span_m": 2 * extent,
        "survey_minus_dem_m_p05_p50_p95": mismatch,
        "triangles": len(f),
    }
    return vertices.astype("<f4"), f.astype("<u4"), stats


def validate_rim(vertices, faces, rim):
    """The regional mesh meets each LiDAR rim edge before visual cover sinking."""
    n = len(rim)
    _check(np.array_equal(vertices[:n], rim), "Shifted survey boundary")
    edges = faces[np.any(faces < n, axis=1)][:, [0, 1, 2, 0]]
    pair = np.stack([edges[:, :-1], edges[:, 1:]], axis=2).reshape(-1, 2)
    i, j = pair[np.all(pair < n, axis=1)].T
    keep = (i + 1) % n == j
    back = (j + 1) % n == i
    for side in [i[keep], j[back]]:
        _check(
            np.array_equal(np.sort(side), np.arange(n)), "Gap in survey-to-horizon seam"
        )


def colour_uv(xy, center, extent):
    """North at v=0, east at u=1. Spend more of a single atlas near the road."""
    delta = (xy - center) * [1, -1]
    return (0.5 + 0.495 * np.arcsinh(delta / 500) / np.arcsinh(extent / 500)).astype(
        "<f4"
    )


def atlas_offset(t, extent):
    """Inverse axis projection for texel centres and half-precision checks."""
    return 500 * np.sinh((t - 0.5) / 0.495 * np.arcsinh(extent / 500))


def _offsets(size, extent):
    """Inverse map evaluated at texel centres, with half a percent edge padding."""
    t = (np.arange(size) + 0.5) / size
    return atlas_offset(np.clip(t, 0.005, 0.995), extent)


def _ground_fields(vertices, faces, rim, center, extent, size):
    """Estimate slope and transition distance on the actual visual surface."""
    from matplotlib import tri

    a = _offsets(size, extent)
    x, y = np.meshgrid(center[0] + a, center[1] - a)
    p = vertices[faces, :2].astype(float)
    ab, ac = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    up = ab[:, 0] * ac[:, 1] > ab[:, 1] * ac[:, 0]
    tin = tri.Triangulation(*vertices[:, :2].T, triangles=faces[up])
    z = tri.LinearTriInterpolator(tin, vertices[:, 2])(x, y)
    pitch = np.maximum(0.01, np.gradient(a))
    dy, dx = np.gradient(z)
    grade = np.hypot(dx / pitch, dy / pitch[:, None]).filled(0)
    d = cKDTree(rim[:, :2]).query(np.stack([x, y], axis=-1), distance_upper_bound=140)[
        0
    ]
    return grade.astype("f4"), np.minimum(d, 140).astype("f4")


def colour_layer(
    vertices,
    faces,
    rim,
    lake,
    size=2048,
    *,
    sampler=None,
    origin=None,
    narrow_edge=False,
):
    """Registered diffuse colour, with an original forest/grass fallback."""
    center = (vertices[:, :2].min(axis=0) + vertices[:, :2].max(axis=0)) / 2
    extent = float(np.ptp(vertices[:, 0])) / 2
    uv = colour_uv(vertices[:, :2], center, extent)
    _check(np.all((uv > 0) & (uv < 1)), "Vista UV outside atlas")
    grade, distance = _ground_fields(vertices, faces, rim, center, extent, size // 4)
    rng = np.random.default_rng(6676)

    def enlarge(a):
        return zoom(a, size / len(a), order=1, mode="nearest", grid_mode=True)

    def field(n):
        return enlarge(rng.standard_normal((n, n), dtype=np.float32))

    def transition(a):
        t = np.clip(a, 0, 1)
        return t * t * (3 - 2 * t)

    # Vary the canopy at several scales. Cover away from the survey is an
    # artistic estimate, never used as evidence of individual tree positions.
    slope = enlarge(grade)
    edge = transition(enlarge(distance) / 110)
    stands = field(44) + 0.55 * field(132)
    crown = 0.65 * field(size // 2) + 0.45 * field(size)
    forest = edge * transition(0.78 + 0.48 * stands + 0.4 * slope + 0.1 * crown)
    rock = transition((slope - 0.71 + 0.09 * field(220)) / 0.36)
    detail = 7 * field(18) + 7 * field(315) + 11 * crown
    rgb = np.empty((size, size, 3), dtype="u1")
    for i, (grass, trees, stone) in enumerate(
        [(115, 50, 92), (119, 78, 86), (67, 53, 79)]
    ):
        vegetation = grass + (trees - grass) * forest
        albedo = vegetation + (stone - vegetation) * rock + detail
        rgb[:, :, i] = np.clip(albedo, 12, 180)
    axis = _offsets(size, extent)
    if sampler is not None:
        border = transition(enlarge(distance) / 60)
        if narrow_edge:
            # On long routes a quarter-resolution texel can span the entire
            # transition and paint an unobserved grass strip along a crest.
            # Keep a muted verge, with the registered scene dominant by 24 m.
            tree = cKDTree(rim[:, :2])
        for row in range(0, size, 64):
            rows = slice(row, row + 64)
            x, y = np.meshgrid(center[0] + axis, center[1] - axis[rows])
            batch = np.column_stack((x.ravel(), y.ravel())) + origin
            samples = np.asarray(sampler(batch))
            _check(
                samples.shape == (len(batch), 3) and samples.dtype == np.uint8,
                "Expected one RGB uint8 triplet per projected sample",
            )
            photo = samples.reshape(rgb[rows].shape)
            w = border[rows, :, None]
            edge_rgb = rgb[rows]
            if narrow_edge:
                d = tree.query(batch - origin, distance_upper_bound=36)[0]
                w = transition(d.reshape(photo.shape[:2]) / 36)[:, :, None]
                edge_rgb = edge_rgb * [0.78, 0.76, 0.90]
            rgb[rows] = np.rint(edge_rgb * (1 - w) + photo * w)
    if lake is not None:
        sh.prepare(lake)
        water = sh.contains_xy(lake, center[0] + axis, center[1] - axis[:, None])
        rgb[water] = [42, 78, 90]  # submerged basin under the separate water surface
    return uv, rgb


def atlas_overview(rgb, extent, size=1024):
    """Reproject the packed atlas to an unwarped, north-up local map."""
    axis = ((np.arange(2 * size) + 0.5) / size - 1) * extent
    x, y = np.meshgrid(axis, -axis)
    uv = colour_uv(np.stack([x, y], axis=-1), np.zeros(2), extent)
    lookup = (uv * len(rgb) - 0.5).transpose(2, 0, 1)[::-1]
    out = np.stack(
        [
            map_coordinates(band, lookup, order=1, mode="nearest")
            for band in rgb.transpose(2, 0, 1)
        ],
        axis=-1,
    )
    return Image.fromarray(out).resize((size, size), Image.Resampling.LANCZOS)
