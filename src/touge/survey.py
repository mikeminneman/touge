"""Bounded provider for the original FY2019 Virtual Shizuoka collection."""

import io
import json
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import laspy
import numpy as np
import requests
import shapely as sh
from PIL import Image
from pyproj import Transformer
from scipy.spatial import cKDTree

FWD = Transformer.from_crs(4326, 6676, always_xy=True)
INV = Transformer.from_crs(6676, 4326, always_xy=True)
BASE = "https://virtual-shizuoka.s3.ap-northeast-1.amazonaws.com/"
RAW = Path("data/raw")


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        encoding="utf8",
    )


def route(path):
    geo = json.loads(Path(path).read_text(encoding="utf8"))
    geom = sh.geometry.shape(geo.get("geometry", geo))
    if geom.geom_type != "LineString" or not geom.is_simple:
        raise ValueError("Supply a single non-self-intersecting WGS84 LineString")
    return sh.transform(geom, FWD.transform, interleaved=False)


def stations(line, s):
    return sh.get_coordinates(sh.line_interpolate_point(line, s))


def sheet(i, j):
    """400 x 300 m sheet given grid indices increasing east and south."""
    row, col = 10 + j // 100, 4 + i // 100
    if not (0 <= row < 20 and 0 <= col < 10):
        raise ValueError("Outside Japan Zone VIII sheet grid")
    return (
        f"08{chr(65 + row)}{chr(65 + col)}{j // 10 % 10}{i // 10 % 10}{j % 10}{i % 10}"
    )


def tiles(geom):
    x0, y0, x1, y1 = geom.bounds
    out = {}
    for j in range(int(-y1 // 300), int(-y0 // 300) + 1):
        for i in range(int(x0 // 400), int(x1 // 400) + 1):
            box = sh.box(i * 400, -(j + 1) * 300, (i + 1) * 400, -j * 300)
            if box.intersects(geom):
                out[sheet(i, j)] = box
    return out


def listing(prefix):
    cache = RAW / "index" / (prefix.replace("/", "_") + ".json")
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf8"))
    result = {}
    params = {"list-type": "2", "prefix": prefix + "/"}
    while True:
        r = requests.get(BASE, params=params, timeout=35)
        r.raise_for_status()
        doc = ET.fromstring(r.content)
        for item in doc.findall("{*}Contents"):
            key = item.findtext("{*}Key")
            result[Path(key).stem.upper()] = {
                "key": key,
                "bytes": int(item.findtext("{*}Size")),
                "etag": item.findtext("{*}ETag").strip('"'),
            }
        if doc.findtext("{*}IsTruncated") != "true":
            break
        params["continuation-token"] = doc.findtext("{*}NextContinuationToken")
    write_json(cache, result)
    return result


def inventory(line):
    boxes = tiles(line)
    index = {k: {"bounds": v.bounds, "sources": []} for k, v in boxes.items()}
    prefixes = [
        f"{year}/{kind}/Ground/08/{k[2:4]}/{k[4:6]}"
        for k in sorted({x[:6] for x in boxes})
        for year in (2019, 2020, 2021, 2022, 2023, 2025)
        for kind in ("LP", "MMS")
    ]
    with ThreadPoolExecutor(6) as pool:
        for results in pool.map(listing, prefixes):
            for key in index.keys() & results.keys():
                index[key]["sources"].append(results[key])
    return index


def fetch(code, kind):
    pre = f"2019/LP/{kind}/08/{code[2:4]}/{code[4:6]}"
    info = listing(pre).get(code)
    if not info:
        raise ValueError(f"{pre} has no {code} survey")
    key = info["key"]
    dest = RAW / key
    if dest.exists() and dest.stat().st_size == info["bytes"]:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    with requests.get(BASE + key, stream=True, timeout=90) as r:
        r.raise_for_status()
        if r.headers.get("ETag", "").strip('"') != info["etag"]:
            raise ValueError("S3 object changed since inventory. Refresh the index.")
        with tmp.open("wb") as output:
            for block in r.iter_content(1024 * 1024):
                output.write(block)
    if tmp.stat().st_size != info["bytes"]:
        raise ValueError(f"Incomplete download of {key}")
    tmp.replace(dest)
    return dest


def crop(paths, xy, radius, target):
    # Keep only the corridor in memory, reading compressed LAS sequentially.
    tree = cKDTree(xy)
    batches = []
    stats = {}
    for path in paths:
        with (
            zipfile.ZipFile(path) as z,
            z.open(path.stem + ".las") as raw,
            laspy.open(raw) as las,
        ):
            h = las.header
            counts = np.zeros(256, dtype=np.int64)
            for pts in las.chunk_iterator(350000):
                counts += np.bincount(pts.classification, minlength=256)
                p = np.column_stack([pts.x, pts.y, pts.z])
                m = np.all(
                    (p[:, :2] >= xy.min(0) - radius) & (p[:, :2] <= xy.max(0) + radius),
                    axis=1,
                )
                idx = np.flatnonzero(m)
                keep = idx[
                    np.isfinite(tree.query(p[idx, :2], distance_upper_bound=radius)[0])
                ]
                if len(keep):
                    batches.append(
                        (
                            p[keep],
                            np.asarray(pts.classification)[keep],
                            pts.intensity[keep],
                            np.column_stack(
                                [pts.red[keep], pts.green[keep], pts.blue[keep]]
                            )
                            // 256,
                        )
                    )
            stats[path.stem] = {
                "points": h.point_count,
                "classes": {str(i): int(counts[i]) for i in np.flatnonzero(counts)},
                "min": h.mins.tolist(),
                "max": h.maxs.tolist(),
                "scale": h.scales.tolist(),
                "las": str(h.version),
                "format": h.point_format.id,
                "embedded_crs": str(h.parse_crs()),
            }
    if not batches:
        raise ValueError("No survey observations in this corridor")
    p, cls, intensity, rgb = (np.concatenate(v) for v in zip(*batches))
    target.parent.mkdir(parents=True, exist_ok=True)
    np.savez(target, p=p, cls=cls, intensity=intensity, rgb=rgb.astype("u1"))
    write_json(target.with_suffix(".json"), stats)


def crop_batches(batches, xy, radius, folder):
    """Partition only the input archives. Fit the entire corridor on one grid.

    Each archive belongs to exactly one batch. All crops use the full guide
    including at turns back into an earlier sheet. Merge one field at a time.
    """
    stats, seen = {}, set()
    if not batches:
        raise ValueError("No survey batches")
    with TemporaryDirectory(dir=folder) as tmp:
        parts = []
        for i, batch in enumerate(batches):
            if not 1 <= len(batch) <= 8 or len({p.stem for p in batch}) != len(batch):
                raise ValueError("Expected one to eight unique sheets per batch")
            if any(p.stem in seen for p in batch):
                raise ValueError("Repeated survey sheet across batches")
            seen.update(p.stem for p in batch)
            parts.append(Path(tmp) / f"{i}.npz")
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [
                pool.submit(crop, batch, xy, radius, part)
                for batch, part in zip(batches, parts, strict=True)
            ]
            for job in jobs:
                job.result()
        for part in parts:
            stats.update(json.loads(part.with_suffix(".json").read_bytes()))
        target = Path(tmp) / "cloud.npz"
        with zipfile.ZipFile(target, "w") as result:
            for field in ("p", "cls", "intensity", "rgb"):
                chunks = []
                for part in parts:
                    with np.load(part) as data:
                        chunks.append(data[field])
                with result.open(field + ".npy", "w", force_zip64=True) as stream:
                    np.lib.format.write_array(stream, np.concatenate(chunks))
        target.replace(folder / "cloud.npz")
    write_json(folder / "cloud.json", stats)


def orthophoto(paths, xy):
    """Sample TFW pixel centres at arbitrary projected coordinates."""
    rgb = np.zeros((*xy.shape[:-1], 3), dtype=np.uint8)
    for path in paths:
        with zipfile.ZipFile(path) as z:
            im = np.asarray(Image.open(io.BytesIO(z.read(path.stem + ".tif"))))
            a, d, b, e, x, y = map(float, z.read(path.stem + ".tfw").split())
            uv = np.rint((xy - [x, y]) @ np.linalg.inv([[a, d], [b, e]])).astype(int)
            good = ((uv >= 0) & (uv < im.shape[1::-1])).all(axis=-1)
            rgb[good] = im[uv[good, 1], uv[good, 0], :3]
    return rgb
