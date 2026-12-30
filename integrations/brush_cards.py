"""Bake an original Hakone bamboo stand into four premultiplied RGBA cards.

Run with python -m integrations.brush_cards OUTPUT.png. Ground is the last
image row. Read the stored sRGB bytes as already premultiplied by alpha and
clamp the bottom edge. Leave horizontal gutters intact when building mips.
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from integrations.brush_thicket import stand
from touge.project import sha

WIDTH, HEIGHT = 2.88, 1.72
SIZE = 512
HEADINGS = (0, 45, 90, 135)


def render(model, heading, size=SIZE, samples=4):
    """Orthographic ENU view looking clockwise from north. Nearest surface wins."""
    xyz, rgb, faces = model
    east, north, up = xyz.T
    yaw = np.radians(heading)
    across = east * np.cos(yaw) - north * np.sin(yaw)
    depth = east * np.sin(yaw) + north * np.cos(yaw)
    n = size * samples
    xy = np.column_stack((across / WIDTH + 0.5, 1 - up / HEIGHT)) * n
    if not np.isfinite(xy).all() or xy.min() < 0 or xy.max() > n:
        raise ValueError("Stand extends outside the card")
    opaque = np.full((n, n), np.inf)
    pixels = np.zeros((n, n, 4), np.float32)
    # Leaf meshes are two-sided. Folded blades catch light on either face.
    a, b, c = xyz[faces].transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    light = (
        0.72
        + 0.35 * np.abs(normal @ [-0.41, -0.54, 0.73])
        + 0.05 * np.abs(normal[:, 2])
    )
    projected = xy[faces]
    lo = np.floor(projected.min(axis=1)).astype(int)
    hi = np.ceil(projected.max(axis=1)).astype(int)
    for i, ((x0, y0), (x1, y1), (x2, y2)) in enumerate(projected):
        det = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        if abs(det) < 1e-10:
            continue
        left, top = lo[i]
        right, bottom = hi[i]
        # Sample pixel centres. Interpolate both depth and vertex pigments
        # so a crossing leaf can pass from behind a stem to in front of it.
        x = np.arange(left, right)[None, :] + 0.5 - x0
        y = np.arange(top, bottom)[:, None] + 0.5 - y0
        u = (x * (y2 - y0) - y * (x2 - x0)) / det
        v = (y * (x1 - x0) - x * (y1 - y0)) / det
        w = 1 - u - v
        z0, z1, z2 = depth[faces[i]]
        z = w * z0 + u * z1 + v * z2
        view = opaque[top:bottom, left:right]
        take = (u >= 0) & (v >= 0) & (w >= 0) & (z < view)
        if not take.any():
            continue
        view[take] = z[take]
        weights = np.column_stack((w[take], u[take], v[take]))
        pixels[top:bottom, left:right, :3][take] = (weights @ rgb[faces[i]]) * light[i]
        pixels[top:bottom, left:right, 3][take] = 1
    # Transparent samples have RGB=0. Box averaging all four channels
    # preserves premultiplication, including subpixel culms and thin tips.
    pixels.clip(0, 1, out=pixels)
    small = pixels.reshape(size, samples, size, samples, 4).mean(axis=(1, 3))
    return np.rint(small * 255).astype(np.uint8)


def bake(path):
    model = stand(0)
    tiles = [render(model, a) for a in HEADINGS]
    for tile in tiles:
        if tile[:16, :, 3].any() or tile[:, :16, 3].any() or tile[:, -16:, 3].any():
            raise ValueError("Too little transparent space around the foliage")
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.hstack(tiles)).save(path, compress_level=9)
    print(sha(path), [round(float(t[:, :, 3].mean()) * 100 / 255, 3) for t in tiles])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    bake(parser.parse_args().path)
