"""Optional offline colour study. All geometry and camera effects stay upstream."""

import numpy as np
from PIL import Image

PROFILES = ("source", "lean", "balanced")


def ridge(samples):
    """Grade green-biased midtones in encoded RGB, before rim blending or water."""
    source = np.asarray(samples)
    if source.dtype != np.uint8 or source.ndim != 2 or source.shape[1] != 3:
        raise ValueError("Expected one RGB uint8 triplet per satellite sample")
    rgb = source.astype(np.float32)
    r, g, b = rgb.T
    y = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)

    def ease(value):
        t = np.clip(value, 0, 1)
        return t * t * (3 - 2 * t)

    # A continuous chroma mask, not a classification of trees. Leave muted
    # neutrals, blues, the deepest shadows and bright clearings alone.
    green = ease((g - r - 1) / 12) * ease((g - b) / 10)
    weight = green * ease((y - 28) / 32) * ease((180 - y) / 55)
    # Blue-grey with red close to green. No view position or baked haze.
    cool = y[:, None] * np.array([0.86, 0.855, 1.025], np.float32)
    target = cool + 0.15 * (rgb - y[:, None])
    return np.rint(rgb + weight[:, None] * (target - rgb)).clip(0, 255).astype("u1")


def atlas(master, profile):
    """Keep one UV lattice. Halve the assembled raster only after composition."""
    if profile not in PROFILES:
        raise ValueError("Unknown visual profile")
    if profile != "lean":
        return master
    image = Image.fromarray(master)
    if image.mode != "RGB" or image.width != image.height or image.width % 2:
        raise ValueError("Expected an even square RGB atlas")
    size = image.width // 2
    return np.asarray(image.resize((size, size), Image.Resampling.BOX))
