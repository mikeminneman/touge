"""Near-forest albedo in the same bounds as the survey crown mesh.

Coordinates are absolute EN metres on the project's 1 m LP lattice. The
survey measures the upper surface. The mottling between returns is inferred.
No direction of illumination, viewer position or theatrical haze is baked in.
"""

import numpy as np
from scipy import ndimage as ndi

from .visual import ridge


def _sample(grid, en, size):
    cell0, ground, distance, top, seen = grid
    if (
        np.shape(cell0) != (2,)
        or np.ndim(ground) != 2
        or any(np.shape(x) != ground.shape for x in (distance, top, seen))
    ):
        raise ValueError("Inconsistent canopy lattice")
    uv = (en - cell0 - 0.5).T
    if np.any(uv < 0) or np.any(uv >= np.array(ground.shape)[:, None] - 1):
        raise ValueError("Forest raster extends beyond registered survey")
    valid = seen & (distance <= 4) & (top >= 4)
    if not valid.any() or not np.isfinite(top[valid]).all():
        raise ValueError("Expected finite surveyed tree heights")

    # Use height over local ground. A steep hillside is not a canopy shadow.
    # Fill voids only to estimate a local mean. The mesh defines actual gaps.
    def mean(sigma):
        norm = ndi.gaussian_filter(valid.astype(float), sigma)
        values = ndi.gaussian_filter(np.where(valid, top, 0.0), sigma)
        return values / np.maximum(norm, 1e-6)

    height = np.where(valid, top, mean(1.3))
    relief = height - mean(3.4)
    peak = ndi.gaussian_filter(relief, 0.6)
    return ndi.map_coordinates(peak, uv, order=1).reshape(size, size)


def albedo(grid, box, sampler, size=512):
    """Restore nearby foliage colour and suggest crowns from local LP relief."""
    extent = np.asarray(box, float)
    if (
        extent.shape != (4,)
        or not np.isfinite(extent).all()
        or np.any(extent[2:] <= extent[:2])
        or type(size) is not int
        or size < 32
        or size > 2048
        or size & (size - 1)
    ):
        raise ValueError("Expected east, north bounds and power-of-two atlas size")
    lo, hi = extent.reshape(2, 2)
    axis = (np.arange(size) + 0.5) / size
    en = np.stack(np.meshgrid(axis, 1 - axis), -1).reshape(-1, 2) * (hi - lo) + lo
    profile = _sample(grid, en, size)
    src = np.asarray(sampler(en))
    if src.dtype != np.uint8 or src.shape != (size**2, 3):
        raise ValueError("Expected registered RGB samples")
    # The same overpass supplies both grades. Retain colour at the near bank
    # and cool only recessed areas. Leave the separate regional atlas alone.
    target = (0.54 * ridge(src) + 0.46 * src).reshape(size, size, 3)

    # Deterministic, metre-scaled breakup. Interpolate fields tied to world
    # samples so a different texture resolution preserves the larger lobes.
    def variation(period, seed):
        uv = en / period
        i = np.floor(uv).astype(np.int64)
        w = uv - i
        w = w * w * (3 - 2 * w)

        def field(dx, dy):
            n = (
                (i[:, 0] + dx) * 374761393 + (i[:, 1] + dy) * 668265263 + seed
            ) & 0xFFFFFFFF
            n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
            return ((n ^ (n >> 16)) / 2147483648.0) - 1

        x, y = w.T
        a = field(0, 0) * (1 - x) + field(1, 0) * x
        b = field(0, 1) * (1 - x) + field(1, 1) * x
        return (a * (1 - y) + b * y).reshape(size, size)

    groups = variation(3.2, 171)
    sprays = variation(1.15, 2019)
    detail = variation(0.54, 419)
    crowns = np.tanh(0.42 * profile + 0.63 * groups + 0.52 * sprays)
    tint = np.tanh(0.3 * profile + groups + 0.63 * variation(8.5, 1813))
    gain = 1.005 + 0.22 * crowns + 0.11 * sprays + 0.18 * detail
    rgb = target * gain[..., None] + tint[..., None] * [7, 3, -3] + [4, 0, -1]
    return np.clip(np.rint(rgb), 0, 255).astype("u1")
