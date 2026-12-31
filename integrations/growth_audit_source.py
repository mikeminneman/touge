"""Private source binding for the independent Skyline drive audit.

Coordinate order in all scratch arrays is local projected east, north and
unshifted survey LAS height (EPSG:6676 horizontal metres). Never load assets
or Paks from the installed game. Match the signed archive to the live receipt.
"""

from __future__ import annotations

import hashlib
import json
import mmap
import struct
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from integrations import art_control, event_ground, stage_preview, sward_field
from touge import terrain_ir
from touge.acr import _require
from touge.project import sha

WORK = Path(".work/skyline")
ROOT = WORK / "growth-audit"
SOURCE = ROOT / "source"
DETAIL = WORK / "detail-native/detailed"
REVIEW = WORK / "detail-review"
WEB = Path("site/generated/projects/skyline")
ARCHIVE = WEB / "history/b43"
SUMMARY = "384cfe7cbd0460ca1a60b197595e113f94cba640d4e2b715a0af839ce367de58"
MESH = "6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"
LIVE = "4ef802f130266c7a5a0215600d9e737e13d60f19e6cdd701f5399979dc7297b9"
FIELD = WORK / "sward-toll/field.json"
REGISTER = "4dad64dbf17cde32c4ac26e3dedbc705744bd47f633f6e09479f232a2a7d2fa5"
ASSETS = Path(".work/reviews/brush/sward/v1/assets")
BOUNDS = "b23c1170f853891a4e336615020d33b2a5eb927fbd97a80205c79aabfbbe2c26"
NAMES = ("cut", "cover", "crest", "early", "field", "fringe", "high", "silver")
TEMPLATES = tuple("touge_susuki_" + name for name in NAMES)
OFFSETS = (
    21,
    340,
    80640965,
    150447679,
    151491900,
    151492219,
    155102000,
    180828167,
    185908932,
    185952273,
    186742622,
    186894579,
    226802160,
    255243086,
    262706398,
    265363676,
    266199999,
    266200860,
    266375289,
    266387350,
    266803367,
    266937380,
    267182241,
    268058126,
    268564479,
    269876172,
    269904905,
    270501980,
    270510233,
    270538966,
    270563603,
    272085328,
    292782925,
    296256874,
    299307271,
    308753156,
    313992705,
    314006688,
    314323925,
    338009944,
)


def checked(path, digest):
    b = path.read_bytes()
    _require(
        hashlib.sha256(b).hexdigest() == digest, "Changed drive input " + str(path)
    )
    return json.loads(b)


def registered():
    stamp = checked(DETAIL / "summary.json", SUMMARY)
    live = checked(REVIEW / "live.json", LIVE)
    _require(
        stamp["mesh_sha256"] == MESH
        and stamp["files"] == live["files"]
        and live["applied"]
        and len(stamp["files"]) == 6,
        "Not the detailed install",
    )
    for name, digest in stamp["files"].items():
        _require(
            sha(DETAIL / "dist" / name) == digest, "Changed private detailed package"
        )
    return stamp


def axis():
    timed = checked(WEB / "timing.json", event_ground.TIMING)
    ref = checked(ARCHIVE / "index.json", event_ground.PREVIEW)
    registration = checked(*art_control.RECORDS[art_control.RELEASE][:2])
    stage_dir = Path(registration["stage"])
    h = ref["hashes"]
    road_path = Path("data/processed/skyline/mesh.npz")
    _require(
        sha(road_path) == h["mesh.npz"]
        and sha(stage_dir / "stage.json") == h["stage.json"]
        and sha(stage_dir / "collision.glb") == h["collision.glb"]
        and timed["frame"] == ref["frame"],
        "Wrong road registration",
    )
    stage, doc, payload = terrain_ir._read(stage_dir)
    with np.load(road_path) as mesh:
        path, length = stage_preview.station_path(stage, mesh)
    _require(abs(length - timed["length_m"]) < 1e-6, "Changed road timing")
    points, _ = terrain_ir._arrays(doc, payload, 0, "TSD+")
    grid = points[: len(path) * stage["validation"]["columns"]].reshape(
        len(path), -1, 3
    )
    left = grid[:, -1, ::2] * [1, -1]
    right = grid[:, 0, ::2] * [1, -1]
    guide = np.arange(0, timed["guide_length_m"], 1.0)
    width = np.minimum(1.0, timed["guide_length_m"] - guide)
    guide += width * 0.5
    t = np.interp(guide, *np.asarray(timed["samples"]).T)
    centre = np.column_stack([path[:, 1:3], path[:, 3] + ref["origin"][2]])
    values = np.column_stack(
        [np.interp(t, path[:, 0], v) for v in np.c_[centre, left, right].T]
    )
    axis = np.c_[guide, width, t, values]
    _require(
        len(axis) == 14007
        and abs(width.sum() - timed["guide_length_m"]) < 1e-6
        and np.isfinite(axis).all()
        and np.all(np.diff(axis[:, 2]) > 0)
        and np.all(np.linalg.norm(values[:, 3:5] - values[:, 5:7], axis=1) > 0),
        "Invalid segment",
    )
    return axis


def packed_ground():
    """Read the final 334-face bay revision and every relevant visual section."""
    stamp = registered()
    file = REVIEW / "detailed/visuals.bin"
    _require(
        sha(file) == MESH and file.stat().st_size == stamp["mesh_bytes"],
        "Wrong final visual",
    )
    slots = [i for i in range(1, 38) if i != 4]
    report = {}
    with (
        file.open("rb") as fd,
        mmap.mmap(fd.fileno(), 0, access=mmap.ACCESS_READ) as data,
        (SOURCE / "mesh.bin").open("wb") as sink,
    ):
        sink.write(struct.pack("<i", len(slots)))
        for i in slots:
            with memoryview(data)[OFFSETS[i] : OFFSETS[i + 1]] as section:
                xyz, faces = event_ground._section(section)
            sink.write(struct.pack("<3i", i, len(xyz), len(faces)))
            xyz.astype("<f4").tofile(sink)
            faces.astype("<i4").tofile(sink)
            report[i] = len(faces)
    _require(
        report[1] == 978463 - 334 and report[7] == 71189 + 334 and report[2] == 586734,
        "Unexpected parking or road geometry",
    )
    return report


def native_models():
    """Pack original procedural mesh cards and the actual compressed alpha atlas."""
    bounds = checked(WORK / "foliage-native/probe/bounds.json", BOUNDS)
    _require(
        all(bounds[k]["screens"][:3] == [1, 0.105, 0.043] for k in TEMPLATES),
        "Wrong card LODs",
    )
    np.array([bounds[key]["radius_m"] for key in TEMPLATES], "<f4").tofile(
        SOURCE / "radii.bin"
    )
    models, _ = sward_field.load_models()
    with Image.open(ASSETS / "color.dds") as tex:
        _require(tex.mode == "RGBA" and tex.size == (1024, 1024), "Unexpected atlas")
        np.asarray(tex)[:, :, 3].copy().tofile(SOURCE / "alpha.bin")
    pack(SOURCE / "cards.bin", [models[label.title()] for label in NAMES])


def pack(path, series):
    with path.open("wb") as sink:
        for lods in series:
            _require(len(lods) == 3, "Incomplete LODs")
            for item in lods:
                xyz = np.asarray(item["pos"], float) / 100
                uv = np.asarray(item["uv"], float)
                idx = np.asarray(item["indices"], "<i4").reshape(-1, 3)
                _require(
                    xyz.shape == (len(uv), 3)
                    and 0 < len(xyz) <= 512
                    and uv.shape == (len(xyz), 2)
                    and idx.size > 0
                    and idx.max() < len(xyz)
                    and idx.min() >= 0
                    and np.isfinite(xyz).all()
                    and np.isfinite(uv).all(),
                    "Bad LOD",
                )
                sink.write(struct.pack("<2i", len(xyz), len(idx)))
                np.c_[xyz, uv].astype("<f4").tofile(sink)
                idx.tofile(sink)


def transforms(rows):
    """IR XYZ = east, up, south. Convert each scaled frame to ENU basis.

    Sward local vertices arrive in X east, Y south, Z up. The transform
    uses the IR order for rotation and scale. Return three basis vectors
    and a local EN / absolute survey Z pivot per row.
    """
    a = np.asarray(rows, dtype=float)
    _require(
        a.ndim == 2
        and a.shape[1] == 10
        and np.isfinite(a).all()
        and np.all(a[:, 7:] > 0)
        and np.all(abs(np.linalg.norm(a[:, 3:7], axis=1) - 1) < 1e-5),
        "Invalid Stage IR transform",
    )
    rot = Rotation.from_quat(a[:, 3:7]).as_matrix()
    frame = rot * a[:, None, 7:]
    frame = (
        frame[:, [0, 2, 1], :][:, :, [0, 2, 1]] * np.array([1, -1, 1])[None, :, None]
    )
    pos = a[:, [0, 2, 1]] * [1, -1, 1]
    return np.column_stack([pos, frame.transpose(0, 2, 1).reshape(-1, 9)])


def original():
    doc = checked(FIELD, REGISTER)
    instances = doc["instances"]
    _require(
        len(instances) == len({p["id"] for p in instances}) == 21782,
        "Wrong detailed root count",
    )
    frames = []
    types = []
    for item in instances:
        tr = item["transform"]
        _require(
            tr["matrix"] is None and item["kind"] == "basic", "Expected fitted sward"
        )
        frames.append([*tr["position"], *tr["rotation"], *tr["scale"]])
        types.append(TEMPLATES.index(item["template"]))
    cards = np.column_stack([types, transforms(frames)]).astype("<f4")
    cards.tofile(SOURCE / "original.bin")
    ref = checked(ARCHIVE / "index.json", event_ground.PREVIEW)
    for name, cols in [("trees", [0, 1, 2, 4, 3]), ("cover", [0, 1, 2, 3, 4])]:
        data = np.asarray(ref[name])[:, cols]
        data[:, 2] += ref["origin"][2]
        _require(np.all(data[:, 3:] > 0), "Non-positive registered plant dimensions")
        data.astype("<f4").tofile(SOURCE / f"{name}.bin")
    return {name: int(np.sum(cards[:, 0] == i)) for i, name in enumerate(NAMES)}


def samples(route):
    left, right = route[:, 6:8], route[:, 8:10]
    n = left - right
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    offset = 0.25 + 0.5 * np.arange(64)
    return np.stack(
        [
            left[:, None] + n[:, None] * offset[None, :, None],
            right[:, None] - n[:, None] * offset[None, :, None],
        ],
        axis=1,
    ).astype("<f4")


def prepare():
    SOURCE.mkdir(parents=True, exist_ok=True)
    route = axis()
    np.save(SOURCE / "axis.npy", route)
    route.astype("<f4").tofile(SOURCE / "axis.bin")
    samples(route).tofile(SOURCE / "samples.bin")
    print("axis", route.shape, route[0], route[-1], flush=True)
    native_models()
    plants = original()
    print("plants", plants, flush=True)
    sections = packed_ground()
    print("ground", sections, flush=True)
    record = {
        "detailed": SUMMARY,
        "mesh": MESH,
        "field": REGISTER,
        "counts": plants,
        "sections": sections,
        "files": {
            p.name: sha(p)
            for p in sorted(SOURCE.iterdir())
            if p.suffix in (".bin", ".npy")
        },
    }
    (SOURCE / "manifest.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    prepare()
