"""Compare the compact ground and wheel surface on the same cross-sections."""

import argparse
import json
from pathlib import Path

from integrations import apron
from touge import acr, terrain_guard, terrain_ir
from touge.acr import _require


def check(folder):
    stage, doc, raw = terrain_ir._read(folder)
    meta = stage["validation"]
    rows, cols = meta["gate_rows"][-1] + 1, meta["columns"]
    pavement, _ = terrain_ir._arrays(doc, raw, 0, acr.CODE)
    grid = pavement[: rows * cols].reshape(rows, cols, 3)
    land, faces = terrain_ir._arrays(doc, raw, 1, terrain_ir.GRASS)
    display, triangles, _, info = apron.surface(folder, stage)
    _require(
        info["surface"] == "touge_surface.glb"
        and acr._position_digest(grid) == meta["position_sha256"]
        and acr._position_digest(land) == meta["terrain"]["position_sha256"],
        "Missing compact display or mismatched collision registration",
    )
    return {
        **info,
        "stage": stage["id"],
        "sample": terrain_guard.corridor(grid, land, faces, display, triangles),
        "warning": "Compact ground before apron and drain materials. These checks do not measure survey accuracy.",
    }


def compare(folder, control=None):
    result = check(folder)
    if control is not None:
        before = check(control)
        _require(
            all(result[k] == before[k] for k in ("stage", "collision_sha256"))
            and result["sample"]["probes"] == before["sample"]["probes"],
            "Cannot compare different stages or probe grids",
        )
        result["baseline"] = before
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--control", type=Path)
    print(json.dumps(compare(**vars(parser.parse_args())), indent=2, allow_nan=False))
