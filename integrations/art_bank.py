"""Verify an optional material fade and an independent historical habitat study.

Inputs are frozen references. Write compact local viewer attributes only.
"""

import hashlib
import json
import os
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from PIL import Image

from integrations import art_review as ar
from integrations import art_vista as av
from scripts import ground_survey as gs
from scripts.ground_survey import require
from touge import art_transition as at
from touge import bank_detail, ground_art, ground_finish, survey, visual_relief
from touge.project import sha

SETTINGS = Path("routes/skyline.art-bank.toml")
HOME = ar.WEB / "art-bank"


def habitat(cfg):
    areas = ar.pinned(Path(cfg["file"]), cfg["digest"])
    require(
        areas["type"] == "FeatureCollection"
        and len(areas["features"]) == 64
        and areas["license"]
        == "https://www.biodic.go.jp/copyright/terms_of_service.html",
        "Incomplete historical crop",
    )
    (item,) = [p for p in areas["features"] if p["properties"]["fid"] == cfg["fid"]]
    label = item["properties"]
    require(
        (label["code"], label["source_year"], label["legend"])
        == (cfg["code"], cfg["year"], cfg["legend"]),
        "Unexpected historical vegetation code",
    )
    geom = sh.transform(
        sh.geometry.shape(item["geometry"]), survey.FWD.transform, interleaved=False
    )
    require(geom.is_valid and geom.area > 0, "Invalid projected vegetation polygon")
    return geom, areas["source"], areas["license"]


def read(directory, model, name):
    (item,) = [r for r in model["terrain"] if r["key"] == name]
    file = directory / item["file"]
    require(
        sha(file) == item["sha256"] and file.stat().st_size == item["bytes"],
        "Changed terrain preview",
    )
    count = item["vertices"]
    fmt = np.dtype([("xyz", "<f4", 3), ("norm", "i1", 4), ("mix", "u1", 4)])
    points = np.fromfile(file, fmt, count=count)
    faces = np.fromfile(file, "<u4", offset=count * fmt.itemsize).reshape(-1, 3)
    require(
        fmt.itemsize == 20
        and len(faces) == item["faces"]
        and not points["norm"][:, 3].any()
        and len(points) == count
        and int(faces.max()) < count,
        "Incorrect packed surface",
    )
    return points, faces


def generate(output):
    cfg = tomllib.loads(SETTINGS.read_text(encoding="utf-8"))
    directory = ar.WEB / "art-pass" / cfg["ground"]
    model = ar.pinned(directory / "index.json", cfg["index"])
    rules, _scene, road, _drive, _finish, holds = ar.bind()
    require(
        cfg["frame"] == model["frame"] == rules["frame"]
        and model["release"] == rules["release"]
        and model["summary"]["rules"] == sha(ar.RECIPE)
        and model["id"] == cfg["ground"]
        and model["registration"] == rules["pin"]["mesh"],
        "Wrong ground study",
    )
    grid, field, reg = gs.reopen(ar.SURVEY, "skyline", gs.folder("skyline"))
    require(reg["cache_sha256"] == rules["pin"]["evidence"], "Stale bank evidence")
    a, f = read(directory, model, "mixed")
    b, g = read(directory, model, "rock")
    v = np.concatenate([a, b])
    xyz, inverse = np.unique(v["xyz"], axis=0, return_inverse=True)
    inverse = inverse.ravel()
    unwrapped = np.vstack([f, g + len(a)])
    faces = inverse[unwrapped]
    used = np.zeros(len(v), bool)
    used[unwrapped.ravel()] = True
    unique = np.zeros(len(xyz), bool)
    unique[faces.ravel()] = True
    require(unique.sum() == model["summary"]["welded"], "Unexpected seam registration")
    _data, info, _lake, pts, _preview = av.register()
    rim = pts[: info["rim_vertices"]]
    rel = info["relief"]
    original = visual_relief.uv(rim[:, :2], rel)
    require(np.max(abs(original - rim[:, 6:])) < 0.000001, "Wrong horizon coordinates")
    origin = np.array(rules["origin"])
    _distance, s, _left, _setback = ground_art.project(road, xyz[:, :2] + origin[:2])
    locked = (ground_finish.safe_section(s, rules["hold"]) == 0) | ~unique
    for shapes, radius in holds.values():
        lock = ground_finish.protected_faces(xyz, faces, shapes, radius)
        locked[faces[lock].ravel()] = True
    rgba = np.zeros((len(xyz), 4), "u1")
    rgba[inverse[used]] = v["mix"][used]
    require(
        np.array_equal(rgba[inverse[used]], v["mix"][used]),
        "Previous mask has an unwelded edge",
    )
    # Do not erase registered cut blend, vegetation or mowing. Freeze all faces
    # touching an existing foreground treatment before considering the far rim.
    reserve = locked | rgba.any(1)
    fade, stats = at.fringe(
        xyz, faces, rim[:, :3], road["xy"] - origin[:2], cfg["rim_width_m"], reserve
    )
    stats["width_m"] = cfg["rim_width_m"]
    half = rel["core_span_m"] / 2
    c = np.array(rel["center_en_m"])
    selected = faces[(fade[faces] > 0).any(1)]
    require(np.max(abs(xyz[selected, :2] - c)) < half, "Unproven chart projection")
    zone, credit, license_url = habitat(cfg["habitat"])
    registered = ~locked & (rgba[:, 0] > 0) & ~rgba[:, 2:].any(1)
    leaves, hab = at.understory(
        xyz, faces, road, origin, grid, field, zone, cfg["trial"], registered
    )
    sparse = at.sparse(
        np.where(used, fade[inverse], 0), np.where(used, leaves[inverse], 0)
    )
    indicator = np.maximum(fade, leaves)[inverse]
    require(not indicator[~used].any(), "Unused vertex entered the mask")
    verify = {}
    for name, points, ids, values in [
        ("mixed", a, f, indicator[: len(a)]),
        ("rock", b, g, indicator[len(a) :]),
    ]:
        m = np.zeros((len(values), 4), dtype=np.uint8)
        m[:, 0] = values
        verify[name] = ar.verify_masks(
            {name: (points["xyz"], ids)}, {name: (m, None)}, holds
        )[name]
    binary = output / "weights.bin"
    sparse.astype("<u4").tofile(binary)
    tile = bank_detail.bamboo(seed=cfg["trial"]["seed"])
    dds = output / "leaves.dds"
    png = output / "leaves.png"
    av.valley_trial._encoder()(dds, tile)
    Image.open(dds).convert("RGB").save(png)
    stats["projection"] = [
        *rel["center_en_m"],
        float(rel["band"]),
        float(np.arcsinh(half / 500)),
    ]
    result = {
        "version": 1,
        "recipe": sha(SETTINGS),
        "ground": model["id"],
        "registration": model["registration"],
        "release": model["release"],
        "frame": model["frame"],
        "slots": [len(a), len(b)],
        "parent": av.SOURCE,
        "counts": len(sparse),
        "sparse": sha(binary),
        "bytes": binary.stat().st_size,
        "leaf": {"dds": sha(dds), "png": sha(png), "bytes": dds.stat().st_size},
        "border": stats,
        "contact": verify,
        "stand": hab,
        "map": cfg["habitat"]["digest"],
        "credit": credit,
        "terms": license_url,
        "legend": cfg["habitat"]["legend"],
        "source_year": cfg["habitat"]["year"],
    }
    result["id"] = hashlib.sha256(
        json.dumps(result, sort_keys=True).encode()
    ).hexdigest()[:16]
    (output / "index.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return result


def publish():
    HOME.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=HOME) as temp:
        src = Path(temp)
        data = generate(src)
        dest = HOME / data["id"]
        dest.mkdir(exist_ok=True)
        for file in src.iterdir():
            target = dest / file.name
            if target.exists():
                require(sha(target) == sha(file), "Frozen material changed")
            else:
                os.replace(file, target)
        active = src / "new.json"
        active.write_bytes((dest / "index.json").read_bytes())
        os.replace(active, HOME / "index.json")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    publish()
