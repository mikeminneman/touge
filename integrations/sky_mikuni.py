"""Separate local material-only trial for the two Mikuni viewpoint bays.

Observed outlines in EPSG:6676 east/north metres, private output in B43
east/north metres. No changes to the stage, civil hold or vegetation layer.
"""

import argparse
import hashlib
import json
import zlib
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.ndimage import distance_transform_edt, label
from scipy.spatial import cKDTree

from integrations import growth_limits as limits
from integrations import growth_limits_lawn_sites as laser
from integrations import growth_limits_parking as parking
from integrations import growth_limits_selective as selective
from integrations import sky_soil
from touge import survey
from touge.acr import _require
from touge.project import sha

LAB = sky_soil.LAB.parent / "mikuni"
WEB = sky_soil.sky_tufts.wind.WEB
ORIGIN = np.array([500.0, -4651.0])
FRAME = np.array(parking.civil.art_control.ORIGIN[:2])
CELL = 0.1
SIZE = (896, 1280)
PIN = "38a698f23d36d1c3f7eb7816574bef2c69f6ef638b4eed08e1f5052cd31c6109"
IMAGES = {
    "08MF8088": "8f0ec8c9efd2be4f2eaa2663ca3a45dfc73bd38a2085febfd568173d8596ca83",
    "08MF8089": "1d81ed8e3367dea174844d37ca70f8523d07d9ca51ad027473d4956da33f9d23",
    "08MF8098": "c266437b2349cb0471eda91fcd33b0c011d1ce8c02f64fb199a6c0da881f94db",
    "08MF8099": "022aed80bd4050ced12d2108537bb8f5ffd285b686a89fb830399b9f4674eb62",
}
# FY2019 orthophoto interpretation. Pixel-edge coordinates of the local
# 20 cm analysis window, NW=(43530,-86625). The return (roadward) arc
# terminates inside the already paved ribbon so there is no green seam.
# The shader may only ever affect the two original ground materials.
NORTH = [
    (451, 374),
    (460, 359),
    (472, 332),
    (481, 301),
    (489, 271),
    (499, 230),
    (502, 222),
    (513, 215),
    (526, 209),
    (542, 204),
    (556, 203),
    (566, 206),
    (579, 214),
    (599, 233),
    (622, 251),
    (636, 254),
    (655, 250),
    (613, 273),
    (574, 296),
    (543, 321),
    (520, 344),
    (493, 371),
    (466, 403),
    (444, 403),
]
SOUTH = [
    (411, 446),
    (393, 463),
    (370, 477),
    (347, 485),
    (314, 493),
    (283, 501),
    (256, 511),
    (243, 518),
    (233, 530),
    (227, 542),
    (224, 552),
    (226, 580),
    (230, 600),
    (234, 620),
    (245, 650),
    (256, 675),
    (266, 699),
    (275, 715),
    (288, 729),
    (300, 736),
    (317, 744),
    (332, 749),
    (361, 760),
    (376, 769),
    (384, 779),
    (386, 714),
    (386, 645),
    (390, 579),
    (395, 544),
    (405, 500),
    (431, 445),
]
# Retain the full conspicuous central object including the visible surround.
ISLAND = (312, 586)
ISLAND_RADIUS = 3.90


def local(px):
    return np.asarray(px, float) * [0.2, -0.2] + [43530.0, -86625.0] - FRAME


def outlines():
    island = sh.Point(local(ISLAND)).buffer(ISLAND_RADIUS, quad_segs=48)
    a, b = sh.Polygon(local(NORTH)), sh.Polygon(local(SOUTH))
    _require(
        a.is_valid and b.is_valid and a.disjoint(b) and b.contains(island),
        "Changed Mikuni outlines",
    )
    return {"north": a, "south": b - island}, island


def controls(area):
    """Read registered civil protections including the original access reserve."""
    doc = json.loads(limits._verified(limits.ROOT / "manifest.json", limits.MANIFEST))
    _require(
        doc["mesh"] == parking.civil.MESH and doc["frame"] == limits.FRAME,
        "Wrong Mikuni frame",
    )
    groups = {"reserve": [], "mapped": [], "blocks": [], "road": [], "aisle": []}
    for item in doc["layers"]:
        name = item["reason"]
        if name in ("mowing", "lot_reserve", "wire", "path"):
            continue
        # The mapped access is a paved aisle inside the southern bay.
        # Check its overlap separately. It remains excluded for all roots.
        kind = (
            "reserve"
            if name == "turnout"
            else "mapped"
            if name == "mapped_parking"
            else "aisle"
            if name == "branch"
            else "road"
            if name in ("road", "edge", "paint", "deck", "apron")
            else "blocks"
        )
        raw = limits._verified(limits.ROOT / item["file"], item["sha256"])
        s = sh.from_wkb([bytes.fromhex(x) for x in raw.decode("ascii").splitlines()])
        groups[kind].extend(s[sh.dwithin(s, area, 1.0)])
    result = {k: sh.union_all(items) for k, items in groups.items()}
    _require(
        not result["mapped"].is_empty and not result["reserve"].is_empty,
        "Missing turnout registration",
    )
    _, openings, _ = selective.profile()
    _require(area.disjoint(openings), "Existing opening conflicts with Mikuni")
    return result


def images(codes):
    files = []
    _require(set(codes) == set(IMAGES), "Unexpected ground survey coverage")
    for code in sorted(codes):
        f = Path("data/raw/2019/LP/Ortho/08/MF/80") / (code + ".zip")
        _require(sha(f) == IMAGES[code], "Wrong Mikuni orthophoto")
        files.append(f)
    return files


def grade(xy, ground):
    """Measure actual class-2 laser support and reject unsupported corners."""
    distance, i = cKDTree(ground[:, :2]).query(xy, k=5)
    slope = np.ptp(ground[i, 2], axis=1)
    return (distance[:, -1] <= 1.20) & (slope <= 0.45), distance[:, -1]


def grid():
    i, j = np.meshgrid(np.arange(SIZE[0]), np.arange(SIZE[1]))
    return ORIGIN + CELL * (0.5 + np.stack((i, j), axis=-1))


def alpha(pick):
    # A half-metre soft edge restricted to the retained footprint.
    dist = distance_transform_edt(pick)
    t = np.clip((dist - 0.15) / 5.5, 0, 1)
    return np.rint(255 * t * t * (3 - 2 * t)).astype("u1")


def adjacent(pick):
    """Keep isolated single texels out of the proposal, without filling holes."""
    regions, _ = label(pick)
    counts = np.bincount(regions.ravel())
    return pick & (counts[regions] > 1)


def retain(mask, area, island, blocks):
    _require(
        mask.shape == SIZE[::-1]
        and mask.dtype == np.uint8
        and not mask[[0, -1]].any()
        and not mask[:, [0, -1]].any(),
        "Invalid display footprint",
    )
    shape = parking.pixels(mask != 0, ORIGIN)
    _require(
        shape.is_valid
        and shape.within(area)
        and shape.disjoint(island)
        and shape.disjoint(blocks),
        "Mikuni spill or obstruction",
    )
    _require(
        abs(shape.area - np.count_nonzero(mask) * 0.01) < 1e-6, "Mikuni area mismatch"
    )
    return shape


def render():
    shapes, island = outlines()
    area = sh.union_all(list(shapes.values()))
    limits_ = controls(area)
    available = limits_["reserve"] | limits_["mapped"]
    allowed = (area & available) - limits_["blocks"].buffer(0.10)
    safe = allowed.buffer(-0.072)
    xy = grid()
    pick = sh.contains_xy(safe, xy[:, :, 0], xy[:, :, 1])
    samples, classes, codes = laser.materials(area)
    survey_xy = xy[pick]
    ok, distance = grade(survey_xy, samples[classes == 2])
    rgb = survey.orthophoto(images(codes), survey_xy + FRAME).astype(float)
    neutral = (rgb.mean(1) > 95) & (np.ptp(rgb, axis=1) <= 28)
    _require(
        np.isfinite(rgb).all() and neutral.mean() > 0.85, "Low orthophoto agreement"
    )
    # Require nearby neutral evidence. Hold coloured islands and borders.
    near_neutral = cKDTree(survey_xy[neutral]).query(survey_xy)[0] <= 0.31
    candidates = pick.copy()
    pick[pick] = ok & near_neutral
    mask = alpha(adjacent(pick))
    _require(label(mask > 0)[1] == 2, "Disconnected ground at Mikuni")
    shape = retain(mask, allowed, island, limits_["blocks"])
    report = {
        "ground_class_2": int((classes == 2).sum()),
        "source_codes": codes,
        "candidates": len(ok),
        "unsupported": int((~ok).sum()),
        "unverified": int((~near_neutral).sum()),
        "isolated": int(pick.sum() - (mask > 0).sum()),
        "fifth_m_p95": round(float(np.percentile(distance, 95)), 3),
        "neutral_fraction": float(neutral.mean()),
        "components": int(label(mask > 0)[1]),
        "island_m2": island.area,
        "island_centre_local_en": local(ISLAND).tolist(),
        "island_clearance_m": shape.distance(island),
        "bays": {},
    }
    for name, poly in shapes.items():
        q = shape & poly
        report["bays"][name] = {
            "area_m2": q.area,
            "measured_outline_m2": poly.area,
            "mapped_m2": (q & limits_["mapped"]).area,
            "turnout_m2": (q & limits_["reserve"]).area,
            "behind_road_m2": (q & limits_["road"]).area,
            "within_access_reserve_m2": (q & limits_["aisle"]).area,
        }
    # Relative brightness only. Neither photo exposure nor 2019 colour
    # is a calibrated material reflectance. Do not copy imagery to the map.
    accepted = (mask > 0)[candidates]
    values = rgb[accepted].mean(1)
    chosen = survey_xy[accepted]
    north = chosen[:, 1] > -4576
    radius = np.linalg.norm(chosen - local(ISLAND), axis=1)
    report["median_rgb8_mean"] = {
        name: round(float(np.median(values[use])), 2)
        for name, use in (
            ("north", north),
            ("south", ~north),
            ("island_3.9_to_5", radius < 5),
            ("island_7_to_10", (radius >= 7) & (radius < 10)),
        )
    }
    report["above_220"] = int((values > 220).sum())
    # A static delineator projects into the northern bay at timed 6880.
    # Record nearby returns only. Narrow posts can fall between shots.
    centre = np.asarray([563.81754437, -4554.30393339])
    seen = np.linalg.norm(samples[:, :2] - centre, axis=1)
    report["delineator"] = {}
    for reach in (0.25, 0.5, 1.0):
        inside = seen < reach
        report["delineator"][str(reach)] = {
            "all": int(inside.sum()),
            "ground": int((classes[inside] == 2).sum()),
            "range_z": round(float(np.ptp(samples[inside, 2])), 3)
            if inside.any()
            else None,
        }
    return mask, report


def report_slots(meta, mask):
    shapes, island = outlines()
    full = parking.pixels(mask > 0, ORIGIN)
    region = sh.box(*full.bounds)
    stats = {k: {} for k in shapes}
    for record in meta["terrain"]:
        x, y, _, u, v, _ = record["box"]
        if not region.intersects(sh.box(x, y, u, v)):
            continue
        for slot, pts, indices in sky_soil.triangles(record):
            p = pts["xyz"][indices, :2]
            lo = np.min(p, axis=1)
            hi = np.max(p, axis=1)
            valid = ((hi >= ORIGIN) & (lo <= ORIGIN + np.array(SIZE) * CELL)).all(1)
            if not valid.any():
                continue
            projected = sh.convex_hull(sh.multipoints(p[valid]))
            tree = sh.STRtree(projected)
            for name, area in shapes.items():
                q = full & area
                subset = projected[tree.query(q, predicate="intersects")]
                if len(subset):
                    cut = sh.intersection(subset, q)
                    a = sh.area(cut)
                    if a.max() < 1e-9:
                        continue
                    entry = stats[name].setdefault(
                        str(slot), {"faces": 0, "area_m2": 0.0}
                    )
                    entry["area_m2"] += float(a.sum())
                    entry["faces"] += int((a > 1e-9).sum())
    for name, slots in stats.items():
        touched = sum(d["area_m2"] for k, d in slots.items() if int(k) in sky_soil.SOFT)
        _require(
            0 < touched <= (full & shapes[name]).area + 0.001 and full.disjoint(island),
            "Unverified ground overlay",
        )
    return stats


def encode(meta, mask):
    data = mask.tobytes()
    packet = zlib.compress(data, 3)
    entry = {
        "file": hashlib.sha256(packet).hexdigest() + ".bin",
        "size": len(data),
        "bytes": len(packet),
        "compressed": True,
    }
    doc = {
        "id": meta["id"],
        "mesh": meta["mesh"],
        "frame": meta["frame"],
        "version": 1,
        "origin": ORIGIN.tolist(),
        "size": list(SIZE),
        "cell": CELL,
        "mask": entry,
        "raw": hashlib.sha256(data).hexdigest(),
        "island": local(ISLAND).tolist(),
        "radius": ISLAND_RADIUS,
        "cells": int(np.count_nonzero(mask)),
    }
    return doc, packet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--publish", action="store_true", help="Register the two local viewer files"
    )
    args = parser.parse_args()
    LAB.mkdir(exist_ok=True, parents=True)
    meta = sky_soil.registration()
    mask, report = render()
    report["sections"] = report_slots(meta, mask)
    doc, packet = encode(meta, mask)
    (LAB / "Mikuni.r8").write_bytes(mask.tobytes())
    for name, result in (("survey", report), ("lab-mikuni", doc)):
        (LAB / f"{name}.json").write_text(
            json.dumps(result, indent=2, allow_nan=False) + "\n",
            encoding="utf8",
            newline="\n",
        )
    print(report, doc, sha(LAB / "lab-mikuni.json"), flush=True)
    if args.publish:
        _require(sha(LAB / "lab-mikuni.json") == PIN, "Unregistered Mikuni output")
        for name, data in (
            (doc["mask"]["file"], packet),
            ("lab-mikuni.json", (LAB / "lab-mikuni.json").read_bytes()),
        ):
            target = WEB / name
            if target.exists():
                _require(target.read_bytes() == data, "Conflicting local study")
            else:
                tmp = LAB / (name + ".tmp")
                tmp.write_bytes(data)
                tmp.rename(target)


if __name__ == "__main__":
    main()
