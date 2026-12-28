"""Ground strips sharing the pavement's serialized edge samples, in Stage IR metres."""

import json
from pathlib import Path

import numpy as np
import trimesh
from scipy.spatial import cKDTree


def strips(
    grid, origin, ground, distances=(0, 0.18, 0.4, 0.75, 1.25, 2, 3, 4.5, 6.5, 9, 12)
):
    """Interpolate elevation from surveyed class 2 returns around each side.

    Geometry arrives in east, absolute height, south. Project only the lookup
    coordinates to the source ENU system and keep pavement corners unchanged.
    """
    d = np.asarray(distances, dtype=float)
    if len(d) < 2 or d[0] != 0 or not np.isfinite(d).all() or np.any(np.diff(d) <= 0):
        raise ValueError("Expected increasing positive offsets after zero")
    if len(ground) < 8 or not np.isfinite(ground).all():
        raise ValueError("Insufficient terrain observations")
    across = grid[:, -1] - grid[:, 0]
    across[:, 1] = 0
    across /= np.linalg.norm(across, axis=1)[:, None]
    tree = cKDTree(ground[:, :2])
    parts = []
    errors = []
    for col, sign in [(0, -1), (-1, 1)]:
        edge = grid[:, col]
        side = edge[:, None] + across[:, None] * d[None, :, None] * sign
        xy = side[:, 1:, [0, 2]] * [1, -1] + origin
        radius, idx = tree.query(xy, k=8)
        # A distance-weighted local mean trimmed around the median of neighbours.
        values = ground[idx, 2]
        mid = np.median(values, axis=2, keepdims=True)
        w = 1 / (radius**2 + 0.04**2)
        w *= np.minimum(1, 0.25 / np.maximum(abs(values - mid), 1e-6))
        side[:, 1:, 1] = (w * values).sum(axis=2) / w.sum(axis=2)
        errors.append(radius[:, :, 0])
        parts.append(side[:, ::-1] if sign == -1 else side)
    nearest = np.stack(errors)
    if nearest.max() > 5:
        raise ValueError("Unsupported terrain more than 5 m from observed ground")
    return *parts, {
        "extension_m": float(d[-1]),
        "sample_count": int(nearest.size),
        "over_1m_from_ground": int((nearest > 1).sum()),
        "nearest_ground_m": np.percentile(nearest, [50, 95, 100]).tolist(),
    }


def from_survey(stage_dir: Path, cloud_file: Path):
    data = json.loads((stage_dir / "stage.json").read_bytes())
    frame = data["coordinates"]["origin"]
    if frame["crs"] != "EPSG:6676":
        raise ValueError("Terrain must use the source survey frame")
    mesh = trimesh.load_scene(stage_dir / "collision.glb", process=False).geometry[
        "collision"
    ]
    grid = np.asarray(mesh.vertices).reshape(-1, data["validation"]["columns"], 3)
    with np.load(cloud_file) as c:
        points = c["p"][c["cls"] == 2]
    return strips(grid, [frame["easting"], frame["northing"]], points)
