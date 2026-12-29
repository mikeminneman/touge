"""Rebuild the isolated Minami field from the private Build 43 archive.

Only fresh scratch directories are accepted. Never pass a live game path.
The mounted views contain read-only inputs by hardlink. Only the six zz_*
files in the final inventory belong to the disposable package comparison.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from touge.acr import _require

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".work"
GRASS = WORK / "reviews/brush/grass"
TOOLS = WORK / "acr"
BUILDER = TOOLS / "ACRMapGenerator/builder"
JOB = TOOLS / "checks/85a6a4f4208c4d56b7610209066d4731"
STAGE = "zz_touge_s_tougeskylinepilot_P"
REGISTRY = "zz_touge_registry_P"
CELL = "22VG0QIP9ATUQI633K86KWPFP"
PREFIX = "acr/Content/Touge/Stages/TougeSkylinePilot"
RELATIVE = f"{PREFIX}/TougeSkylinePilot/_Generated_/{CELL}.umap"
BRUSH = "acr/Content/TougeBrush/Minami"
MESH = "/Game/TougeBrush/Minami/SM_Susuki"
ADDITIONS = {
    f"../../../{BRUSH}/{item}.uasset"
    for item in [
        "SM_Susuki",
        "Mat/MI_susuki",
        "Tex/T_susuki_color",
        "Tex/T_susuki_spec",
        "Tex/T_susuki_normal",
    ]
}
# These five legacy-to-Zen conversions can change the saved header size.
# Restore their original chunks before the comparison, even if retoc rewrites them.
MATERIALS = {
    "MI_native_rock_0",
    "MI_native_mixed_0",
    *(f"MI_edge_tarmac_alsace_dark_{k}_0" for k in ("dirt", "grass", "rock")),
}
PIN = {
    "field.json": "50c6730321e937914a4fa7f9f7c827f6c3a5e0b4f7232bcbe6bd15028978f354",
    "assets/grass-0.json": "baf056d6471e203f8e5b9d7e7cad234f385097e549a11dc6904de7a9941e78c5",
    "assets/grass-1.json": "907f667663310e0775af6406e25bfbc41b57c260b0d02248940f22aefe97a39e",
    "assets/grass-2.json": "2bc31082a55463fc5e72330bf3bfb73d8dbd0884a068ff6a0872bebd1a7daf11",
    "assets/color.dds": "801fb7313bcf9f71ef1146d9a548d374ead3b7897d7a5ea34ee5c839fee3eb95",
    "assets/normal.dds": "d8b685422e1c0b0c88b2d152e620e92192d6ad7835400f517ad8a400d62c85db",
    "assets/spec.dds": "d21ccd770bd69c64f29bb4f42af64f771c66f253e58bc0cce8fe91d4ec59060e",
}
PAK = "75e7144577253917f6da7312ef5e585b12fb728226a22b0938323751a6b555cd"
BASE = {
    STAGE + ".pak": PAK,
    REGISTRY + ".pak": PAK,
    STAGE + ".ucas": "390c80d6c2e32c863630b4c795019584b85fc65a3e857a432981b12b28de61a4",
    STAGE + ".utoc": "23849003cfeea8ba5284356a5946c53073663202dff309f9f62a2e38593e01ea",
    REGISTRY
    + ".ucas": "73a796c3258dee7666434730802df250832626d178af0860ff2400f8dddea4ad",
    REGISTRY
    + ".utoc": "14f16f5ca3b266453b3204e6fc28d402ef17d0839d49391ce6c7176ac3566048",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def pinned(directory, pins):
    for key, expected in pins.items():
        _require(digest(directory / key) == expected, f"Unregistered input {key}")


def inventory(text):
    out = {}
    seen = set()
    for line in text.splitlines():
        _, chunk, content, kind, size, name = line.split(maxsplit=5)
        _require(
            re.fullmatch("[0-9a-f]{24}", chunk)
            and re.fullmatch("[0-9a-f]{64}", content)
            and name not in out
            and chunk not in seen
            and int(size) > 0,
            "Unexpected chunk entry",
        )
        out[name] = (chunk, content, kind, int(size))
        seen.add(chunk)
    return out


def compare(before, after):
    _require(
        before.keys() <= after.keys() and after.keys() - before.keys() == ADDITIONS,
        "Changed package inventory",
    )
    changed = {p for p in before if before[p] != after[p]}
    _require(
        changed == {"-", "../../../" + RELATIVE}
        and all(
            before[p][0] == after[p][0] and before[p][2] == after[p][2] for p in changed
        ),
        "Unexpected changes outside the gameplay cell or header",
    )
    return len(before) - len(changed)


def check_rows(field, receipt):
    entries = receipt["component_list"]
    count = field["count"]
    _require(
        len(entries) == 1
        and count > 0
        and receipt["instances"] == count
        and field["timed_m"] == [11200, 11400]
        and field["archive"] == 43
        and len(field["instances"]) == len(field["patches"]) == count,
        "Incomplete Minami test",
    )
    item = entries[0]
    _require(
        item["instances"] == len(item["ids"]) == count
        and item["mesh"] == MESH
        and item["class"] == "HierarchicalInstancedStaticMeshComponent"
        and item["material"] is None,
        "Grass mesh, instance count or fallback",
    )
    _require(
        len(set(item["ids"])) == count
        and set(item["ids"]) == {r["id"] for r in field["instances"]},
        "Instance IDs",
    )
    for patch, row in zip(field["patches"], field["instances"], strict=True):
        x, y, z, i, j, k, w, s, t, u = patch
        m = row["transform"]
        _require(
            row["template"] == "touge_susuki"
            and m["position"] == [x, z, -y]
            and m["rotation"] == [-i, -k, -j, w]
            and m["scale"] == [s, u, t]
            and min(s, t, u) > 0
            and m.get("matrix") is None,
            "Preview registration",
        )


def fresh(label):
    _require(
        re.fullmatch(r"[a-z0-9][a-z0-9-]{0,44}", label) is not None,
        "Choose a fresh local review name",
    )
    destination = GRASS / label
    _require(
        not destination.exists()
        and not destination.is_symlink()
        and destination.resolve().parent == GRASS.resolve()
        and destination.resolve().is_relative_to(WORK.resolve()),
        "Existing or unsafe output",
    )
    return destination


def build(label):
    dest = fresh(label)
    pinned(GRASS, PIN)
    field = json.loads((GRASS / "field.json").read_text(encoding="utf8"))
    assets = GRASS / "assets"
    info = json.loads((JOB / "paths.json").read_text(encoding="utf8"))
    report = Path(info["report"])
    _require(
        digest(report)
        == "8fe4c8d229c2616a09377ff7f438f129d27e74556ddd24cdf90213efd755bea9",
        "Wrong placement report",
    )
    source = report.parent
    dist = source / "dist"
    mounted = source / "check/acr/Content/Paks"
    pinned(dist, BASE)
    pinned(mounted, BASE)
    mappings = Path(os.environ["LOCALAPPDATA"]) / "Touge/mappings/26756580.usmap"
    _require(
        digest(mappings)
        == "833ee2bc75cc12fad411c70f08e64629cee9bf3c940481287a89156750ded9b5",
        "Game mappings",
    )
    reader = BUILDER / "tools/acr-ref"
    _require(
        digest(reader / "GameMeshInstances.cs")
        == "5604ea71f32e68d071605e6f5ef1d3cc14fbb0c873f763eb78d62d0dec1254c9",
        "Pinned writer",
    )
    dest.mkdir()
    retoc = TOOLS / "bin/retoc.exe"
    dotnet = TOOLS / "dotnet/dotnet.exe"
    env = {
        **os.environ,
        "ACR_USMAP": str(mappings),
        "DOTNET_GCHeapHardLimit": "0xA0000000",
        "DOTNET_ROOT": str(dotnet.parent),
        "NUGET_PACKAGES": str(TOOLS / "nuget"),
        "DOTNET_CLI_HOME": str(TOOLS / "dotnet-home"),
    }

    def run(*cmd, capture=False):
        return subprocess.run(
            list(map(str, cmd)),
            check=True,
            env=env,
            stdout=subprocess.PIPE if capture else None,
            encoding="utf8",
            errors="replace",
        ).stdout

    def view(key):
        root = dest / key
        paks = root / "acr/Content/Paks"
        paks.mkdir(parents=True)
        for f in mounted.iterdir():
            if f.name.startswith(("global.", "pakchunk")) and f.suffix in {
                ".ucas",
                ".utoc",
                ".pak",
            }:
                os.link(f, paks / f.name)
        env["ACR_GAME_DIR"] = str(root)
        return paks

    def read_assets(paks, filter_text, out):
        run(
            retoc,
            "to-legacy",
            "--version",
            "UE5_6",
            "--no-shaders",
            "--no-script-objects",
            "--filter",
            filter_text,
            paks,
            out,
        )

    def zen(src, name):
        run(retoc, "to-zen", "--version", "UE5_6", src, name)

    def inspect(paks, label):
        target = paks / (STAGE + ".utoc")
        run(retoc, "verify", target)
        text = run(retoc, "list", "--path", "--hash", "--size", target, capture=True)
        (dest / (label + "-hashes.txt")).write_text(text, encoding="utf8")
        return inventory(text)

    clean = dest / "control"
    templates = dest / "template"
    read_assets(mounted, "Touge/Stages/TougeSkylinePilot/", clean)
    pinned(
        clean,
        {
            RELATIVE: "a610d22e79bf4b69d06e3d2e662bc0d256c327393a3410c25e37f61ec52ed0ca",
            RELATIVE[:-4]
            + "uexp": "a1ba614e46c2c96fa4fbde83ba69e15dab579f27b6f4d39d7e6dec09286fdca9",
        },
    )
    read_assets(mounted, "FallenLeaf/MI_FallenLeaf.uasset", templates)
    for package in (
        "Materials/PhotoMode/Textures/T_Dirt",
        "Effects/Vehicles/Skid/T_SkidDebug_N",
    ):
        for suffix in (".uasset", ".uexp"):
            rel = "acr/Content/" + package + suffix
            (templates / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source.parent / "legacy-vanilla" / rel, templates / rel)
    probe = view("probe")
    binary = dest / "bin"
    run(
        dotnet,
        "build",
        ROOT / "integrations/bamboo_lab/BambooLab.csproj",
        "-c",
        "Release",
        f"-p:Reader={reader}",
        f"-p:BaseIntermediateOutputPath={dest}/obj/",
        "-o",
        binary,
        "--ignore-failed-sources",
        "-v:q",
    )
    shutil.copyfile(TOOLS / "bin/oo2core_9_win64.dll", binary / "oo2core_9_win64.dll")

    def lab(*args):
        run(dotnet, binary / "BambooLab.dll", "grass", *args)

    content = dest / "assets"
    lab("pack", assets, content, BUILDER, templates)
    zen(content, probe / "zz_grass_P.utoc")
    candidate = dest / "sample"
    receipt = dest / "hism.json"
    lab(
        "write",
        assets,
        GRASS / "field.json",
        report,
        clean / RELATIVE,
        receipt,
        candidate / RELATIVE,
    )
    check_rows(field, json.loads(receipt.read_text(encoding="utf8")))
    for f in clean.rglob("*"):
        if f.is_file() and f.stem != CELL:
            new = candidate / f.relative_to(clean)
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, new)
    shutil.copytree(content / BRUSH, candidate / BRUSH)
    stage = STAGE + ".utoc"
    zen(candidate, dest / stage)
    raw = dest / "raw"
    run(retoc, "unpack-raw", dest / stage, raw)
    before = inspect(dist, "archive")
    for path, (chunk, *_) in before.items():
        if Path(path).stem in MATERIALS:
            data = raw / "chunks" / chunk
            archived = dest / (chunk + ".bin")
            run(retoc, "get", dist / stage, chunk, archived)
            x, y = archived.read_bytes(), data.read_bytes()
            _require(
                x[:20] == y[:20] and x[22:] == y[22:],
                "Unexpected material content drift",
            )
            shutil.copyfile(archived, data)
    final = view("release-test")
    run(retoc, "pack-raw", raw, final / stage)
    for file in BASE:
        if file.startswith(REGISTRY) or file.endswith(".pak"):
            shutil.copyfile(dist / file, final / file)
    unchanged = compare(before, inspect(final, "release"))
    read_assets(final, "TougeSkylinePilot/_Generated_/" + CELL, dest / "back")
    lab(
        "verify",
        assets,
        GRASS / "field.json",
        report,
        dest / "back" / RELATIVE,
        receipt,
    )
    pinned(
        final,
        {k: v for k, v in BASE.items() if k.startswith(REGISTRY) or k.endswith(".pak")},
    )
    summary = {
        "input": PIN,
        "unchanged_chunks": unchanged,
        "added": sorted(ADDITIONS),
        "files": {k: digest(final / k) for k in BASE},
        "field_count": field["count"],
        "hism_receipt": digest(receipt),
        "game_tested": False,
    }
    (dest / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf8"
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "label", help="Fresh subdirectory within .work/reviews/brush/grass"
    )
    print(json.dumps(build(parser.parse_args().label), indent=2))
