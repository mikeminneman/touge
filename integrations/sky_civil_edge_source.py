"""Recover every B43 roadside strip in the actual unmodified Detailed control."""

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from integrations import art_control
from integrations import growth_limits_source as native
from integrations import rail_occlusion as rail
from integrations import sky_verge_survey as v9
from scripts import growth_view as gv
from touge.acr import _require
from touge.project import sha

HOME = Path(".work/skyline/lab/civil-edge")
IR = Path(".work/acr/checks/85a6a4f4208c4d56b7610209066d4731/ir/TougeSkylinePilot")
SOURCE = Path("data/processed/skyline")
MESH = gv.DETAILED / "visuals.bin"
PINS = {
    IR
    / "stage.json": "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
    IR
    / "roadside-review.json": "57875c6a7c73be5333b756488e5061c8d437c324b69cb9e3525f0362eef59225",
    IR
    / "collision.glb": "eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56",
    MESH: gv.MESH,
    art_control.WEB
    / "timing.json": "814a447124b2f4f79b1561540d71b55a9ef72e8292208e26df78c8ac42880bcc",
}
SLOTS = {"blocks": 30, "cable": 31, "cap": 32, "curb": 33, "post": 34}
GROUND = (1, 5, 7, 8, 12, 13, 14)
UP = art_control.ORIGIN[2]
QUAD = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7]])


def section(slot):
    raw = np.memmap(MESH, dtype="u1", mode="r")
    vertices, faces, end = gv.section(memoryview(raw), slot, native.OFFSETS[slot])
    _require(
        end == native.OFFSETS[slot + 1] and gv.VERTEX.itemsize == 28,
        "Changed Detailed section",
    )
    return vertices, faces


def control():
    for path, pin in PINS.items():
        _require(sha(path) == pin, "Unregistered civil source " + path.name)
    idx = v9.registered()[0]
    _require(idx["mesh"] == gv.MESH == native.MESH, "Mesh mismatch")
    rows = json.loads((IR / "roadside-review.json").read_bytes())
    stage = json.loads((IR / "stage.json").read_bytes())
    _, features, fit = rail._registered(SOURCE, stage)
    _require(fit["frame"] == idx["frame"], "Survey frame changed")
    rails, posts, walls = rail._decode(stage, rows, features)
    links = rail._link_checks(rails, features, posts)
    _require((len(rails), len(posts), len(walls)) == (232, 1426, 17), "Missing assets")
    return stage, rows, features, links


def strips(stage):
    obj = stage["objects"]
    instances = {item["template"]: item["transform"] for item in obj["instances"]}
    runs = defaultdict(list)
    counts = defaultdict(int)
    lookup = {}
    for key in instances:
        spec = obj["templates"][key].get("acr_strip")
        if not spec or "touge_side_" not in spec["texture"]:
            continue
        name, high, low = rail._strip(obj, instances, key)
        corners = np.stack((high[:-1], high[1:], low[1:], low[:-1]), axis=1)
        xyz = corners[:, :, [0, 2, 1]] * [1, -1, 1] - [0, 0, UP]
        slot = SLOTS[name]
        a = counts[slot]
        counts[slot] += len(xyz)
        runs[slot].append(xyz)
        lookup[key] = (slot, a, counts[slot])
    mesh = {}
    worst = 0.0
    for slot, rows in runs.items():
        vertices, faces = section(slot)
        quads = vertices.reshape(-1, 8)
        guide = np.concatenate(rows)
        _require(
            len(quads) == len(guide)
            and np.array_equal(quads["xyz"][:, :4], quads["xyz"][:, 4:]),
            "Missing back faces",
        )
        _require(
            np.array_equal(
                faces.reshape(-1, 4, 3), QUAD + 8 * np.arange(len(quads))[:, None, None]
            ),
            "Unrecognised winding",
        )
        delta = np.linalg.norm(quads["xyz"][:, :4] - guide, axis=2)
        worst = max(worst, float(delta.max()))
        _require(worst < 0.001, "Unregistered strip order")
        mesh[slot] = quads
    return mesh, lookup, worst


def catalogue(rows, features, lookup):
    rails, walls = [], []
    for row in rows:
        if row["status"] != "placed":
            continue
        uid = row["id"]
        prop = features[uid]["properties"]
        parts = [lookup[f"{row['prefix']}_{i}"] for i in range(row["strips"])]
        record = {
            "id": uid,
            "side": uid.split("/")[4],
            "method": prop.get("method"),
            "manual": bool(prop.get("override")),
            "confidence": row["confidence"],
            "source_length_m": row["length_m"],
            "parts": parts,
        }
        if row["category"] == "guardrail":
            cables = [(j, k) for slot, j, k in parts if slot == 31]
            posts = [(j, k) for slot, j, k in parts if slot == 34]
            _require(
                len(cables) == 4
                and len(posts) == row["posts"]
                and all(k - j == 8 for j, k in posts),
                "Unmatched cable band",
            )
            _require(len({k - j for j, k in cables}) == 1, "Unequal cable lengths")
            record.update(
                bands=cables,
                posts=posts,
                adjustment_m=row["offset_max_m"],
                reference=row["segments"][0],
            )
            rails.append(record)
        else:
            _require(
                parts[0][0] == 33 and (len(parts) - 1) % 6 == 0, "Wrong wall system"
            )
            n = parts[0][2] - parts[0][1]
            _require(
                sum(b - a for s, a, b in parts if s == 30) == n, "Missing wall panel"
            )
            walls.append(record)
    _require((len(rails), len(walls)) == (232, 17), "Inconsistent runs")
    return rails, walls


def collision(stage):
    v, f, _ = rail._surface(IR / "collision.glb", stage["validation"])
    return v[:, [0, 2, 1]] * [1, -1, 1] - [0, 0, UP], f


def recover():
    stage, rows, features, links = control()
    mesh, lookup, worst = strips(stage)
    rails, walls = catalogue(rows, features, lookup)
    return (
        stage,
        mesh,
        rails,
        walls,
        {
            "links": links,
            "max_registration_m": worst,
            "not_placed": [
                {k: r.get(k) for k in ("id", "category", "status")}
                for r in rows
                if r["status"] != "placed"
            ],
        },
    )
