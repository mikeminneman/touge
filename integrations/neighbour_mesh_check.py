"""Offline proof of the two-gate visual replacement, before the grass append.

Call verify() with the raw bytes of export 882 from each plain gameplay cell.
The caller checks the export tables, import bindings, other exports and chunks.
All offsets below are relative to this export, never absolute UCAS offsets.
"""

import hashlib
import json
import math
import struct
from pathlib import Path

import numpy as np

from integrations import toll_grass, toll_kerb
from touge.acr import _require

STUDY = Path("site/generated/projects/skyline/toll-neighbours")
REGISTER = "6856a9fc1372e3cb7ecd3ec35550cd5761ef9aeb9038edac736d5c7b3ee757d5"
CONTROL_BYTES = 334763400
CONTROL_TRIANGLES = 2971645
ROOF = (6192, 3096)
INSCRIPTION = (12728, 5728)
# Offsets and sizes from the original two-station readback. The entire input
# digest is checked before using these ranges. All other slots stay opaque.
WINDOWS = {
    22: (267179791, 22013, 108, 8432, 4124, ("N1",)),
    23: (267201804, 59613, 292, 4878, 2354, ("N2",)),
    24: (267261417, 132797, 652, 12640, 6076, ("S1", "S2", "S3")),
    35: (306271198, 4567437, 20628, 50616, 23260, ("roof",)),
}
# Populated sections without collision, one nonzero UV pair, no tangent flip.
SECTION = bytes.fromhex("800b08")
VERTEX = np.dtype(
    [
        ("header", "V3"),
        ("xyz", "<3f8"),
        ("normal", "<3f8"),
        ("tangent_header", "V3"),
        ("tangent", "<3f8"),
        ("colour", "<u4"),
        ("uv", "<2f8"),
    ]
)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def _project(source, origin_z):
    """Preview E,N,U m to stage float32 E,Z,S then placed UE centimetres."""
    xyz = source[:, :3].astype(float)
    xyz[:, 2] += origin_z
    xyz = xyz.astype("<f4").astype(float)
    p = toll_kerb.PLACEMENT
    rad = math.radians(p["theta_deg"])
    c, s = math.cos(rad), math.sin(rad)
    dx, dz = xyz[:, 0] - p["cx"], -xyz[:, 1] - p["cz"]
    point = np.column_stack(
        [c * dx + s * dz + p["tx"], -s * dx + c * dz + p["tz"], xyz[:, 2] + p["dy"]]
    )
    east, north, up = source[:, 3:6].astype(float).T
    normal = np.column_stack([c * east - s * north, -s * east - c * north, up]).astype(
        "<f4"
    )
    axis = np.where(
        np.abs(normal[:, 2:3]) < 0.9, np.float32([0, 0, 1]), np.float32([1, 0, 0])
    )
    tangent = np.cross(axis, normal)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    result = np.empty(len(source), VERTEX)
    result["header"] = bytes.fromhex("8011e0")
    result["tangent_header"] = bytes.fromhex("800502")
    result["xyz"] = (100 * point).astype("<f4")
    result["normal"] = normal
    result["tangent"] = tangent
    result["colour"] = 0xFFFFFFFF
    result["uv"] = source[:, 6:8]
    return result


def _models():
    raw = (STUDY / "index.json").read_bytes()
    _require(digest(raw) == REGISTER, "Changed registered neighbours")
    doc = json.loads(raw)
    result = {}
    for m in doc["variants"]["both"]["meshes"]:
        raw = (STUDY / m["file"]).read_bytes()
        n = m["vertices"]
        _require(
            digest(raw) == m["sha256"] and len(raw) == 32 * n + 12 * m["triangles"],
            "Changed registered model",
        )
        src = np.frombuffer(raw, "<f4", count=8 * n).reshape(-1, 8)
        faces = np.frombuffer(raw, "<u4", offset=32 * n).reshape(-1, 3)
        result[m["group"]] = (_project(src, doc["origin"][2]), faces)
    return result


def _combine(parts):
    points = []
    triangles = []
    used = 0
    for vertices, faces in parts:
        _require(
            faces.max() < len(vertices) and np.unique(faces).size == len(vertices),
            "Invalid source index or unused station vertex",
        )
        points.append(vertices)
        triangles.append(faces + used)
        used += len(vertices)
    return np.concatenate(points), np.vstack(triangles)


def _station(before, roof):
    """Replace only the first roof. Keep the remaining 17,532 triangles intact."""
    n, t = 44080, 20628
    _require(
        len(before) == 4567437 and digest(before) == toll_grass.STATION_HASH,
        "Unexpected station control",
    )
    vertices = np.frombuffer(before, VERTEX, count=n, offset=7)
    indices = np.frombuffer(
        before, "<u4", count=t * 3, offset=11 + n * VERTEX.itemsize
    ).reshape(-1, 3)
    new, faces = roof
    v, f = ROOF
    _require(
        (len(new), len(faces)) == INSCRIPTION
        and np.array_equal(indices[:f], faces[:f])
        and indices[f:].min() >= v
        and all(
            np.array_equal(new[key][:v], vertices[key][:v])
            for key in VERTEX.names
            if key != "uv"
        ),
        "A retained roof position, face or attribute changed",
    )
    return _combine([roof, (vertices[v:], indices[f:] - v)])


def _section(vertices, faces):
    """Reference layout of the four changed slots, including bounds and flags."""
    pos = vertices["xyz"]
    _require(
        np.isfinite(pos).all()
        and (vertices["uv"] > 0).all()
        and (vertices["uv"] <= 1).all(),
        "Unsupported geometry or atlas coordinates",
    )
    bounds = np.concatenate((pos.min(0), pos.max(0))).astype("<f8")
    return b"".join(
        (
            SECTION,
            struct.pack("<I", len(vertices)),
            vertices.tobytes(),
            struct.pack("<I", faces.size),
            faces.astype("<u4").tobytes(),
            bounds.tobytes(),
            b"\x01\x01",
        )
    )


def _expected(before):
    models = _models()
    for slot, (start, size, prior, n, t, groups) in WINDOWS.items():
        parts = [models[g] for g in groups]
        vertices, faces = (
            _station(before[start : start + size], parts[0])
            if slot == 35
            else _combine(parts)
        )
        _require(
            len(vertices) == n and len(faces) == t,
            "Unexpected replacement triangle or vertex total",
        )
        yield slot, start, size, prior, n, t, _section(vertices, faces)


def _compare(before, after, sections):
    """Walk two streams in lockstep outside the four independent changes."""
    src = dst = delta = 0
    records = {}
    for slot, start, size, prior, n, t, expected in sections:
        _require(
            src <= start < start + size <= len(before), "Overlapping section ranges"
        )
        count = start - src
        # Hash spans directly over memory-mapped views. Never duplicate a full
        # terrain or road section on laptops with the editor open.
        _require(
            digest(before[src:start]) == digest(after[dst : dst + count]),
            f"Unrelated mesh data changed before slot {slot}",
        )
        dst += count
        part = after[dst : dst + len(expected)]
        sha = digest(part)
        _require(sha == digest(expected), f"Unexpected packed geometry in slot {slot}")
        records[str(slot)] = {
            "offset": dst,
            "bytes": len(expected),
            "sha256": sha,
            "vertices": n,
            "triangles": t,
        }
        src = start + size
        dst += len(expected)
        delta += t - prior
    _require(
        len(after) - dst == len(before) - src
        and digest(before[src:]) == digest(after[dst:]),
        "Remaining mesh sections, component bounds, materials or trailer changed",
    )
    return records, delta


def verify(before, after):
    """Validate a pair of raw visual exports and return offsets for the HISM check."""
    with memoryview(before).cast("B") as old, memoryview(after).cast("B") as new:
        _require(
            len(old) == CONTROL_BYTES and digest(old) == toll_grass.TOLL_MESH,
            "Wrong original visual export 882",
        )
        _require(len(new) == 337915020, "Wrong revised visual export length")
        records, delta = _compare(old, new, _expected(old))
        station = records["35"]
        _require(
            delta == 14134
            and station["offset"] == 308750706
            and station["bytes"] == 5239549,
            "Incorrect visual geometry accounting",
        )
        return {
            "mesh_sha256": digest(new),
            "mesh_bytes": len(new),
            "sections": records,
            "unchanged_sections": 39 - len(records),
            "triangles": CONTROL_TRIANGLES + delta,
            "station_sha256": station["sha256"],
            "station_offset": station["offset"],
            "station_bytes": station["bytes"],
            "station_triangles": station["triangles"],
        }
