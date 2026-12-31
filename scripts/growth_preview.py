"""Assemble or verify the private Skyline viewer. No game or network IO."""

import argparse
import hashlib
import json
import re
import tempfile
import zlib
from pathlib import Path

from integrations import growth_atlas
from integrations import growth_botany as botany
from integrations import growth_parking_view as parking
from integrations import growth_sightlines as review
from integrations import growth_surface_tone as surface
from scripts import growth_frames
from scripts import growth_view as view
from touge.acr import _require
from touge.project import sha

EXTRA = "ab31f7d0393eb59d4012744a12cfbd486a40f816c36699f7f81b7d72573ee68a"
TICKET = review.HOME / "v7/ticket.json"
OPT_IN = review.HOME / "v9/optional.jsonl"
RIDGE = view.WORK / "growth-hills/ridge"
INDEX = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
GALLERY = "a1e057936205c82ac8ff1bfbd4723404cf03a68744fa87118ca5fb6619e56362"
SHOTS = "c2805f2d3385ceb8d0c57b18f5a50c12acc2b68ebb5d4e0bbf7ac5ab7bc884a4"
PAGE = view.SITE.parent / "growth-frames-v9.html"
PINS = {
    "atlas": "c63c0fa9099622905becf8fd7fa884bc9c89aef5ac8cddde42350268728a9034",
    "botany": "a375502ddd24afbb181cc99e7618f28e691b19d39038e74a2e739a48846ef1d9",
    "ridge": "126d1ded56f89251639deb9a5ed9beaa8f5512d051e769bdb0113c49e42d88be",
    "woods": "9b0fd3972577cd19ee0ff38c547345e932381856d0ff17b9b071e92477763c77",
    "surface": "816d8528d09363ee56717357311ccc7ab3c2060c81860e9a361fe7ef8d143d87",
    "decisions": "a647cf80bc23b1dc11644b4491ccd2fbc5dae395a4d870360963703e6780ec6e",
    "hardstanding": "ad0c837655aa2505b7426f91dfc9aa2b2f54325140fc9cea3ebd15315f802521",
}


def packet(folder, row):
    key = row["file"]
    _require(
        re.fullmatch(r"[0-9a-f]{64}\.(?:dds|bin)", key), "Unexpected private asset name"
    )
    data = view.checked(folder / key, key[:64])
    _require(len(data) == row["bytes"], "Wrong stored byte count")
    if row["compressed"]:
        raw = zlib.decompress(data)
    else:
        raw = data
    _require(len(raw) == row["size"], "Wrong decoded byte count")
    return data


def plants(manifests):
    """Verify the alternate colours against the active originals, including every mip."""
    meta = json.loads((manifests / "index.json").read_bytes())
    slots = {
        "textures.color": (
            "2f00480411bd3380a8d1c7a2696338e37b58a275b77168f3f7088487b1fc7770",
            meta["textures"]["color"],
        ),
        "hedges.maps.color": (
            "795eccccb186579eacd6f6c961bb1336d151481fc7d0cdcf47588f8b8699f9e4",
            meta["hedges"]["maps"]["color"],
        ),
    }
    source, maps = [], []
    for key, (pin, info) in slots.items():
        _require(info["file"] == botany.SOURCES[key] + ".dds", "Unknown source atlas")
        base = packet(view.SITE, info)
        colour = botany.grade(base, key)
        _require(hashlib.sha256(colour).hexdigest() == pin, "Unexpected plant colours")
        botany.verify(base, colour, key)
        source.append(info["file"])
        maps.append(view.publish(colour, ext="dds"))
    data = {
        "frame": view.control.FRAME,
        "mesh": view.MESH,
        "source": source,
        "textures": {"color": maps[0]},
        "hedges": {"maps": {"color": maps[1]}},
    }
    tmp = view.PRIVATE / "botany.tmp"
    tmp.write_bytes(view.encode(data))
    tmp.replace(manifests / "botany.json")


def ridge(manifests):
    raw = view.checked(RIDGE / "ridge.json", PINS["ridge"])
    doc = json.loads(raw)
    _require(
        doc["mesh"] == view.MESH
        and doc["frame"] == view.control.FRAME
        and doc["origin"] == [2144, -8664]
        and doc["size"] == [672, 608]
        and doc["cell"] == 3
        and doc["packet"]["size"] == 817152,
        "Changed slope projection",
    )
    data = packet(RIDGE, doc["packet"])
    item = view.publish(data)
    _require(item["file"] == doc["packet"]["file"], "Changed slope packet")
    tmp = view.PRIVATE / "ridge.tmp"
    tmp.write_bytes(raw)
    tmp.replace(manifests / "ridge.json")


def packets(doc):
    if isinstance(doc, dict):
        if "file" in doc and "compressed" in doc:
            yield doc
        for value in doc.values():
            yield from packets(value)
    elif isinstance(doc, list):
        for value in doc:
            yield from packets(value)


def verify(manifests=view.SITE, page=PAGE):
    index = json.loads(view.checked(manifests / "index.json", INDEX))
    _require(sha(page) == GALLERY, "Mismatched driver review")
    stamp = index.pop("id")
    _require(
        hashlib.sha256(view.encode(index)).hexdigest()[:16] == stamp,
        "Viewer index has drifted",
    )
    _require(
        index["ticket"] == review.TICKET
        and index["parent"]["total"] == 26632
        and index["proposal"]["total"] == 1216033,
        "Wrong strict control",
    )
    extra = index["habitat"]
    _require(
        extra["default"] is False
        and extra["total"] == 24459
        and extra["sources"] == [{"name": "optional.jsonl", "sha256": EXTRA}],
        "Wrong sightline trial",
    )
    seen = {}
    for name in ("index", *PINS):
        doc = (
            index
            if name == "index"
            else json.loads(view.checked(manifests / (name + ".json"), PINS[name]))
        )
        _require(
            doc["frame"] == view.control.FRAME and doc["mesh"] == view.MESH,
            "Wrong survey frame",
        )
        for row in packets(doc):
            key = row["file"]
            sizes = (row["bytes"], row["size"], row["compressed"])
            if key in seen:
                _require(seen[key] == sizes, "Conflicting packet lengths")
            else:
                packet(view.SITE, row)
                seen[key] = sizes
    return {
        "index": stamp,
        "packets": len(seen),
        "bytes": sum(x[0] for x in seen.values()),
    }


def assemble(reset=False):
    atlas = view.encode(growth_atlas.atlas()) + b"\n"
    _require(hashlib.sha256(atlas).hexdigest() == PINS["atlas"], "Changed gap audit")
    report, sets = growth_frames.compare("v9", INDEX, SHOTS)
    gallery = growth_frames.render(report, sets).encode()
    _require(
        hashlib.sha256(gallery).hexdigest() == GALLERY, "Changed driver comparison"
    )
    _require(
        sha(TICKET) == review.TICKET and sha(OPT_IN) == EXTRA, "Wrong review inputs"
    )
    parking.masks(parking.SOURCE, parking.PIN)
    view.checked(RIDGE / "ridge.json", PINS["ridge"])
    with tempfile.TemporaryDirectory(dir=review.HOME) as temp:
        stage = Path(temp)
        print(
            view.generate(
                reset=reset, ticket=TICKET, habitat=(OPT_IN,), manifests=stage
            ),
            flush=True,
        )
        view.diagnostic(manifests=stage)
        view.woods(manifests=stage)
        parking.generate(manifests=stage)
        ridge(stage)
        plants(stage)
        (stage / "atlas.json").write_bytes(atlas)
        (stage / PAGE.name).write_bytes(gallery)
        surface.generate(stage / "fields", revision="v7", manifests=stage)
        publish(stage)
    return verify()


def publish(stage):
    """All packets are immutable. Check every reference before replacing any public name."""
    verify(stage, stage / PAGE.name)
    for name in (*PINS, "index"):
        file = stage / (name + ".json")
        file.replace(view.SITE / file.name)
    (stage / PAGE.name).replace(PAGE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--build",
        action="store_true",
        help="Reassemble from the reviewed private inputs",
    )
    mode.add_argument(
        "--reset",
        action="store_true",
        help="Reassemble including the base display mesh",
    )
    args = parser.parse_args()
    print(assemble(args.reset) if args.build or args.reset else verify())
