"""Build the static overview relief from public terrain data, never the road mesh."""

import argparse
import math
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / ".work" / "relief"
# These correspond to the viewBox transform in map.js. Units are zoom 12 tiles.
CX, CY = 3629.27664, 1619.23010
ANGLE = math.radians(-43)
ZOOM = 720


def tile(x: int, y: int) -> np.ndarray:
    path = CACHE / f"{x}_{y}.png"
    url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/{x}/{y}.png"
    if not path.exists():
        with urlopen(url, timeout=30) as response:
            path.write_bytes(response.read())
    with Image.open(path) as image:
        r, g, b = np.array(image.convert("RGB"), dtype=np.float32).transpose(2, 0, 1)
    return r * 256 + g + b / 256 - 32768


def relief(left: int = -280, right: int = 800) -> Image.Image:
    # The dashboard extends west for the title. The longer guide needs more
    # room on the east. Both share the same origin, angle and pixels per tile.
    y, x = np.mgrid[-240:240:0.5, left - 410 : right - 410 : 0.5].astype("f")
    c, s = math.cos(ANGLE), math.sin(ANGLE)
    u = CX + (c * x + s * y) / ZOOM
    v = CY + (-s * x + c * y) / ZOOM
    west, north = math.floor(u.min()), math.floor(v.min())
    h = np.block(
        [
            [tile(i, j) for i in range(west, math.ceil(u.max()))]
            for j in range(north, math.ceil(v.max()))
        ]
    )
    elev = map_coordinates(
        h, [(v - north) * 256 - 0.5, (u - west) * 256 - 0.5], mode="nearest"
    )
    # Soft light from upper left, exaggerate relief for legibility at small sizes.
    dy, dx = np.gradient(gaussian_filter(elev, 1.5))
    light = (0.54 * dx + 0.84 * dy + 1.1) / np.sqrt(1.8 + dx**2 + dy**2)
    tint = np.clip(0.34 + 0.37 * light + 0.00034 * (elev - 900), 0, 1)
    rgb = np.array([12, 23, 26]) + tint[:, :, None] * [63, 88, 85]
    # A 50 m contour, with approximately constant screen width at varying slopes.
    smooth = gaussian_filter(elev, 4)
    gy, gx = np.gradient(smooth)
    distance = abs((smooth + 25) % 50 - 25) / np.maximum(0.25, np.hypot(gx, gy))
    rgb += (np.exp(-(distance**2) * 1.25) * 33)[:, :, None]
    rng = np.random.default_rng(42)
    rgb += rng.normal(0, 1.45, size=(*elev.shape, 1))
    return Image.fromarray(np.clip(rgb, 0, 255).astype("uint8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skylines", action="store_true", help="Render the guide to Hakone Pass"
    )
    args = parser.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    if args.skylines:
        relief(80, 1040).save(HERE / "skylines.webp", quality=91, method=6)
    else:
        relief().save(HERE / "hakone.webp", quality=91, method=6)
