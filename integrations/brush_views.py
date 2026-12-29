"""Prepare independent, ground-following inspection paths for the local viewer."""

import argparse
import json
from pathlib import Path

import numpy as np

from integrations import brush_survey
from integrations import verge_corridor as vc
from integrations.brush import write
from touge.acr import _require
from touge.project import sha


def paths(manifest, folder, preview, ride, out):
    _, index, info = brush_survey.inputs(manifest, folder, preview)
    _, _, road, _, _, axis, _, _, terrain = info
    model = json.loads(ride.read_bytes())
    _require(
        model["frame"] == index["frame"]
        and model["origin"] == index["origin"]
        and model["guide"] == "skylines",
        "Different survey view",
    )
    curve = np.asarray(model["path"])
    stations = np.arange(0, int(curve[-1, 0]), 1.0)
    xyz = np.column_stack(
        [np.interp(stations, curve[:, 0], col) for col in curve[:, 1:4].T]
    )
    heading = np.arctan2(
        *np.array(
            [
                np.interp(stations + 5, curve[:, 0], col)
                - np.interp(stations - 2, curve[:, 0], col)
                for col in curve[:, [2, 1]].T
            ]
        )
    )
    across = np.column_stack((np.sin(heading), -np.cos(heading)))
    offsets = [-12, 12, -21, 21]
    probes = xyz[None, :, :2] + across[None, :, :] * np.array(offsets)[:, None, None]
    z, _ = vc.verge_sites._surface(*terrain, probes.reshape(-1, 2))
    relative = z.reshape(len(offsets), -1) - xyz[:, 2]
    guide = np.interp(stations, curve[:, 0], curve[:, 7])
    timed = np.interp(np.interp(guide, road["s"], road["arc"]), axis[1], axis[0])
    _require(np.all(np.diff(timed) > 0), "Non-increasing inspection path")
    view = {
        "frame": model["frame"],
        "preview": sha(preview / "index.json"),
        "ride": sha(ride),
        "offsets": offsets,
        "timed": timed.round(3).tolist(),
        "height": [
            [round(float(v), 3) if np.isfinite(v) else None for v in row]
            for row in relative
        ],
    }
    write(out, view)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("manifest", "folder", "preview", "ride", "out"):
        parser.add_argument(field, type=Path)
    paths(**vars(parser.parse_args()))
