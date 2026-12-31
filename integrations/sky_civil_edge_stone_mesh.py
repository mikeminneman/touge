"""A coursed random rubble skin for the two measured southern steps."""

import itertools
from io import BytesIO

import numpy as np
import shapely as sh
from PIL import Image

from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone_fit as fit
from touge.acr import _require

TEXTURE = "a142c3bdfca0d628aa89bc6a533e8e015ee7dfd8b27ec716dc3e5644aeffaf16.dds"


def palette(index):
    """Select quiet regions of the existing authored stone. Never copy a photo."""
    part = index["textures"]["30"]
    _require(part["file"] == TEXTURE, "Unregistered stone")
    with Image.open(BytesIO(src.v9.packet(part))) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=float)
    lum = rgb.mean(2)
    centres = []
    for i in range(12, 245, 5):
        for j in range(12, 245, 5):
            tile = lum[i - 9 : i + 9, j - 9 : j + 9]
            if tile.min() > 40 and tile.std() < 8:
                centres.append((tile.mean(), j / 256, i / 256))
    _require(len(centres) > 30, "Missing palette")
    patches = np.array(sorted(centres))[:, 1:]
    j, i = np.unravel_index(np.argmin(lum), lum.shape)
    return np.array([i + 0.5, j + 0.5]) / 256, patches


def mosaic(length, height, seed):
    rng = np.random.default_rng(seed)
    n = round(height / 0.29)
    spacing = height / n
    points = []
    for j in range(n):
        x = -0.16 + (j % 2) * 0.23
        while x < length + 0.12:
            y = (j + 0.5 + rng.uniform(-0.21, 0.21)) * spacing
            points.append((x, y))
            x += rng.uniform(0.31, 0.53)
    polygons = sh.voronoi_polygons(sh.MultiPoint(points))
    box = sh.box(0.009, 0.008, length - 0.009, height - 0.009)
    tiles = []
    for part in polygons.geoms:
        tile = part.intersection(box).buffer(-0.006, join_style="mitre").simplify(0.012)
        if not tile.is_empty and tile.area > 0.011:
            tiles.append(sh.orient_polygons(tile))
    return sorted(tiles, key=lambda tile: tile.bounds)


def unroll(profile, uv, depth, height):
    s, _, _, nx, ny, _, _, _ = profile.T
    face, _, base, _ = fit.physical(profile)
    a, b = uv.T

    def interp(y):
        return np.interp(a, s, y)

    x = interp(face[:, 0]) - depth * interp(nx)
    y = interp(face[:, 1]) - depth * interp(ny)
    z = interp(base[:, 2]) + (b / height) * interp(face[:, 2] - base[:, 2])
    return np.stack([x, y, z], axis=1)


def generate(profile, colors, seed):
    dark, patches = colors
    front, rear, base, foot = fit.physical(profile)
    span = profile[-1, 0]
    height = np.median(front[:, 2] - base[:, 2])
    tri = []
    tex = []
    rng = np.random.default_rng(seed)

    def add(xyz, uv):
        tri.append(xyz)
        tex.append(np.broadcast_to(uv, (3, 2)))

    def quad(row, uv):
        for ids in ([0, 1, 2], [0, 2, 3]):
            add(row[ids], uv)

    # Front, top, back, buried bottom. The same corners close both returns.
    tube = np.stack([base, front, rear, foot], axis=1)
    for j, (start, end) in enumerate(itertools.pairwise(tube)):
        for i in range(4):
            k = (i + 1) % 4
            uv = dark if i == 0 else patches[len(patches) // 4]
            quad(np.array([start[i], end[i], end[k], start[k]]), uv)
    quad(tube[0], patches[len(patches) // 3])
    quad(tube[-1, ::-1], patches[len(patches) // 3])
    skin_start = len(tri)
    tiles = mosaic(span, height, seed)
    for tile in tiles:
        hull = np.asarray(tile.exterior.coords)[:-1]
        c = np.array(tile.centroid.coords[0])
        # A slight bevel and irregular centre keep grazing-angle light broken.
        inner = hull + (c - hull) * rng.uniform(0.065, 0.145)
        z = rng.uniform(0.010, 0.018)
        back = unroll(profile, hull, -0.009, height)
        rim = unroll(profile, inner, z, height)
        centre = unroll(profile, c[None], z + rng.uniform(0.002, 0.008), height)[0]
        patch = patches[rng.integers(len(patches))]
        ratio = min(0.14, 0.031 / abs(hull - c).max())
        uv = patch + (inner - c) * [ratio, -ratio]
        shadow = patch + (hull - c) * [ratio, -ratio]
        for a in range(len(rim)):
            b = (a + 1) % len(rim)
            add([centre, rim[a], rim[b]], [patch, uv[a], uv[b]])
            add([rim[a], back[a], back[b]], [uv[a], shadow[a], shadow[b]])
            add([rim[a], back[b], rim[b]], [uv[a], shadow[b], uv[b]])
        for i in range(1, len(back) - 1):
            add([back[0], back[i + 1], back[i]], [shadow[0], shadow[i + 1], shadow[i]])
    xyz = np.array(tri, dtype="f4")
    v = np.empty(xyz.shape[:2], src.gv.VERTEX)
    v["xyz"] = xyz
    v["uv"] = np.array(tex)
    v["slot"] = 30
    v["bgra"] = 255
    edges = (xyz[:, 1:] - xyz[:, :1]).astype(float)
    normals = np.cross(edges[:, 0], edges[:, 1])
    area = np.linalg.norm(normals, axis=1)
    _require(np.min(area) > 1.0e-8, "Degenerate stone")
    v["normal"] = np.rint((127 * normals / area[:, None])[:, None, :]).astype("i1")
    return v.reshape(-1), {
        "stones": len(tiles),
        "core_faces": skin_start,
        "faces": len(v),
        "min_area_m2": float(area.min() / 2),
    }


def sealed(vertices):
    tri = vertices["xyz"].reshape(-1, 3, 3)
    _, inv = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
    edges = inv.reshape(-1, 3)
    edges = np.stack([edges, np.roll(edges, -1, axis=1)], axis=-1).reshape(-1, 2)
    ids, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    _require(
        (counts == 2).all()
        and len(ids) * 2 == len(edges)
        and len(np.unique(edges, axis=0)) == len(edges),
        "Open or reversed stone edge",
    )
