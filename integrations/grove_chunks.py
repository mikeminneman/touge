"""Compare two local Touge exports in the pinned plain, single-partition layout."""

import hashlib
import struct
from dataclasses import dataclass

from touge.acr import _require
from touge.project import sha

HEADER = 144
BLOCK = 65536
NONE = 0xFFFFFFFF
REGISTRY = "zz_touge_registry_P"
MAGIC = b"-==--==--==--==-"


@dataclass(frozen=True)
class Index:
    header: bytes
    ranges: dict[bytes, tuple[int, int]]
    tags: dict[bytes, bytes]
    paths: dict[tuple[bytes, ...], bytes]


def _directory(data, ids):
    """Compare directory bindings by actual indexed path, independent of row order."""
    pos = 0

    def take(length):
        nonlocal pos
        _require(0 < length <= len(data) - pos, "Truncated Touge directory")
        pos += length
        return data[pos - length : pos]

    def count():
        return int.from_bytes(take(4), "little")

    def label():
        value = take(count())
        _require(
            value.endswith(b"\0") and b"\0" not in value[:-1], "Invalid Touge name"
        )
        return value[:-1]

    mount = label()
    folders = [struct.unpack("<4I", take(16)) for _ in range(count())]
    files = [struct.unpack("<3I", take(12)) for _ in range(count())]
    labels = [label() for _ in range(count())]
    _require(
        pos == len(data)
        and folders
        and files
        and len(files) == len(ids) - 1
        and folders[0][0] == folders[0][2] == NONE
        and len(set(labels)) == len(labels),
        "Unexpected Touge directory layout",
    )
    used, seen, seen_files = set(), set(), set()

    def name(k):
        _require(k < len(labels) and labels[k], "Unknown directory label")
        used.add(k)
        return labels[k]

    paths = {}
    pending = [(0, (mount,))]
    while pending:
        row, parent = pending.pop()
        _require(row < len(folders) and row not in seen, "Invalid Touge directory link")
        seen.add(row)
        title, child, sibling, file = folders[row]
        if sibling != NONE:
            pending.append((sibling, parent))
        prefix = parent + (name(title),) if row else parent
        _require(child != NONE or file != NONE, "Empty Touge directory")
        if child != NONE:
            pending.append((child, prefix))
        while file != NONE:
            _require(
                file < len(files) and file not in seen_files, "Invalid Touge file link"
            )
            seen_files.add(file)
            leaf, file, item = files[file]
            path = prefix + (name(leaf),)
            _require(
                item < len(ids) and path not in paths,
                "Duplicate path or bad Touge chunk index",
            )
            paths[path] = ids[item]
    _require(
        len(seen) == len(folders)
        and len(paths) == len(files) == len(set(paths.values()))
        and len(used) == len(labels),
        "Incomplete Touge directory",
    )
    return paths


def index(path, size):
    """Accept only the uncompressed indexed v8 form written for this project."""
    _require(
        HEADER <= path.stat().st_size < 8 * 1024 * 1024, "Unexpected Touge index length"
    )
    data = path.read_bytes()
    version, header, n, count, stride, methods, width, block, di, parts = (
        struct.unpack_from("<10I", data, 16)
    )
    _require(
        data[:16] == MAGIC
        and version == 8
        and header == HEADER
        and 2 <= n <= count
        and (stride, methods, width, block, parts) == (12, 0, 32, BLOCK, 1)
        and not any(data[64:80])
        and struct.unpack_from("<IIQ", data, 80) == (8, 0, 2**64 - 1)
        and not any(data[96:HEADER])
        and len(data) == HEADER + 22 * n + stride * count + di + 24 * n,
        "Unsupported Touge index, flags, partition or length",
    )
    ids = [data[k : k + 12] for k in range(HEADER, HEADER + 12 * n, 12)]
    _require(len(set(ids)) == n, "Repeated Touge chunk ID")
    logical = HEADER + 12 * n
    blocks = logical + 10 * n
    start = blocks + stride * count
    ranges = {}
    tags = {}
    cursor = number = 0
    for i, key in enumerate(ids):
        pos = logical + 10 * i
        offset = int.from_bytes(data[pos : pos + 5], "big")
        length = int.from_bytes(data[pos + 5 : pos + 10], "big")
        _require(
            offset == number * BLOCK and 0 < length <= size - cursor,
            "Missing or overlapping Touge range",
        )
        ranges[key] = (cursor, length)
        for step in range(0, length, BLOCK):
            p = blocks + stride * number
            amount = min(BLOCK, length - step)
            _require(
                number < count
                and int.from_bytes(data[p : p + 5], "little") == cursor
                and int.from_bytes(data[p + 5 : p + 8], "little") == amount
                and int.from_bytes(data[p + 8 : p + 12], "little") == amount,
                "Unsupported Touge block, gap or truncation",
            )
            number += 1
            cursor += amount
        t = start + di + 24 * i
        tag = data[t : t + 20]
        _require(
            any(tag) and not any(data[t + 20 : t + 24]),
            "Unsupported Touge chunk metadata",
        )
        tags[key] = tag
    _require(number == count and cursor == size, "Uncovered Touge bytes or blocks")
    return Index(data[:HEADER], ranges, tags, _directory(data[start : start + di], ids))


def _identical(before, after, i, j, size):
    """Limit temporary copies even for the large road and terrain exports."""
    for step in range(0, size, 1 << 20):
        end = min(step + (1 << 20), size)
        _require(
            before[i + step : i + end] == after[j + step : j + end],
            "Unexpected Touge chunk content change",
        )


def compare(old_index, new_index, before, after, *, source=None, active=None):
    """Check each byte at its offset within the same ID, permitting one complete replacement."""
    old = index(old_index, len(before))
    new = index(new_index, len(after))
    _require(
        old.header == new.header
        and old.paths == new.paths
        and old.ranges.keys() == new.ranges.keys()
        and len(before) == len(after),
        "Changed Touge header, directory bindings or chunk IDs",
    )
    changed = None
    proof = {}
    if source is not None or active is not None:
        _require(
            source and active and source != active and len(source) == len(active),
            "Invalid grove replacement",
        )
        a = before.find(source)
        b = after.find(active)
        _require(
            a >= 0
            and b >= 0
            and before.find(source, a + 1) == after.find(active, b + 1) == -1
            and before.find(active) == after.find(source) == -1,
            "Missing, duplicate or stale grove mip chain",
        )
        for key, (offset, size) in old.ranges.items():
            if offset <= a and a + len(source) <= offset + size:
                changed = key
                break
        _require(
            changed is not None and changed in old.paths.values(),
            "Unindexed or split grove mip chain",
        )
        relative = a - offset
        _require(
            new.ranges[changed][0] + relative == b,
            "Grove replacement moved within or across chunks",
        )
        proof = {
            "control_offset": a,
            "offset": b,
            "chunk_offset": relative,
            "chain_bytes": len(active),
            "chunk_id_sha256": hashlib.sha256(changed).hexdigest(),
        }
    for key, (i, length) in old.ranges.items():
        j, other = new.ranges[key]
        _require(
            length == other and (old.tags[key] != new.tags[key]) == (key == changed),
            "Changed Touge chunk length or unexpected tag",
        )
        if key == changed:
            _identical(before, after, i, j, relative)
            end = relative + len(source)
            _identical(before, after, i + end, j + end, length - end)
        else:
            _identical(before, after, i, j, length)
    return {
        **proof,
        "chunks": len(old.ranges),
        "order_changes": sum(
            a != b for a, b in zip(old.ranges, new.ranges, strict=True)
        ),
        "relocated_chunks": sum(
            old.ranges[k][0] != new.ranges[k][0] for k in old.ranges
        ),
    }


def containers(folder, stage):
    """Pin every file size and both unchanged PAKs without interpreting their contents."""
    files = [
        folder / (name + ext)
        for name in (REGISTRY, stage)
        for ext in (".ucas", ".utoc", ".pak")
    ]
    return {
        "bytes": {f.name: f.stat().st_size for f in files},
        "pak_sha256": {f.name: sha(f) for f in files if f.suffix == ".pak"},
    }


def registry(old, new):
    """Require identical content under every registry ID."""
    a, b = (folder / (REGISTRY + ".ucas") for folder in (old, new))
    _require(
        a.stat().st_size == b.stat().st_size < 8 * 1024 * 1024,
        "Unexpected Touge registry length",
    )
    return compare(
        a.with_suffix(".utoc"), b.with_suffix(".utoc"), a.read_bytes(), b.read_bytes()
    )
