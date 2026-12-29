"""A local Sentinel-2 L2A true-colour backdrop from one reviewed overpass."""

import argparse
import hashlib
import io
import json
import re
import zlib
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import requests
from PIL.TiffImagePlugin import ImageFileDirectory_v2
from pyproj import Transformer
from scipy.ndimage import distance_transform_edt, map_coordinates

BUCKET = "https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/sentinel-2-c1-l2a"
TERMS = "https://ewds.climate.copernicus.eu/licences/ec-sentinel"


def check(value, message):
    if not value:
        raise ValueError(message)


def url(item, band):
    m = re.fullmatch(
        r"S2[ABC]_T(\d\d)([A-Z])([A-Z]{2})_(\d{4})(\d\d)\d\dT\d{6}_L2A", item
    )
    check(m and band in ("TCI", "SCL"), "Invalid Sentinel asset")
    zone, lat, square, year, month = m.groups()
    return f"{BUCKET}/{int(zone)}/{lat}/{square}/{year}/{int(month)}/{item}/{band}.tif"


def _part(session, href, start, size):
    check(0 < size <= 32_000_000 and start >= 0, "Invalid COG range")
    span = f"bytes={start}-{start + size - 1}"
    with session.get(
        href, headers={"Range": span}, timeout=45, stream=True, allow_redirects=False
    ) as r:
        r.raise_for_status()
        check(
            r.status_code == 206
            and r.headers.get("Content-Range", "").startswith(
                span.replace("=", " ") + "/"
            ),
            "Expected exact HTTP range for Sentinel COG",
        )
        data = r.content
        check(len(data) == size, "Incomplete Sentinel range")
        return data


def _block(raw, n, channels):
    """Element 84 stores interleaved uint8 tiles with DEFLATE and TIFF Predictor 2."""
    count = n * n * channels
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(raw, count + 1)
    check(decoder.eof and len(pixels) == count, "Invalid Sentinel tile")
    diff = np.frombuffer(pixels, np.uint8).reshape(n, n, channels)
    return np.cumsum(diff, axis=1, dtype=np.uint8)


def window(session, item, band, epsg, bounds):
    """Read only the intersecting full-resolution tile rows. Area pixels, north up."""
    href = url(item, band)
    buf = io.BytesIO(_part(session, href, 0, 16384))
    tags = ImageFileDirectory_v2(buf.read(8))
    buf.seek(tags.next)
    tags.load(buf)
    keys = np.asarray(tags[34735][4:]).reshape(-1, 4)
    check(
        [3072, 0, 1, epsg] in keys.tolist() and [1025, 0, 1, 1] in keys.tolist(),
        "Unexpected UTM grid",
    )
    step, c = (10, 3) if band == "TCI" else (20, 1)
    n = tags[322]
    check(
        tags[33550][:2] == (step, step)
        and tags[258] == (8,) * c
        and tags[259] == 8
        and tags[277] == c
        and tags[284] == 1
        and tags[317] == 2
        and 0 < n == tags[323] <= 1024,
        "Unsupported Sentinel-2 COG layout",
    )
    west, south, east, north = bounds
    x, y = tags[33922][3:5]
    check(
        tags[33922][:3] == (0, 0, 0) and x % 20 == y % 20 == 0,
        "Unexpected Sentinel tiepoint",
    )
    left, top = int(x), int(y)
    x0, y0 = max(0, (west - left) // step), max(0, (top - north) // step)
    x1, y1 = (
        min(tags[256], (east - left) // step),
        min(tags[257], (top - south) // step),
    )
    check(x0 < x1 and y0 < y1, "Scene misses the requested footprint")
    result = np.zeros(((north - south) // step, (east - west) // step, c), np.uint8)
    dx, dy = (left - west) // step, (north - top) // step
    offsets, counts = tags[324], tags[325]
    for j in range(y0 // n, (y1 - 1) // n + 1):
        base = j * ((tags[256] + n - 1) // n)
        first, last = x0 // n, (x1 - 1) // n
        pos = offsets[base + first]
        end = offsets[base + last] + counts[base + last]
        data = _part(session, href, pos, end - pos)
        for i in range(first, last + 1):
            k = base + i
            start = offsets[k] - pos
            tile = _block(data[start : start + counts[k]], n, c)
            a, b = max(i * n, x0), min((i + 1) * n, x1)
            d, e = max(j * n, y0), min((j + 1) * n, y1)
            result[d + dy : e + dy, a + dx : b + dx] = tile[
                d - j * n : e - j * n, a - i * n : b - i * n
            ]
    return result


def _fetch(item, epsg, bounds):
    with requests.Session() as session:
        scl = window(session, item, "SCL", epsg, bounds)[:, :, 0]
        rgb = window(session, item, "TCI", epsg, bounds)
    return rgb, scl


def _digest(rgb, scl):
    return hashlib.sha256(rgb.tobytes() + scl.tobytes()).hexdigest()


def acquire(scene, epsg, bounds, cache):
    item = scene["id"]
    url(item, "TCI")
    cache.mkdir(exist_ok=True, parents=True)
    path = cache / (item + "_" + "_".join(map(str, [epsg, *bounds])) + ".npz")
    if path.exists():
        with np.load(path) as arrays:
            rgb, scl = arrays["rgb"], arrays["scl"]
    else:
        rgb, scl = _fetch(item, epsg, bounds)
    check(
        _digest(rgb, scl) == scene["sha256"],
        f"Sentinel pixels changed for {item}. Review before use",
    )
    west, south, east, north = bounds
    h, w = (north - south) // 20, (east - west) // 20
    check(
        rgb.shape == (2 * h, 2 * w, 3)
        and scl.shape == (h, w)
        and rgb.dtype == scl.dtype == np.uint8,
        "Sentinel grid dimensions changed",
    )
    if not path.exists():
        np.savez_compressed(path, rgb=rgb, scl=scl)
    return rgb, scl


def compose(tiles):
    """Balance paired colours, cross-fade over shared ground and fill small cloud holes."""
    check(len(tiles) in (1, 2), "Supply one or two adjacent Sentinel granules")
    valid = []
    observed = []
    for rgb, scl in tiles:
        check(
            rgb.ndim == 3
            and rgb.shape[2] == 3
            and scl.shape == tuple(x // 2 for x in rgb.shape[:2])
            and scl.dtype == rgb.dtype == np.uint8,
            "Expected 10 m RGB and 20 m classification",
        )
        observed.append(scl > 0)
        valid.append(np.isin(scl, [2, 4, 5, 6, 7]))
    check(np.logical_or.reduce(observed).all(), "Incomplete Sentinel coverage")
    good = np.logical_or.reduce(valid)
    missing = good.size - int(good.sum())
    check(missing / good.size <= 0.0025, "Too many cloudy, saturated or snowy pixels")
    stats = {"mask_cells": int(good.size), "filled_cells": missing, "fill_max_m": 0.0}

    def double(data):
        return np.repeat(np.repeat(data, 2, axis=0), 2, axis=1)

    if len(tiles) == 1:
        out = tiles[0][0].astype(np.float32)
    else:
        both = valid[0] & valid[1]
        check(both.sum() >= 20, "Not enough common terrain to balance the two granules")
        # Robust difference on homologous pixels only, without averaging unrelated slopes.
        a, b = (pair[0] for pair in tiles)
        mask = double(both)
        delta = b[mask].astype(np.int16) - a[mask]
        bias = np.median(delta, axis=0).astype(np.float32)
        residual = np.abs(delta - bias)
        check(
            np.abs(bias).max() <= 28 and np.percentile(residual, 95) <= 25,
            "Poor overlap agreement",
        )
        stats.update(
            common_pixels=len(delta),
            bias=bias.tolist(),
            before=float(np.median(np.abs(delta))),
            after=float(np.median(residual)),
            residual_p95=float(np.percentile(residual, 95)),
        )
        # Feather across the footprint, not around every individual masked cloud.
        # With no internal boundary EDT measures from a fictitious corner.
        wa, wb = (
            np.full(v.shape, max(v.shape), np.float32)
            if v.all()
            else distance_transform_edt(v).astype(np.float32)
            for v in observed
        )
        weight = wa / (wa + wb)
        weight[~valid[0]] = 0
        weight[~valid[1]] = 1
        w = double(weight)[:, :, None]
        out = (a + bias / 2) * w + (b - bias / 2) * (1 - w)
    if missing:
        dist, nearest = distance_transform_edt(~good, return_indices=True)
        stats["fill_max_m"] = round(float(dist.max() * 20), 2)
        check(dist.max() * 20 <= 240, "Large obscured area in Sentinel coverage")
        yy, xx = np.where(~good)
        y, x = nearest[:, yy, xx]
        for j, i in [(0, 0), (1, 0), (0, 1), (1, 1)]:
            out[2 * yy + j, 2 * xx + i] = out[2 * y + j, 2 * x + i]
    # The RGB composite already contains lighting. Soften contrast and chroma
    # for the lit terrain while keeping local variations and ridge colours.
    lum = out @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    out = out * 0.64 + lum[:, :, None] * 0.09 + np.array([26, 26, 23], np.float32)
    return np.clip(np.rint(out), 0, 212).astype(np.uint8), stats


def _validate(project):
    epsg = project["epsg"]
    bounds = project["bounds"]
    west, south, east, north = bounds
    check(
        32601 <= epsg <= 32660
        and all(type(i) is int and i % 20 == 0 for i in bounds)
        and 0 < east - west <= 40000
        and 0 < north - south <= 40000,
        "Invalid Sentinel footprint",
    )
    sources = project["scenes"]
    ids = [s["id"] for s in sources]
    for i in ids:
        url(i, "TCI")
    check(
        len(ids) in (1, 2)
        and len(set(ids)) == len(ids)
        and len({(i[:3], i[11:26]) for i in ids}) == 1,
        "Choose one Sentinel overpass",
    )
    for scene in sources:
        item = scene["id"]
        check(
            int(item[5:7]) == epsg - 32600 and "N" <= item[7] <= "X",
            "Sentinel scene and northern UTM zone disagree",
        )
        start = datetime.strptime(item[11:26], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
        stamp = datetime.fromisoformat(scene["time"])
        check(
            stamp.tzinfo is not None and abs((stamp - start).total_seconds()) < 3600,
            "Review Sentinel acquisition time",
        )


def inspect(project, cache):
    """Report candidate pins for human review. Never write a manifest or replace existing pins."""
    _validate(project)
    epsg, bounds = project["epsg"], project["bounds"]
    scenes, tiles = [], []
    for scene in project["scenes"]:
        if "sha256" in scene:
            rgb, scl = acquire(scene, epsg, bounds, cache)
        else:
            rgb, scl = _fetch(scene["id"], epsg, bounds)
        tiles.append((rgb, scl))
        scenes.append({**scene, "sha256": _digest(rgb, scl)})
    _, stats = compose(tiles)
    return {
        "candidate": {**project, "scenes": scenes},
        "quality": stats,
        "unclassified_cells_by_scene": [int((scl == 7).sum()) for _, scl in tiles],
    }


class Satellite:
    def __init__(self, project, cache):
        _validate(project)
        epsg, bounds, sources = project["epsg"], project["bounds"], project["scenes"]
        ids = [s["id"] for s in sources]
        check(
            all(re.fullmatch("[a-f0-9]{64}", s.get("sha256", "")) for s in sources),
            "Review and pin Sentinel pixels before building",
        )
        self.transform = Transformer.from_crs(6676, epsg, always_xy=True)
        self.left, self.top = bounds[0], bounds[3]
        self.rgb, stats = compose([acquire(s, epsg, bounds, cache) for s in sources])
        self.credit = f"Contains modified Copernicus Sentinel data {ids[0][11:15]} · Sentinel-2 L2A via Earth Search · {TERMS}"
        self.metadata = {
            "scenes": sources,
            "bounds": bounds,
            "epsg": epsg,
            "quality": stats,
            "credit": self.credit,
            "pixel_m": 10,
        }

    def __call__(self, xy):
        x, y = self.transform.transform(*xy.T, errcheck=True)
        row = (self.top - y) / 10 - 0.5
        col = (x - self.left) / 10 - 0.5
        h, w = self.rgb.shape[:2]
        check(
            ((row >= 0) & (row <= h - 1) & (col >= 0) & (col <= w - 1)).all(),
            "Vista exceeds reviewed satellite extent",
        )
        return np.column_stack(
            [
                map_coordinates(channel, [row, col], order=1)
                for channel in self.rgb.transpose(2, 0, 1)
            ]
        )


def load(project_name, root):
    from .project import region_path

    manifest = region_path(Path(root) / "routes" / project_name, ".satellite.json")
    if not manifest.is_file():
        return None
    return Satellite(
        json.loads(manifest.read_bytes()), Path(root) / "data/raw/sentinel"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Review Sentinel-2 coverage, quality and pixel hashes"
    )
    parser.add_argument("--inspect", required=True, type=Path, metavar="MANIFEST")
    args = parser.parse_args()
    print(
        json.dumps(
            inspect(json.loads(args.inspect.read_bytes()), Path("data/raw/sentinel")),
            indent=2,
        )
    )
