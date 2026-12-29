"""Opt in to the five roadside buildings and revised Hakone name after the toll pass.

All distances are metres in the B43 prepared east, LAS height, south basis.
Never write the parent study, original DDS files or the live stage.
"""

import copy
import hashlib
import io
import json
import os
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from integrations import toll_detail
from integrations import toll_stations_native as stations
from touge.acr import _require
from touge.project import sha

LAYER = "touge_neighbours"
BINARY = LAYER + ".bin"
MANIFEST = LAYER + ".json"
TILES = tuple(
    f"touge_landmark_v2/touge_landmark_{role}.dds"
    for role in ("clay", "siding", "slate")
)
FILES = (BINARY, *TILES, MANIFEST)
CONTROL = "6c67c2c8885cdde13f335f4a354b2c0a99111e90145c38b5588fb0085b978201"
REVISION = "6856a9fc1372e3cb7ecd3ec35550cd5761ef9aeb9038edac736d5c7b3ee757d5"
MODEL_SHA256 = toll_detail.MODEL
PREVIOUS = 218157
DELTA = 14134
OBJECTS = PREVIOUS + DELTA
SLOTS = [
    {
        "slot": 22,
        "name": "touge_landmark_clay",
        "vertices": 8432,
        "triangles": 4124,
        "previous": 108,
    },
    {
        "slot": 23,
        "name": "touge_landmark_siding",
        "vertices": 4878,
        "triangles": 2354,
        "previous": 292,
    },
    {
        "slot": 24,
        "name": "touge_landmark_slate",
        "vertices": 12640,
        "triangles": 6076,
        "previous": 652,
    },
    {
        "slot": 35,
        "name": stations.LAYER,
        "vertices": 50616,
        "triangles": 23260,
        "previous": 20628,
    },
]
GROUPS = (
    ("toll_n1",),
    ("toll_n2",),
    ("toll_s1", "toll_s2", "toll_s3"),
    ("toll_hakone_inscription",),
)
BINARY_SHA256 = "75008256aeb59b0d52b76fedfa483d65beae1ef65ac61eb2b4eaf69b2e61f35d"
TEXTURE_SHA256 = "2db26e3a4fa8f9d0d7e7a1458708c0d1e9fe3a21ff033fdd3b84aa8986e905e7"
SHA256 = "fd012143e7fc3025f52e6dfddce54a1635f5f3f2b1bf17c09e7f9fe99744c9a8"


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _file(path, digest):
    _require(
        path.is_file() and path.resolve() == path and sha(path) == digest,
        f"Changed neighbour input {path.name}",
    )
    return path


def _parent(prepared):
    root = prepared / "render"
    parent = json.loads(_file(root / stations.MANIFEST, CONTROL).read_bytes())
    stations.receipt({**parent, "sha256": CONTROL})
    for filename, digest in (
        ("stage.json", parent["stage_sha256"]),
        ("collision.glb", parent["collision_sha256"]),
        ("render/" + stations.BINARY, stations.STREAM_PIN),
        ("render/" + stations.TILE, stations.TEXTURE_PIN),
    ):
        _file(prepared / filename, digest)
    return parent


def _info(parent, binary, texture):
    return {
        "version": 1,
        "frame": parent["frame"],
        "stage_sha256": parent["stage_sha256"],
        "collision_sha256": parent["collision_sha256"],
        "station_sha256": CONTROL,
        "model_manifest_sha256": MODEL_SHA256,
        "neighbours_sha256": REVISION,
        "slots": SLOTS,
        "objects": OBJECTS,
        "delta": DELTA,
        "collision_changed": False,
        "binary_sha256": binary,
        "texture_sha256": texture,
    }


def _stream(skyline):
    new = skyline / "toll-neighbours"
    before = skyline / "toll-models"
    scene, models = toll_detail.sources(skyline / "history/b43", before)
    revision = json.loads(_file(new / "index.json", REVISION).read_bytes())
    _require(
        revision["model_manifest_sha256"] == MODEL_SHA256
        and revision["collision_changed"] is False
        and all(revision[k] == scene[k] for k in ("origin", "frame", "axes"))
        and all(site["sightlines"]["clear"] for site in revision["checks"].values()),
        "Wrong neighbour frame",
    )
    records = {m["name"]: m for m in revision["variants"]["both"]["meshes"]}
    old = models["stations"]["hakone"]["meshes"][0]
    _require(
        old["name"] == "toll_hakone_roof"
        and old["vertices"] == 6192
        and old["triangles"] == 3096,
        "Wrong parent fascia",
    )

    def mesh(folder, m):
        path = _file(folder / m["file"], m["sha256"])
        _file(folder / m["texture"], m["texture_sha256"])
        v = np.fromfile(path, "<f4", m["vertices"] * 8).reshape(-1, 8)
        f = np.fromfile(path, "<u4", offset=32 * len(v)).reshape(-1, 3)
        p, faces, cuts = stations.prepare_vertices(v, f, scene["origin"][2])
        _require(
            len(faces) == m["triangles"]
            and not cuts
            and np.unique(faces).size == len(v),
            "Folded or unused neighbour geometry",
        )
        return p, faces

    original, source = mesh(before, old)
    out = io.BytesIO()
    for names, slot in zip(GROUPS, SLOTS, strict=True):
        vertices = []
        faces = []
        offset = 0
        for name in names:
            spec = records[name]
            _require(
                spec["texture"]
                == ("toll_finish.png" if slot["slot"] == 35 else "toll_yard.png"),
                "Bad neighbour atlas",
            )
            p, f = mesh(new, spec)
            vertices.append(p)
            faces.append(f + offset)
            offset += len(p)
        points, indices = np.vstack(vertices), np.vstack(faces)
        if slot["slot"] == 35:
            _require(
                np.array_equal(indices[:3096], source)
                and np.array_equal(points[:6192, :6], original[:, :6])
                and spec["texture_sha256"] == old["texture_sha256"]
                and len(points) == 12728
                and len(indices) == 5728,
                "Changed roof or original station finish",
            )
        else:
            _require(
                len(indices) == slot["triangles"] and len(points) == slot["vertices"],
                "Unexpected landmark cost",
            )
        stations.write_mesh(out, points, indices)
    return out.getvalue()


def _facade(skyline):
    """Compensate the stock strip material's linear 1.5 colour gain."""
    from tempfile import TemporaryDirectory

    from acr_map_generator.export import dds

    with Image.open(skyline / "toll-neighbours/toll_yard.png") as im:
        _require(
            im.mode == "RGB" and im.size == (1024, 1024), "Unexpected yard texture"
        )
        c = np.asarray(im, dtype=np.float64) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) / 1.5
    rgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    with TemporaryDirectory() as tmp:
        dst = Path(tmp) / "yard.dds"
        dds.write_bc1_dds(dst, np.rint(255 * rgb).astype("u1"))
        data = dst.read_bytes()
    _require(
        data[:4] == b"DDS "
        and data[84:88] == b"DXT1"
        and struct.unpack_from("<I", data, 28) == (11,),
        "Incomplete facade mip chain",
    )
    return data


def receipt(info):
    doc = dict(info)
    value = doc.pop("sha256", None)
    _require(
        value == SHA256 == _hash(stations.compact(doc) + b"\n")
        and doc["binary_sha256"] == BINARY_SHA256
        and doc["texture_sha256"] == TEXTURE_SHA256
        and doc["slots"] == SLOTS,
        "Unregistered neighbour receipt",
    )
    return {**info, "checked_after_wrap": True}


def read(prepared: Path, sha256: str):
    prepared = prepared.absolute()
    root = prepared / "render"
    _require(sha256 == SHA256, "Unregistered building option")
    parent = _parent(prepared)
    info = json.loads(_file(root / MANIFEST, sha256).read_bytes())
    _require(
        info == _info(parent, BINARY_SHA256, TEXTURE_SHA256),
        "Unexpected neighbour metadata",
    )
    _file(root / BINARY, BINARY_SHA256)
    for tile in TILES:
        _file(root / tile, TEXTURE_SHA256)
    return {**info, "sha256": sha256}


def prepare(prepared: Path, skyline: Path):
    prepared = prepared.absolute()
    root = prepared / "render"
    _require(
        prepared.parent.name == "ir"
        and root.resolve() == root
        and not os.path.lexists(prepared.parent.parent / "paths.json")
        and not any(os.path.lexists(root / n) for n in (*FILES, Path(TILES[0]).parent)),
        "Expected a fresh private station build",
    )
    parent = _parent(prepared)
    binary = _stream(skyline.absolute())
    tile = _facade(skyline.absolute())
    manifest = stations.compact(_info(parent, _hash(binary), _hash(tile))) + b"\n"
    _require(_hash(manifest) == SHA256, "Unexpected neighbour payload")
    (root / TILES[0]).parent.mkdir()
    for name, data in (
        (BINARY, binary),
        *((file, tile) for file in TILES),
        (MANIFEST, manifest),
    ):
        with (root / name).open("xb") as out:
            out.write(data)
    return read(prepared, SHA256)


START = "// TOUGE STATIONS BEGIN"
VARS = "Action? tollStationFinish = null;"
BIND = '(bindNeighbours ?? throw new InvalidDataException("Missing building slots"))();'
FINISH = '(finishNeighbours ?? throw new InvalidDataException("Missing station replacement"))();'


def instructions(info):
    snippet = (
        Path(__file__).with_name("TollNeighbours.cs").read_text(encoding="utf8").strip()
    )
    fields = {
        "CONTROL": CONTROL,
        "BINARY": BINARY_SHA256,
        "TEXTURE": TEXTURE_SHA256,
        "MANIFEST": SHA256,
        "RECEIPT": stations.compact(receipt(info)).decode(),
        "ROWS": ", ".join(
            '({slot}, "{name}", {previous}, {vertices}, {triangles})'.format(**row)
            for row in SLOTS[:3]
        ),
    }
    for marker, value in fields.items():
        token = "@" + marker + "@"
        _require(snippet.count(token) == 1, "Missing or duplicated building insertion")
        snippet = snippet.replace(token, value)
    return [
        (
            VARS,
            "Action? bindNeighbours = null, finishNeighbours = null;\n        " + VARS,
        ),
        (START, snippet.replace("\n", "\n            ") + "\n            " + START),
        (stations.HOOK, stations.HOOK + "\n            " + BIND),
        (stations.END, stations.END + "\n        " + FINISH),
    ]


def adapt(text, info):
    text = text.replace("\r\n", "\n")
    _require(
        LAYER not in text
        and 0
        < text.find(VARS)
        < text.find(START)
        < text.find("// TOUGE STATIONS END")
        < text.find(stations.HOOK)
        < text.rfind("UvWrap.Apply(")
        < text.find("tollStationFinish ??")
        < text.find(stations.END)
        < text.find('r["triangles_total"] = sections.Sum'),
        "Expected final verified station renderer",
    )
    for old, new in instructions(info):
        _require(text.count(old) == 1, "Missing or repeated building anchor")
        text = text.replace(old, new)
    verify_source(text, info)
    return text


def verify_source(text, info):
    source = text.replace("\r\n", "\n")
    positions = []
    for _, block in instructions(info):
        _require(source.count(block) == 1, "Changed or missing neighbour adapter")
        positions.append(source.index(block))
    _require(
        positions == sorted(positions)
        and positions[2]
        < source.rfind("UvWrap.Apply(")
        < source.find("tollStationFinish ??")
        < positions[3]
        < source.find('r["triangles_total"] = sections.Sum'),
        "Incorrect building adapter order",
    )


def description(slot):
    label = stations.description(slot["name"], slot["triangles"])
    if slot["slot"] == 35:
        return label
    return label.replace("render/", "render/touge_landmark_v2/")


def verify(visual, info):
    _require(
        visual.get(LAYER) == receipt(info)
        and visual.get(stations.LAYER, {}).get("sha256") == CONTROL,
        "Invalid building receipt",
    )
    objects = visual["objects"]
    sections, materials = visual["sections"], visual["materials"]
    _require(
        objects["triangles"] == OBJECTS and len(sections) == len(materials) == 39,
        "Wrong object cost or section count",
    )
    for slot in SLOTS:
        name = slot["name"]
        section, material = stations.material(name)
        i = slot["slot"]
        _require(
            sections[i] == section
            and materials[i] == material
            and sections.count(section) == materials.count(material) == 1
            and objects.get(stations.strip(name)) == description(slot),
            "Reordered or stale landmark slot",
        )
    _require(
        not any("touge_landmark_v2/" in k for k in objects),
        "Staging key in final sections",
    )
    return visual[LAYER]


def restore_view(visual, info):
    """Restore verified report fields only. Parent and aggregate checks stay independent."""
    verify(visual, info)
    previous = copy.deepcopy(visual)
    del previous[LAYER]
    objects = previous["objects"]
    objects["triangles"] -= DELTA
    for slot in SLOTS:
        name = slot["name"]
        objects[stations.strip(name)] = stations.description(name, slot["previous"])
    return previous
