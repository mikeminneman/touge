"""Stream Kojiri MMS records into a small geographic subset after ZIP CRC verification."""

import argparse
import io
import json
import struct
import tempfile
import time
import zipfile
import zlib
from pathlib import Path

import laspy
import numpy as np
import shapely as sh

from touge.survey import route, write_json

CHUNK = 16 * 1024**2


def compressed_blocks(path, size, follow):
    """Read consecutive, completely downloaded ranges, optionally following fetch_mms."""
    partial = path.with_suffix(".part")
    progress = path.with_suffix(".progress")
    for start in range(0, size, CHUNK):
        end = min(start + CHUNK, size)
        timeout = time.monotonic() + 240
        while not path.is_file():
            if not follow or time.monotonic() > timeout:
                raise FileNotFoundError(f"Complete the MMS download first: {path}")
            if (
                end < size
                and progress.exists()
                and str(start // CHUNK) in progress.read_text().splitlines()[1:]
            ):
                break
            time.sleep(1)
        with (path if path.is_file() else partial).open("rb") as f:
            f.seek(start)
            block = f.read(end - start)
        if len(block) != end - start:
            raise OSError("Truncated compressed MMS data")
        yield block


def records(path, size, follow):
    """Decode the full, single-member DEFLATE stream. Validate central ZIP CRC and LAS length."""
    stream = zlib.decompressobj(-15)
    carry = b""
    crc = nbytes = count = 0
    for n, chunk in enumerate(compressed_blocks(path, size, follow)):
        if n == 0:
            if (
                not chunk.startswith(b"PK\x03\x04")
                or struct.unpack_from("<H", chunk, 8)[0] != 8
            ):
                raise ValueError("Expected single-member DEFLATE archive")
            chunk = chunk[30 + sum(struct.unpack_from("<HH", chunk, 26)) :]
        decoded = stream.decompress(chunk)
        crc = zlib.crc32(decoded, crc)
        nbytes += len(decoded)
        if n == 0:
            h = laspy.LasHeader.read_from(io.BytesIO(decoded))
            if h.point_format.id != 3 or str(h.version) != "1.2":
                raise ValueError("Unexpected Kojiri LAS layout")
            decoded = decoded[h.offset_to_point_data :]
        data = carry + decoded
        length = len(data) // h.point_format.size
        batch = np.frombuffer(data, dtype=h.point_format.dtype(), count=length)
        count += len(batch)
        carry = data[length * h.point_format.size :]
        yield h, batch
    with zipfile.ZipFile(path) as z:
        (member,) = z.infolist()
        if (
            not stream.eof
            or member.CRC != crc
            or member.file_size != nbytes
            or carry
            or count != h.point_count
        ):
            raise ValueError(
                f"ZIP or LAS validation failed. Remove the invalid {path.name} and fetch again."
            )


def occupancy(target, line):
    """Report occupied cells separately from the full tile envelope."""
    with np.load(target) as arrays:
        xy, cls = arrays["p"][:, :2], arrays["cls"]
    origin = np.floor(xy.min(0)).astype(int)
    dims = np.floor(xy.max(0)).astype(int) - origin + 1
    ids = np.ravel_multi_index((np.floor(xy).astype(int) - origin).T, dims)
    count = np.bincount(ids, minlength=int(np.prod(dims)))
    ground = np.bincount(ids[cls == 2], minlength=len(count))
    points = sh.points(np.indices(dims).reshape(2, -1).T[count > 0] + origin + 0.5)
    ground = ground[count > 0]
    count = count[count > 0]
    stations = sh.line_locate_point(line, points)
    distance = sh.distance(line, points)
    result = {}
    for radius in (4, 8):
        keep = distance <= radius
        if keep.any():
            result[str(radius)] = {
                "occupied_cells": int(keep.sum()),
                "returns": int(count[keep].sum()),
                "class_2": int(ground[keep].sum()),
                "stations_m": [
                    round(float(stations[keep].min()), 2),
                    round(float(stations[keep].max()), 2),
                ],
                "by_station_10m": {
                    str(k): int(
                        count[keep & (stations >= k) & (stations < k + 10)].sum()
                    )
                    for k in np.unique(np.floor(stations[keep] / 10).astype(int) * 10)
                },
            }
    return result


def crop(path, folder, follow=False):
    info = next(
        s
        for s in json.loads((folder / "tiles.json").read_bytes())["08MF8048"]["sources"]
        if s["key"] == "2019/MMS/Ground/08/MF/80/08MF8048.zip"
    )
    line = route("routes/hakone.geojson")
    bins = np.zeros(32, dtype="int64")
    retained = np.zeros_like(bins)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        scratch = Path(scratch)
        with (
            (scratch / "p").open("wb") as p,
            (scratch / "cls").open("wb") as c,
            (scratch / "intensity").open("wb") as intensity,
        ):
            for i, (h, batch) in enumerate(records(path, info["bytes"], follow)):
                if i == 0:
                    origin = np.floor(h.mins[:2]).astype(int)
                    dims = np.floor(h.maxs[:2]).astype(int) - origin + 1
                    xx, yy = np.indices(dims)
                    centres = sh.points(xx + origin[0] + 0.5, yy + origin[1] + 0.5)
                    mask = sh.dwithin(line, centres, 8.0)
                x = batch["X"] * h.scales[0] + h.offsets[0]
                y = batch["Y"] * h.scales[1] + h.offsets[1]
                hit = mask[
                    np.floor(x).astype(int) - origin[0],
                    np.floor(y).astype(int) - origin[1],
                ]
                cls = batch["raw_classification"] & 31
                bins += np.bincount(cls, minlength=32)
                if hit.any():
                    retained += np.bincount(cls[hit], minlength=32)
                    z = batch["Z"][hit] * h.scales[2] + h.offsets[2]
                    np.column_stack([x[hit], y[hit], z]).tofile(p)
                    cls[hit].tofile(c)
                    batch["intensity"][hit].tofile(intensity)
                if i % 25 == 0:
                    print(
                        i,
                        round(time.monotonic() - started),
                        bins.sum(),
                        retained.sum(),
                        flush=True,
                    )
        if not retained.sum():
            raise ValueError("Empty Kojiri crop")
        target = scratch / "kojiri_mms.npz"
        np.savez(
            target,
            p=np.memmap(scratch / "p", mode="r", dtype="f8").reshape(-1, 3),
            cls=np.memmap(scratch / "cls", mode="r", dtype="u1"),
            intensity=np.memmap(scratch / "intensity", mode="r", dtype="<u2"),
        )
        target.replace(folder / target.name)

    def counts(bins):
        return {str(i): int(bins[i]) for i in np.flatnonzero(bins)}

    with zipfile.ZipFile(path) as z:
        (member,) = z.infolist()
    report = {
        "archive": info["key"],
        "bytes": info["bytes"],
        "verified_crc32": f"{member.CRC:08x}",
        "las": str(h.version),
        "point_format": h.point_format.id,
        "embedded_crs": str(h.parse_crs()),
        "point_count": int(bins.sum()),
        "class_counts": counts(bins),
        "kept": int(retained.sum()),
        "kept_classes": counts(retained),
        "selection": "1m grid cell centres within 8m of EPSG:6676 OSM alignment",
        "occupancy_by_radius_m": occupancy(folder / "kojiri_mms.npz", line),
        "elapsed_s": round(time.monotonic() - started, 2),
    }
    write_json(folder / "kojiri_mms.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--follow", action="store_true", help="Follow the active fetch process"
    )
    args = parser.parse_args()
    crop(
        Path("data/raw/2019/MMS/Ground/08/MF/80/08MF8048.zip"),
        Path("data/processed/hakone"),
        args.follow,
    )
