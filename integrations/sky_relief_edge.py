"""Study continuity between the regional landscape and the eight detail charts.

Off-line CPU proposal only. Never rewrite the approved page or alter previous UVs.
See the proof and transfer notes in .work/skyline/lab/relief.
"""

import json
from pathlib import Path

import numpy as np
import shapely as sh
from pyproj import Transformer
from scipy import ndimage as nd
from shapely.geometry import shape

from integrations import growth_hills_field as field
from integrations import sky_relief as rel
from integrations import sky_relief_review as review
from scripts.ground_survey import require
from touge.project import sha

MOE = Path(".work/brush-survey/data/raw/vegetation/2024-5-f13b787533eb.geojson")
PIN = "f7a5909029679eefccc2393f30f6130016112545e6beef7b218f9ca6c49b6750"
CREDIT = "現存植生図2024 (環境省生物多様性センター), processed by Touge. https://www.biodic.go.jp/copyright/terms_of_service.html"
EDGE = "dfe0740b95069a950629858d89f68773c02ea7494088a1ec41e1fc1c828d68c7"
FOOTPRINT = rel.CELL * np.sqrt(2.0)
MIN_ROAD = 110.0 + FOOTPRINT
P = rel.HOME


def observations():
    require(sha(rel.SOURCE) == review.SOURCE, "Unregistered sources")
    with np.load(rel.SOURCE) as source:
        data = dict(source)
    page = rel.paint(**data)
    require(
        rel.packet(page)[0] == review.read(P / "relief.json", review.CONFIG)["packet"],
        "Altered control",
    )
    return data, page


def zones():
    """Use unclipped original features. Never enlarge the earlier 100 m crop."""
    raw = review.read(MOE, PIN)
    require(
        len(raw["features"]) == 281 and not raw.get("exceededTransferLimit"),
        "Different MOE envelope",
    )
    project = Transformer.from_crs(4326, 6676, always_xy=True)
    forest = []
    for f in raw["features"]:
        if int(f["properties"]["凡例コード"]) in field.BROAD + field.PINE:
            forest.append(
                sh.make_valid(
                    sh.transform(
                        shape(f["geometry"]), project.transform, interleaved=False
                    )
                )
            )
    return sh.union_all(forest)


def historic(data, lower=MIN_ROAD):
    en = rel.grid() + rel.g.ORIGIN[:2]
    ids = (
        (data["ground"] < 6)
        & data["valid"]
        & ~data["blocked"]
        & (data["road"] >= lower)
        & (data["road"] < 225)
    )
    # Do not let even a bilinear footprint touch an adjacent historical class.
    area = zones().buffer(-(FOOTPRINT + 5))
    sh.prepare(area)
    out = np.zeros_like(ids)
    out[ids] = sh.contains_xy(area, *en[ids].T)
    return out


def masks(data, page, mapped, clearance=None):
    """Only strengthen well-supported bank cells. Tuple order is LP, then LP+historic."""
    require(
        mapped.shape == page.shape[:2] and mapped.dtype == bool, "Bad zone registration"
    )
    require(np.array_equal(rel.paint(**data), page), "Wrong page for this input")
    smooth = rel.sky.smooth
    road = data["road"]
    ground = data["ground"].astype(float)
    high = data["high"] / np.maximum(1.0, ground)
    y = data["y"].astype(float)
    ok = data["valid"] & ~data["blocked"] & (data["prior"] <= 0)
    ok[[0, -1]] = False
    ok[:, [0, -1]] = False
    margin = smooth(1.42, 3.2, nd.distance_transform_edt(ok))
    if clearance is None:
        band = (road >= MIN_ROAD) & (road < 225.0)
        ramp = smooth(MIN_ROAD, 178.0, road)
    else:
        require(
            clearance.shape == road.shape and np.isfinite(clearance).all(),
            "Invalid clearance grid",
        )
        band = (road >= 110.0) & (road < 225.0) & (clearance >= 110.05)
        ramp = smooth(110.05, 151.0, clearance)
    eligible = ok & band & (y >= 40.0) & (y <= 116.0)
    observed = eligible & (ground >= 8) & (high >= 0.56)
    history = eligible & mapped & (ground < 6) & (y >= 50.0) & (y <= 104.0)
    weight = (0.64 + 0.36 * ramp) * margin
    woody = weight * observed * (0.67 + 0.24 * smooth(0.56, 0.92, high))
    guessed = weight * history * 0.49
    tone = smooth(55.0, 124.0, y)
    colour = np.where(history, 0.15 + 0.85 * tone, 0.86 * (1.0 - high) + 0.14 * tone)
    result = []
    for support in (woody, np.maximum(woody, guessed)):
        candidate = np.rint(255 * np.stack([support, support * colour], axis=2)).astype(
            "u1"
        )
        active = candidate[:, :, 0] > page[:, :, 0]
        require(not np.any(active & ~(observed | history)), "Unsupported weight")
        out = page.copy()
        out[active] = candidate[active]
        result.append(out)
    return tuple(result)


def classify(uv):
    """Reject unknown atlas layouts rather than silently grading another island."""
    detail = ((uv >= [0.625, 0.125]) & (uv <= [0.875, 0.375])).all(axis=1)
    region = ((uv >= 0) & (uv < 0.5)).all(axis=1)
    require(np.all(region | detail), "Unknown terrain chart")
    return detail


def weight(page, xyz, uv, d, bridge):
    local = classify(uv)
    lookup = np.where(local[:, None], 0.0, uv) if bridge else uv
    return review.sample(page, xyz, lookup, d)


def compare(frame, source, page, bridge=True, sun=rel.sky.SUN):
    xyz, norm, d, uv = [frame[k] for k in ["xyz", "norm", "dist", "uv"]]
    v, t = weight(page, xyz, uv, d, bridge)
    return review.fine(source, xyz, norm, d, frame["eye"], sun, v, t)


def tile_summary(data, base, trial):
    changed = trial[:, :, 0] != base[:, :, 0]
    require(
        np.all(trial[:, :, 0] >= base[:, :, 0])
        and not np.any(changed & (data["blocked"] | ~data["valid"])),
        "Lost existing support or crossed hold",
    )
    return {
        "cells": int(changed.sum()),
        "ground_missing": int((changed & (data["ground"] < 6)).sum()),
        "min_clearance": float(data["road"][changed].min() - FOOTPRINT)
        if changed.any()
        else None,
        "packet": rel.packet(trial)[0],
    }


if __name__ == "__main__":
    params, old = observations()
    extra = historic(params)
    for candidate in masks(params, old, extra):
        print(json.dumps(tile_summary(params, old, candidate)))
