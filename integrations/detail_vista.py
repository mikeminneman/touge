"""Build one private Skyline vista section and its BC1 atlas, offline only.

Run python -m integrations.detail_vista LABEL. The input is the frozen rally
trial, never game files. The native visual export is unchanged outside slot 38.
An external caller must replace just [START:STOP], adjust export lengths and
bind the new DDS through the existing 4096-capable material writer.
"""

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import (
    art_control,
    toll_grass,
    valley_trial,
)
from integrations import neighbour_mesh_check as mesh
from touge import hill_art, patch_art
from touge.acr import _require

ROOT = Path(".work/skyline/detail-vista")
CONTROL = Path(".work/skyline/event-native/rally")
TRIAL = "450eac837d7fa61b52c108ece79a794256bdf5e8373afbb133e18b47a4d6907c"
MESH = "461bc7a0866b921010fe23a4e088e31b407975083d35134f9d19cd7ad485d75b"
START, STOP = 314321573, 337914884
SECTION = "9dd26d6bdab1c2bba19684044143c8b0ef47dfaf633ad60309c0ed7cd94b9e61"
WEB = art_control.WEB
HILLS = WEB / "art-hills/7237e176e634e104"
PATCH = WEB / "art-patches/b4cc2acfe16a8f24"
CHART = "68e5075b7654af800f7c94f0e71e25114cb92198daaef97b0cc95196f507b731"
REGIONAL = "7237e176e634e104760029d7a358ef63537492536a5fc91cd864bafd86e3a326"
CREDIT = "Virtual Shizuoka FY2019 LP, Shizuoka Prefecture via AIGID. Contains modified Copernicus Sentinel data 2023. Terrain via Mapzen. Guide and lake © OpenStreetMap contributors."


def _read(path, digest):
    raw = path.read_bytes()
    _require(mesh.digest(raw) == digest, "Changed input " + path.name)
    return raw


def control():
    receipt = json.loads(_read(CONTROL / "summary.json", TRIAL))
    dist = CONTROL / "dist"
    for name in (toll_grass.pilot.TOC, toll_grass.pilot.DATA):
        _require(art_control.sha(dist / name) == receipt["files"][name], "Wrong stage")
    with toll_grass._read(dist) as (data, index):
        start, _, table, _, _ = toll_grass._cell(data, index, 1892)
        off, size, _ = table[882]
        at = start + off
        with memoryview(data)[at : at + size] as raw:
            _require(hashlib.sha256(raw).hexdigest() == MESH, "Changed export 882")
            result = bytes(raw[START:STOP])
    _require(mesh.digest(result) == SECTION, "Unregistered vista")
    return result


def _unpack(raw):
    _require(raw[:3] == mesh.SECTION and len(raw) >= 61, "Unexpected vista header")
    count = struct.unpack_from("<I", raw, 3)[0]
    address = 7 + count * mesh.VERTEX.itemsize
    _require(address + 54 <= len(raw), "Truncated vertices")
    v = np.frombuffer(raw, mesh.VERTEX, count, offset=7)
    length = struct.unpack_from("<I", raw, address)[0]
    _require(
        length % 3 == 0 and address + 54 + length * 4 == len(raw), "Truncated triangles"
    )
    f = np.frombuffer(raw, "<u4", length, offset=address + 4).reshape(-1, 3)
    _require(
        len(f) > 0
        and f.max() < count
        and np.unique(f).size == count
        and mesh._section(v, f) == raw,
        "Unsupported topology or bounds",
    )
    return v, f


def _chart(info):
    raw = _read(PATCH / "partition.bin", info["partition_sha256"])
    t, n = info["triangles"], info["vertices"]
    _require(
        (t, n) == (7268, 4119) and len(raw) == t * 16 + n * 40, "Incorrect patch size"
    )
    ids = np.frombuffer(raw, "<u4", t)
    a = np.frombuffer(raw, "<f4", n * 10, offset=t * 4).reshape(-1, 10)
    tri = np.frombuffer(raw, "<u4", offset=t * 4 + n * 40).reshape(-1, 3)
    original = _read(WEB / "history/b43/touge_vista.bin", info["mesh"])
    points = np.frombuffer(original, "<f4", 188308 * 8).reshape(-1, 8)
    faces = np.frombuffer(original, "<u4", offset=188308 * 32).reshape(-1, 3)
    _require(
        len(np.unique(ids)) == len(ids)
        and np.array_equal(points[faces[ids]], a[tri][:, :, [0, 1, 2, 3, 4, 5, 8, 9]]),
        "Patch diverged from original preview",
    )
    return a, tri


def _map(v, f, a, tri):
    # The game clips and reorders this surface. Never reuse preview indices.
    d, ix = cKDTree(v["uv"]).query(a[:, 8:], k=2)
    _require(
        np.all(d[:, 0] < 4e-8)
        and np.all(d[:, 1] > 4e-8)
        and np.unique(ix[:, 0]).size == len(a),
        "Ambiguous native UV",
    )
    pick = ix[:, 0]
    lookup = np.full(len(v), -1)
    lookup[pick] = np.arange(len(pick))
    selected = (lookup[f] >= 0).all(axis=1)

    def ordered(rows):
        table = np.sort(rows, axis=1)
        return table[np.lexsort(table.T)]

    _require(
        np.array_equal(ordered(lookup[f[selected]]), ordered(tri)),
        "Missing or additional native faces",
    )
    return pick, selected


def _remap(v, f, pick, selected, uv):
    _require(
        uv.shape == (len(pick), 2) and np.all((uv > 0) & (uv < 1)),
        "Bad detail coordinates",
    )
    common = np.intersect1d(pick, f[~selected])
    old = np.concatenate([np.arange(len(v)), common])
    new = v[old].copy()
    new["uv"] *= 0.5
    table = np.arange(len(v), dtype="<u4")
    table[common] = np.arange(len(v), len(new))
    target = (uv.astype(float) * 0.25 + [0.625, 0.125]).astype("<f4")
    new["uv"][table[pick]] = target
    faces = f.copy()
    faces[selected] = table[f[selected]]
    return new, faces, old


def _verify(raw, original, f, pick, selected, uv, old):
    result, faces = _unpack(raw)
    # Index equality through the split map proves all corner positions and winding.
    _require(
        len(result) == len(old)
        and np.array_equal(old[faces], f)
        and np.array_equal(faces[~selected], f[~selected]),
        "Changed triangle winding",
    )
    _require(
        all(
            np.array_equal(result[key], original[key][old])
            for key in mesh.VERTEX.names
            if key != "uv"
        ),
        "Changed native attribute",
    )
    lookup = np.full(len(original), -1)
    lookup[pick] = np.arange(len(pick))
    actual = result["uv"]
    src = np.unique(faces[~selected])
    patch = np.unique(faces[selected])
    _require(
        len(patch) == len(pick)
        and not len(np.intersect1d(src, patch))
        and np.array_equal(actual[src] * 2, original["uv"][old[src]]),
        "Broken regional registration",
    )
    error = float(
        np.max(abs((actual[patch] - [0.625, 0.125]) * 4 - uv[lookup[old[patch]]]))
        * 1024
    )
    _require(error <= 0.00013, "Broken patch registration")
    return error


def section(raw, a, tri):
    _require(mesh.digest(raw) == SECTION, "Unknown control section")
    v, f = _unpack(raw)
    pick, sel = _map(v, f, a, tri)
    xyz = art_control.local(
        v["xyz"][pick], dict(mesh.toll_kerb.PLACEMENT, ground_offset_m=0)
    )
    delta = xyz - a[:, :3]
    sunk = delta[:, 2] < -0.5
    delta[sunk, 2] += 1
    _require(abs(delta).max() < 0.0003 and sunk.sum() == 284, "Wrong native positions")
    uv = a[:, 6:8]
    new, faces, old = _remap(v, f, pick, sel, uv)
    _require(len(new) == len(v) + 946, "Changed native perimeter")
    out = mesh._section(new, faces)
    error = _verify(out, v, f, pick, sel, uv, old)
    return out, {
        "vertices": len(new),
        "duplicates": len(new) - len(v),
        "sunk_preserved": int(sunk.sum()),
        "faces": len(f),
        "detail_faces": len(tri),
        "max_uv_error_texels": error,
        "max_registration_mm": 1000 * float(abs(delta).max()),
        "corners_verified": f.size,
    }


def _stretch(line, axis, last):
    # Keep BC1 colour endpoints. Repeat only the outermost pixel selectors.
    idx = line >> 32
    if axis == 0:
        sel = ((idx >> (24 if last else 0)) & 255) * 0x01010101
    else:
        sel = ((idx >> (6 if last else 0)) & 0x03030303) * 85
    return (line & 0xFFFFFFFF) | (sel << 32)


def _extend(src):
    """Double in both directions with clamped pixels at the two wrap edges."""
    n = len(src)
    _require(n >= 2 and n % 2 == 0 and src.shape == (n, n), "Invalid BC1 grid")
    out = np.empty((n * 2, n * 2), dtype="<u8")
    end = n + n // 2
    out[:n, :n] = src
    out[:n, n:end] = _stretch(src[:, -1:], 1, True)
    out[:n, end:] = _stretch(src[:, :1], 1, False)
    out[n:end] = _stretch(out[n - 1 : n], 0, True)
    out[end:] = _stretch(out[:1], 0, False)
    return out


def _combine(base, chart):
    """Exact existing compressed pixels plus gutters on both sides of each seam."""
    n = len(base)
    _require(n % 4 == 0 and len(chart) * 2 == n, "Bad chart layout")
    result = _extend(base)
    # Only write an inset in the right half. Keep a border on all four sides.
    k = len(chart)
    margin = max(1, k // 4)
    pad = _extend(chart)
    area = np.roll(pad, (margin, margin), axis=(0, 1))
    start = n // 4 - margin
    end = start + k + 2 * margin
    result[start:end, n + start : n + end] = area[: k + 2 * margin, : k + 2 * margin]
    _require(
        np.array_equal(result[:n, :n], base)
        and np.array_equal(
            result[n // 4 : n // 4 + k, 5 * n // 4 : 5 * n // 4 + k], chart
        ),
        "Lost exact high mip",
    )
    return result


def _guard(original, enhanced, uv, tri, side):
    # The detailed island edges were authored against the original chart.
    # Preserve every block intersecting the bilinear footprint of those edges.
    edges = patch_art.edges(tri)
    a, b = uv[edges].astype(float).transpose(1, 0, 2) * side - 0.5
    lo = np.floor(np.minimum(a, b)).astype(int) // 4
    hi = (np.floor(np.maximum(a, b)).astype(int) + 1) // 4
    keep = np.zeros(original.shape, bool)
    for (x, y), (xx, yy) in zip(lo, hi, strict=True):
        keep[max(y, 0) : yy + 1, max(x, 0) : xx + 1] = True
    return np.where(keep, original, enhanced)


def _blocks(raw, level):
    n, start, end = hill_art.layouts(raw)[level]
    return np.frombuffer(raw, "<u8", offset=start, count=(end - start) // 8).reshape(
        n // 4, n // 4
    )


def _coarse(base, chart, decode, encode):
    """Sub-block gutter widths at 32², 16², 8². Anchor both regional wrap edges."""
    n = len(base) * 4
    _require(n in (4, 8, 16), "Bad coarse size")
    k = n // 2
    regional = decode(base.tobytes(), n, n)
    axis = np.r_[np.arange(n), np.full(k, n - 1), np.zeros(k, int)]
    rgb = regional[axis[:, None], axis[None, :]]
    # At 8² a single pixel separates the regional and hill charts.
    # Reserve that pixel for the regional edge. Duplicate patch colours where possible.
    guard = n // 8
    lo, hi = n // 4 - guard, 3 * n // 4 + guard
    rgb[lo:hi, n + lo : n + hi] = np.pad(
        decode(chart, k, k), ((guard, guard), (guard, guard), (0, 0)), mode="edge"
    )
    q = n // 4
    blocks = np.frombuffer(encode(rgb), "<u8").reshape(2 * q, 2 * q).copy()
    blocks[:q, :q] = base
    if n == 16:
        blocks[1:3, 5:7] = np.frombuffer(chart, "<u8").reshape(2, 2)
    return blocks


def atlas(source, regional, detail, a, tri):
    codec = valley_trial._encoder().__globals__
    encode, decode = codec["encode_bc1"], codec["decode_bc1"]
    _require(
        [hill_art.layouts(x)[0][0] for x in (source, regional, detail)]
        == [2048, 2048, 1024],
        "Mismatched source textures",
    )
    header = bytearray(regional[:128])
    struct.pack_into("<5I", header, 12, 4096, 4096, 4096 * 4096 // 2, 0, 13)
    levels = []
    changed = []
    uv = a[:, 8:]
    seams = []
    for level in range(7):
        orig = _blocks(source, level)
        base = _blocks(regional, level)
        patch = _blocks(detail, level)
        n = len(base) * 4
        if level < 3:
            base = _guard(orig, base, uv, tri, n)
            changed.append(int((base != orig).sum()))
        if level == 0:
            image = decode(base.tobytes(), n, n)
        if level < 4:
            chart = decode(patch.tobytes(), n // 2, n // 2)
            stats = patch_art.seam_error(image, uv, chart, a[:, 6:8], tri)
            _require(
                stats["edges"] == 954 and (level > 0 or stats["p99"] < 10),
                "Hill boundary drift",
            )
            seams.append(stats)
        levels.append(_combine(base, patch).tobytes())
    for level in range(7, 10):
        _, start, end = hill_art.layouts(detail)[level]
        coarse = _coarse(_blocks(regional, level), detail[start:end], decode, encode)
        levels.append(coarse.tobytes())
    # The final 4, 2 and 1 pixel levels share a single BC1 block per mip.
    pixels = decode(levels[-1], 8, 8)
    for level in range(10, 13):
        n = len(pixels) // 2
        pixels = np.rint(pixels.reshape(n, 2, n, 2, 3).mean((1, 3))).astype("u1")
        data = encode(pixels)
        levels.append(data)
    result = bytes(header) + b"".join(levels)
    _require(len(hill_art.layouts(result)) == 13, "Missing mips")
    return result, {
        "width": 4096,
        "mips": 13,
        "exact_detail_levels": 8,
        "regional_changes": changed,
        "boundary_33_samples_per_edge": seams,
    }


def build(label):
    _require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", label), "Invalid trial name")
    info = json.loads(_read(PATCH / "index.json", CHART))
    a, tri = _chart(info)
    raw = control()
    slot, checks = section(raw, a, tri)
    original = _read(HILLS / "source.dds", info["source"])
    regional = _read(HILLS / "foothills.dds", REGIONAL)
    detail = _read(PATCH / "upland-1024.dds", info["textures"]["1024"]["dds"])
    texture, levels = atlas(original, regional, detail, a, tri)
    result = dict(
        slot=38,
        export=882,
        start=START,
        stop=STOP,
        mesh_sha256=MESH,
        parent_section_sha256=SECTION,
        section_sha256=mesh.digest(slot),
        section_bytes=len(slot),
        texture_sha256=mesh.digest(texture),
        texture_bytes=len(texture),
        regional_sha256=REGIONAL,
        patch_sha256=mesh.digest(detail),
        chart_sha256=CHART,
        credit=CREDIT,
        game_tested=False,
        **checks,
        **levels,
    )
    output = ROOT / label
    output.mkdir(parents=True, exist_ok=False)
    (output / "section.bin").write_bytes(slot)
    (output / "touge_vista.dds").write_bytes(texture)
    (output / "summary.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    return result


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("label")
    print(json.dumps(build(arg.parse_args().label), indent=2))
