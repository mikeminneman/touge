"""Local Lake Ashi experiment. Remap part of the vista without changing a triangle.

Run with uv run --frozen python -m integrations.lakeside_study. No stage writes.
EPSG:6676, east/north in metres. Height is canopy height over local LP ground,
never a correction to the stitched background surface or its vertical datum.
"""

import json
import zipfile
from pathlib import Path

import laspy
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from integrations.valley_trial import _encoder
from touge.project import sha
from touge.scenery import canopy_grid

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "site/generated/projects/skyline"
HISTORY = WEB / "history/b43"
SHEET = ROOT / "data/raw/2019/LP/Ground/08/MF/91/08MF9184.zip"
SOURCE = "5a22caad872abf77aff96528e26ce9ae206f8ed8e3609c23c008f589e92f4ae3"
ARCHIVE = "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"
RIDE = "2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51"
SOUTH = "bd3179e5457a02a2087a8e95703966c415d0eb043fcc6fb9ba2e65e1874888c4"
LOW, HIGH = np.array([45660, -89860]), np.array([45940, -89480])
# A 32 by 24 texel rectangle on the variable-scale 2048 square horizon atlas.
OFFSET, SPAN = np.array([1642, 1787]), np.array([32, 24])
SIZES = (256, 512, 1024)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def checked(path, stamp):
    require(sha(path) == stamp, f"Wrong control for {path.name}")
    return path


def survey():
    parts = []
    for file, pin in ((SHEET, SOURCE), (SHEET.with_name("08MF9194.zip"), SOUTH)):
        with (
            zipfile.ZipFile(checked(file, pin)) as z,
            z.open(file.stem + ".las") as raw,
            laspy.open(raw) as reader,
        ):
            lo, hi = (
                np.array([LOW, HIGH]) - reader.header.offsets[:2]
            ) / reader.header.scales[:2]
            for points in reader.chunk_iterator(400000):
                use = (
                    (points.X >= lo[0])
                    & (points.X < hi[0])
                    & (points.Y >= lo[1])
                    & (points.Y < hi[1])
                )
                if use.any():
                    p = points[use]
                    parts.append(np.c_[p.x, p.y, p.z, p.classification])
    data = np.vstack(parts)
    base, _, _, height, valid = canopy_grid(data[:, :3], data[:, 3])
    require(
        np.array_equal(base, LOW) and np.array_equal(height.shape, HIGH - LOW),
        "Wrong survey window",
    )
    return height, valid


def atlas():
    stage = json.loads(checked(HISTORY / "index.json", ARCHIVE).read_bytes())
    checked(WEB / "ride/index.json", RIDE)
    (spec,) = [s for s in stage["meshes"] if s["name"] == "touge_vista"]
    file = checked(HISTORY / spec["file"], spec["sha256"])
    img = checked(HISTORY / spec["texture"], spec["texture_sha256"])
    n = spec["vertices"]
    points = np.fromfile(file, "<f4", count=n * 8).reshape(n, 8)
    faces = np.fromfile(file, "<u4", offset=n * 32).reshape(-1, 3)
    require(
        stage["axes"] == "ENU" and len(faces) * 3 == spec["indices"],
        "Wrong vista frame",
    )
    return stage, spec, points, faces, np.asarray(Image.open(img).convert("RGB"))


def remap(points, faces, origin):
    """Assign whole original triangles to the inset. Keep the leading six floats verbatim."""
    uv = (points[:, 6:].astype(float) * 2048 - OFFSET) / SPAN
    inside = ((uv > 0.053) & (uv < 0.947)).all(1)
    keys = np.flatnonzero(inside[faces].all(1)).astype("<u4")
    vertex, inverse = np.unique(faces[keys], return_inverse=True)
    patch = points[vertex].copy()
    patch[:, 6:] = uv[vertex]
    local = inverse.astype("<u4").reshape(-1, 3)
    en = patch[:, :2].astype(float) + origin[:2]
    require(
        len(keys) and (abs(en - (LOW + HIGH) / 2) < 198).all(), "Unexpected atlas alias"
    )
    verify(points, faces, keys, patch, local)
    return keys, patch, local, en


def verify(points, faces, keys, patch, local):
    require(
        len(keys) == len(local)
        and np.all(np.diff(keys.astype(int)) > 0)
        and keys[-1] < len(faces)
        and local.max() < len(patch),
        "Non-unique source faces",
    )
    original = points[faces[keys]]
    target = patch[local]
    require(
        original[:, :, :6].tobytes() == target[:, :, :6].tobytes(),
        "Changed positions, normals or winding",
    )
    expected = (original[:, :, 6:].astype(float) * 2048 - OFFSET) / SPAN
    require(
        np.array_equal(target[:, :, 6:], expected.astype("<f4")), "Misregistered UV"
    )
    require(
        (np.linalg.det(expected[:, 1:] - expected[:, :1]) < 0).all(), "Inverted chart"
    )


def coverage(uv, faces, en, size):
    """Invert the actual piecewise-linear chart, including its irregular road boundary."""
    pixels = uv.astype(float) * size - 0.5
    field = np.full((size, size, 2), np.nan)
    for tri in faces:
        corners = pixels[tri]
        x0, y0 = np.ceil(corners.min(0)).astype(int)
        x1, y1 = np.floor(corners.max(0)).astype(int)
        y, x = np.mgrid[y0 : y1 + 1, x0 : x1 + 1]
        basis = corners[1:] - corners[0]
        w = (np.stack([x, y], -1) - corners[0]) @ np.linalg.inv(basis)
        ok = (w.min(2) >= -1e-9) & (w.sum(2) <= 1 + 1e-9)
        xy = en[tri[0]] + w[ok] @ (en[tri[1:]] - en[tri[0]])
        prev = field[y[ok], x[ok]]
        require(
            np.all(~np.isfinite(prev) | (abs(prev - xy) < 1e-6)), "Overlapping chart"
        )
        field[y[ok], x[ok]] = xy
    return field


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def colour(field, height, valid, step):
    """Canopy lighting proxy. Survey controls the broad masses. Twig variation is inferred."""
    support = valid & (height >= 4)
    mask = np.isfinite(field[:, :, 0])
    en = np.where(mask[:, :, None], field, LOW)
    grid = (en - LOW - 0.5).transpose(2, 0, 1)
    sample = lambda a: ndi.map_coordinates(a, grid, order=1, mode="constant")
    blur = lambda a, s: ndi.gaussian_filter(a.astype(float), s)
    density = blur(support, 1.25)
    measured = blur(height * support, 0.74) / np.maximum(0.1, blur(support, 0.74))
    # Fit the aspect of crown groups to the grade. Oblique views compress
    # distance up the slope. Stretch only the inferred lobes, never the survey mask.
    rng = np.random.default_rng(9184)

    def noise(scale):
        side = max(4, round(len(field) * step / scale))
        seed = rng.normal(size=(side, side))
        return ndi.zoom(seed, len(field) / side, order=3, mode="reflect")

    stands, lobes, leaf, flecks = [noise(s) for s in (12, 2.2, 0.85, 0.38)]
    inset = ndi.distance_transform_edt(mask) * step
    edge = np.minimum(en - LOW, HIGH - en).min(2)
    alpha = (
        ease((inset - 5) / 23)
        * ease((edge - 2) / 20)
        * ease((sample(density) - 0.42) / 0.43)
        * sample(support.astype(float))
    )
    # Broad crown positions come from local maxima of the measured canopy.
    # A fixed EN basis points uphill. Texture stays locked when the camera moves.
    maxima = np.argwhere((ndi.maximum_filter(measured, size=5) == measured) & support)
    require(len(maxima) > 0, "No measured stand")
    basis = np.array([[0.25, 0.97], [-0.97, 0.25]]) * [1.0, 0.56]
    sites = (maxima + 0.5) @ basis
    tree = cKDTree(sites)
    radii = rng.uniform(1.7, 3.4, size=len(sites))
    lift = np.clip((measured[tuple(maxima.T)] - 14) * 0.037, -0.21, 0.21)
    uv = (en - LOW) @ basis
    uv[:, :, 0] += 0.32 * lobes + 0.17 * leaf
    uv[:, :, 1] += 0.31 * noise(2.1) + 0.14 * flecks
    top = np.zeros(mask.shape)
    for start in range(0, len(mask), 64):
        rows = slice(start, start + 64)
        dist, near = tree.query(uv[rows], k=min(5, len(sites)))
        if len(sites) == 1:
            dist, near = dist[..., None], near[..., None]
        top[rows] = np.max(1 + lift[near] - (dist / radii[near]) ** 1.65, axis=-1)
    top = np.clip(top, -0.32, 1.2)
    relief = (
        1.26 * top
        + 0.77 * sample(measured)
        + 0.62 * lobes
        + 0.43 * leaf
        + 0.26 * flecks
    )
    high = relief - blur(relief, 3.4 / step)
    dy, dx = np.gradient(blur(relief, 0.24 / step), step * 1.5, step)
    direct = (0.73 + 0.41 * dx - 0.54 * dy) / np.sqrt(1 + dx**2 + dy**2)
    exposure = np.clip(
        0.288
        + 0.32 * direct
        + 0.12 * high
        + 0.078 * top
        + 0.058 * stands
        + 0.090 * leaf
        + 0.095 * flecks,
        0,
        1,
    )
    sky = np.array([28.0, 39.0, 46.0])
    sun = np.array([86.0, 103.0, 70.0])
    rgb = sky + (sun - sky) * exposure[:, :, None] ** 1.43
    rgb += np.clip(stands * 0.65 + 0.35 * lobes, -1.5, 1.5)[:, :, None] * [5, 3, -2]
    return rgb, alpha


def paint(stage, spec, points, faces, parent, height, valid, output):
    keys, patch, local, en = remap(points, faces, stage["origin"])
    require(len(keys) == 1135 and len(patch) == 636, "Unexpected patch extent")
    require(parent.shape == (2048, 2048, 3), "Wrong atlas resolution")
    size = max(SIZES)
    field = coverage(patch[:, 6:], local, en, size)
    canopy, alpha = colour(field, height, valid, 264 / size)
    y, x = np.indices((size, size))
    coords = ((np.stack([x, y], -1) + 0.5) / size * SPAN + OFFSET - 0.5).transpose(
        2, 0, 1
    )
    old = np.stack(
        [
            ndi.map_coordinates(channel.astype(float), coords[::-1], order=1)
            for channel in parent.transpose(2, 0, 1)
        ],
        -1,
    )
    composed = old + (canopy - old) * alpha[:, :, None]
    rgb = Image.fromarray(composed.round().clip(0, 255).astype("uint8"))
    output.mkdir(parents=True, exist_ok=True)
    ids = output / "faces.bin"
    ids.write_bytes(keys.tobytes())
    info = {
        "archive": ARCHIVE,
        "ride": RIDE,
        "source": [SOURCE, SOUTH],
        "mesh": spec["sha256"],
        "frame": stage["frame"],
        "faces": sha(ids),
        "triangles": len(local),
        "vertices": len(patch),
        "cells": int((valid & (height >= 4)).sum()),
        "tiles": {},
    }
    encode = _encoder()
    for side in SIZES:
        dds, png = [output / f"ashi-{side}.{ext}" for ext in ("dds", "png")]
        tile = rgb.resize((side, side), Image.Resampling.LANCZOS)
        encode(dds, np.asarray(tile))
        Image.open(dds).convert("RGB").save(png)
        info["tiles"][str(side)] = {
            "dds": sha(dds),
            "png": sha(png),
            "bytes": dds.stat().st_size,
        }
    (output / "index.json").write_text(
        json.dumps(info, indent=2) + "\n", encoding="utf8"
    )
    return info


if __name__ == "__main__":
    print(json.dumps(paint(*atlas(), *survey(), WEB / "lakeside"), indent=2))
