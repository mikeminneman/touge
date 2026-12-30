"""Move the reviewed Lake View display faces into the existing paved apron."""

import struct
from hashlib import sha256
from pathlib import Path

import numpy as np
import shapely as sh
from scipy.spatial import cKDTree

from integrations import art_control, toll_kerb
from integrations.neighbour_mesh_check import SECTION, VERTEX
from integrations.verge_sites import _mesh
from scripts import rally_controls
from scripts.scenery_trial import _stream
from touge.acr import _require

APRON = Path(".work/reviews/layby/event/apron.json")
PIN = "be238cadfdc7bcbef1eb35dab2f0cfad0e3d6a41cf8eb320ef3a3beb1a48e96b"


def read(raw, faces):
    xyz, tri, last = _stream(raw, 0, faces)
    _require(last == len(raw), "Trailing surface data")
    return np.frombuffer(raw, dtype=VERTEX, offset=7, count=len(xyz)), tri


def pack(rows, faces):
    xyz = rows["xyz"]
    limits = np.concatenate([xyz.min(0), xyz.max(0)]).astype("<f8")
    return b"".join(
        (
            SECTION,
            struct.pack("<I", len(rows)),
            rows.tobytes(),
            struct.pack("<I", faces.size),
            faces.astype("<u4", copy=False).tobytes(),
            limits.tobytes(),
            b"\1\1",
        )
    )


def match(target, xyz, faces):
    """Unique face assignment, including ordered 3D corners after placement."""
    lo, hi = target.min((0, 1)), target.max((0, 1))
    pts = xyz[faces[:, 0]]
    use = np.flatnonzero(np.all((pts >= lo - 0.001) & (pts <= hi + 0.001), axis=1))
    _require(len(use) >= len(target) > 0, "Missing apron candidates")
    centroids = xyz[faces[use]].mean(1)
    ds, index = cKDTree(centroids).query(target.mean(1), k=2)
    selected = use[index[:, 0]]
    _require(
        ds[:, 0].max() < 0.0002
        and ds[:, 1].min() > 0.0002
        and len(np.unique(selected)) == len(target),
        "Ambiguous apron binding",
    )
    q = xyz[faces[selected]]
    errors = np.min(
        [
            np.linalg.norm(np.roll(q, i, axis=1) - target, axis=2).max(1)
            for i in range(3)
        ],
        axis=0,
    )
    _require(errors.max() < 0.0002, "Displaced or reversed apron corner")
    return selected, float(errors.max() * 1000)


def transfer(rows, tri, apron, old, selected):
    _require(
        len(np.unique(selected)) == len(selected) > 0
        and min(selected) >= 0
        and max(selected) < len(tri),
        "Invalid apron selection",
    )
    moved = tri[selected]
    keep = np.ones(len(tri), bool)
    keep[selected] = False
    src = np.unique(moved)
    new = rows[src].copy()
    # Preserve the stage's 4 m repeat. Use one integer offset on this whole bay.
    uv = new["xyz"][:, :2] / 400
    new["uv"] = (uv - np.rint(uv.mean(0))).astype("<f4")
    new["colour"] = 0xFFFFFFFF
    _require(
        np.max(abs(new["uv"])) < 8 and (new["uv"] != 0).all(), "Unsupported apron UV"
    )
    added = np.searchsorted(src, moved) + len(apron)
    remain = tri[keep]
    # Only retire vertices made redundant by this move. Preserve every unrelated
    # row, including unused entries in the already reviewed mixed section.
    used = np.ones(len(rows), bool)
    used[src] = False
    used[remain] = True
    remap = np.cumsum(used, dtype="<u4") - 1
    mixed = pack(rows[used], remap[remain])
    paved = pack(np.concatenate((apron, new)), np.vstack([old, added]))
    a, t = read(mixed, len(remain))
    b, p = read(paved, len(old) + len(selected))
    _require(
        np.array_equal(a, rows[used])
        and np.array_equal(np.flatnonzero(used)[t], remain)
        and np.array_equal(b[: len(apron)], apron)
        and np.array_equal(p[: len(old)], old)
        and np.array_equal(b["xyz"][p[len(old) :]], rows["xyz"][moved]),
        "Apron remap changed geometry",
    )
    return mixed, paved


def bake(mixed, apron, source=APRON):
    info = art_control._json(source, PIN)
    folder = art_control.WEB / "history/b43"
    index = art_control._json(
        folder / "index.json",
        "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58",
    )
    _require(
        info["frame"] == index["frame"] == art_control.FRAME
        and len(info["ids"]) == 334
        and info["sha256"]
        == next(m["sha256"] for m in index["meshes"] if m["name"] == "ground"),
        "Wrong parking plan",
    )
    points, faces = _mesh(folder, index, "ground")
    vertices, tri = read(mixed, 978463)
    paving, prior = read(apron, 71189)
    xyz = art_control.local(
        vertices["xyz"], dict(**toll_kerb.PLACEMENT, ground_offset_m=0)
    )
    selected, error = match(points[faces[info["ids"]]], xyz, tri)
    footprint = sh.union_all(sh.polygons(xyz[tri[selected], :2]))
    placements = rally_controls.pinned(
        rally_controls.REVIEW / "survey.json", rally_controls.SURVEY
    )["placements"]
    crew = [
        sh.Polygon(item["footprint"])
        for item in placements
        if item["window"] == "layby"
    ]
    _require(
        len(crew) == 3
        and footprint.is_valid
        and abs(footprint.area - info["area_m2"]) < 0.001
        and all(
            footprint.contains(q) and footprint.boundary.distance(q) > 1.92
            for q in crew
        ),
        "Changed parking support",
    )
    out = transfer(vertices, tri, paving, prior, selected)
    return *out, {
        "faces": len(selected),
        "area_m2": float(footprint.area),
        "min_margin_m": min(footprint.boundary.distance(q) for q in crew),
        "max_match_mm": error,
        "selection": sha256(selected.astype("<u4").tobytes()).hexdigest(),
    }
