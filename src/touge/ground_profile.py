"""Portable, offline station checks. Relative heights in metres, right and left.

A project may be inspectable before it has any route-specific material recipe.
Unresolved cover, ambiguous addresses and missing terrain never enable a layer.
"""

import numpy as np

from . import ground_art as ga
from . import ground_finish as gf
from . import terrain

OFFSETS = (0.75, 1.5, 2.5, 4, 6, 9, 12, 16)
CHANNELS = ("guide_m", "centre_z", "right_width", "left_width", "right_z", "left_z")
BANDS = ("relative_z", "outward_slope", "flags", "living", "understory", "valid_plane")
KNOWN = 8
AMBIGUOUS = 16


def align(s, road):
    def copy(key):
        values = road[key]
        if values.ndim == 1:
            return np.interp(s, road["s"], values)
        return np.stack(
            [np.interp(s, road["s"], column) for column in values.T], axis=-1
        )

    z = copy("z")
    widths = copy("edges")
    x = widths * [-1, 1]
    edges = z[:, None] + copy("bank")[:, None] * x + copy("crown")[:, None] * x * x
    return np.column_stack([s, z, widths, edges])


def probe(road, mesh, ground, grid, data, *, capture=None):
    """Apply the shared material model to independent IDW strips, in memory only.

    These are analytical probes around fitted guide edges. We never request an
    export, replace a physical mesh, place a tree or infer any access clearances.
    """
    origin = mesh["origin"]
    coords = mesh["vertices"].reshape(len(mesh["station"]), -1, 3)[:, [0, -1]]
    strip_input = coords[:, :, [0, 2, 1]] * [1.0, 1.0, -1.0] + [0, origin[2], 0]
    # Check the complete 12 m probe as a unit. No per-project forced shifts.
    try:
        a, b, support = terrain.strips(strip_input, origin[:2], ground)
    except ValueError as exc:
        if str(exc) != "Unsupported terrain more than 5 m from observed ground":
            raise
        return None, {"state": "held", "reason": str(exc)}
    combined = np.stack([a[:, ::-1], b], axis=1)
    if not np.array_equal(combined[:, :, 0], strip_input):
        raise ValueError("Moved road contact")
    xyz = combined.reshape(-1, 3)[:, [0, 2, 1]] * [1, -1, 1] - [0, 0, origin[2]]
    weights, station, quality = gf.weights(xyz, [], road, grid, data, origin, {})
    rows = np.interp(mesh["station"], road["arc"], road["s"])
    _, _, left, d = ga.project(road, xyz[:, :2] + origin[:2])
    size = combined.shape[:3]
    same = (left.reshape(size) > 0) == np.array([[False], [True]])
    wrong = (
        (abs(station.reshape(size) - rows[:, None, None]) > 2)
        | ~same
        | (d.reshape(size) < 0)
    )
    weights[wrong.ravel()] = 0.0
    mask = np.rint(weights.reshape(*size, 4) * 255).astype("u1")
    if (
        mask[:, :, 0].any()
        or mask[:, :, :, 2:].any()
        or mask.reshape(-1, 4)[quality == 0].any()
    ):
        raise ValueError("Unregistered, unsupported or nonzero edge treatment")
    if capture is not None:
        capture.update(rows=rows, strip=xyz.reshape(*size, 3), mask=mask)
    return mask, {
        "state": "tested",
        "shape": list(mask.shape),
        "support": support,
        "rows": len(rows),
        "vertices": len(xyz),
        "held_address": int(wrong.sum()),
        "nonzero": int(np.count_nonzero(mask.any(axis=3))),
        "road_contact_change": 0,
        "bytes": int(mask.nbytes),
    }


def profiles(road, grid, data):
    """One-metre audit. Compact float rows hold eight setbacks on either side."""
    axis, xy, obs, slope, supported, ambiguous = ga.transect(road, grid, data)
    if xy.shape != (len(axis), 2, len(OFFSETS), 2):
        raise ValueError("Different station contract")
    guide = align(axis, road)
    pos = xy - (np.floor(xy) + 0.5)
    z = obs["height"] + obs["u"] * pos[..., 0] + obs["v"] * pos[..., 1]
    flags = np.where(
        supported,
        KNOWN + (obs["low"] >= 3) + 2 * (obs["middle"] >= 3) + 4 * (obs["upper"] >= 3),
        np.where(ambiguous, AMBIGUOUS, 0),
    )
    # Coefficients on estimated ground are indicative only. An actual mesh
    # can diverge vertically and is always checked again before use.
    xyz = np.column_stack([xy.reshape(-1, 2), z.ravel()])
    xyz[~supported.ravel(), 2] = 0
    weights, _, quality = gf.weights(xyz, [], road, grid, data, [0.0, 0.0, 0.0], {})
    weights = weights.reshape(*z.shape, 4)
    weights[~supported] = 0
    layers = np.stack(
        [
            np.where(supported, z - guide[:, 1, None, None], 0),
            np.where(supported, slope, 0),
            flags,
            weights[..., 0],
            weights[..., 1],
            supported.astype(float),
        ],
        axis=-1,
    )
    if (
        not np.isfinite(layers).all()
        or np.any(weights[:, :, :, 2:])
        or np.any((quality > 0) & ~obs["ok"].ravel())
    ):
        raise ValueError("Unproven treatment")
    return guide, layers


def road_only(mesh, offset):
    """Terrain-only DEM inputs show a road cross-section with unknown banks."""
    axis = mesh["station"] + offset
    v = mesh["vertices"].reshape(len(axis), -1, 3)
    center = mesh["centerline"]
    edges = v[:, [0, -1]]
    width = np.linalg.norm(edges[:, :, :2] - center[:, None, :2], axis=2)
    z = mesh["origin"][2]
    return np.column_stack([axis, center[:, 2] + z, width, edges[:, :, 2] + z]), None


def pack(guide, layers):
    if (
        guide.ndim != 2
        or guide.shape[1] != len(CHANNELS)
        or len(guide) < 2
        or not np.isfinite(guide).all()
        or (np.any(np.diff(guide[:, 0]) <= 0) or np.any(guide[:, 2:4] <= 0))
    ):
        raise ValueError("Invalid station profile")
    if layers is not None:
        if (
            layers.shape != (len(guide), 2, len(OFFSETS), len(BANDS))
            or not np.isfinite(layers).all()
            or np.any(layers[..., 3:] < 0)
            or np.any(layers[..., 3:] > 1)
        ):
            raise ValueError("Invalid bank profile")
        bits = layers[..., 2]
        if (
            not np.isin(bits, [0, AMBIGUOUS, *range(8, 16)]).all()
            or np.any((layers[..., 5] == 1) != ((bits >= KNOWN) & (bits < AMBIGUOUS)))
            or np.any(layers[layers[..., 5] != 1][:, [0, 1, 3, 4, 5]])
        ):
            raise ValueError("Unsupported cells are not material decisions")
        guide = np.column_stack([guide, layers.reshape(len(guide), -1)])
    packed = guide.astype("<f4")
    if np.any(np.diff(packed[:, 0]) <= 0):
        raise ValueError("Station interval below display precision")
    return packed
