"""Private Nagao + Minami grass trial against the archived Build 43 cell.

Requires the prior, verified Minami comparison and its local authoring tools.
No game process, live registry, editor or installation directory is used.
"""

from __future__ import annotations

import argparse
import json
import math
import mmap
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

from integrations import grass_native as base
from integrations import grove_chunks as chunks
from integrations.visual_native import digest
from touge.acr import _require

ROOT = base.WORK / "skyline/nagao-native"
FIELD = base.WORK / "skyline/nagao/field.json"
LAB = base.GRASS / "native"
PAKS = Path("acr/Content/Paks")
PRIOR = LAB / "release-test" / PAKS
CELL = "../../../" + base.RELATIVE
TOC = base.STAGE + ".utoc"
DATA = base.STAGE + ".ucas"
STATIC = {k: v for k, v in base.BASE.items() if k not in (TOC, DATA)}
MINAMI = {
    **STATIC,
    TOC: "ca293bbcab309827cfc7cfa1e9d6d769c10721b93dbce4a37ffd621675a7e105",
    DATA: "c481a16bb3fecb5c74492ca7f2c58c6dcfb3ee485fc3a9f235f3ea0b8f26587f",
}
TOOL_PINS = {
    "bin/BambooLab.dll": "3ff8419935f1375cf813372e018411db147a3b2fb833e38df25ebde6ee712db8",
    "bin/oo2core_9_win64.dll": "6f5d41a7892ea6b2db420f2458dad2f84a63901c9a93ce9497337b16c195f457",
    "hism.json": "8bd5ebcd560a32b42c5e5cf19cd380d324cfe3938d4928b1cfddb856f2570742",
    "control/"
    + base.RELATIVE: "a610d22e79bf4b69d06e3d2e662bc0d256c327393a3410c25e37f61ec52ed0ca",
    "control/"
    + base.RELATIVE[:-4]
    + "uexp": "a1ba614e46c2c96fa4fbde83ba69e15dab579f27b6f4d39d7e6dec09286fdca9",
    "release-back/"
    + base.RELATIVE[:-4]
    + "uexp": "95e7ab46e51733786c31ede14c9e0f64890df4b483e03413202bc56883598be6",
}
PARENT_KEYS = (
    "frame",
    "origin",
    "archive",
    "preview",
    "template",
    "stage_sha256",
    "base_plan_sha256",
    "coordinates",
)
OWNER_OFFSET = 372304437


def _read(path):
    return json.loads(path.read_bytes())


def combine(minami, nagao):
    """Keep the original records verbatim. Ordering in the HISM is independent."""
    _require(
        all(minami[k] == nagao[k] for k in PARENT_KEYS)
        and minami["archive"] == 43
        and minami["template"] == "touge_susuki"
        and minami["timed_m"] == [11200, 11400]
        and nagao["timed_m"][0] <= 0 < nagao["timed_m"][1] <= 300
        and nagao["timed_m"][0] >= -250,
        "Unregistered field, template or route window",
    )
    ids = set()
    for source in (minami, nagao):
        _require(
            0 < source["count"] == len(source["patches"]) == len(source["instances"])
            and digest(source["instances"]) == source["instances_sha256"],
            "Invalid field or instance count",
        )
        for patch, row in zip(source["patches"], source["instances"], strict=True):
            x, y, z, i, j, k, w, sx, sy, sz = patch
            _require(
                all(math.isfinite(v) for v in patch)
                and min(sx, sy, sz) > 0
                and abs(math.hypot(i, j, k, w) - 1) < 1e-6
                and row["template"] == source["template"]
                and row["id"] == "susuki_" + digest([x, y])[:16]
                and row["id"] not in ids
                and row["transform"]
                == {
                    "position": [x, z, -y],
                    "rotation": [-i, -k, -j, w],
                    "scale": [sx, sz, sy],
                    "matrix": None,
                },
                "Repeated patch or invalid preview-to-native registration",
            )
            ids.add(row["id"])
    rows = minami["instances"] + nagao["instances"]
    return {
        **{k: minami[k] for k in PARENT_KEYS},
        "windows": [minami["timed_m"], nagao["timed_m"]],
        "count": len(rows),
        "instances": rows,
        "instances_sha256": digest(rows),
    }


def _fresh(label):
    _require(
        re.fullmatch(r"[a-z0-9][a-z0-9-]{0,32}", label) is not None,
        "Expected a simple review name",
    )
    job = ROOT / label
    _require(
        not os.path.lexists(job)
        and job.resolve() == job
        and job.is_relative_to(base.WORK.resolve()),
        "Existing or unsafe trial",
    )
    job.mkdir(parents=True)
    return job


def _matrices(body, ids):
    """Index native HISM matrix bytes by writer ID. Empty per-instance custom data."""
    mark = struct.pack("<ii", 128, len(ids))
    pos = body.find(mark)
    _require(
        pos >= 0 and body.count(mark) == 1 and len(set(ids)) == len(ids),
        "Missing or ambiguous HISM matrices",
    )
    start = pos + len(mark)
    tail = start + 128 * len(ids)
    _require(
        len(body) >= tail + 20
        and struct.unpack_from("<4i", body, tail) == (4, 0, 0, 64),
        "Unexpected HISM tree layout",
    )
    nodes = struct.unpack_from("<i", body, tail + 16)[0]
    _require(
        nodes > 0 and len(body) == tail + 20 + 64 * nodes, "Incomplete cluster tree"
    )
    return {
        key: body[i : i + 128]
        for key, i in zip(ids, range(start, tail, 128), strict=True)
    }, nodes


def _receipt(job, source, field):
    proof = _read(job / "hism.json")
    _require(
        proof["instances"] == field["count"] and len(proof["component_list"]) == 1,
        "Expected one new HISM",
    )
    item = proof["component_list"][0]
    _require(
        item["mesh"] == base.MESH
        and item["material"] is None
        and item["class"] == "HierarchicalInstancedStaticMeshComponent"
        and item["templates"] == ["touge_susuki"]
        and item["instances"] == len(item["ids"]) == field["count"]
        and set(item["ids"]) == {v["id"] for v in field["instances"]},
        "Wrong mesh, material or IDs",
    )
    # All Build 43 export payloads must survive. Only append the HISM reference
    # to its owner and add the new payload just before the four-byte footer.
    filepath = Path(base.RELATIVE).with_suffix(".uexp")
    before = LAB / "control" / filepath
    after = job / "back" / filepath
    ref = struct.pack("<18i", 17, *range(1794, 1811))
    active = struct.pack("<19i", 18, *range(1794, 1811), 1867)
    pos = OWNER_OFFSET
    size = item["bytes"]
    with (
        before.open("rb") as a,
        after.open("rb") as b,
        mmap.mmap(a.fileno(), 0, access=mmap.ACCESS_READ) as x,
        mmap.mmap(b.fileno(), 0, access=mmap.ACCESS_READ) as y,
    ):
        _require(
            len(y) == len(x) + 4 + size
            and x[pos : pos + len(ref)] == ref
            and y[pos : pos + len(active)] == active
            and x[-4:] == y[-4:],
            "Unregistered cell append",
        )
        chunks._identical(x, y, 0, 0, pos)
        chunks._identical(
            x, y, pos + len(ref), pos + len(active), len(x) - 4 - pos - len(ref)
        )
        rows, nodes = _matrices(y[-size - 4 : -4], item["ids"])
    parent = _read(LAB / "hism.json")["component_list"][0]
    with (LAB / "release-back" / filepath).open("rb") as stream:
        stream.seek(-parent["bytes"] - 4, 2)
        old, _ = _matrices(stream.read(parent["bytes"]), parent["ids"])
    _require(
        len(old) == 3905 and all(rows.get(k) == v for k, v in old.items()),
        "Minami transforms changed",
    )
    # Check the physical mesh again against the archived input that generated it.
    _require(
        base.digest(source / "collision.glb")
        == "eb76f47b2bc29c2f20256203da35877393d9ae4d19a8ca8a82a39d5d4ac3eb56",
        "Unexpected driveable surface",
    )
    return nodes


def _same_assets(a, b):
    _require(
        a.keys() == b.keys()
        and {p for p in a if a[p] != b[p]} == {CELL}
        and a[CELL][0] == b[CELL][0]
        and a[CELL][2] == b[CELL][2],
        "Unexpected change outside the pilot gameplay cell",
    )


def _packed(stage, final, cell_id):
    with (
        (stage / DATA).open("rb") as a,
        (final / DATA).open("rb") as b,
        mmap.mmap(a.fileno(), 0, access=mmap.ACCESS_READ) as x,
        mmap.mmap(b.fileno(), 0, access=mmap.ACCESS_READ) as y,
    ):
        old = chunks.index(stage / TOC, len(x))
        new = chunks.index(final / TOC, len(y))
        _require(
            old.paths == new.paths and old.ranges.keys() == new.ranges.keys(),
            "Package paths changed",
        )
        for key, (i, n) in old.ranges.items():
            if key == cell_id:
                continue
            j, m = new.ranges[key]
            _require(n == m, "Unexpected package length")
            chunks._identical(x, y, i, j, n)
        return len(old.ranges) - 1


def build(label):
    """Rebuild from the original B43 export and verify in a disposable view."""
    base.pinned(base.GRASS, base.PIN)
    base.pinned(LAB, TOOL_PINS)
    base.pinned(
        FIELD.parent,
        {
            FIELD.name: "2929eff7689a12c7c243b71c0b80566a26c149ef99b952624b819f19465b82a7"
        },
    )
    source = _read(base.JOB / "paths.json")
    report = Path(source["report"])
    control = Path(source["source"])
    prepared = Path(source["prepared"])
    _require(
        base.digest(report)
        == "8fe4c8d229c2616a09377ff7f438f129d27e74556ddd24cdf90213efd755bea9"
        and control == report.parent / "dist"
        and prepared == base.JOB / "ir/TougeSkylinePilot",
        "Expected B43 control",
    )
    base.pinned(control, base.BASE)
    base.pinned(PRIOR, MINAMI)
    mapping = Path(os.environ["LOCALAPPDATA"]) / "Touge/mappings/26756580.usmap"
    retoc = base.TOOLS / "bin/retoc.exe"
    dotnet = base.TOOLS / "dotnet/dotnet.exe"
    _require(
        base.digest(mapping)
        == "833ee2bc75cc12fad411c70f08e64629cee9bf3c940481287a89156750ded9b5"
        and base.digest(retoc)
        == "6e9b61e1b92c0fc1b5f3fb4401673462e6525b287371aed325de6d73750e9425",
        "Local tools do not match Minami",
    )
    minami = _read(base.GRASS / "field.json")
    nagao = _read(FIELD)
    pair = combine(minami, nagao)
    dest = _fresh(label)
    paired = dest / "paired.json"
    paired.write_text(json.dumps(pair, allow_nan=False), encoding="utf8")
    receipt = dest / "hism.json"
    env = {
        **os.environ,
        "ACR_GAME_DIR": str(LAB / "release-test"),
        "ACR_USMAP": str(mapping),
        "DOTNET_ROOT": str(dotnet.parent),
        "DOTNET_GCHeapHardLimit": "A0000000",
        "DOTNET_GCConserveMemory": "7",
        "DOTNET_GCServer": "0",
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "DOTNET_CLI_HOME": str(base.TOOLS / "dotnet-home"),
        "RAYON_NUM_THREADS": "2",
    }

    def run(*args, capture=False):
        return subprocess.run(
            [str(a) for a in args],
            env=env,
            cwd=dest,
            check=True,
            stdout=subprocess.PIPE if capture else None,
            encoding="utf8",
            errors="replace",
        ).stdout

    def inspect(folder, key):
        run(retoc, "verify", folder / TOC)
        output = run(
            retoc, "list", "--path", "--size", "--hash", folder / TOC, capture=True
        )
        (dest / (key + "-hashes.txt")).write_text(output, encoding="utf8")
        return base.inventory(output)

    def lab(mode, cell, *extra):
        run(
            dotnet,
            LAB / "bin/BambooLab.dll",
            "grass",
            mode,
            base.GRASS / "assets",
            paired,
            report,
            cell,
            receipt,
            *extra,
        )

    before = inspect(control, "b43")
    previous = inspect(PRIOR, "minami")
    _require(base.compare(before, previous) == 245, "Unregistered Minami trial")
    restored = LAB / "control" / base.RELATIVE
    cell = dest / "sample" / base.RELATIVE
    lab("write", restored, cell)

    # The exact five assets, their dependencies, and the number of component
    # exports are identical to Minami. Replace the cell payload alone. All other
    # chunks, including the container header, must remain byte-identical.
    zen = dest / "cell.utoc"
    run(retoc, "to-zen", "--version", "UE5_6", dest / "sample", zen)
    inventory = base.inventory(
        run(retoc, "list", "--path", "--size", "--hash", zen, capture=True)
    )
    key = previous[CELL][0]
    _require(
        inventory.keys() == {"-", CELL} and inventory[CELL][0] == key,
        "Unknown cell output",
    )
    raw = dest / "raw"
    run(retoc, "unpack-raw", PRIOR / TOC, raw)
    payload = dest / "paired-cell.bin"
    run(retoc, "get", zen, key, payload)
    replace = raw / "chunks" / key
    _require(
        replace.resolve() == replace and replace.stat().st_nlink == 1,
        "Unsafe scratch cell",
    )
    shutil.copyfile(payload, replace)
    final = dest / "dist"
    final.mkdir()
    run(retoc, "pack-raw", raw, final / TOC)
    for name in STATIC:
        shutil.copyfile(control / name, final / name)
    _require(
        {p.name for p in final.iterdir()} == base.BASE.keys()
        and all(
            p.is_file() and p.resolve() == p and p.stat().st_nlink == 1
            for p in final.iterdir()
        ),
        "Expected six independent distribution files",
    )
    base.pinned(final, STATIC)
    run(retoc, "verify", final / (base.REGISTRY + ".utoc"))
    after = inspect(final, "paired")
    _same_assets(previous, after)
    _require(
        base.compare(before, after) == 245 and after[CELL] == inventory[CELL],
        "Unexpected Build 43 delta",
    )
    same = _packed(PRIOR, final, bytes.fromhex(key))
    _require(same == 251, "Unverified original package data")

    # Only pre-existing vanilla files are linked. The six checked files are
    # ordinary independent copies. This view is never a deployment source.
    mount = dest / "view" / PAKS
    mount.mkdir(parents=True)
    for p in PRIOR.iterdir():
        if p.name.startswith(("global.", "pakchunk")) and p.suffix in {
            ".ucas",
            ".utoc",
            ".pak",
        }:
            os.link(p, mount / p.name)
    for name in base.BASE:
        shutil.copyfile(final / name, mount / name)
    pins = {name: base.digest(final / name) for name in base.BASE}
    base.pinned(mount, pins)
    env["ACR_GAME_DIR"] = str(dest / "view")
    run(
        retoc,
        "to-legacy",
        "--version",
        "UE5_6",
        "--no-shaders",
        "--no-script-objects",
        "--filter",
        "TougeSkylinePilot/_Generated_/" + base.CELL,
        mount,
        dest / "back",
    )
    lab("verify", dest / "back" / base.RELATIVE)
    nodes = _receipt(dest, prepared, pair)
    base.pinned(control, base.BASE)
    result = {
        "source": str(control),
        "trial": str(final),
        "control": base.BASE,
        "files": pins,
        "package_bytes": sum((final / k).stat().st_size for k in pins),
        "retained_from_b43": 245,
        "retained_from_minami": same,
        "control_instances": 4852,
        "minami": minami["count"],
        "nagao": nagao["count"],
        "total_grass": pair["count"],
        "clusters": nodes,
        "nagao_field": base.digest(FIELD),
        "proof": base.digest(receipt),
        "collision_sha256": base.digest(prepared / "collision.glb"),
        "game_tested": False,
    }
    (dest / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label")
    print(json.dumps(build(parser.parse_args().label), indent=2))
