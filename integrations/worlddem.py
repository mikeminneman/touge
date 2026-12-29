"""Bounded, local-only GLO-30 trial on the archived Skyline terrain lattice."""

import argparse
import hashlib
import html
import json
import re
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import rasterio
import shapely as sh
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

from touge.horizon import read_lake, regional_heights
from touge.survey import INV

RAW = Path("data/raw/worlddem")
SITE = Path("site/generated/projects/skyline")
ARCHIVE = SITE / "history/b43"
GUIDE = Path("site/generated/trackside/v4")
TERMS = (
    "https://dataspace.copernicus.eu/explore-data/data-collections/"
    "copernicus-contributing-missions/collections-description/COP-DEM"
)
NOTICE = "43effaecdc3e6a0d3c6c60f4f192c7bccaa22e48797dc49ce9b48e616facd233"
PINS = {
    138: "06d8b0fa3ebe34ec2c2d2900d7576aeb457beb40f0216d9bebd234610e5ecf03",
    139: "a4a8dd95b4d3a9f06d7bd09d5125e3196efd7e142fc5b4c6a85431a46f1905fc",
}
KENGAMINE = np.array([20674.427934839438, -70886.67185253251, 3776.0])
WIDTH = 1920
FOV = 80.0


def check(valid, reason):
    if not valid:
        raise ValueError(reason)


def checked(path, pin):
    raw = path.read_bytes()
    check(hashlib.sha256(raw).hexdigest() == pin, f"Changed input {path.name}")
    return raw


def tile(lon):
    return f"Copernicus_DSM_COG_10_N35_00_E{lon}_00_DEM"


def acquire():
    """Two public COGs and the exact credit required for derivative products."""
    RAW.mkdir(parents=True, exist_ok=True)
    notice = RAW / "notice.txt"
    if not notice.exists():
        with urlopen(TERMS, timeout=25) as response:
            body = html.unescape(re.sub("<[^>]+>", " ", response.read().decode()))
        match = re.search(
            r"produced using Copernicus WorldDEM-30 .*?all rights reserved[.]",
            " ".join(body.split()),
        )
        check(
            match and hashlib.sha256(match[0].encode()).hexdigest() == NOTICE,
            "Review the current Copernicus terms and modified-data notice",
        )
        notice.write_bytes(match[0].encode())
    checked(notice, NOTICE)
    for lon, pin in PINS.items():
        name = tile(lon)
        dest = RAW / (name + ".tif")
        if not dest.exists():
            url = f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{dest.name}"
            with urlopen(url, timeout=100) as response:
                raw = response.read(50_000_000)
            check(hashlib.sha256(raw).hexdigest() == pin, f"Review new tile {name}")
            dest.write_bytes(raw)
        checked(dest, pin)


def raster():
    # AWS removed shared east and south posts. Join first, interpolate second.
    grid = np.empty((3600, 7200), dtype=np.float32)
    for lon, pin in PINS.items():
        file = RAW / (tile(lon) + ".tif")
        checked(file, pin)
        with rasterio.open(file) as src:
            check(
                src.crs.to_epsg() == 4326
                and src.tags().get("AREA_OR_POINT") == "Point"
                and src.shape == (3600, 3600)
                and src.dtypes == ("float32",)
                and src.nodata is None
                and np.allclose(src.xy(0, 0), (lon, 36), rtol=0, atol=1e-10)
                and np.allclose(
                    src.transform.to_gdal()[1:3], (1 / 3600, 0), rtol=0, atol=1e-12
                )
                and np.allclose(
                    src.transform.to_gdal()[4:], (0, -1 / 3600), rtol=0, atol=1e-12
                ),
                f"Unexpected point grid {file.name}",
            )
            start = (lon - 138) * 3600
            grid[:, start : start + 3600] = src.read(1)
    return grid


def sample(grid, lon, lat):
    """WGS84 longitude and latitude in degrees to EGM2008 metres."""
    y, x = (36 - np.asarray(lat)) * 3600, (np.asarray(lon) - 138) * 3600
    coords = np.array([y, x])
    check(
        np.isfinite(coords).all()
        and (coords >= 0).all()
        and (coords <= np.array(grid.shape)[:, None] - 1).all(),
        "Outside point grid",
    )
    z = map_coordinates(
        grid, coords, order=1, output=np.float64, mode="constant", cval=np.nan
    )
    check(
        np.isfinite(z).all() and (z > -100).all() and (z < 4000).all(),
        "Missing heights",
    )
    return z


def scene():
    scene = json.loads(
        checked(
            ARCHIVE / "index.json",
            "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58",
        )
    )
    drive = json.loads(
        checked(
            GUIDE / "index.json",
            "aaa8fadbf58a34927e5c47c2bd19ef27cb3804de01ba7c836059d527b336798f",
        )
    )
    check(
        scene["axes"] == "ENU"
        and scene["frame"] == drive["frame"]
        and scene["origin"] == drive["origin"],
        "Unregistered camera path",
    )
    path = (
        np.frombuffer(checked(GUIDE / "path.bin", drive["pathSha256"]), "<f4")
        .reshape(-1, 4)
        .astype(float)
    )
    path[:, 1:] += scene["origin"]
    return scene, path


def mesh(scene, name):
    (spec,) = (m for m in scene["meshes"] if m["name"] == name)
    buf = checked(ARCHIVE / spec["file"], spec["sha256"])
    n = spec["vertices"]
    xyz = np.frombuffer(buf, "<f4", count=8 * n).reshape(-1, 8)[:, :3] + scene["origin"]
    tri = np.frombuffer(buf, "<u4", offset=32 * n).reshape(-1, 3)
    pairs = tri[:, [[0, 1], [0, 2], [1, 2]]].reshape(-1, 2)
    pairs.sort(axis=1)
    keys = np.unique(pairs[:, 0].astype("i8") * n + pairs[:, 1])
    return xyz, np.column_stack(divmod(keys, n)).astype("i4")


def registration(z, original):
    # The 500 metre perimeter closure must remain exactly that far below its top.
    skirt = abs(z - original + 500) < 0.001
    error = np.abs(z + 500 * skirt - original)
    check(error.max() < 0.001, "Vista height disagrees with replayed Terrain Tiles")
    return skirt, error.max()


def compare(xyz, path):
    lake_file = Path("routes/hakone.lake.geojson")
    checked(
        lake_file, "af3ea2108e20c2f9d69efc380c85c2b8d31ec39ac32af68ed2849e4a1ed8fe1d"
    )
    lake = read_lake(lake_file, [0, 0])[0].buffer(250)
    near = cKDTree(path[:, 1:3]).query(xyz[:, :2], distance_upper_bound=1001)[0]
    # Also retain a full metre beyond the 1 km exclusion for discretisation.
    mask = (near > 1001) & ~sh.intersects_xy(lake, *xyz[:, :2].T)
    xy = np.vstack((xyz[mask, :2], KENGAMINE[:2]))
    settings = json.loads(
        checked(
            Path("routes/skyline.relief.json"),
            "9c6bc8bd5c47b348dd94eeaa97e88e1aaff423432b3236944f8a3d14e8b4f0e9",
        )
    )
    old = np.empty(len(xy))
    pins = {}
    for keep in (xy[:, 0] < 31000, xy[:, 0] >= 31000):
        old[keep], used = regional_heights(Path(".work/relief"), xy[keep], fetch=False)
        check(used.items() <= settings["tiles"].items(), "Unreviewed Mapzen tile")
        pins.update(used)
    check(pins == settings["tiles"], "Incomplete comparison area")
    skirt, residual = registration(xyz[mask, 2], old[:-1])
    lon, lat = INV.transform(*xy.T, errcheck=True)
    new = sample(raster(), lon, lat)
    candidate = xyz[:, 2].copy()
    candidate[mask] = new[:-1] - 500 * skirt
    delta = (new[:-1] - old[:-1])[~skirt]
    stats = {
        "posts": len(delta),
        "skirt": int(skirt.sum()),
        "control_mm": residual * 1000,
        "bounds": [lon.min(), lat.min(), lon.max(), lat.max()],
        "median_m": np.median(delta),
        "p95_abs_m": np.quantile(abs(delta), 0.95),
        "summit_m": [old[-1], new[-1]],
        "peak_m": [xyz[:, 2].max(), candidate.max()],
    }
    return candidate, stats


def profile(points, edges, z, eye, bearing, width=WIDTH, fov=FOV):
    """Maximum projected elevation over each edge at each pixel centre.

    A level camera keeps X independent of height. Edge intersections in
    projected space determine the upper envelope of the triangle surfaces.
    """
    scale = (width / 2) / np.tan(np.radians(fov / 2))
    s, c = np.sin(np.radians(bearing)), np.cos(np.radians(bearing))
    e, n = (points[:, :2] - eye[:2]).T
    across = e * c - n * s
    forward = e * s + n * c
    up = z - eye[2]
    result = np.full(width, -np.inf)
    for start in range(0, len(edges), 100000):
        i, j = edges[start : start + 100000].T
        # Clip to the 10 cm near plane and skip fully hidden edges.
        keep = (forward[i] >= 0.10) | (forward[j] >= 0.10)
        i, j = i[keep], j[keep]
        a, b = forward[i], forward[j]
        left = a < 0.10
        right = b < 0.10

        def project(p, q, behind):
            depth = forward[p].copy()
            x, y = across[p], up[p]
            t = (0.10 - depth[behind]) / (forward[q[behind]] - depth[behind])
            depth[behind] = 0.10
            x[behind] += t * (across[q[behind]] - x[behind])
            y[behind] += t * (up[q[behind]] - y[behind])
            return (width - 1) * 0.5 + scale * x / depth, scale * y / depth

        x1, y1 = project(i, j, left)
        x2, y2 = project(j, i, right)
        lo = np.maximum(np.ceil(np.minimum(x1, x2)), 0).astype(int)
        hi = np.minimum(np.floor(np.maximum(x1, x2)), width - 1).astype(int)
        ids = np.flatnonzero(hi >= lo)
        count = hi[ids] - lo[ids] + 1
        k = np.repeat(ids, count)
        col = np.arange(len(k)) - np.repeat(np.cumsum(count) - count - lo[ids], count)
        length = x2[k] - x1[k]
        t = np.divide(col - x1[k], length, out=np.zeros_like(length), where=length != 0)
        height = np.where(
            length == 0, np.maximum(y1[k], y2[k]), (1 - t) * y1[k] + t * y2[k]
        )
        np.maximum.at(result, col, height)
    return result


def lens(path, station, lake=False):
    pos = lambda m: np.array([np.interp(m, path[:, 0], v) for v in path[:, 1:].T])
    eye = pos(station)
    eye[2] += 1.32
    goal = KENGAMINE[:2]
    if lake:
        goal = np.array([45826, -89642])
    bearing = np.degrees(np.arctan2(*(goal - eye[:2]))) % 360
    return eye, bearing


def build():
    credit = checked(RAW / "notice.txt", NOTICE).decode()
    stage, path = scene()
    shots = [
        ("fuji", "Ashinoko · Fuji", 6200),
        ("nagao", "Nagao · Fuji", 620),
        ("shakushi", "Shakushi · Fuji", 9335),
        ("bend", "Screened bend", 3725),
        ("hakone", "Hakone · Lake Ashi", 12202),
    ]
    cameras = [lens(path, m, k == "hakone") for k, _, m in shots]
    front = np.full((len(shots), WIDTH), -np.inf)
    for name in ["ground", "road", "paint", "touge_lake", "touge_grove"]:
        v, idx = mesh(stage, name)
        for i, cam in enumerate(cameras):
            np.maximum(front[i], profile(v, idx, v[:, 2], *cam), out=front[i])
    v, idx = mesh(stage, "touge_vista")
    new, stats = compare(v, path)
    result = {
        "schema": "touge-worlddem-v1",
        "frame": stage["frame"],
        "credit": credit,
        "terms": TERMS,
        "tiles": PINS,
        "width": WIDTH,
        "fov": FOV,
        "stats": stats,
        "views": [],
    }
    print(stats)
    for (key, label, m), (eye, bearing), foreground in zip(
        shots, cameras, front, strict=True
    ):
        profiles = []
        for z in [v[:, 2], new]:
            skyline = np.maximum(foreground, profile(v, idx, z, eye, bearing))
            check(np.isfinite(skyline).all(), "Incomplete projected skyline")
            profiles.append(skyline)
        a, b = np.clip(profiles, -540, 540)
        change = b - a
        summit = slice(WIDTH // 2 - 50, WIDTH // 2 + 50)
        counts = {
            "p95": np.quantile(abs(change), 0.95),
            "maximum": abs(change).max(),
            "over_one": int((abs(change) >= 1).sum()),
            "peak_shift": float(b[summit].max() - a[summit].max()),
        }
        print(key, counts)
        result["views"].append(
            {
                "key": key,
                "label": label,
                "station": m,
                "eye": eye.tolist(),
                "bearing": bearing,
                "summary": counts,
                "mapzen": a.round(4).tolist(),
                "glo30": b.round(4).tolist(),
            }
        )
    dest = SITE / "worlddem/index.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(
        (
            json.dumps(
                result, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            )
            + "\n"
        ).encode()
    )
    print(dest, hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch", action="store_true", help="Acquire missing public GLO-30 inputs"
    )
    if parser.parse_args().fetch:
        acquire()
    build()
