"""Forecast the pinned builder's service park from a local survey text or build report.

No game files or installation required. The input dimensions are rounded, so
the actual packaged stage still needs the report checks in touge.preview.
"""

import argparse
import json
import math
import re
from pathlib import Path

import numpy as np
import shapely
from shapely.affinity import affine_transform

from . import survey, terrain_ir
from .preview import _require, _rotation, pad_coverage

BOX = re.compile(r"X (-?\d+)\.\.(-?\d+), Y (-?\d+)\.\.(-?\d+)")
PARK = re.compile(r"^==== ([A-Za-z]+ServicePark)\s*$")
TARGET = re.compile(r"^target point \(([-.\d]+), ([-.\d]+),")


def templates(text):
    """Read dimension summaries only. Skip actor details and asset references."""
    if text.lstrip().startswith("{"):
        park = json.loads(text)["service_park"]
        position = park["placement"]
        t = np.array([float(x) for x in position["translation_m"].split(",")])
        target = np.array([float(x) for x in position["target_point_m"].split(",")])
        local = (target - t)[:2] @ _rotation(-position["yaw_deg"])
        name = park["level"].split("/")[-1]
        box = BOX.search(park["pad_local_m"])
        _require(box, "Unrecognised park bounds")
        return {name: (local, list(map(float, box.groups())))}

    found = {}
    name = None
    for raw in text.splitlines():
        line = raw.strip()
        if m := PARK.match(line):
            name = m[1]
        elif name and (target := TARGET.match(line)) and (box := BOX.search(line)):
            found[name] = (
                np.array(list(map(float, target.groups()))),
                list(map(float, box.groups())),
            )
            name = None
    _require(found, "No service-park-survey summaries or service park report found")
    return found


def predict(gates, theta, target, box):
    """Reproduce the first feasible 5 m radius, 15° bearing and 15° pad yaw.

    Geometry follows the placement order in the pinned ServicePark.MakePlan.
    Work relative to the first gate to avoid depending on world translation.
    """
    lo, hi = np.asarray(box).reshape(2, 2).T
    _require(
        np.all(lo < hi) and np.all((target >= lo) & (target <= hi)), "Invalid local pad"
    )
    turns = np.arange(0, 360, 15)
    inv = np.stack([_rotation(-a) for a in turns])
    directions = np.column_stack((np.cos(np.radians(turns)), np.sin(np.radians(turns))))
    offsets = (gates - gates[0]) @ _rotation(-theta)

    def clear(xy):
        delta = np.maximum(np.maximum(lo - xy, xy - hi), 0)
        return np.sum(delta**2, axis=-1) >= 50**2

    for radius in range(25, 1001, 5):
        # Prune poses where even the very first gate pierces the 50 m setback.
        first = target - np.einsum("pi,yij->pyj", radius * directions, inv)
        for bearing, yaw in np.argwhere(clear(first)):
            offset = radius * directions[bearing]
            if clear((offsets - offset) @ inv[yaw] + target).all():
                corners = np.array(
                    [[lo[0], lo[1]], [hi[0], lo[1]], [hi[0], hi[1]], [lo[0], hi[1]]]
                )
                centre = gates[0] + offset @ _rotation(theta)
                pad = centre + (corners - target) @ _rotation(theta + turns[yaw])
                return shapely.Polygon(pad), shapely.Point(centre), int(turns[yaw])
    raise ValueError("No feasible pad within 1 km of the first gate")


def forecast(stage, angle, terrain, faces, names):
    gates = np.array(
        [g[k] for g in stage["gates"] for k in ("crossing", "left", "right")]
    )[:, [0, 2]]
    origin = stage["coordinates"]["origin"]
    _require(origin["crs"] == "EPSG:6676", "Expected EPSG:6676 survey coordinates")
    results = []
    for name, (target, box) in names.items():
        pad, point, yaw = predict(gates, angle, target, box)
        coverage, supported = pad_coverage(pad, point, terrain, faces)
        projected = affine_transform(
            pad, [1, 0, 0, -1, origin["easting"], origin["northing"]]
        )
        # The actual ground blends out for another 40 m. Leave wiggle room for
        # the provider-edge inset, metres-rounded box and clipping at the shell.
        distance = np.linalg.norm(
            np.array(pad.exterior.coords) - gates[0], axis=1
        ).max()
        results.append(
            {
                "park": name,
                "estimated_pad_coverage": round(coverage, 4),
                "target_supported": supported,
                "target_ir_xz_m": next(iter(point.coords)),
                "yaw_deg": yaw,
                "pad_ir_xz_m": list(pad.exterior.coords)[:-1],
                "reach_from_first_gate_with_blend_m": math.ceil(distance + 43),
                "tiles_with_blend": sorted(survey.tiles(projected.buffer(43))),
            }
        )
    return sorted(
        results,
        key=lambda x: (
            not x["target_supported"],
            -x["estimated_pad_coverage"],
            len(x["tiles_with_blend"]),
            x["reach_from_first_gate_with_blend_m"],
        ),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("fit", type=Path)
    p.add_argument("survey", type=Path)
    args = p.parse_args()
    fit = json.loads(args.fit.read_bytes())
    matches = [
        s
        for s in fit["stages"]
        if s["stage"] == args.prepared.name and s["status"] == "ok"
    ]
    _require(
        len(matches) == 1, "Need one successful stage-fit result for this prepared IR"
    )
    stage, doc, raw = terrain_ir._read(args.prepared)
    _require(
        matches[0]["gates"] == len(stage["gates"]), "Gate count changed since stage-fit"
    )
    terrain, faces = terrain_ir._arrays(doc, raw, 1, terrain_ir.GRASS)
    result = forecast(
        stage,
        matches[0]["theta_deg"],
        terrain,
        faces,
        templates(args.survey.read_text(encoding="utf-8-sig")),
    )
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
