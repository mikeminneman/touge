"""Publish optional, registered local scenery studies without rewriting the V9 index."""

import argparse
import hashlib
import json
import zlib
from pathlib import Path

from scripts import growth_view as gv
from touge.acr import _require
from touge.project import sha

LAB = gv.PRIVATE.parent / "lab"
CONTROL = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
HORIZON = "cd2db6648a5e565c3fe3d6c6387f92b12b16574e1b8caecc4bbd60abfee5a2da"
HORIZON_GUARD = "01624c1fd46af3a6e4cf398df6fad6a9ace64ba8bb9e37e73582733fad85c50c"
HORIZON_DEPTH = "85a17de602d417d8ffa16cb1f7fa6cdf2e7ffad7384cba64f87f27ea0ff57337"
CLOUD = "2d7be60c07ea30d0fcebc2f67b9f0696c1b60b6bab81f80affb7adda0f032ca3"
VERGE = "c451bc1f72edf91ab69723471f5a8153d8329f6e76133d4308564050971d5bd7"
STRICT_KIT = "1fa6f336f30084f144591a648860b91c7c27e8e0a46daac5f08ebfdd2503da0e"
STRICT_HOLDS = "2b2995260a919f3dfdb867a1dc6f85344632b8815df64b9a4e7fbeeade9e6120"
BROAD_KIT = "e835392056454f64941a36d18fd5477b24bc0fd79b9899c98e3e2e4884e4d81b"
BROAD_HOLDS = "9ada5522c70d9ab661da4111b0fcc338e195c789f7edc46da5dcf90e8a5e3f15"
EDGE_KIT = "0ac0128685ec97e9e390785270443c944ae2fe6ae662b082dbfea24a8ddc77ba"
EDGE_HOLDS = "fe99a6b5e446d822c110252e37380257251d91cbd6a3fea14d8ecf6621d013d1"
KITS = {
    "bamboo": ("first", STRICT_KIT, STRICT_HOLDS, 2692),
    "broad": ("", BROAD_KIT, BROAD_HOLDS, 2692),
    "edge": ("edge", EDGE_KIT, EDGE_HOLDS, 829),
}


def manifest(name: str, info: dict) -> str:
    """Commit each option independently, after checking its data packets."""
    target = gv.SITE / ("lab-" + name + ".json")
    tmp = gv.PRIVATE / (target.name + ".tmp")
    tmp.write_bytes(gv.encode(info))
    tmp.replace(target)
    return sha(target)


def verge(meta: dict, src: Path) -> str:
    doc = json.loads(gv.checked(src / "verge.json", VERGE))
    _require(
        doc["frame"] == meta["frame"]
        and doc["mesh"] == meta["mesh"]
        and doc["control"] == meta["id"]
        and doc["slots"] == [1, 12],
        "Wrong verge frame or ground slots",
    )
    mask = gv.checked(src / "verge.r8", doc["sha256"])
    _require(
        len(mask) == doc["width"] * doc["height"] and 128 not in mask,
        "Incomplete verge classes",
    )
    return manifest("verge", {"survey": VERGE, "mask": gv.publish(mask, compress=True)})


def validate_holds(meta: dict, held: dict, expected: int) -> None:
    lookup = {
        cell["file"]: cell
        for family in ("proposal", "habitat")
        for cell in meta[family]["cells"]
    }
    _require(sum(map(len, held.values())) == expected, "Missing road holds")
    for filename, rows in held.items():
        _require(filename in lookup, "Wrong vegetation packet")
        record = lookup[filename]
        _require(
            rows
            and all(type(i) is int for i in rows)
            and rows == sorted(set(rows))
            and 0 <= rows[0] <= rows[-1] < record["n"],
            "Invalid shrub packet rows",
        )
        data = gv.checked(gv.SITE / filename, filename.split(".")[0])
        raw = zlib.decompress(data) if record["compressed"] else data
        _require(
            len(raw) == 36 * record["n"]
            and all(raw[36 * i + 30] in (24, 25) for i in rows),
            "Hold does not reference a hedge",
        )


def bamboo(meta: dict, name: str) -> str:
    directory, kit, holds, expected = KITS[name]
    src = LAB / "bamboo" / directory
    masks = src.with_name("edge-screen") if name == "edge" else src
    doc = json.loads(gv.checked(masks / "holds.json", holds))
    _require(
        doc["v9_sha256"] == CONTROL and doc["kit_sha256"] == kit,
        "Wrong road hold registration",
    )
    validate_holds(meta, doc["packets"], expected)
    shapes = gv.read_kit(src / "kit", kit, ("Bamboo", "Coppice"))
    _require(shapes["maps"] == meta["hedges"]["maps"], "Unexpected hedge textures")
    return manifest(
        name,
        {
            "kit": kit,
            "lod": shapes["lod"],
            "holds": gv.publish(gv.encode(doc["packets"]), compress=True),
        },
    )


def clouds(src: Path) -> str:
    doc = json.loads(gv.checked(src / "cloud.json", CLOUD))
    stamp = doc["packet"]
    _require(
        doc["version"] == 1
        and doc["size"] == [2048, 512]
        and doc["format"] == "RGBA8"
        and doc["sun"] == ["original", "overhead", "low"]
        and stamp["compressed"]
        and stamp["size"] == 4194304,
        "Changed sky projection or encoding",
    )
    target = gv.SITE / stamp["file"]
    data = gv.checked(src / stamp["file"], stamp["file"].split(".")[0])
    raw = zlib.decompress(data)
    _require(
        len(data) == stamp["bytes"]
        and len(raw) == stamp["size"]
        and hashlib.sha256(raw).hexdigest() == doc["rawSha256"],
        "Wrong sky bake",
    )
    if not target.exists():
        target.write_bytes(data)
    _require(sha(target) == target.stem, "Stored sky map changed")
    return manifest("cloud", {"bake": CLOUD, "mask": stamp})


def horizon(meta: dict, src: Path, *, depth=False, guard=False) -> str:
    """Publish only an address list. Every source still belongs to V9."""
    target = gv.SITE / ("lab-horizon-v2.json" if depth else "lab-horizon.json")
    if guard:
        target = gv.SITE / "lab-horizon-v3.json"
    data = gv.checked(
        src / target.name,
        HORIZON_GUARD if guard else HORIZON_DEPTH if depth else HORIZON,
    )
    doc = json.loads(data)
    if guard:
        _require(
            doc["original"] == HORIZON
            and doc["eye_bounds"] == [-4, 4, 0.55, 14]
            and doc["certificate"]
            == "039f0d6f7e5e2263f22de046642280fed3ca2e719a0a95e78dca24794df18037",
            "Different horizon guard",
        )
    if depth or guard:
        _require(
            doc["predecessor"] == (HORIZON_DEPTH if guard else HORIZON)
            and doc["cell"] == 8
            and doc["schema"] == (3 if guard else 2)
            and len(doc["windows"]) == 282
            and doc["lookahead"] == 10000,
            "Unmatched horizon masks",
        )
    files = {r["id"]: r["file"] for r in meta["terrain"]}
    _require(
        doc["index"] == CONTROL
        and doc["id"] == meta["id"]
        and doc["mesh"] == meta["mesh"]
        and doc["frame"] == meta["frame"]
        and doc["drive"] == meta["drive"]["file"]
        and doc["sky"] == files["sky"]
        and doc["near_end"] == 1220
        and len(doc["adjacent"]) == 282
        and all(files.get(r["id"]) == r["source"] for r in doc["tiles"]),
        "Wrong original terrain for horizon",
    )
    tmp = gv.PRIVATE / (target.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(target)
    return sha(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = ["verge", "cloud", "horizon", "horizon2", "horizon3", *KITS]
    parser.add_argument("study", choices=[*options, "all"])
    args = parser.parse_args()
    control = json.loads(gv.checked(gv.SITE / "index.json", CONTROL))
    for name in options if args.study == "all" else [args.study]:
        if name == "cloud":
            digest = clouds(LAB / "cloud" / "review")
        elif name == "horizon":
            digest = horizon(control, LAB / "sectors/b/horizon/original02")
        elif name == "horizon3":
            digest = horizon(control, LAB / "sectors/b/horizon/guard01", guard=True)
        elif name == "horizon2":
            digest = horizon(control, LAB / "sectors/b/horizon/depth02", depth=True)
        elif name == "verge":
            digest = verge(control, LAB / "verge")
        else:
            digest = bamboo(control, name)
        print(name, digest)


if __name__ == "__main__":
    main()
