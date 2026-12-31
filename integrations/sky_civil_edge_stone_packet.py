"""Replace exactly the two surveyed traces. Keep all other V9 streams literal."""

import hashlib
import zlib

import numpy as np

from integrations import sky_civil_edge_source as src
from integrations import sky_civil_edge_stone_mesh as stone
from integrations import sky_civil_edge_survey as survey
from touge.acr import _require

KEY = "25_-66"
PIN = "72d3ede49d1c276cdcc94c31305c0d9ae96884b924bfdedd5e28484223e229b6"
RANGES = ({31: (8, 80), 34: (24, 64)}, {31: (80, 204), 34: (64, 120)})
KEEP = [1, 2, 3, 5, 6, 11, 12, 13]


def gate(rows):
    for uid, expected in zip(survey.SOUTH, RANGES, strict=True):
        r = rows[uid]
        _require(
            r["id"] == uid
            and r["decision"] == "road_cut_hold"
            and not r["protected"]
            and not r["manual"],
            "Reserved trace",
        )
        parts = r["parts"]
        _require(
            {s for s, _, _ in parts} == set(expected)
            and all(b > a for s, a, b in parts),
            "Unexpected strip",
        )
        for slot, (start, end) in expected.items():
            ids = [i for s, a, b in parts if s == slot for i in range(a, b)]
            _require(ids == list(range(start, end)), "Incomplete or shared strip")


def tail(mesh):
    data = b""
    for s in (31, 34):
        a, b = RANGES[0][s][0], RANGES[1][s][1]
        tri = (8 * np.arange(b - a)[:, None, None] + src.QUAD).astype("<u4")
        data += mesh[s][a:b].tobytes() + tri.tobytes()
    return data


def patch(old, raw, mesh, v):
    _require(
        old["id"] == KEY
        and old["file"] == PIN + ".bin"
        and [part[0] for part in old["parts"]] == KEEP + [31, 34],
        "Wrong southern cell",
    )
    preserved = old["parts"][:-2]
    start = sum(n * 28 + k * 4 for _, n, k, *_ in preserved)
    _require(
        [p[:3] for p in old["parts"][-2:]] == [[31, 1568, 2352], [34, 768, 1152]]
        and raw[start:] == tail(mesh),
        "Cable or post stream mismatch",
    )
    _require(
        v.dtype == src.gv.VERTEX
        and len(v) > 0
        and len(v) % 3 == 0
        and (v["slot"] == 30).all()
        and np.isfinite(v["xyz"]).all()
        and np.isfinite(v["uv"]).all(),
        "Invalid veneer",
    )
    xyz = v["xyz"]
    _require((np.floor(xyz[:, :2] / 128) == [25, -66]).all(), "Cross-cell stone")
    stone.sealed(v)
    parts = [
        *preserved,
        [30, len(v), len(v), *xyz.min(0).tolist(), *xyz.max(0).tolist()],
    ]
    data = raw[:start] + v.tobytes() + np.arange(len(v), dtype="<u4").tobytes()
    bounds = np.array([p[3:] for p in parts])
    box = [*bounds[:, :3].min(0).tolist(), *bounds[:, 3:].max(0).tolist()]
    return (
        {"id": KEY, "parts": parts, "box": box, "compressed": True, "size": len(data)},
        data,
        start,
    )


def write(index, rows, mesh, v, root):
    gate(rows)
    (old,) = [r for r in index["terrain"] if r["id"] == KEY]
    raw = src.v9.packet(old)
    part, data, start = patch(old, raw, mesh, v)
    compressed = zlib.compress(data, 3)
    digest = hashlib.sha256(compressed).hexdigest()
    file = root / (digest + ".bin")
    if not file.exists():
        file.write_bytes(compressed)
    part.update(file=file.name, bytes=len(compressed))
    result = src.v9.packet(part, root)
    restored = np.frombuffer(result, src.gv.VERTEX, len(v), start)
    ids = np.frombuffer(result, "<u4", offset=start + 28 * len(v))
    _require(
        raw[:start] == result[:start]
        and np.array_equal(restored, v)
        and np.array_equal(ids, np.arange(len(v))),
        "Corrupt stone replay",
    )
    stone.sealed(restored)
    return {
        "key": KEY,
        "original": PIN,
        "slots": [30, 31, 34],
        "group": "stone_hypothesis",
        "cell": part,
    }, start
