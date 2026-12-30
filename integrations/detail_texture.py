"""Repack the stage's own regional BC1 texture with a full-resolution atlas.

Keep the existing inline, single-export slot. All payload offsets below are
relative to the export, except for the package header's absolute table offsets.
"""

import struct
from hashlib import sha256

from touge.acr import _require

STEM = "T_touge_vista"
ORIGINAL = "4f8e926f4980a82129b0e53b4bae183455761f00f1eecf589ca7e2edbb0c8d62"
TABLE = struct.Struct("<QqQQ")
TAG = bytes.fromhex("c1832a9e")


def _sizes(side):
    return [8 * max(1, (side >> i) // 4) ** 2 for i in range(side.bit_length())]


def _dds(raw):
    _require(
        len(raw) >= 128 and raw[:4] == b"DDS " and raw[84:88] == b"DXT1",
        "Expected BC1 DDS",
    )
    header = struct.unpack_from("<31I", raw, 4)
    side = header[2]
    _require(
        header[0] == 124
        and header[18] == 32
        and header[19] & 4
        and header[27] == 0
        and side == header[3] == 4096
        and header[6] == side.bit_length(),
        "Expected flat 4096 BC1 with all mips",
    )
    _require(len(raw) == 128 + sum(_sizes(side)), "Invalid DDS payload length")
    return side, raw[128:]


def _read(raw, side):
    """Read all slices and verify both copies of each offset and size."""
    sizes = _sizes(side)
    minimum = (
        216 + TABLE.size * len(sizes) + 136 + 109 + 16 * len(sizes) + sum(sizes) + 16
    )
    _require(len(raw) == minimum and raw[-4:] == TAG, "Missing texture package or tag")
    h = struct.unpack_from("<15I", raw)
    start = h[1]
    _require(
        start == h[6] + 136
        and start + 113 < len(raw)
        and h[6] == 216 + TABLE.size * len(sizes)
        and h[8] == h[6] + 24
        and h[9] == h[8] + 72
        and struct.unpack_from("<QQ", raw, h[8]) == (0, len(raw) - start - 4)
        and struct.unpack_from("<Q", raw, 208) == (TABLE.size * len(sizes),),
        "Unexpected inline BC1 header",
    )
    body = raw[start:-4]
    _require(
        struct.unpack_from("<2I", body, 4) == (side, side)
        and struct.unpack_from("<Q", body, 53) == (len(body) - 61,)
        and struct.unpack_from("<4I8sII", body, 77)
        == (side, side, 1, 8, b"PF_DXT1\0", 0, len(sizes)),
        "Invalid BC1 platform data",
    )
    levels = []
    pos = 109
    for i, size in enumerate(sizes):
        dim = side >> i
        _require(
            pos + 16 + size <= len(body)
            and TABLE.unpack_from(raw, 216 + TABLE.size * i) == (pos + 4, -1, size, 72)
            and struct.unpack_from("<I", body, pos) == (i,)
            and struct.unpack_from("<3I", body, pos + 4 + size) == (dim, dim, 1),
            "Unexpected BC1 mip record",
        )
        levels.append(body[pos + 4 : pos + 4 + size])
        pos += size + 16
    _require(body[pos:] == bytes(12), "Unexpected end of texture")
    return b"".join(levels)


def _write(control, side, levels):
    old = list(struct.unpack_from("<15I", control))
    sizes = _sizes(side)
    _require(len(levels) == sum(sizes), "Unexpected BC1 byte count")
    body = bytearray(control[old[1] : old[1] + 109])
    for offset in (4, 77):
        struct.pack_into("<2I", body, offset, side, side)
    struct.pack_into("<I", body, 105, len(sizes))
    entries = bytearray()
    offset = 0
    for i, size in enumerate(sizes):
        dim = side >> i
        body += struct.pack("<I", i)
        entries += TABLE.pack(len(body), -1, size, 72)
        body += levels[offset : offset + size]
        body += struct.pack("<3I", dim, dim, 1)
        offset += size
    body += bytes(12)
    struct.pack_into("<Q", body, 53, len(body) - 61)
    header = (
        bytearray(control[:208])
        + struct.pack("<Q", len(entries))
        + entries
        + control[old[6] : old[1]]
    )
    delta = len(header) - old[1]
    h = old.copy()
    for i in (1, *range(6, 15)):
        h[i] += delta
    # One 44-byte record per mip in the legacy header, 32 bytes in Zen.
    h[5] += 44 * (delta // TABLE.size)
    struct.pack_into("<15I", header, 0, *h)
    struct.pack_into("<Q", header, h[8] + 8, len(body))
    return bytes(header + body + TAG)


def assemble(control, dds):
    _require(sha256(control).hexdigest() == ORIGINAL, "Changed regional stage texture")
    restored = _write(control, 2048, _read(control, 2048))
    _require(restored == control, "Original BC1 replay failed")
    side, levels = _dds(dds)
    data = _write(control, side, levels)
    _require(_read(data, side) == levels, "BC1 atlas did not round trip")
    _require(
        _write(data, 2048, _read(control, 2048)) == control,
        "Unrelated texture metadata changed",
    )
    return data
