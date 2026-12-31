"""Optional alternate RG8. Does not touch the registered Fine page or viewer."""

import hashlib
import json
from pathlib import Path

import numpy as np
import shapely as sh

from integrations import sky_relief_edge as edge
from integrations import sky_relief_edge_audit as audit
from scripts.ground_survey import require
from touge.project import sha

GUIDE = "e45e0003b82b6e48432d81d069834f3392f146dd047b682f53b37588b4ab8134"
TARGET = edge.P / "edges" / "page"
rel = edge.rel


def footprint(guide, xy):
    """Exact minimum from each whole bilinear footprint to all guide segments."""
    require(
        guide.ndim == 2
        and guide.shape[1] == 2
        and len(guide) > 1
        and np.isfinite(guide).all()
        and xy.ndim == 2
        and xy.shape[1] == 2
        and np.isfinite(xy).all(),
        "Unregistered geometry",
    )
    segments = sh.linestrings(np.stack([guide[:-1], guide[1:]], axis=1))
    tree = sh.STRtree(segments)
    # A texel contributes out to one full cell on each axis.
    boxes = sh.box(*(xy - rel.CELL).T, *(xy + rel.CELL).T)
    ix, dist = tree.query_nearest(boxes, all_matches=False, return_distance=True)
    require(len(np.unique(ix[0])) == len(xy), "Unresolved edge clearance")
    result = np.empty(len(xy))
    result[ix[0]] = dist
    return result


def propose():
    data, base = edge.observations()
    guide = rel.g.ac.path()[:, 1:3].astype("<f8")
    require(hashlib.sha256(guide.tobytes()).hexdigest() == GUIDE, "Different guide")
    road = data["road"]
    valid = data["valid"] & ~data["blocked"] & (road >= 110.0) & (road < 225.0)
    clearance = np.zeros_like(road)
    clearance[valid] = footprint(guide, rel.grid()[valid])
    observed, combo = edge.masks(data, base, edge.historic(data, 110.0), clearance)
    active = combo[:, :, 0] > 0
    require(
        np.all(clearance[valid & active] >= 110.05)
        and np.all(road[active & ~valid] >= 225.0),
        "Bilinear guard",
    )
    delta = combo[:, :, 0] > base[:, :, 0]
    history = combo[:, :, 0] > observed[:, :, 0]
    require(
        np.all(combo[:, :, 0] >= base[:, :, 0])
        and np.array_equal(combo[~delta], base[~delta])
        and not np.any(
            delta & (data["blocked"] | ~data["valid"] | (data["prior"] > 0))
        ),
        "Changed held cell",
    )
    info = {
        "guide_en": GUIDE,
        "parent": edge.review.CONFIG,
        "data": edge.review.SOURCE,
        "moe": edge.PIN,
        "credit": edge.CREDIT,
        "changed": int(delta.sum()),
        "mapped_only": int(history.sum()),
        "repeated_high": int(delta.sum() - history.sum()),
        "min_footprint_m": float(clearance[valid & active].min()),
    }
    return base, observed, combo, info


def save(root, config, compressed):
    root = Path(root)
    name = config["packet"]["file"]
    require(name == hashlib.sha256(compressed).hexdigest() + ".bin", "Bad packet name")
    receipt = root / "relief-edge.json"
    if receipt.exists():
        require(
            json.loads(receipt.read_bytes()) == config
            and (root / name).read_bytes() == compressed,
            "Changed alternate page",
        )
    else:
        root.mkdir(exist_ok=False, parents=True)
        with (root / name).open("xb") as stream:
            stream.write(compressed)
        with receipt.open("x", encoding="utf8") as stream:
            json.dump(config, stream, ensure_ascii=False, indent=2, allow_nan=False)
    return sha(receipt)


def run():
    base, observed, combo, info = propose()
    cases = {
        "fine": (base, False),
        "charts": (base, True),
        "lp": (observed, True),
        "extended": (combo, True),
    }
    boundaries = audit.joins(audit.trace.trace.control(), cases)
    for key, value in boundaries.items():
        if not isinstance(value, dict):
            continue
        test = value["extended"]
        require(
            test["weight_jump"] == 0
            and test["all"][0] <= value["off"][0]
            and test["all"][-1] <= value["off"][-1] + 0.001,
            "Failed chart test " + key,
        )
    rows = audit.screen(cases)
    print("incremented samples, views, and matches")
    for key in cases:
        counts = np.array([r["impact"][key] for r in rows])
        print(key, counts.sum(0), (counts > 0).sum(0), (counts >= 44).sum(0))
    for row in rows:
        if row["view"] in ("8650-L", "7500-R", "13150-L"):
            print(row)
    cfg = edge.review.read(rel.HOME / "relief.json", edge.review.CONFIG)
    packet, compressed = rel.packet(combo)
    data, _ = edge.observations()
    active = combo[:, :, 0] > 0
    cfg.update(
        packet=packet,
        extension=info,
        cells=int(active.sum()),
        with_ground=int((active & (data["ground"] >= 6)).sum()),
        road_min_m=float(data["road"][active].min()),
    )
    print(info, packet)
    print("manifest", save(TARGET, cfg, compressed))
    receipt = TARGET / "metrics.json"
    detail = {"joins": boundaries, "views": rows}
    if receipt.exists():
        require(json.loads(receipt.read_bytes()) == detail, "Different measurements")
    else:
        with receipt.open("x", encoding="utf8") as stream:
            json.dump(detail, stream, indent=1)


if __name__ == "__main__":
    run()
