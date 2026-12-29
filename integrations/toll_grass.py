"""Rebuild the registered two-station comparison with the two original grass pilots.

The toll cell owns every road and scenery section. Grass contributes only its
five original assets, verified ID-to-pose list and one collision-free HISM.
Use a fresh label. No live game directory, network, editor or installer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mmap
import os
import re
import shutil
import struct
import subprocess
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from integrations import grass_native as grass
from integrations import grove_chunks as chunks
from integrations import nagao_native as pilot
from touge.acr import _require

ROOT = grass.WORK / "skyline/toll-grass"
PAIR = pilot.ROOT / "first"
TICKET = grass.TOOLS / "checks/d503362bd7bb4d938e1d43d5f5f99417/toll-trial.json"
TOLL = {
    pilot.DATA: "d11d78d40afa7fb0fbeadee033b204d04fef241059f547ef96f451d319c1c82f",
    pilot.TOC: "6e8dae716cc5c828cb839bd66fce7049a25b42008d9b2ae5d55f219682802f7a",
    grass.REGISTRY
    + ".ucas": "f199ec5035dfe8339c77ca9ca9e97cacb3ee944c3184d1793e0ad6ade7bb4802",
    grass.REGISTRY
    + ".utoc": "f29c32f13b9e159da25616f5085b03a8b6c2ef4609c6bb0690e50079f1455ead",
    grass.REGISTRY + ".pak": grass.PAK,
    grass.STAGE + ".pak": grass.PAK,
}
PAIRED = {
    **pilot.STATIC,
    pilot.DATA: "82dfb733f893698dbbf4f5adc7960e6b284b85eaac35c448a104666af9cc1963",
    pilot.TOC: "e0e85bd19a1d902b1a783b617aa2637b62e6a9788b7e098d352b41d8b6ffb4af",
}
MANIFEST = "stage-tougeskylinepilot.report.json"
TOLL_REPORT = "13679b380f0030cf09b8ab0d05c330a42fba650d7b20517068a76242ee15ebbc"
TOLL_MESH = "2eb06fef87625bda7faf7b8b8f133f55e4bbf7184ac3300f4644f064c4150369"
COLLISION = "eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56"
STATION_HASH = "23f4260efebb7e9d1129bc2228a732785c8c2714029fde2620753ef77813b10f"


def _fresh(label):
    _require(
        re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", label), "Expected a fresh review label"
    )
    dest = ROOT / label
    _require(
        dest.resolve() == dest
        and dest.is_relative_to(grass.WORK.resolve())
        and not os.path.lexists(dest),
        "Existing or unsafe trial",
    )
    dest.mkdir(parents=True)
    return dest


def _inputs():
    _require(
        grass.digest(TICKET)
        == "6cdd76af64ff60691faecd6289e8184e0fce6f22ac73dee704f7b1dcd2b85bd9",
        "Unregistered toll input",
    )
    meta = json.loads(TICKET.read_bytes())
    toll = Path(meta["work"]) / "acr/additive"
    grass.pinned(toll, {MANIFEST: TOLL_REPORT})
    grass.pinned(toll / "dist", TOLL)
    grass.pinned(toll / "check" / pilot.PAKS, TOLL)
    grass.pinned(Path(meta["stage"]), {"collision.glb": COLLISION})
    grass.pinned(
        PAIR,
        {
            "paired.json": "7615a095fc1f8cb6be5ef63e4ba5295f828c45ce5bc7649989f8f10dd2911993",
            "hism.json": "a940a9724095f65acdc01e46ff694e02237d373777d7e3776b29529d24e7ff7b",
        },
    )
    grass.pinned(PAIR / "dist", PAIRED)
    grass.pinned(PAIR / "view" / pilot.PAKS, PAIRED)
    grass.pinned(grass.GRASS, grass.PIN)
    grass.pinned(pilot.LAB, pilot.TOOL_PINS)
    _require(
        chunks.registry(toll / "dist", PAIR / "dist")["chunks"] == 11,
        "Registry content drift",
    )
    return toll


def _compare(before, plants, after):
    _require(
        grass.compare(before, after) == 239 and len(after) == 246,
        "Unexpected toll inventory",
    )
    _require(
        all(plants[k] == after[k] for k in grass.ADDITIONS), "Unregistered plant asset"
    )


def _restore(before, temporary, folder, fetch):
    """Only the five known legacy header length fields can round-trip differently."""
    _require(
        temporary.keys() == before.keys() | grass.ADDITIONS, "Wrong conversion inputs"
    )
    for path, (key, *_) in before.items():
        if path in ("-", pilot.CELL) or before[path] == temporary[path]:
            continue
        _require(
            Path(path).stem in grass.MATERIALS and temporary[path][0] == key,
            "Changed material outside conversion allowlist",
        )
        src = fetch(key)
        target = folder / "chunks" / key
        x, y = src.read_bytes(), target.read_bytes()
        _require(
            x[:20] == y[:20]
            and x[22:] == y[22:]
            and target.resolve() == target
            and target.stat().st_nlink == 1,
            "Unexpected material or shared file",
        )
        shutil.copyfile(src, target)


def _build(toll, dest):
    mapping = Path(os.environ["LOCALAPPDATA"]) / "Touge/mappings/26756580.usmap"
    retoc = grass.TOOLS / "bin/retoc.exe"
    dotnet = grass.TOOLS / "dotnet/dotnet.exe"
    _require(
        grass.digest(mapping)
        == "833ee2bc75cc12fad411c70f08e64629cee9bf3c940481287a89156750ded9b5"
        and grass.digest(retoc)
        == "6e9b61e1b92c0fc1b5f3fb4401673462e6525b287371aed325de6d73750e9425",
        "Unexpected local tools",
    )
    env = {
        **os.environ,
        "ACR_GAME_DIR": str(PAIR / "view"),
        "ACR_USMAP": str(mapping),
        "DOTNET_ROOT": str(dotnet.parent),
        "DOTNET_GCServer": "0",
        "DOTNET_CLI_HOME": str(grass.TOOLS / "dotnet-home"),
        "DOTNET_PROCESSOR_COUNT": "2",
        "DOTNET_GCHeapHardLimit": "A0000000",
        "DOTNET_GCConserveMemory": "7",
        "RAYON_NUM_THREADS": "2",
    }

    def run(*args, capture=False):
        return subprocess.run(
            [str(p) for p in args],
            env=env,
            cwd=dest,
            check=True,
            stdout=subprocess.PIPE if capture else None,
            encoding="utf8",
            errors="replace",
            creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS,
        ).stdout

    def inspect(folder, label):
        run(retoc, "verify", folder / pilot.TOC)
        text = run(
            retoc,
            "list",
            "--path",
            "--size",
            "--hash",
            folder / pilot.TOC,
            capture=True,
        )
        (dest / (label + "-hashes.txt")).write_text(text, encoding="utf8")
        return grass.inventory(text)

    def legacy(mounted, mask, out):
        run(
            retoc,
            "to-legacy",
            "--version",
            "UE5_6",
            "--no-shaders",
            "--no-script-objects",
            "--filter",
            mask,
            mounted,
            out,
        )

    def lab(mode, cell, *extra):
        run(
            dotnet,
            pilot.LAB / "bin/BambooLab.dll",
            "grass",
            mode,
            grass.GRASS / "assets",
            PAIR / "paired.json",
            toll / MANIFEST,
            cell,
            dest / "hism.json",
            *extra,
        )

    control = toll / "dist"
    before = inspect(control, "toll")
    plants = inspect(PAIR / "dist", "grass")
    folder = dest / "legacy"
    legacy(toll / "check" / pilot.PAKS, "Touge/Stages/TougeSkylinePilot/", folder)
    path = folder / grass.RELATIVE
    old = dest / "control" / grass.RELATIVE
    old.parent.mkdir(parents=True)
    for f in (path, path.with_suffix(".uexp")):
        _require(
            f.stat().st_nlink == 1 and f.resolve() == f, "Unexpected conversion link"
        )
        f.rename(old.with_suffix(f.suffix))
    lab("write", old, path)
    _require(
        (dest / "hism.json").read_bytes() == (PAIR / "hism.json").read_bytes(),
        "Different pilot receipt",
    )
    shutil.copytree(pilot.LAB / "assets" / grass.BRUSH, folder / grass.BRUSH)
    pack = dest / "pack"
    pack.mkdir()
    run(retoc, "to-zen", "--version", "UE5_6", folder, pack / pilot.TOC)
    temporary = inspect(pack, "temporary")
    raw = dest / "raw"
    run(retoc, "unpack-raw", pack / pilot.TOC, raw)

    def fetch(key):
        archive = dest / (key + ".bin")
        run(retoc, "get", control / pilot.TOC, key, archive)
        return archive

    _restore(before, temporary, raw, fetch)
    final = dest / "dist"
    final.mkdir()
    run(retoc, "pack-raw", raw, final / pilot.TOC)
    for filename in pilot.STATIC:
        shutil.copyfile(PAIR / "dist" / filename, final / filename)
    grass.pinned(final, pilot.STATIC)
    run(retoc, "verify", final / (grass.REGISTRY + ".utoc"))
    after = inspect(final, "combined")
    _compare(before, plants, after)
    _require(
        {p.name for p in final.iterdir()} == PAIRED.keys()
        and all(
            p.is_file() and p.resolve() == p and p.stat().st_nlink == 1
            for p in final.iterdir()
        ),
        "Expected only six independent files",
    )
    view = dest / "view" / pilot.PAKS
    view.mkdir(parents=True)
    for p in (PAIR / "view" / pilot.PAKS).iterdir():
        if p.name.startswith(("global.", "pakchunk")) and p.suffix in {
            ".ucas",
            ".utoc",
            ".pak",
        }:
            os.link(p, view / p.name)
    for name in PAIRED:
        shutil.copyfile(final / name, view / name)
    digests = {k: grass.digest(final / k) for k in PAIRED}
    grass.pinned(view, digests)
    legacy(view, "TougeSkylinePilot/_Generated_/" + grass.CELL, dest / "back")
    env["ACR_GAME_DIR"] = str(dest / "view")
    lab("verify", dest / "back" / grass.RELATIVE)
    return digests


def _names(header, p):
    n, z = struct.unpack_from("<II", header, p)
    _require(n < 65536, "Unexpected package name table")
    lens = struct.unpack_from(f">{n}H", header, p + 16 + 8 * n)
    pos = begin = p + 16 + 10 * n
    out = []
    for code in lens:
        width = 2 if code & 0x8000 else 1
        end = pos + width * (code & 0x7FFF)
        out.append(header[pos:end].decode("utf-16-le" if width == 2 else "utf8"))
        pos = end
    _require(pos == begin + z and pos <= len(header), "Incomplete package name table")
    return out


def _bindings(header, h):
    packages = _names(header, h[12])
    keys = [row[0] for row in struct.iter_unpack("<Q", header[h[6] : h[7]])]
    refs = []
    for (ref,) in struct.iter_unpack("<Q", header[h[7] : h[8]]):
        if ref >> 62 == 2:
            refs.append((packages[(ref >> 32) & 0x3FFFFFFF], keys[ref & 0xFFFFFFFF]))
        else:
            refs.append(ref)
    return refs


def _cell(data, index, count):
    start, size = index.ranges[index.paths[pilot.CELL]]
    h = struct.unpack_from("<15I", data, start)
    _require(
        60 < h[1] < min(size, 1 << 20) and h[9] - h[8] == count * 72,
        "Unexpected cell header",
    )
    body = start + h[1]
    header = data[start:body]
    table = [struct.unpack_from("<QQ56s", header, pos) for pos in range(h[8], h[9], 72)]
    _require(table[-1][0] + table[-1][1] + 4 == size - h[1], "Incomplete cell")
    return body, start + size, table, _bindings(header, h), _names(header, 60)


def _exports(old, new):
    _require(len(new) == len(old) + 1, "Expected one more HISM")
    for i, (off, length, meta) in enumerate(old):
        _require(
            new[i] == (off + 4 * (i > 1753), length + 4 * (i == 1753), meta),
            "Changed toll export",
        )


def _append(old, new, a, b, end, tail, size):
    ref = struct.pack("<18i", 17, *range(1794, 1811))
    active = struct.pack("<19i", 18, *range(1794, 1811), 1867)
    _require(
        end - a > len(ref) + 4
        and tail - b == end - a + 4 + size
        and old[a : a + len(ref)] == ref
        and new[b : b + len(active)] == active
        and old[end - 4 : end] == new[tail - 4 : tail],
        "Unexpected vegetation append",
    )
    chunks._identical(old, new, a + len(ref), b + len(active), end - a - len(ref) - 4)


def _packed(src, index, ref, plants, data, final, ids):
    _require(
        final.paths.keys() == index.paths.keys() | grass.ADDITIONS,
        "Wrong combined paths",
    )
    for path, key in final.paths.items():
        original, reader = (ref, plants) if path in grass.ADDITIONS else (src, index)
        _require(key == reader.paths[path], "Changed package identity")
        if path == pilot.CELL:
            continue
        i, size = reader.ranges[key]
        j, m = final.ranges[key]
        _require(
            m == size and reader.tags[key] == final.tags[key],
            "Different package metadata",
        )
        chunks._identical(original, data, i, j, size)
    a, end, old, refs, names = _cell(src, index, 1866)
    b, tail, new, bindings, table = _cell(data, final, 1867)
    _, stop, pair, _, _ = _cell(ref, plants, 1867)
    _exports(old, new)
    _require(
        table[: len(names)] == names
        and bindings[: len(refs)] == refs
        and bindings[195]
        == (
            "/Game/Touge/Stages/TougeSkylinePilot/Mat/MI_strip_touge_toll_stations",
            0xF7A2D0D91EFAA194,
        ),
        "Changed toll import or name binding",
    )
    p, size, _ = new[882]
    _require(
        (p, size) == (41155811, 334763400)
        and hashlib.sha256(memoryview(data)[b + p : b + p + size]).hexdigest()
        == TOLL_MESH,
        "Changed full road or station geometry",
    )
    station = b + p + 306271198
    _require(
        hashlib.sha256(data[station : station + 4567437]).hexdigest() == STATION_HASH,
        "Changed toll strip",
    )
    pos = old[1753][0] + 45
    size = new[-1][1]
    _require(
        size == pair[-1][1] == 1353757 and pos == 376217126, "Unexpected grass payload"
    )
    chunks._identical(src, data, a, b, pos)
    _append(src, data, a + pos, b + pos, end, tail, size)
    hi = data[tail - 4 - size : tail - 4]
    lo = ref[stop - 4 - size : stop - 4]
    matrices, nodes = pilot._matrices(hi, ids)
    _require(
        (matrices, nodes) == pilot._matrices(lo, ids)
        and len(matrices) == 9888
        and nodes == 137
        and hi[-64 * nodes :] == lo[-64 * nodes :],
        "Changed grass IDs, poses or cluster tree",
    )
    return station


@contextmanager
def _read(folder):
    with (
        (folder / pilot.DATA).open("rb") as f,
        mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data,
    ):
        index = chunks.index(folder / pilot.TOC, len(data))
        paths = {
            (path[0] + b"/".join(path[1:])).decode("utf8"): k
            for path, k in index.paths.items()
        }
        yield data, replace(index, paths=paths)


def verify(toll, dest, digests):
    """Check the combined cell directly against each independently pinned parent."""
    final = dest / "dist"
    _require(
        digests.keys() == PAIRED.keys() == {p.name for p in final.iterdir()}
        and all(
            p.is_file() and p.resolve() == p and p.stat().st_nlink == 1
            for p in final.iterdir()
        ),
        "Expected only six independent files",
    )
    grass.pinned(final, digests)
    grass.pinned(final, pilot.STATIC)
    grass.pinned(dest / "view" / pilot.PAKS, digests)
    _compare(
        *(
            grass.inventory((dest / f"{label}-hashes.txt").read_text(encoding="utf8"))
            for label in ("toll", "grass", "combined")
        )
    )
    _require(
        (dest / "hism.json").read_bytes() == (PAIR / "hism.json").read_bytes(),
        "Changed pilot receipt",
    )
    ids = json.loads((dest / "hism.json").read_bytes())["component_list"][0]["ids"]
    with (
        _read(toll / "dist") as original,
        _read(PAIR / "dist") as plants,
        _read(final) as combined,
    ):
        station = _packed(*original, *plants, *combined, ids)
    return {
        "source": str(PAIR / "dist"),
        "trial": str(final),
        "control": PAIRED,
        "toll": TOLL,
        "files": digests,
        "package_bytes": sum((final / k).stat().st_size for k in digests),
        "retained_from_toll": 239,
        "toll_mesh_sha256": TOLL_MESH,
        "station_sha256": STATION_HASH,
        "station_offset": station,
        "station_bytes": 4567437,
        "station_triangles": 20628,
        "control_instances": 4852,
        "minami": 3905,
        "nagao": 5983,
        "total_grass": len(ids),
        "clusters": 137,
        "proof": grass.digest(dest / "hism.json"),
        "collision_sha256": COLLISION,
        "game_tested": False,
    }


def _record(dest, summary):
    with (dest / "summary.json").open("x", encoding="utf8") as f:
        json.dump(summary, f, indent=2)
        f.write("\n")
    return summary


def build(label):
    toll = _inputs()
    dest = _fresh(label)
    digests = _build(toll, dest)
    return _record(dest, verify(toll, dest, digests))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", help="New offline trial name")
    print(json.dumps(build(parser.parse_args().label), indent=2))
