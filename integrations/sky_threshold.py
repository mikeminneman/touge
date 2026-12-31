"""Optional 10 cm grit wash on surveyed Skyline thresholds. No mesh or parking edit."""

import json
import zlib
from hashlib import sha256
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.ndimage import distance_transform_edt, gaussian_filter, label
from scipy.spatial import cKDTree

from integrations import sky_verge as verge
from integrations import sky_verge_survey as src
from integrations.growth_parking_view import PIN, SOURCE
from scripts import growth_view as gv
from touge.acr import _require

OUTPUT = Path(".work/skyline/lab/mid-weather/threshold")
WIDTH, HEIGHT, OLD_ROWS = 380, 1180, 600
# Local east, north in metres, width, height, column and row in texels.
LAYOUT = (
    (64, -423, 300, 340, 0, 600),
    (2970, -8084, 220, 240, 0, 940),
    (3015, -8126, 160, 240, 220, 940),
)
# Review windows in forward, left metres about guide 715 and 12939.
# The shoulder in front of the second office at Minami has no approved window.
WINDOWS = ((-4.0, 2.64, 9.0, 8.6), (-30.75, 4.1, -15.4, 10.8), (32.0, 11.0, 40.2, 15.3))
# Preserve all earlier Hakone equipment holds plus the small raised bank,
# foreground vehicle and obscured ground around the Minami service bays.
KEEP = {
    "hakone": (*verge.KEEP_OUT["hakone"], (3.0, 4.0, 7.1, 6.1), (9.0, 2.0, 14.5, 5.9)),
    "minami": (
        (-20.0, 9.0, 3.5, 25.0),
        (-15.0, 6.0, -2.0, 11.0),
        (-30.6, 13.0, -20.0, 24.0),
        (0.0, 11.0, 12.0, 17.0),
        (18.7, 10.0, 25.0, 17.0),
        (29.0, 14.9, 34.0, 17.0),
    ),
}


def screen(xy, uv, groups, name):
    """The entire texel must be in a turnout and outside previous physical holds."""
    points = sh.points(xy)
    tree = groups["turnout"]
    box = sh.box(*xy.min(0), *xy.max(0))
    area = sh.union_all(tree.geometries[tree.query(box)])
    safe = sh.contains_xy(area.buffer(-verge.RADIUS), *xy.T)
    for role, tree in groups.items():
        if role == "turnout":
            continue
        gap = 2.0 if role in ("event", "gantry", "parking") else verge.PADDING
        hits = tree.query(points, predicate="dwithin", distance=gap + verge.RADIUS)[0]
        safe[hits] = False
    cover = sh.union_all([sh.box(*bounds) for bounds in KEEP[name]])
    return safe & ~sh.dwithin(sh.points(uv), cover, verge.RADIUS + verge.PADDING)


def eligible(plane, lp, rgb, fifth):
    fit, plant, neutral = verge.evidence({"plane": plane, "lp": lp, "rgb": rgb})
    return (
        fit
        & neutral
        & ~plant
        & (fifth <= 1.2)
        & (lp[:, 8] + lp[:, 9] <= 2)
        & (np.linalg.norm(plane[:, :2], axis=1) < 0.22)
        & (np.ptp(rgb.astype(float), axis=1) < 45)
    )


def wash(selection):
    """Soften inward only. A one-pixel obstruction always keeps its old material."""
    group, _ = label(selection)
    allowed = selection & (np.bincount(group.ravel())[group] >= 24)
    strength = np.minimum(distance_transform_edt(allowed) / 4.0, 1.0) ** 0.7
    confidence = strength * gaussian_filter(allowed.astype(float), 2.2)
    return np.where(allowed, np.rint(255 * confidence), 0).astype("u1")


def page(k, idx, docs, groups, plan, openings):
    name = "minami" if k else "hakone"
    station = plan["stations"][name]
    centre = np.asarray(station["anchor_xy"])
    basis = np.asarray(station["forward_left"])
    x, y, w, h, _, _ = LAYOUT[k]
    grid = np.stack(np.meshgrid(np.arange(w), np.arange(h)), axis=-1)
    grid = [x, y] + (grid + 0.5) * src.PIXEL
    local = (grid - centre) @ basis.T
    window = sh.box(*WINDOWS[k]).buffer(-verge.RADIUS)
    keep = sh.contains_xy(window, local[..., 0], local[..., 1])
    xy = grid[keep]
    _require(len(xy) > 200, "Missing threshold coverage")
    area = sh.box(*xy.min(0), *xy.max(0))
    plane = src.surface(idx, xy, area.bounds)
    cloud, classes, sheets = src.lawn.materials(area)
    photos = src.parking.sources(sheets)
    ground = cloud[classes == 2]
    raised = cloud[classes == 1]
    _require(min(len(ground), len(raised)) >= 48, "Missing threshold survey")
    lp = src.support(xy, ground, raised)
    fifth = cKDTree(ground[:, :2]).query(xy, k=5)[0][:, -1]
    rgb = src.survey.orthophoto(photos, (xy + src.ac.ORIGIN[:2])[:, None, :])[:, 0]
    safe = screen(xy, local[keep], groups, name)
    safe &= ~src.rectangles(xy, docs)
    valid = eligible(plane, lp, rgb, fifth) & safe
    selected = np.zeros(keep.shape, bool)
    selected[keep] = valid
    result = wash(selected)
    live = result[keep] > 0
    _require(live.any() and not (live & ~valid).any(), "Invalid shoulder treatment")
    shape = src.parking.pixels(result > 0, (x, y))
    _require(shape.disjoint(openings), "Threshold reaches a reserved turf opening")
    cover = sh.union_all(
        np.concatenate(
            [
                sh.polygons(v["xyz"][f, :2])
                for _, v, f in src.triangles(idx, shape.bounds, {1, 12})
            ]
        )
    )
    _require(cover.covers(shape), "Threshold left the displayed terrain")
    stats = {
        "name": name,
        "sheets": sheets,
        "cells": int(live.sum()),
        "max_fifth_ground_m": float(fifth[live].max()),
        "median_grade": float(np.median(np.linalg.norm(plane[live, :2], axis=1))),
        "max_ground_delta_m": float(abs(plane[live, 2] - lp[live, 6]).max()),
        "median_rgb": np.median(rgb[live], axis=0).tolist(),
    }
    return result, stats


def pack(original, pages):
    _require(
        len(original) == WIDTH * OLD_ROWS and len(pages) == len(LAYOUT),
        "Wrong original plaza or page count",
    )
    atlas = np.zeros((HEIGHT, WIDTH), "u1")
    atlas[:OLD_ROWS] = np.frombuffer(original, "u1").reshape(OLD_ROWS, WIDTH)
    for (_, _, w, h, i, j), page in zip(LAYOUT, pages, strict=True):
        _require(
            page.dtype == np.uint8
            and page.shape == (h, w)
            and 0 <= i <= WIDTH - w
            and OLD_ROWS <= j <= HEIGHT - h,
            "Wrong threshold page",
        )
        atlas[j : j + h, i : i + w] = page
    raw = atlas.tobytes()
    _require(raw.startswith(original), "Changed Minami plaza")
    return raw


def build():
    idx, _, docs = src.registered()
    plan = json.loads(gv.checked(SOURCE / "parking.json", PIN))
    parent = docs["areas"][1]
    _require(
        parent["size"] == [WIDTH, OLD_ROWS] and docs["cell"] == 0.1,
        "Changed Minami layout",
    )
    original = src.packet(parent["packet"])
    _require(
        original
        == gv.checked(SOURCE / "minami.r8", plan["stations"]["minami"]["sha256"]),
        "Changed Minami source",
    )
    groups = verge.holds()
    _, _, openings = src.parking.private_holds()
    samples = [page(i, idx, docs, groups, plan, openings) for i in range(len(LAYOUT))]
    raw = pack(original, [p for p, _ in samples])
    payload = zlib.compress(raw, 9)
    name = sha256(payload).hexdigest() + ".bin"
    doc = {
        "schema": 1,
        "id": idx["id"],
        "frame": idx["frame"],
        "mesh": idx["mesh"],
        "base": src.FILES["hardstanding.json"],
        "south": parent["packet"]["file"],
        "cell": src.PIXEL,
        "layout": LAYOUT,
        "packet": {
            "file": name,
            "bytes": len(payload),
            "size": len(raw),
            "compressed": True,
        },
    }
    return doc, payload, [info for _, info in samples]


def main():
    doc, payload, notes = build()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, data in (
        (doc["packet"]["file"], payload),
        ("lab-threshold.json", gv.encode(doc)),
        ("evidence.json", gv.encode(notes)),
    ):
        path = OUTPUT / name
        if path.exists():
            _require(path.read_bytes() == data, "Different threshold review exists")
        else:
            with path.open("xb") as file:
                file.write(data)
        print(name, sha256(data).hexdigest())
    print(doc, notes)


if __name__ == "__main__":
    main()
