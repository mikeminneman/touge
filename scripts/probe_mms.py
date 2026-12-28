"""Audit route-intersecting MMS headers and optionally probe the Kojiri ZIP.

The interior samples establish local evidence only. They never enter reconstruction.
"""

import argparse
import io
import json
import struct
import zlib
from pathlib import Path

import laspy
import numpy as np
import requests
import shapely as sh

from touge.survey import BASE, RAW, route, write_json

KOJIRI = "2019/MMS/Ground/08/MF/80/08MF8048.zip"
KOJIRI_ETAG = "5e7f26332c5661db36aaf24c3cce1e23-253"


def read_range(session, info, start, length):
    path = RAW / "mms-probe" / info["etag"] / f"{start}-{length}.bin"
    if path.exists() and path.stat().st_size == length:
        return path.read_bytes()
    end = start + length - 1
    headers = {"Range": f"bytes={start}-{end}", "If-Match": f'"{info["etag"]}"'}
    with session.get(BASE + info["key"], headers=headers, stream=True, timeout=60) as r:
        r.raise_for_status()
        expected = f"bytes {start}-{end}/{info['bytes']}"
        if r.status_code != 206 or r.headers.get("Content-Range") != expected:
            raise ValueError("Server did not honor the requested MMS byte range")
        data = r.content
    if len(data) != length:
        raise ValueError("Truncated S3 response")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def header(prefix):
    if (
        not prefix.startswith(b"PK\x03\x04")
        or struct.unpack_from("<H", prefix, 8)[0] != 8
    ):
        raise ValueError("Expected a deflated LAS as the first ZIP member")
    pos = 30 + sum(struct.unpack_from("<HH", prefix, 26))
    raw = zlib.decompressobj(-15).decompress(prefix[pos:], 1_000_000)
    return laspy.LasHeader.read_from(io.BytesIO(raw))


def bit_shift(data, n):
    if n == 0:
        return data
    raw = np.frombuffer(data, dtype="u1")
    return ((raw[:-1] >> n) | (raw[1:] << (8 - n))).tobytes()


def partial_inflate(data):
    """Look for a dynamic DEFLATE block, then track unknown dictionary bytes.

    DEFLATE emits literals or copies of prior output. An output byte that
    differs between an all-zero and all-ones history depends on pre-window
    data. Never use these bytes even if the resulting value looks plausible.
    """
    zero = zlib.decompressobj(-15, zdict=bytes(32768))
    for shift in range(8):
        probe = bit_shift(data[:100_000], shift)
        for start in np.flatnonzero((np.frombuffer(probe, "u1")[:-4096] & 7) == 4):
            try:
                if len(zero.copy().decompress(probe[start : start + 256], 1024)) < 40:
                    continue
                if (
                    len(zero.copy().decompress(probe[start : start + 4096], 16000))
                    < 1000
                ):
                    continue
                block = bit_shift(data[start:], shift)
                size_limit = 8 * len(block)
                a = zero.copy().decompress(block, size_limit)
                b = zlib.decompressobj(-15, zdict=b"\xff" * 32768).decompress(
                    block, size_limit
                )
            except zlib.error:
                continue
            if len(a) == len(b) and 100_000 < len(a) < size_limit:
                return a, np.frombuffer(a, "u1") == np.frombuffer(b, "u1")
    raise ValueError("No usable dynamic DEFLATE block found in this sample")


def supported_xyz(data, las):
    """Accept only an unambiguous LAS record phase with thousands of valid XYZs."""
    output, known = partial_inflate(data)
    step = las.point_format.size
    count = len(output) // step - 1
    candidates = []
    for phase in range(step):
        xyz = np.ndarray(
            (count, 3), "<i4", buffer=output, offset=phase, strides=(step, 4)
        )
        # Testing just X first discards most wrong byte alignments cheaply.
        x = xyz[:, 0] * las.scales[0] + las.offsets[0]
        plausible = (x >= las.mins[0] - 1e-6) & (x <= las.maxs[0] + 1e-6)
        if plausible.sum() < 1000:
            continue
        mask = (
            known[phase : phase + count * step].reshape(count, step)[:, :12].all(axis=1)
        )
        if mask.sum() < 1000 or not plausible[mask].all():
            continue
        points = xyz[mask] * las.scales + las.offsets
        if (points >= las.mins - 1e-6).all() and (points <= las.maxs + 1e-6).all():
            candidates.append(points)
    if len(candidates) != 1:
        raise ValueError("No unique header-consistent LAS record phase")
    return candidates[0]


def probe(session, info, las, line):
    if info["etag"] != KOJIRI_ETAG or las.point_format.id != 3:
        raise ValueError("Kojiri archive changed. Review byte offsets before sampling.")
    results = []
    for pct in (25, 75):
        start = info["bytes"] * pct // 100
        data = read_range(session, info, start, 8 * 1024**2)
        xyz = supported_xyz(data, las)
        local = line.intersection(sh.box(*las.mins[:2], *las.maxs[:2]).buffer(6))
        hit = sh.dwithin(sh.points(xyz[:, :2]), local, 4.0)
        row = {
            "start_byte": start,
            "sample_bytes": len(data),
            "supported_xyz": len(xyz),
            "within_4m_count": int(hit.sum()),
        }
        if hit.any():
            near = xyz[hit]
            # Each occupied 1 m cell gets one representative for along-road bounds.
            _, idx = np.unique(np.floor(near[:, :2]), axis=0, return_index=True)
            s = sh.line_locate_point(line, sh.points(near[idx, :2]))
            row.update(
                occupied_square_metres=len(s),
                station_range_m=[round(float(s.min()), 2), round(float(s.max()), 2)],
                raw_z_range_m=[
                    round(float(near[:, 2].min()), 3),
                    round(float(near[:, 2].max()), 3),
                ],
            )
        results.append(row)
    return results


def check_control(session, info, las):
    """Cross-check supported XYZ triples against a normal decode of the same prefix."""
    prefix = read_range(session, info, 0, 4 * 1024**2)
    pos = 30 + sum(struct.unpack_from("<HH", prefix, 26))
    body = zlib.decompressobj(-15).decompress(prefix[pos:])
    start = las.offset_to_point_data
    size = las.point_format.size
    rows = np.ndarray(
        ((len(body) - start) // size, 3),
        "<i4",
        buffer=body,
        offset=start,
        strides=(size, 4),
    )
    trusted = set(map(tuple, rows))
    probe_xyz = supported_xyz(prefix[1024**2 :], las)
    decoded = np.rint((probe_xyz - las.offsets) / las.scales).astype(int)
    if not all(tuple(row) in trusted for row in decoded):
        raise ValueError("Sample differs from direct ZIP-prefix validation")
    return len(decoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", type=Path, default=Path("routes/hakone.geojson"))
    parser.add_argument(
        "--sample", action="store_true", help="Read two 8 MiB ranges from 08MF8048"
    )
    parser.add_argument(
        "--control",
        action="store_true",
        help="Check recovery against a 4 MiB ZIP prefix",
    )
    args = parser.parse_args()
    folder = Path("data/processed") / args.route.stem
    inventory = json.loads((folder / "tiles.json").read_bytes())
    line = route(args.route)
    result = []
    with requests.Session() as session:
        for tile in inventory.values():
            for info in tile["sources"]:
                if "/MMS/" not in info["key"]:
                    continue
                las = header(read_range(session, info, 0, 65536))
                box = sh.box(*las.mins[:2], *las.maxs[:2])
                row = {
                    "key": info["key"],
                    "bounds": box.bounds,
                    "count": las.point_count,
                    "distance_m": round(box.distance(line), 2),
                    "overlap_m": round(line.intersection(box).length, 2),
                }
                if args.sample and info["key"] == KOJIRI:
                    row["probes"] = probe(session, info, las, line)
                if args.control and info["key"] == KOJIRI:
                    row["control_matches"] = check_control(session, info, las)
                result.append(row)
    write_json(folder / "mms.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
