"""Artificial keyed byte ranges for the offline grove comparison."""

import hashlib
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from integrations import grove_chunks as chunks


def assemble(path, rows):
    """Write a small synthetic index. Only key 0 is a directory-less footer."""

    def u32(*values):
        return struct.pack(f"<{len(values)}I", *values)

    def text(s):
        return u32(len(s) + 1) + s + b"\0"

    named = [(k, i) for i, (k, _) in enumerate(rows) if k != 0]
    count = len(named)
    nil = 2**32 - 1
    folder = text(b"demo/") + u32(1, nil, nil, nil, 0, count)
    for j, (_, i) in enumerate(named):
        folder += u32(j, j + 1 if j + 1 < count else nil, i)
    folder += u32(count) + b"".join(text(f"item{k}".encode()) for k, _ in named)
    header = bytearray(144)
    header[:16] = b"-==--==--==--==-"
    ids = offsets = blocks = tags = body = b""
    number = 0
    for k, value in rows:
        ids += k.to_bytes(12, "little")
        offsets += (number * 65536).to_bytes(5, "big") + len(value).to_bytes(5, "big")
        for p in range(0, len(value), 65536):
            size = min(len(value) - p, 65536)
            blocks += (
                (len(body) + p).to_bytes(5, "little")
                + size.to_bytes(3, "little") * 2
                + b"\0"
            )
            number += 1
        # Opaque fixture tags only. Comparison does not calculate a container hash.
        tags += hashlib.sha256(value).digest()[:20] + bytes(4)
        body += value
    header[16:56] = u32(8, 144, len(rows), number, 12, 0, 32, 65536, len(folder), 1)
    header[80:96] = u32(8, 0, nil, nil)
    path.write_bytes(bytes(header) + ids + offsets + blocks + folder + tags)
    return body


@pytest.fixture
def paths(tmp_path):
    return tmp_path / "old.utoc", tmp_path / "new.utoc"


def test_moved_material_crossing_block_is_valid(paths):
    x, y = paths
    payload = b"k" * 65534
    a = assemble(x, [(3, b"road"), (7, payload + b"green"), (0, b"end")])
    b = assemble(y, [(7, payload + b"cedar"), (3, b"road"), (0, b"end")])
    proof = chunks.compare(x, y, a, b, source=b"green", active=b"cedar")
    assert proof["control_offset"] == 65538 and proof["offset"] == 65534
    assert proof["chunk_offset"] == 65534
    assert proof["order_changes"] == 2 and proof["relocated_chunks"] == 2


@pytest.mark.parametrize(
    "bad",
    [
        "shift",
        "inside",
        "other",
        "remap",
        "relabel",
        "duplicate",
        "split",
        "footer",
        "size",
    ],
)
def test_altered_content_rejected_even_if_repacked(paths, bad):
    x, y = paths
    old = [(1, b"abc"), (2, b"xgreeny"), (0, b"end")]
    new = [(2, b"xcedary"), (1, b"abc"), (0, b"end")]
    if bad == "shift":
        new[0] = (2, b"cedarxy")
    elif bad == "inside":
        new[0] = (2, b"xcedarz")
    elif bad == "other":
        new[1] = (1, b"ABC")
    elif bad == "remap":
        old[0] = (1, b"xsky__y")
        new = [(1, b"xcedary"), (2, b"xsky__y"), (0, b"end")]
    elif bad == "relabel":
        new[1] = (3, b"abc")
    elif bad == "duplicate":
        new[1] = (2, b"abc")
    elif bad == "split":
        old = [(1, b"xgre"), (2, b"eny"), (0, b"end")]
        new = [(1, b"xced"), (2, b"ary"), (0, b"end")]
    elif bad == "footer":
        old = [(1, b"abc"), (0, b"green")]
        new = [(1, b"abc"), (0, b"cedar")]
    elif bad == "size":
        new = [(2, b"xcedarye"), (1, b"abc"), (0, b"nd")]
    a = assemble(x, old)
    b = assemble(y, new)
    with pytest.raises(ValueError):
        chunks.compare(x, y, a, b, source=b"green", active=b"cedar")


@pytest.mark.parametrize(
    "field",
    [
        0,
        16,
        20,
        24,
        28,
        32,
        36,
        40,
        44,
        48,
        52,
        64,
        80,
        84,
        88,
        96,
        143,
        144 + 3 * 12 + 4,
        144 + 3 * 12 + 9,
        144 + 3 * 22,
        144 + 3 * 22 + 5,
        144 + 3 * 22 + 8,
        144 + 3 * 22 + 11,
        -1,
    ],
)
def test_unsupported_header_gap_or_truncated_block(paths, field):
    x, _ = paths
    payload = assemble(x, [(1, b"abc"), (2, b"xyz"), (0, b"end")])
    index = bytearray(x.read_bytes())
    index[field] ^= 1
    x.write_bytes(index)
    with pytest.raises(ValueError):
        chunks.index(x, len(payload))


@pytest.mark.parametrize(
    "bad",
    [
        "gap",
        "truncated",
        "extra",
        "index",
        "tags",
        "header",
        "names",
        "bind",
        "loop",
        "directory_length",
    ],
)
def test_registry_content_and_directory_proof(paths, bad):
    x, y = paths
    a = assemble(x, [(1, b"plant"), (2, b"sky"), (0, b"end")])
    b = assemble(y, [(2, b"sky"), (1, b"plant"), (0, b"end")])
    assert chunks.compare(x, y, a, b)["order_changes"] == 2
    idx = bytearray(y.read_bytes())
    if bad == "gap":
        idx[144 + 3 * 22 + 12] += 1
    elif bad == "truncated":
        b = b[:-1]
    elif bad == "extra":
        b += b"."
    elif bad == "index":
        idx = idx[:-1]
    elif bad == "tags":
        idx[-24] ^= 1
    elif bad == "header":
        idx[56] ^= 1
    elif bad == "names":
        idx = idx.replace(b"item2", b"item9")
    elif bad == "bind":
        idx = (
            idx.replace(b"item2", b"temp!")
            .replace(b"item1", b"item2")
            .replace(b"temp!", b"item1")
        )
    elif bad == "loop":
        # First file points to itself.
        offset = 144 + 3 * (22 + 12) + 10 + 24 + 4
        idx[offset : offset + 4] = bytes(4)
    else:
        idx[144 + 3 * (22 + 12)] = 255
    y.write_bytes(idx)
    with pytest.raises(ValueError):
        chunks.compare(x, y, a, b)
