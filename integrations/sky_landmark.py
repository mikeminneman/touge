"""Recover the original five-building facade atlas for the local V9 preview."""

import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np

from integrations import sky_civil_edge_source as civil
from integrations import sky_horizon as terrain
from integrations import toll_facades
from integrations import toll_neighbours_native as houses
from scripts import growth_view as gv
from touge.acr import _require
from touge.project import sha

OUTPUT = Path(".work/skyline/lab/landmark")
RENDER = Path(
    ".work/acr/checks/ab98becbf6994db8ae8c4964e4ff42e7/ir/TougeSkylinePilot/render"
)
HEADER = "lab-landmark.json"
CONTROL = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
RECEIPT = "fd012143e7fc3025f52e6dfddce54a1635f5f3f2b1bf17c09e7f9fe99744c9a8"
ART = "be2bad0f1f3cde45433ccb3c49a79da7e5a27ca5e94e74b7eab94a93baa6d716"
DDS = "2db26e3a4fa8f9d0d7e7a1458708c0d1e9fe3a21ff033fdd3b84aa8986e905e7"
SLOTS = (22, 23, 24)


def verify_uv(slot, source, indices, vertices, faces):
    """Compare original ENU section UVs to the registered house-local stream."""
    _require(
        slot in SLOTS
        and np.all(vertices["slot"] == slot)
        and np.array_equal(vertices["uv"], source[:, 6:8])
        and np.isfinite(vertices["uv"]).all()
        and np.all((vertices["uv"] > 0) & (vertices["uv"] < 1))
        and np.array_equal(faces, indices),
        "Changed building slot, UV or corner order",
    )
    charts = np.floor(vertices["uv"][faces] * 4)
    _require(np.all(charts == charts[:, :1, :]), "Face crosses an atlas boundary")


def sections(binary):
    """Reproduce each original V9 cell partition without publishing anything."""
    offset, expected = 0, {}
    for slot, spec in zip(SLOTS, houses.SLOTS[:3], strict=True):
        nv, nf = struct.unpack_from("<II", binary, offset)
        _require(
            (slot, nv, nf) == (spec["slot"], spec["vertices"], spec["triangles"]),
            "Changed landmark layout",
        )
        offset += 8
        source = np.frombuffer(binary, "<f4", nv * 8, offset).reshape(nv, 8)
        offset += nv * 32
        indices = np.frombuffer(binary, "<u4", nf * 3, offset).reshape(nf, 3)
        offset += nf * 12
        vertices, faces = civil.section(slot)
        verify_uv(slot, source, indices, vertices, faces)
        for (x, y), points, local in gv.split(vertices, faces):
            expected[f"{x}_{y}", slot] = points.tobytes() + local.tobytes()
    return expected


def verify_cells(expected, control):
    pending = dict(expected)
    for tile in control["terrain"]:
        if not any(row[0] in SLOTS for row in tile["parts"]):
            continue
        for row, _, _, data in terrain.parts(tile, terrain.trace.packet(tile)):
            if row[0] in SLOTS:
                key = (tile["id"], row[0])
                _require(
                    key in pending and pending.pop(key) == bytes(data),
                    "Changed V9 building packet",
                )
    _require(not pending, "Incomplete V9 building packets")


def verify_atlas(image):
    _require(
        len(image) == 699192
        and image[:4] == b"DDS "
        and image[84:88] == b"DXT1"
        and struct.unpack_from("<II", image, 12) == (1024, 1024)
        and struct.unpack_from("<I", image, 28) == (11,)
        and hashlib.sha256(image).hexdigest() == DDS,
        "Unregistered facade atlas",
    )


def build(render=RENDER):
    control = json.loads(gv.checked(gv.SITE / "index.json", CONTROL))
    source = json.loads(gv.checked(render / houses.MANIFEST, RECEIPT))
    _require(
        source["frame"] == control["frame"] == "a4d5ebe7fbf8424ccc68"
        and control["id"] == "bceeb93f22d4a11d"
        and control["mesh"] == gv.MESH == sha(civil.MESH)
        and source["neighbours_sha256"] == houses.REVISION
        and source["slots"] == houses.SLOTS
        and source["texture_sha256"] == DDS
        and hashlib.sha256(toll_facades.atlas()[0].tobytes()).hexdigest() == ART,
        "Unregistered building source",
    )
    verify_cells(
        sections(gv.checked(render / houses.BINARY, source["binary_sha256"])), control
    )
    original = []
    for slot, path in zip(SLOTS, houses.TILES, strict=True):
        ref = control["textures"][str(slot)]
        base = render / Path(path).name
        _require(
            ref["file"] == sha(base) + ".dds"
            and ref["size"] == ref["bytes"] == base.stat().st_size == 11064
            and not ref["compressed"]
            and sha(gv.SITE / ref["file"]) == sha(base),
            "Unexpected building control",
        )
        original.append(ref["file"])
        image = (render / path).read_bytes()
        verify_atlas(image)
    doc = {
        "version": 1,
        "id": control["id"],
        "frame": control["frame"],
        "mesh": control["mesh"],
        "control": CONTROL,
        "receipt": RECEIPT,
        "slots": list(SLOTS),
        "original": original,
        "packet": {
            "file": DDS + ".dds",
            "size": len(image),
            "bytes": len(image),
            "compressed": False,
        },
    }
    return gv.encode(doc), image


def write(folder, manifest, image):
    folder.mkdir(parents=True, exist_ok=True)
    files = [(folder / (DDS + ".dds"), image), (folder / HEADER, manifest)]
    for path, data in files:
        _require(
            not path.exists() or path.read_bytes() == data,
            "Refusing to overwrite a different landmark study",
        )
    for path, data in files:
        if not path.exists():
            with path.open("xb") as out:
                out.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", type=Path, default=RENDER)
    header, packet = build(parser.parse_args().render)
    write(OUTPUT, header, packet)
    print(HEADER, hashlib.sha256(header).hexdigest(), len(header))
    print(DDS + ".dds", len(packet))
