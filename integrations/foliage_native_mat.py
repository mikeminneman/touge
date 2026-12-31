"""Local preview measurements and distance settings for the original mat kit."""

from __future__ import annotations

import json

import numpy as np

from integrations import foliage_native as native
from integrations import foliage_native_hedge as hedge
from integrations.foliage_native import detail, grass
from touge.acr import _require

VARIANTS = ("Leaf", "Skirt", "Straw")
MODELS = {
    f"touge_mat_{key.lower()}": f"/Game/TougeBrush/Mat/SM_Mat_{key}" for key in VARIANTS
}
ALL = hedge.Hedge.models | MODELS
ASSETS = grass.WORK / "skyline/growth/mat-kit"
KIT = "37e2c02d470f96f7f181ab8e300f4542c3d9653eb76a8d21d953af79f8a97e37"


def measurements(path=ASSETS):
    """Measure the three authored levels in Stage coordinates for preview use."""
    manifest = detail._digest_json(path / "hashes.json", KIT)
    _require(
        set(manifest)
        == {"color.dds", "normal.dds", "spec.dds"}
        | {f"{key}/grass-{n}.json" for key in VARIANTS for n in range(3)},
        "Incomplete mat kit",
    )
    grass.pinned(path, manifest)
    result = {}
    for key in VARIANTS:
        levels = []
        geometry = []
        for i in range(3):
            obj = json.loads((path / key / f"grass-{i}.json").read_bytes())
            vertices = np.asarray(obj["pos"], np.float32)[:, [0, 2, 1]]
            indices = np.asarray(obj["indices"], int).reshape(-1, 3)
            _require(
                vertices.shape[1] == 3
                and np.isfinite(vertices).all()
                and len(indices) > 0
                and indices.min() >= 0
                and indices.max() < len(vertices),
                "Invalid mat geometry",
            )
            geometry.append(vertices)
            levels.append({"vertices": len(vertices), "triangles": len(indices)})
        p = np.concatenate(geometry)
        origin = (p.min(0) + p.max(0)) * 0.5
        extent = abs(p - origin).max(0)
        radius = np.linalg.norm(p - origin, axis=1).max()
        name = "touge_mat_" + key.lower()
        result[name] = {
            "origin_m": (origin.astype(float) / 100).tolist(),
            "extent_m": (extent.astype(float) / 100).tolist(),
            "radius_m": float(radius) / 100,
            "preview_only": True,
            "screens": [1, 0.105, 0.043],
            "lods": levels,
        }
    return result


def layers(inputs):
    """Normalize only the new cull category, keeping previous tickets isolated."""
    normalized = []
    for layer in inputs:
        limits = layer.get("cull_m", {}).copy()
        common = limits.pop("mat", [70, 105])
        for key in MODELS:
            limits.setdefault(key, common)
        normalized.append({**layer, "cull_m": limits})
    return native._layers(normalized, ALL)
