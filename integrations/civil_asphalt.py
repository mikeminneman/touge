"""Generate an opt-in, metric dense-graded surface colour for Skyline."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

PIXELS = 1024
TILE_M = 2.0
NAME = "civil-asphalt"


def _aggregate(rng, pixels, pitch, low, high, density):
    """Rasterize angular, worn chips on a torus. Dimensions are millimetres."""
    width, height = pitch
    n = round(width * height * pixels**2 * density)
    mask = np.zeros((pixels, pixels), dtype=np.float32)
    tone = np.zeros_like(mask)
    radius = rng.uniform(low / 2, high / 2, n)
    angle = rng.uniform(0, np.pi, n)
    centres = rng.uniform(0, pixels, (n, 2))
    aspect = rng.uniform(0.54, 1.0, n)
    colour = rng.normal(6, 16, n).clip(-25, 46)
    # Only visit the footprint of each chip. Wrap at both edges, including
    # corners, so a cut through a facet continues in the next tile.
    rx, ry = np.ceil(high / (2 * pitch)).astype(int)
    ox, oy = np.meshgrid(np.arange(-rx, rx + 1), np.arange(-ry, ry + 1))
    for first in range(0, n, 4096):
        ix = slice(first, first + 4096)
        x, y = centres[ix].T[:, :, None]
        u = np.rint(x).astype(int) + ox.ravel()
        v = np.rint(y).astype(int) + oy.ravel()
        dx, dy = (u - x) * width, (v - y) * height
        c, s = np.cos(angle[ix, None]), np.sin(angle[ix, None])
        a, b = dx * c + dy * s, (dx * s - dy * c) / aspect[ix, None]
        # Faceted outline inscribed in an ellipse. Subpixel coverage softens
        # the perimeter enough to avoid one-pixel white flecks in motion.
        extent = np.maximum.reduce([np.abs(a), np.abs(b), (abs(a) + abs(b)) * 0.71])
        weight = np.clip((radius[ix, None] * 0.92 - extent) / pitch.mean() + 0.5, 0, 1)
        alive = weight > 0
        where = (v[alive] % pixels, u[alive] % pixels)
        facet = colour[ix, None] + 3 * a / radius[ix, None] - 8 * (1 - weight)
        np.add.at(mask, where, weight[alive])
        np.add.at(tone, where, (weight * facet)[alive])
    return np.minimum(mask, 1), tone / np.maximum(1, mask)


def texture(tile_m=(TILE_M, TILE_M), pixels=PIXELS):
    """Return original RGB artwork and rendered fractions, never survey pixels."""
    rng = np.random.default_rng(20240613)
    pitch = np.array(tile_m) * 1000 / pixels
    # Passing mass is not visible area. The exposed fractions are art choices
    # informed by the two coarse bands in Shizuoka's Table 2-27, mix ② (13).
    coarse, large = _aggregate(rng, pixels, pitch, 4.75, 13.2, 0.010)
    fines, small = _aggregate(rng, pixels, pitch, 2.36, 4.75, 0.036)
    field = rng.standard_normal(coarse.shape, dtype=np.float32)

    def variation(mm):
        layer = gaussian_filter(field, mm / pitch[::-1], mode="wrap")
        return (layer - layer.mean()) / layer.std()

    # Sub-2.36 mm sand and binder share a speckled matrix. The broader tones
    # represent patchy ageing. Keep less chroma here than in the old preview.
    level = large + small * (1 - coarse) * 0.77
    level += 5 * field + 2.5 * variation(6) + 1.8 * variation(37)
    level += 68 - level.mean()
    warm = 0.12 * large + 0.75 * variation(13)
    rgb = np.stack([level + warm, level, level - warm + 1], axis=-1)
    return np.clip(np.rint(rgb), 20, 139).astype("u1"), {
        "coarse_fraction": round(float(coarse.mean()), 5),
        "fine_fraction": round(float((fines * (1 - coarse)).mean()), 5),
    }


def write_asphalt(output_dir: Path) -> dict:
    """Produce a repeatable plan-mapped preview and its material receipt."""
    rgb, fractions = texture()
    output_dir.mkdir(parents=True, exist_ok=True)
    file = output_dir / f"{NAME}.png"
    Image.fromarray(rgb).save(file)
    receipt = {
        "schema": 1,
        "texture": file.name,
        "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
        "tile_m": TILE_M,
        "pixels": PIXELS,
        "mean_rgb": rgb.mean(axis=(0, 1)).round(3).tolist(),
        "proposal": "Recycled dense-graded (13) A, appearance only",
        **fractions,
    }
    (output_dir / f"{NAME}.json").write_bytes(
        (json.dumps(receipt, indent=2) + "\n").encode()
    )
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    print(json.dumps(write_asphalt(parser.parse_args().out), indent=2))
