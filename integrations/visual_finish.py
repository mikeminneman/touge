"""Optional five-slot roadside albedos. Coordinates are the existing strip UVs."""

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROLES = ("blocks", "cap", "curb", "cable", "post")
PROFILES = {"weathered": "Weathered", "compact": "Compact"}


def _unit(a):
    return np.clip(a, 0, 1)


def _noise(rng, n, sigma):
    # The camera can approach both sides. Never mirror a shadow onto the reverse.
    field = gaussian_filter(rng.standard_normal((n, n)), sigma, mode="wrap")
    return np.clip((field - field.mean()) / field.std(), -3, 3)


def _blocks(u, v, rng):
    """Four diamond courses per panel. Keep the original weep-hole centres."""
    n = len(u)
    grit = _noise(rng, n, 0.65)
    chip = _noise(rng, n, 2.3)
    cloud = _noise(rng, n, 10)
    seep = _noise(rng, n, (45, 6))
    stain = _noise(rng, n, (67, 17))
    # Joint widths vary within a narrow band. Slanted periodic indices ensure
    # that neighbouring faces meet across the U wrap even as V restarts.
    a = 4 * (u + v) + 0.008 * chip + 0.002 * grit
    b = 4 * (u - v) + 0.008 * chip - 0.002 * grit
    da, db = a - a.round(), b - b.round()
    d = np.minimum(abs(da), abs(db))
    tone = rng.uniform(-8, 8, (8, 8))
    first, second = np.floor(a).astype(int), np.floor(b).astype(int)
    stone = tone[(first - second) % 8, (first + second) % 8]
    # Keep the aggregate visible without isolated high-albedo pinpoints.
    y = 2.8 * grit + 3.5 * chip + 3 * cloud + stone
    y -= 29 * _unit(1 - d / 0.049)
    shoulder = np.where(abs(da) < abs(db), da, -db)
    y += 6 * np.sign(shoulder) * _unit(1 - abs(d - 0.054) / 0.023)
    y -= 6 * _unit(seep + 0.15) + 5 * _unit(stain - 0.18)
    y += 9 * _unit(0.74 * cloud + 0.3 * chip - 0.97)
    toe = _unit((v - 0.71) * 4 + 0.24 * stain + 0.08 * seep)
    lip = _unit(1 - v * 18)
    moss = _unit(
        toe * 0.75 + 0.45 * lip + 0.25 * cloud + 0.14 * chip + 0.19 * stain - 0.24
    )
    y -= 15 * toe + 12 * lip + 6 * moss
    hole = np.hypot((u + 0.125) % 0.5 - 0.25, v - 0.79)
    y += 9 * _unit(1 - abs(hole - 0.015) / 0.004) - 43 * _unit((0.013 - hole) / 0.003)
    return [80, 80, 75] + y[..., None] + moss[..., None] * [-4, 5, -14]


def _hardware(role, u, v, rng):
    n = len(u)
    grit = _noise(rng, n, 0.7)
    patina = _noise(rng, n, (12, 4))
    if role == "cable":
        # One repeat spans 340 mm along the wire and 26 mm in elevation.
        # Fine strand relief averages away in the lower mips.
        strand = np.cos(2 * np.pi * (8 * u + 1.25 * v))
        y = 3 * grit + 4 * patina + 7 * strand
        y += 16 * np.sin(2 * np.pi * v) - 7 * np.cos(2 * np.pi * v)
        return [83, 84, 81] + y[..., None]
    # V starts at the post head. The circumference is world-aligned, so omit
    # direction-specific pins, reflectors or alternate paint marks.
    seam = _unit(1 - abs(v - 0.055) / 0.014)
    lip = _unit((0.043 - v) * 98)
    dirt = _unit(3.2 * (v - 0.59) + 0.10 * patina)
    wear = _unit(0.65 * patina + 0.18 * grit + 1.3 * dirt - 1.5)
    y = 1.8 * grit + 2.6 * patina - 67 * seam - 35 * lip - 43 * dirt
    return [213, 213, 202] + y[..., None] + wear[..., None] * [-10, -18, -24]


def _concrete(role, u, v, rng):
    n = len(u)
    grit = _noise(rng, n, 0.7)
    body = _noise(rng, n, 4.5)
    pale = _noise(rng, n, (12, 6))
    # The same cap wraps both top and end faces. No fixed rain direction.
    joint = _unit(1 - np.minimum(u, 1 - u) / 0.012)
    growth = _unit(0.65 * body + 0.55 * pale + 0.12 * grit - 1.1)
    y = 4 * grit + 4 * body + 3 * pale - 21 * joint - 9 * growth
    base = [135, 135, 128] if role == "cap" else [126, 125, 117]
    return base + y[..., None] + growth[..., None] * [-3, 2, -8]


def albedo(role: str, profile: str) -> np.ndarray:
    """Return one original RGB8 map. Both budgets use identical masters."""
    if role not in ROLES or profile not in PROFILES:
        raise ValueError("Unknown roadside role or finish")
    high = 256 if role == "blocks" else 128
    size = high if profile == "weathered" else high // 2
    n = high * 2
    v, u = (np.indices((n, n)) + 0.5) / n
    rng = np.random.default_rng(71031 + ROLES.index(role))
    if role == "blocks":
        master = _blocks(u, v, rng)
    elif role in ("cap", "curb"):
        master = _concrete(role, u, v, rng)
    else:
        master = _hardware(role, u, v, rng)
    image = Image.fromarray(np.clip(np.rint(master), 0, 255).astype(np.uint8))
    return np.array(image.resize((size, size), Image.Resampling.BOX))
