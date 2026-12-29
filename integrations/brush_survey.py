"""Sample the six original LP crops against the registered Build 43 display.

Local east, north, up metres from EPSG:6676 with unchanged survey Z. The
regular transects describe evidence. The irregular trials are proposals.
Run from the root as python -m integrations.brush_survey.
"""

import argparse
from pathlib import Path

import numpy as np
import shapely as sh

from integrations import verge_banks as banks
from integrations import verge_corridor as vc
from touge import scenery
from touge.acr import _require
from touge.project import sha

MOE = "13a123917d85afcb2eadc0a2ba8d31cd30209d7a9b3fd3313fd39a145d48fc0f"
STAGE = "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f"
OFFSETS = (1.75, 4, 7, 11, 16, 22)
PARTS = ("nagao", "koji", "ashinoko", "shakushi", "minami", "hakonepass")


def inputs(manifest, folder, preview):
    source = vc._read(manifest)
    prepared = Path(source["prepared"])
    index = vc._read(preview / "index.json")
    _require(
        index["project"] == "skyline"
        and index["archive"] == 43
        and index["surface"] == "visual"
        and index["axes"] == "ENU"
        and index["hashes"]["stage.json"] == STAGE == sha(prepared / "stage.json"),
        "Expected the registered Build 43 display",
    )
    info = vc._inputs(prepared, folder, preview)
    _require(
        all(
            index["hashes"][k] == info[1][k]
            for k in ("mesh.npz", "road.npz", "scenery.geojson")
        ),
        "Wrong joined survey",
    )
    return prepared, index, info


def bounds(routes, folder, name):
    section = vc._table(routes / (name + ".toml"))["section"]
    generated = vc._read(folder.parent / name / "generation.json")
    _require(
        all(
            section[k] == generated["section"][k] for k in ("start", "length", "radius")
        )
        and section["radius"] >= 35,
        "Survey interval or reach has changed",
    )
    return section["start"], section["start"] + section["length"]


def layout(guide, grid, start, end, seed):
    """Fixed transects, then windrows broken into locally coherent patches."""
    rng = np.random.default_rng(seed)
    axis = np.arange(start + 2, end, 4.0)
    n = len(axis) * 2 * len(OFFSETS)
    stations = np.repeat(axis, 2 * len(OFFSETS))
    side = np.tile(np.repeat([1, -1], len(OFFSETS)), len(axis))
    depth = np.tile(OFFSETS, len(axis) * 2)
    # Three overlapping scales of patch. Jitter in both axes avoids visible rows.
    count = int((end - start) * 1.18)
    centers = rng.uniform(start + 3, end - 3, count)
    widths = rng.choice([1.3, 2.6, 4.1], count)
    banks = rng.choice([-1, 1], count)
    reach = rng.uniform([1.6, 4, 10, 18], [5, 11, 19, 25], (count, 4))
    choice = rng.choice(4, count, p=[0.31, 0.32, 0.22, 0.15])
    repeats = rng.integers(5, 12, count)
    groups = np.repeat(np.arange(count), repeats)
    offsets = rng.normal(size=(len(groups), 2))
    stations = np.r_[stations, centers[groups] + widths[groups] * offsets[:, 0]]
    side = np.r_[side, banks[groups]]
    depth = np.r_[depth, reach[groups, choice[groups]] + 1.15 * offsets[:, 1]]
    valid = (stations >= start) & (stations < end) & (depth >= 1.2) & (depth <= 26)
    i = np.searchsorted(guide, stations[valid])
    left, right = grid[i, -1, :2], grid[i, 0, :2]
    across = left - right
    across /= np.linalg.norm(across, axis=1)[:, None]
    xy = (
        np.where(side[valid, None] > 0, left, right)
        + across * (side[valid] * depth[valid])[:, None]
    )
    return xy.round(4), side[valid], depth[valid], n


def labels(geo, xy):
    features = geo["features"]
    polygons = [scenery._project(sh.geometry.shape(f["geometry"])) for f in features]
    names = np.array([f["properties"]["legend"] for f in features] + ["unknown"])
    i, j = sh.STRtree(polygons).query(sh.points(xy), predicate="within")
    ids = np.full(len(xy), -1)
    ids[i] = j
    ids[np.bincount(i, minlength=len(xy)) != 1] = -1
    return names[ids]


def confirm_crop(p, cls, controls, offset):
    """link_survey.inputs kept every sixteenth point, including original Z."""
    end = offset + len(p[::16])
    _require(
        p.shape == (len(cls), 3)
        and np.isfinite(p).all()
        and np.isin(cls, [1, 2]).all()
        and np.array_equal(p[::16], controls[0][offset:end])
        and np.array_equal(cls[::16], controls[1][offset:end]),
        "Different crop, point order, classification or survey frame",
    )
    return end


def evidence(xy, z, cloud, origin, controls, offset):
    with np.load(cloud) as data:
        points, cls = data["p"], data["cls"]
    end = confirm_crop(points, cls, controls, offset)
    # Subdivide the query by world position. Overlap both class neighbourhoods
    # across the cell boundaries, including on the inside of a hairpin.
    out = np.zeros(len(xy), bool)
    stats = np.zeros((len(xy), 6))
    absolute = xy + origin[:2]
    base = absolute.min(0) - 3
    shape = np.ceil(absolute.max(0) - base + 4).astype(int)
    occupied = np.zeros(shape, bool)
    cells = (absolute - base).astype(int)
    for u in range(-2, 3):
        for v in range(-2, 3):
            occupied[cells[:, 0] + u, cells[:, 1] + v] = True
    keep = np.zeros(len(points), bool)
    for i in range(0, len(points), 500000):
        part = slice(i, i + 500000)
        locations = np.floor(points[part, :2] - base).astype(int)
        keep[part] = occupied[tuple(locations.clip(0, shape - 1).T)]
    raw = points[keep] - origin
    classes = cls[keep]
    del points, cls, keep
    # Restrict each KD-tree to the bounding box of a continuous road slice.
    order = np.argsort(xy[:, 1], kind="stable")
    for ids in np.array_split(order, max(1, int(np.ceil(len(xy) / 12000)))):
        lo, hi = xy[ids].min(0) - 1.16, xy[ids].max(0) + 1.16
        mask = (
            (raw[:, 0] >= lo[0])
            & (raw[:, 0] <= hi[0])
            & (raw[:, 1] >= lo[1])
            & (raw[:, 1] <= hi[1])
        )
        out[ids], stats[ids] = banks._observed(
            xy[ids], z[ids], raw[mask], classes[mask]
        )
    return out, stats, end


def survey(manifest, folder, preview, zones, output, routes=Path("routes")):
    _require(sha(zones) == MOE, "Use the reviewed full Skyline vegetation clip")
    geo = vc._read(zones)
    _, index, info = inputs(manifest, folder, preview)
    stage, hashes, road, _, path, axis, origin, grid, terrain = info
    vc._register_routes(stage, routes, hashes)
    config = vc._table(routes / "skylines.stages.toml")
    _require(
        tuple(config["projects"]) == PARTS
        and config["guide_sha256"] == hashes["skylines.geojson"],
        "Wrong project order or guide",
    )
    guide = np.interp(np.interp(path[:, 0], axis[0], axis[1]), road["arc"], road["s"])
    with np.load(folder / "cloud.npz") as data:
        controls = data["p"], data["cls"]
    inventory = vc._read(folder / "cloud.json")
    offset = 0
    output.mkdir(parents=True, exist_ok=True)
    for i, name in enumerate(PARTS):
        cloud = folder.parent / name / "cloud.npz"
        header = vc._read(cloud.with_suffix(".json"))
        _require(
            header and all(inventory.get(k) == v for k, v in header.items()),
            "Foreign LP sheet",
        )
        start, end = bounds(routes, folder, name)
        xy, side, depth, n = layout(guide, grid, start, end, 4391 + i)
        z, grade = vc.verge_sites._surface(*terrain, xy)
        _require(np.isfinite(z).all(), "Missing display surface")
        layer = labels(geo, xy + origin[:2])
        ok, stats, offset = evidence(xy, z, cloud, origin, controls, offset)
        with (output / (name + ".npz")).open("xb") as stream:
            np.savez_compressed(
                stream,
                xy=xy,
                z=z,
                grade=grade,
                layer=layer,
                ok=ok,
                obs=stats,
                side=side,
                depth=depth,
                n=n,
                project=name,
                bounds=[start, end],
                frame=index["frame"],
                stage=STAGE,
                preview=hashes["index.json"],
                zones=MOE,
                cloud=sha(cloud),
            )
        print(
            name,
            "regular",
            int(ok[:n].sum()),
            n,
            "patches",
            int(ok[n:].sum()),
            len(ok) - n,
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("manifest", "folder", "preview", "zones", "output"):
        parser.add_argument(field, type=Path)
    survey(**vars(parser.parse_args()))
