"""Private full-stage exposure ranking and area-budgeted display-only atlas.

The sweep can propose charts. Rendering always uses the reviewed register.
There is no stage write, new mesh surface, overlay or registration relaxation.
"""

import argparse
import hashlib
import json
import os
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from PIL import Image
from scipy.spatial import cKDTree

from integrations import art_vista as av
from scripts import art_hills, ground_survey
from scripts.ground_survey import require
from touge import hill_art, visual_relief
from touge import patch_art as pa
from touge.project import sha

WEB = av.control.WEB / "art-patches"
SETTINGS = Path("routes/skyline.patch-art.toml")
HEIGHTS = av.HOME / "heights"
BALANCE = Path("routes/skyline.patch-balance.toml")
FIRST = "1684d1141d6bab44"
VERTICES = 188308
TRIANGLES = 368375
ATLAS = 2048


def load():
    cfg = tomllib.loads(SETTINGS.read_text(encoding="utf-8"))
    _raw, horizon, water, p, rgb = av.register()
    actual = av.art_review.B43 / "touge_vista.bin"
    require(
        cfg["frame"] == av.control.FRAME
        and cfg["project"] == "skyline"
        and cfg["side"] == ATLAS
        and cfg["atlas"] == av.SOURCE
        and cfg["mesh"] == sha(actual)
        and cfg["survey"] == av.SHEETS
        and len(p) == VERTICES,
        "Unregistered release",
    )
    t = np.fromfile(actual, dtype="<u4", offset=len(p) * 32).reshape(-1, 3)
    require(len(t) == TRIANGLES, "Incorrect landscape extent")
    registry = av.art_review.pinned(av.HOME / "sheets.json", av.SHEETS)
    canopy = av.coverage(registry, horizon["foothills"]["sheets"])
    origin = np.array(av.control.ORIGIN[:2])
    road = av.control.path()
    nearby = cKDTree(road[:, 1:3] + origin)
    box = sh.box(*horizon["canopy_shade"]["box_en_m"])
    protected = sh.union_all([water.buffer(25), box.buffer(12)])
    return cfg, horizon, p, t, rgb, canopy, origin, road, nearby, protected


def rank(file):
    cfg, horizon, _p, _t, _rgb, canopy, origin, road, _nearby, protected = load()
    sample = ground_survey.read(file)
    block = cfg["block"]
    end = float(road[-1, 7])
    require(
        sample["registration"]
        == tomllib.loads(av.art_review.RECIPE.read_text(encoding="utf-8"))["pin"][
            "mesh"
        ]
        and sample["frame"] == cfg["frame"]
        and sample["source"] == cfg["mesh"]
        and sample["version"] == 1
        and sample["release"] == av.control.RELEASE
        and sample["block"] == block == 4
        and sample["width"] == 640
        and sample["height"] == 360
        and sample["fov"] == 81
        and abs(sample["guide_end"] - end) < 1e-5,
        "Sweep register mismatch",
    )
    rel = horizon["relief"]
    centers = origin + rel["center_en_m"]

    def axes(x):
        return centers + visual_relief.offsets(x[:, None], rel) * [1, -1]

    blocks = ATLAS // block
    edges = axes(np.arange(ATLAS + 1) / ATLAS)
    mids = axes((np.arange(blocks) + 0.5) / blocks)
    wh = np.abs(np.diff(edges[::block], axis=0))
    heat = pa.exposure(sample["poses"], end)
    y, x = np.nonzero(heat)
    en = np.column_stack([mids[x, 0], mids[y, 1]])
    area = np.column_stack([wh[x, 0], wh[y, 1]])
    cells, _ = hill_art.footprint(en, area, road[:, 1:3] + origin, 950.0, canopy)
    confidence = np.zeros_like(heat)
    confidence[y, x] = cells[:, 3] * (~sh.contains_xy(protected, en[:, 0], en[:, 1]))
    candidates = pa.nominate(
        heat,
        confidence,
        *edges.T,
        span=cfg["span_m"],
        budget=cfg["layout"] ** 2,
        step=block,
    )
    return {
        "sweep": sha(file),
        "positions": len(sample["poses"]),
        "weight": int(heat.sum()),
        "support": (heat * confidence).sum() / max(1, heat.sum()),
        "proposal": [a for a, b in candidates],
        "score": [b for a, b in candidates],
        "matches_pinned": cfg["windows"] == [a for a, b in candidates],
    }


def elevations(mosaic):
    checks = ground_survey.read(HEIGHTS / "index.json")
    raw = av.art_review.pinned(av.HOME / "sheets.json", av.SHEETS)
    require(sorted(checks) == sorted(raw), "Missing sheet heights")
    grid = np.zeros(mosaic.data.shape[:2], dtype="f4")
    for code, digest in checks.items():
        path = HEIGHTS / (code + ".npz")
        require(sha(path) == digest, "Top hash mismatch")
        with np.load(path) as f:
            require(
                f["cache"].item() == raw[code]["cache"] and f["schema"].item() == 1,
                "Unexpected sheet height identity",
            )
            xy = art_hills.origin(code) - mosaic.origin
            x, y = xy
            grid[x : x + art_hills.GRID[0], y : y + art_hills.GRID[1]] = f["tops"]
    require(
        np.array_equal(grid >= 4, mosaic.data[:, :, 3])
        and np.isfinite(grid).all()
        and np.all((grid == 0) | ((grid >= 4) & (grid <= 45))),
        "Inconsistent upper elevations",
    )
    return grid


def sample_window(
    group,
    box,
    origin,
    nearby,
    road,
    protected,
    grid,
    mosaic,
    parent,
    n,
    seed,
    aspect=None,
):
    ids, mesh, idx, chart, vertex = group
    pos = mesh[:, :2].astype(float) + origin
    field = pa.project(pos, chart, idx, n)
    mask = np.isfinite(field[:, :, 0])
    xy = field[mask]
    require(len(xy) > 0, "No samples inside inset")
    lower = np.maximum(0, np.floor(xy.min(0) - mosaic.origin - 24).astype(int))
    upper = np.minimum(
        np.array(grid.shape), np.ceil(xy.max(0) - mosaic.origin + 24).astype(int)
    )
    require((upper > lower).all(), "Outside registered census")
    heights = grid[lower[0] : upper[0], lower[1] : upper[1]]
    allowed = np.zeros((n, n), dtype=bool)
    distance, near = nearby.query(xy)
    sh.prepare(protected)
    allowed[mask] = (distance < 490.0) & ~sh.contains_xy(protected, xy[:, 0], xy[:, 1])
    ratio = np.ptp(xy, axis=0) / np.maximum(1e-3, np.ptp(chart, axis=0))
    step = float(ratio.mean() / n)
    require(np.all((ratio > 190) & (ratio < 390)), "Scale outside registered footprint")
    colour, opacity = pa.paint(
        field, lower + mosaic.origin, heights, step, seed, allowed, aspect=aspect
    )
    changed = opacity > 0
    require(
        changed.any()
        and np.all(allowed[changed])
        and np.all(mosaic.lookup(field[changed])[:, 3]),
        "Canopy outside survey support",
    )
    sampler = (np.arange(n) + 0.5) / n
    x0, y0, x1, y1 = box
    uv = (
        np.stack(
            np.meshgrid(x0 + sampler * (x1 - x0), y0 + sampler * (y1 - y0)), axis=-1
        )
        / ATLAS
    )
    base = pa.linear(parent, uv)
    image = base + (colour - base) * opacity[:, :, None]
    meta = {
        "projected_span_m": ratio.round(2).tolist(),
        "guide_m": [
            round(float(road[near, 7].min()), 2),
            round(float(road[near, 7].max()), 2),
        ],
        "covered": int(changed.sum()),
        "domain": int(mask.sum()),
        "triangles": len(ids),
        "vertices": len(vertex),
        "bounds_en": [*xy.min(0).round(2), *xy.max(0).round(2)],
    }
    return image.round().clip(0, 255).astype("u1"), meta


def pack(groups, owners, source, triangles, layout, output):
    """Face order retained in each disjoint draw. Original UV for matched controls."""
    ids = np.concatenate([g[0] for g in groups])
    target = np.vstack([g[1] for g in groups])
    from_uv = np.vstack([source[g[4], 6:] for g in groups])
    points = np.column_stack([target, from_uv]).astype("<f4")
    offsets = np.cumsum([0] + [len(g[1]) for g in groups])
    faces = np.concatenate([g[2] + offsets[i] for i, g in enumerate(groups)]).astype(
        "<u4"
    )
    require(
        np.array_equal(np.sort(ids), np.flatnonzero(owners >= 0))
        and np.array_equal(
            source[triangles[ids]], points[faces][:, :, [0, 1, 2, 3, 4, 5, 8, 9]]
        ),
        "Partition does not match release surface",
    )
    common = np.intersect1d(np.unique(triangles[owners < 0]), np.unique(triangles[ids]))
    content = ids.astype("<u4").tobytes() + points.tobytes() + faces.tobytes()
    file = output / "partition.bin"
    file.write_bytes(content)
    return {
        "vertices": len(points),
        "triangles": len(ids),
        "shared_vertices": len(common),
        "added_triangles": 0,
        "layout": layout,
        "passes": 1,
        "partition_sha256": sha(file),
        "partition_bytes": len(content),
    }


def generate(output, adjust=False):
    cfg, _info, p, t, rgb, mosaic, origin, road, nearby, protected = load()
    layout = cfg["layout"]
    grid = elevations(mosaic)
    pages = None
    views = None
    order = list(range(len(cfg["windows"])))
    if adjust:
        recipe = tomllib.loads(BALANCE.read_text(encoding="utf-8"))
        base = av.art_review.pinned(WEB / FIRST / "index.json", recipe["trial"])
        require(
            sha(SETTINGS) == recipe["source"]
            and sha(HEIGHTS / "index.json") == recipe["heights"]
            and base["recipe"] == recipe["source"]
            and base["height_register"] == recipe["heights"],
            "Unregistered exposure adjustment",
        )
        pages = recipe["pages"]
        views = recipe["observations"]
        order = pa.rebalance(
            base["areas"], minimum=recipe["minimum"], observations=views, pages=pages
        )
        require(
            len(order) == len(pages) and pa.validate_pages(pages).all(),
            "Incomplete review chart",
        )
    boxes = [cfg["windows"][j] for j in order]
    groups, owners = pa.partition(p, t, boxes, ATLAS, layout, pages=pages)
    samples = []
    size = 2048
    pitch = (64 // layout) * size // 64
    combined = np.zeros((size, size, 3), "u1")
    for i, (g, window) in enumerate(zip(groups, boxes, strict=True)):
        source = order[i]
        left = i % layout * pitch
        top = i // layout * pitch
        w = h = n = pitch
        if pages is not None:
            left, top, w, h = [a * size // 64 for a in pages[i]]
            n = max(w, h)
        aspect = None if views is None else views[source][-2:]
        image, record = sample_window(
            g,
            window,
            origin,
            nearby,
            road,
            protected,
            grid,
            mosaic,
            rgb,
            n,
            cfg["seed"] + source,
            aspect,
        )
        if adjust:
            record["page"] = pages[i]
            record["source_id"] = source + 1
            image = np.asarray(
                Image.fromarray(image).resize((w, h), Image.Resampling.LANCZOS)
            )
        samples.append(record)
        print(i, record, flush=True)
        combined[top : top + h, left : left + w] = image
    if not adjust:
        combined[:, pitch * layout :] = combined[:, pitch * layout - 1 : pitch * layout]
        combined[pitch * layout :] = combined[pitch * layout - 1 : pitch * layout]
    record = {
        "version": 1,
        "release": av.control.RELEASE,
        "frame": cfg["frame"],
        "mesh": cfg["mesh"],
        "source": cfg["atlas"],
        "recipe": sha(SETTINGS),
        "height_register": sha(HEIGHTS / "index.json"),
        "areas": samples,
        "textures": {},
        **pack(groups, owners, p, t, layout, output),
    }
    if adjust:
        record["adjustment"] = sha(BALANCE)
    encode = av.valley_trial._encoder()
    for width in [512, 1024]:
        base = Image.fromarray(combined).resize(
            (width, width), Image.Resampling.LANCZOS
        )
        name = f"upland-{width}"
        dds = output / (name + ".dds")
        encode(dds, np.asarray(base))
        png = output / (name + ".png")
        Image.open(dds).convert("RGB").save(png)
        data = dds.read_bytes()
        decoded = encode.__globals__["decode_bc1"]
        seams = []
        for shift, (n, start, end) in enumerate(hill_art.layouts(data)[:4]):
            bits = decoded(data[start:end], n, n)
            errors = [
                pa.seam_error(rgb, p[g[4], 6:], bits, g[1][:, 6:], g[2]) for g in groups
            ]
            stats = {
                "level": shift,
                "max_mean": round(max(a["mean"] for a in errors), 4),
                "max_p99": round(max(a["p99"] for a in errors), 4),
                "peak": round(max(a["peak"] for a in errors), 4),
                "edges": sum(a["edges"] for a in errors),
            }
            if not shift:
                require(
                    stats["max_mean"] < 4 and stats["max_p99"] < 10,
                    "Seam error over the release gate",
                )
            seams.append(stats)
        print(width, seams, flush=True)
        record["textures"][str(width)] = {
            "bytes": len(data),
            "dds": sha(dds),
            "png": sha(png),
            "seams": seams,
        }
    record["id"] = hashlib.sha256(
        json.dumps(record, sort_keys=True).encode()
    ).hexdigest()[:16]
    (output / "index.json").write_text(
        json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return record


def publish(adjust=False):
    WEB.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=WEB) as folder:
        src = Path(folder)
        record = generate(src, adjust)
        target = WEB / record["id"]
        target.mkdir(exist_ok=True)
        for entry in src.iterdir():
            path = target / entry.name
            if path.exists():
                require(sha(entry) == sha(path), "Frozen atlas hash changed")
            else:
                os.replace(entry, path)
        pointer = src / "active.json"
        pointer.write_bytes((target / "index.json").read_bytes())
        os.replace(pointer, WEB / ("balanced.json" if adjust else "index.json"))
    print("Published local chart", record["id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rank", type=Path, help="Suggest areas from a fresh WebGL exposure pass only."
    )
    parser.add_argument(
        "--balance",
        action="store_true",
        help="Omit sparse cover areas and allocate by registered demand",
    )
    args = parser.parse_args()
    if args.rank:
        print(json.dumps(rank(args.rank), indent=2))
    else:
        publish(args.balance)
