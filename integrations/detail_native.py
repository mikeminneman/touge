"""Narrow, offline detail pass on the registered Skyline operations comparison.

Accept only the complete original UE visual export replacement (index 882)
and approved stage-authored texture packages. No material swaps, object
imports, registry changes, or modifications to earlier trials.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
from functools import lru_cache
from pathlib import Path

from integrations import grass_native as grass
from integrations import nagao_native as pilot
from integrations import toll_grass as booth
from touge.acr import _require

ROOT = grass.WORK / "skyline/detail-native"
PARENT = grass.WORK / "skyline/event-native/rally"
DIST = PARENT / "dist"
PRIOR_SHA = "450eac837d7fa61b52c108ece79a794256bdf5e8373afbb133e18b47a4d6907c"
MESH_SHA = "461bc7a0866b921010fe23a4e088e31b407975083d35134f9d19cd7ad485d75b"
MESH = 882
EXPORTS = 1892
TEXTURES = f"../../../{grass.PREFIX}/Tex/"
RETOC = grass.TOOLS / "bin/retoc.exe"
RETOC_SHA = "6e9b61e1b92c0fc1b5f3fb4401673462e6525b287371aed325de6d73750e9425"


def _digest_json(path, sha):
    data = Path(path).read_bytes()
    _require(
        hashlib.sha256(data).hexdigest() == sha, "Incorrect ticket or registered parent"
    )
    return json.loads(data)


def _registered():
    summary = _digest_json(PARENT / "summary.json", PRIOR_SHA)
    _require(
        summary["mesh_sha256"] == MESH_SHA
        and summary["collision_sha256"] == booth.COLLISION,
        "Unregistered control",
    )
    return summary


@lru_cache(maxsize=1)
def _ranges(stamp):
    summary = _registered()
    grass.pinned(DIST, {k: summary["files"][k] for k in (pilot.TOC, pilot.DATA)})
    with booth._read(DIST) as (data, index):
        start, _, rows, _, _ = booth._cell(data, index, EXPORTS)
        offset, size, _ = rows[MESH]
        _require(
            hashlib.sha256(
                memoryview(data)[start + offset : start + offset + size]
            ).hexdigest()
            == MESH_SHA,
            "Unregistered control geometry",
        )
        textures = {
            Path(k).stem: index.ranges[v]
            for k, v in index.paths.items()
            if k.startswith(TEXTURES) and k.endswith(".uasset")
        }
        return (DIST / pilot.DATA, start + offset, size), textures


def _source():
    return _ranges(
        tuple(
            (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            for stat in ((DIST / k).stat() for k in (pilot.TOC, pilot.DATA))
        )
    )


def mesh_range():
    """File, absolute byte offset and length for a read-only streamed control."""
    return _source()[0]


def read_mesh():
    """Raw gameplay visual export only, without the Zen package header."""
    file, start, size = mesh_range()
    with file.open("rb") as stream:
        stream.seek(start)
        result = stream.read(size)
    _require(hashlib.sha256(result).hexdigest() == MESH_SHA, "Control geometry changed")
    return result


def texture_stems():
    return tuple(sorted(_source()[1]))


def read_texture(stem):
    """Complete original Zen texture chunk by stem, including header and tag."""
    ranges = _source()[1]
    _require(stem in ranges, "Unknown stage texture")
    offset, size = ranges[stem]
    with (DIST / pilot.DATA).open("rb") as stream:
        stream.seek(offset)
        result = stream.read(size)
    _require(len(result) == size, "Incomplete texture")
    return result


def _fresh(label):
    _require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", label), "Expected private label")
    path = ROOT / label
    _require(
        path.resolve() == path
        and path.is_relative_to(grass.WORK.resolve())
        and not os.path.lexists(path),
        "Unsafe or existing detail trial",
    )
    path.mkdir(parents=True)
    return path


def _texture(stem):
    return TEXTURES + stem + ".uasset"


def _approve(ticket, pin):
    spec = _digest_json(ticket, pin)
    textures = spec.get("textures", {})
    _require(
        isinstance(textures, dict) and set(textures) <= set(texture_stems()),
        "Unknown texture package",
    )
    _require(spec.get("mesh") or textures, "No detail edits")
    patches = {_texture(stem): item for stem, item in textures.items()}
    if spec.get("mesh"):
        patches[pilot.CELL] = spec["mesh"]
    out = {}
    for name, record in patches.items():
        _require(
            isinstance(record, dict)
            and {"file", "sha256"} <= record.keys()
            and re.fullmatch("[a-f0-9]{64}", record["sha256"]),
            "Incomplete file pin",
        )
        source = (Path(ticket).resolve().parent / record["file"]).resolve()
        _require(
            source.is_file() and grass.digest(source) == record["sha256"],
            f"Unregistered {Path(name).name}",
        )
        out[name] = source, record["sha256"]
    return out


def _resize(header, count, index, size):
    """Rebase the contiguous serialized export bodies. All binding bytes survive."""
    h = struct.unpack_from("<15I", header)
    _require(
        len(header) == h[1]
        and h[9] - h[8] == 72 * count
        and 0 <= index < count
        and size > 0,
        "Unexpected export table",
    )
    out = bytearray(header)
    cursor = delta = 0
    for i in range(count):
        pos = h[8] + 72 * i
        start, n = struct.unpack_from("<QQ", header, pos)
        _require(start == cursor, "Non-contiguous export table")
        if i == index:
            delta = size - n
            struct.pack_into("<Q", out, pos + 8, size)
        elif i > index:
            struct.pack_into("<Q", out, pos, start + delta)
        cursor += n
    return bytes(out)


def _mesh(data, idx):
    start, total = idx.ranges[idx.paths[pilot.CELL]]
    body, end, rows, _, _ = booth._cell(data, idx, EXPORTS)
    offset, size, _ = rows[MESH]
    _require(end == start + total and offset > 0 and size > 197, "Wrong visual export")
    return start, body, body + offset, size, end


def _copy(stream, data, i, j):
    for pos in range(i, j, 1 << 20):
        stream.write(data[pos : min(pos + (1 << 20), j)])


def _write_cell(data, idx, source, target):
    start, body, off, size, end = _mesh(data, idx)
    new_size = source.stat().st_size
    header = _resize(data[start:body], EXPORTS, MESH, new_size)
    with target.open("xb") as writer, source.open("rb") as reader:
        writer.write(header)
        _copy(writer, data, body, off)
        shutil.copyfileobj(reader, writer, 1 << 20)
        _copy(writer, data, off + size, end)


def _check_cell(a, old, b, new, mesh_pin):
    start, body, off, size, end = _mesh(a, old)
    pos, base, revised, n, stop = _mesh(b, new)
    _require(
        stop - revised - n == end - off - size
        and off - body == revised - base
        and b[pos:base] == _resize(a[start:body], EXPORTS, MESH, n),
        "Unexpected cell header or export count",
    )
    booth.chunks._identical(a, b, body, base, off - body)
    booth.chunks._identical(a, b, off + size, revised + n, end - off - size)
    _require(
        a[off : off + 21] == b[revised : revised + 21]
        and a[off + size - 176 : off + size] == b[revised + n - 176 : revised + n],
        "Changed visual section count or material bindings",
    )
    _require(
        hashlib.sha256(memoryview(b)[revised : revised + n]).hexdigest() == mesh_pin,
        "Visual export did not match supplied bytes",
    )
    return n


def _bc1(chunk):
    """Validate each inline BC1 mip independently of the supplied digest."""
    h = struct.unpack_from("<15I", chunk)
    base = h[1]
    size = len(chunk) - base - 4
    _require(
        60 < base < 1 << 20
        and h[9] - h[8] == 72
        and size >= 149
        and struct.unpack_from("<QQ", chunk, h[8]) == (0, size)
        and chunk[base : base + 4] == b"\x04\x04\x19\x03"
        and chunk[base + 93 : base + 101] == b"PF_DXT1\0"
        and struct.unpack_from("<Q", chunk, base + 53)[0] == size - 61,
        "Invalid single-export BC1 texture",
    )
    w, t = struct.unpack_from("<II", chunk, base + 4)
    levels = struct.unpack_from("<I", chunk, base + 105)[0]
    bulk = h[6] - levels * 32
    _require(
        w > 0
        and t > 0
        and w & (w - 1) == 0
        and t & (t - 1) == 0
        and (w, t) == struct.unpack_from("<II", chunk, base + 77)
        and 0 < levels <= max(w, t).bit_length()
        and bulk >= 68
        and struct.unpack_from("<Q", chunk, bulk - 8)[0] == 32 * levels,
        "Invalid texture extent or bulk directory",
    )
    off = 113
    for level in range(levels):
        x, y = max(1, w >> level), max(1, t >> level)
        n = ((x + 3) // 4) * ((y + 3) // 4) * 8
        _require(
            off + n + 12 <= size
            and struct.unpack_from("<QqQQ", chunk, bulk + 32 * level)
            == (off, -1, n, 72)
            and struct.unpack_from("<I", chunk, base + off - 4)[0] == level
            and struct.unpack_from("<III", chunk, base + off + n) == (x, y, 1),
            "Malformed compressed mip or inline offset",
        )
        off += n + 16
    _require(
        off + 8 == size and chunk[-16:] == bytes(12) + b"\xc1\x83\x2a\x9e",
        "Invalid texture trailer",
    )
    return h, bulk, {"width": w, "height": t, "mips": levels, "bytes": len(chunk)}


def _check_texture(old, new):
    a, bulk, old_desc = _bc1(old)
    b, new_bulk, desc = _bc1(new)
    extra = desc["mips"] - old_desc["mips"]
    _require(
        bulk == new_bulk
        and b[1] == a[1] + 32 * extra
        and b[5] == a[5] + 44 * extra
        and all(b[i] == a[i] + 32 * extra for i in range(6, 15))
        and a[0] == b[0]
        and a[2:5] == b[2:5]
        and old[60 : bulk - 8] == new[60 : bulk - 8]
        and old[a[6] : a[8] + 8] == new[b[6] : b[8] + 8]
        and old[a[8] + 16 : a[1]] == new[b[8] + 16 : b[1]],
        "Changed texture name, class, dependency or import",
    )
    _require(
        all(
            old[a[1] + i : a[1] + j] == new[b[1] + i : b[1] + j]
            for i, j in ((12, 53), (61, 77), (85, 105))
        ),
        "Changed texture properties",
    )
    return desc


def _packed(folder, patches):
    textures = {}
    with booth._read(DIST) as (a, old), booth._read(folder) as (b, new):
        _require(
            len(old.paths) == 252
            and old.paths == new.paths
            and old.ranges.keys() == new.ranges.keys(),
            "Changed parent paths or IDs",
        )
        approved = {old.paths[k] for k in patches}
        for key, (i, n) in old.ranges.items():
            if key in approved:
                continue
            j, m = new.ranges[key]
            _require(
                n == m and old.tags[key] == new.tags[key], "Unapproved chunk changed"
            )
            booth.chunks._identical(a, b, i, j, n)
        for path, (_, sha) in patches.items():
            if path == pilot.CELL:
                continue
            key = old.paths[path]
            i, n = old.ranges[key]
            j, m = new.ranges[key]
            _require(
                hashlib.sha256(memoryview(b)[j : j + m]).hexdigest() == sha,
                "Wrong packed texture digest",
            )
            textures[Path(path).stem] = {
                **_check_texture(a[i : i + n], b[j : j + m]),
                "sha256": sha,
            }
        mesh = patches.get(pilot.CELL, (None, MESH_SHA))[1]
        size = _check_cell(a, old, b, new, mesh)
        changed = [
            k
            for k in sorted(patches)
            if old.tags[old.paths[k]] != new.tags[new.paths[k]]
        ]
        _require(changed, "No changed detail payload")
        return {
            "changed": changed,
            "retained_chunks": len(old.ranges) - len(changed),
            "retained_exports": EXPORTS - int(mesh != MESH_SHA),
            "mesh_bytes": size,
            "mesh_sha256": mesh,
            "textures": textures,
        }


def _run(folder, *args):
    subprocess.run(
        [str(RETOC), *map(str, args)],
        check=True,
        cwd=folder,
        env={**os.environ, "RAYON_NUM_THREADS": "2"},
        creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS,
    )


def _stage(dest, patches):
    raw = dest / "raw"
    _run(dest, "unpack-raw", DIST / pilot.TOC, raw)
    manifest = json.loads((raw / "manifest.json").read_bytes())["chunk_paths"]
    with booth._read(DIST) as (data, idx):
        _require(
            manifest == {i.hex(): k for k, i in idx.paths.items()},
            "Wrong raw directory",
        )
        originals = dest / "prior"
        originals.mkdir()
        for path, (file, _) in patches.items():
            key = idx.paths[path]
            target = raw / "chunks" / key.hex()
            _require(
                target.resolve() == target and target.stat().st_nlink == 1,
                "Unexpected shared chunk",
            )
            target.rename(originals / target.name)
            if path == pilot.CELL:
                _write_cell(data, idx, file, target)
            else:
                i, n = idx.ranges[key]
                _check_texture(data[i : i + n], file.read_bytes())
                with file.open("rb") as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output, 1 << 20)
    final = dest / "dist"
    final.mkdir()
    _run(dest, "pack-raw", raw, final / pilot.TOC)
    for k in pilot.STATIC:
        shutil.copyfile(DIST / k, final / k)
    return final


def _mount(dest, digests):
    mounted = dest / "view" / pilot.PAKS
    mounted.mkdir(parents=True)
    for f in (PARENT / "view" / pilot.PAKS).iterdir():
        if f.name.startswith(("global.", "pakchunk")) and f.suffix in (
            ".ucas",
            ".utoc",
            ".pak",
        ):
            os.link(f, mounted / f.name)
    for name in digests:
        shutil.copyfile(dest / "dist" / name, mounted / name)
    grass.pinned(mounted, digests)
    for pattern in (
        "TougeSkylinePilot/_Generated_/" + grass.CELL,
        "Touge/Stages/TougeSkylinePilot/Tex/",
    ):
        _run(
            dest,
            "to-legacy",
            "--version",
            "UE5_6",
            "--no-shaders",
            "--no-script-objects",
            "--filter",
            pattern,
            mounted,
            dest / "back",
        )


def _check_legacy(dest):
    expected = {}
    with booth._read(dest / "dist") as (data, index):
        for path, key in index.paths.items():
            if path != pilot.CELL and not path.startswith(TEXTURES):
                continue
            file = dest / "back" / path.removeprefix("../../../")
            start, n = index.ranges[key]
            h = struct.unpack_from("<15I", data, start)
            expected_sha = hashlib.sha256(
                memoryview(data)[start + h[1] : start + n]
            ).hexdigest()
            _require(
                file.stat().st_size == h[5]
                and grass.digest(file.with_suffix(".uexp")) == expected_sha,
                f"Legacy round-trip mismatch: {file.name}",
            )
            expected[file.stem] = expected_sha
    return expected


def _inputs():
    summary = _registered()
    grass.pinned(DIST, summary["files"])
    _require(grass.digest(RETOC) == RETOC_SHA, "Unexpected retoc tool")
    return summary


def verify(dest, ticket, ticket_sha):
    """Revalidate a completed output offline against the immutable rally parent."""
    return _verify(
        Path(dest).resolve(), _approve(ticket, ticket_sha), ticket_sha, _inputs(), False
    )


def _verify(dest, patches, ticket_sha, prior, mount):
    final = dest / "dist"
    _require(
        final.resolve() == final
        and final.is_relative_to(ROOT)
        and {p.name for p in final.iterdir()} == prior["files"].keys()
        and all(
            p.resolve() == p and p.is_file() and p.stat().st_nlink == 1
            for p in final.iterdir()
        ),
        "Expected only six independent files",
    )
    grass.pinned(final, pilot.STATIC)
    for toc in (pilot.TOC, grass.REGISTRY + ".utoc"):
        _run(dest, "verify", final / toc)
    checked = _packed(final, patches)
    hashes = {k: grass.digest(final / k) for k in prior["files"]}
    if mount:
        _mount(dest, hashes)
    grass.pinned(dest / "view" / pilot.PAKS, hashes)
    legacy = _check_legacy(dest)
    return {
        "source": str(DIST),
        "control": prior["files"],
        "trial": str(final),
        "files": hashes,
        "package_bytes": sum((final / f).stat().st_size for f in hashes),
        "ticket_sha256": ticket_sha,
        "parent_sha256": PRIOR_SHA,
        "collision_sha256": prior["collision_sha256"],
        "events_sha256": prior["events_sha256"],
        "event_instances": prior["event_instances"],
        "legacy_exports": legacy,
        **checked,
        "game_tested": False,
    }


def build(label, ticket, ticket_sha):
    prior = _inputs()
    patches = _approve(ticket, ticket_sha)
    dest = _fresh(label)
    _stage(dest, patches)
    summary = _verify(dest, patches, ticket_sha, prior, True)
    return booth._record(dest, summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    parser.add_argument("ticket", type=Path)
    parser.add_argument("ticket_sha")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    result = (
        verify(ROOT / args.label, args.ticket, args.ticket_sha)
        if args.verify_only
        else build(args.label, args.ticket, args.ticket_sha)
    )
    print(json.dumps(result, indent=2))
