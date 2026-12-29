"""Terminal visual pass over the registered B43 plaza and pooled concrete slots.

Prepare only a disposable build. The archived parent, original strips, terrain
and collision remain intact. Staging the three output files alone has no effect.
"""

import copy
import hashlib
import io
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from integrations import stage_preview, toll_detail, toll_kerb
from scripts.exit_kerb_geometry import to_ue
from touge.acr import _require
from touge.project import sha

LAYER = "touge_toll_stations"
MANIFEST = LAYER + ".json"
BINARY = LAYER + ".bin"
TILE = LAYER + ".dds"
PARENT = {
    "glazing": 40,
    "hazard": 300,
    "kerb": 3153,
    "mist": 20,
    "nose": 40,
    "reflector": 140,
    "roof": 40,
    "sand": 32,
    "steel": 412,
}
RESULT = {"hazard": 140, "kerb": 3337, "nose": 40, "reflector": 140, "steel": 120}
# Stage IR collects both directions of each strip immediately. Preview back
# faces live in another range. These are native (first, count) in triangles.
REMOVE = {
    "glazing": [(0, 40)],
    "hazard": [(20, 40), (80, 40), (140, 40), (200, 40)],
    "kerb": [(400, 40)],
    "mist": [(0, 20)],
    "roof": [(0, 40)],
    "sand": [(0, 32)],
    "steel": [(0, 292)],
}
OBJECTS = 197929
ADDED = 20628
DELTA = ADDED - 584 + 184
STREAM_PIN = "1e94ee3d711126f49bfdfb620e86cafd569a3524853106bdd68d1e9ec3a453e7"
TEXTURE_PIN = "c1dc51f087b0c97331e8882784fd076729c75178410e8d0783120c65433c3da9"
FILES = (BINARY, TILE, MANIFEST)
HOOK = 'AddStripSections(ir, objSecs, sections, mats, sectionNames, dr2, MatPath, Mat("object_materials", "concrete"), objRep);'
END = 'r["sections"] = sectionNames;'
START = (
    'var sectionNames = new JsonArray("dummy", "terrain", "road", "posts", "gates");'
)


def strip(role):
    return "strip:render/" + role + ".dds"


def role_name(role):
    return "touge_plaza_" + role


def description(name, count):
    return f"{count} triangles, render/{name}.dds through a MIC"


def compact(data):
    return json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def ir(xyz, z0=0):
    result = xyz[:, [0, 2, 1]].astype(float)
    result[:, 1] += z0
    result[:, 2] *= -1
    return result.astype("<f4")


def parent_stream(stage, models):
    """Audit original front corners, not just totals. Both windings share these UVs."""
    obj = stage["objects"]
    streams = {r: [] for r in REMOVE}
    for item in obj["instances"]:
        key = item["template"]
        if not key.startswith("touge_plaza_"):
            continue
        tpl = obj["templates"][key]
        spec = tpl["acr_strip"]
        role = Path(spec["texture"]).stem.removeprefix("touge_plaza_")
        _require(
            key == item["id"]
            and tpl["decor"]
            and not any(body["shapes"] for body in tpl["bodies"])
            and role in PARENT
            and "acr_tape" not in tpl,
            "Wrong native plaza instance",
        )
        if role in REMOVE:
            pos, uv = stage_preview.strip_quads(spec, item["transform"], 0)
            streams[role].append(np.column_stack([ir(pos), uv]).astype("<f4"))
    expected = []
    for role, ranges in REMOVE.items():
        old = np.vstack(streams[role])
        if role != "kerb":
            preview = models["replacements"][role_name(role)]
            fronts = [[a // 2, (a + n) // 2] for a, n in ranges]
            # Compare coverage after merging adjacent gates, independent of packing.
            front_ids = np.concatenate([np.arange(a, b) for a, b in fronts])
            check_ids = np.concatenate(
                [
                    np.arange(a, b)
                    for grp in preview["remove_ranges"].values()
                    for a, b in grp
                ]
            )
            _require(
                preview["triangles"] == PARENT[role]
                and np.array_equal(
                    np.sort(check_ids), np.r_[front_ids, front_ids + PARENT[role] // 2]
                ),
                "Unmatched station proxy selection",
            )
        for first, count in ranges:
            _require(
                first % 4 == count % 4 == 0 and first + count <= len(old),
                "Invalid strip boundary",
            )
            expected.append(old[first : first + count])
    return np.vstack(expected)


def prepare_vertices(v, f, z0):
    """The IR basis has positive determinant. Placement into UE changes handedness."""
    _require(
        v.ndim == 2
        and v.shape[1] == 8
        and np.isfinite(v).all()
        and f.ndim == 2
        and f.shape[1] == 3
        and f.min() >= 0
        and f.max() < len(v)
        and (v[:, 6:] >= 0).all()
        and (v[:, 6:] <= 1).all()
        and np.allclose(np.linalg.norm(v[:, 3:6], axis=1), 1, atol=2e-6),
        "Invalid booth vertex stream",
    )
    data = np.column_stack([ir(v[:, :3], z0), ir(v[:, 3:6]), v[:, 6:]]).astype("<f4")
    placed = to_ue(data[:, :3].astype(float), toll_kerb.PLACEMENT)
    _require(
        np.linalg.norm(placed - data[:, :3], axis=1).max() < 0.001,
        "Station placement drift",
    )
    q = placed[f]
    n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    lengths = np.linalg.norm(n, axis=1)
    _require(np.all(lengths > 1e-8), "Collapsed station triangle")
    n /= lengths[:, None]
    dots = np.sum(n[:, None, :] * data[f, 3:6], axis=2)
    # A few faceted leaves have strongly folded quads. Give those triangles
    # separate normals without moving a single position or changing the UVs.
    split = dots.min(1) < 0.1
    if split.any():
        extra = data[f[split]].copy()
        extra[:, :, 3:6] = n[split, None, :]
        f = f.copy()
        f[split] = np.arange(len(data), len(data) + 3 * len(extra)).reshape(-1, 3)
        data = np.vstack([data, extra.reshape(-1, 8)])
        used, indices = np.unique(f.ravel(), return_inverse=True)
        data, f = data[used], indices.reshape(-1, 3)
    return data, f.astype("<u4"), int(split.sum())


def write_mesh(stream, v, f):
    stream.write(struct.pack("<II", len(v), len(f)))
    stream.write(v.astype("<f4").tobytes())
    stream.write(f.astype("<u4").tobytes())


def payload(stage, stations, models, cap):
    out = io.BytesIO()
    out.write(parent_stream(stage, models).tobytes())
    p, f, n, uv = cap.patch
    write_mesh(out, np.column_stack([p, n, uv]), f)
    verts = []
    faces = []
    total = splits = 0
    for name in ("hakone", "minami"):
        st = models["stations"][name]
        _require(
            st["sightlines"]["clear"]
            and st["clearance"] >= 4.5
            and st["setback"] > 0.1
            and st["roof_lift_m"] == 0,
            "Unreviewed gate envelope",
        )
        for spec in st["meshes"]:
            path = stations / spec["file"]
            _require(
                sha(path) == spec["sha256"]
                and spec["texture"] == "toll_finish.png"
                and sha(stations / spec["texture"]) == spec["texture_sha256"],
                "Unregistered station component",
            )
            count = spec["vertices"]
            v = np.fromfile(path, "<f4", 8 * count).reshape(-1, 8)
            f = np.fromfile(path, "<u4", offset=count * 32).reshape(-1, 3)
            v, f, cut = prepare_vertices(v, f, models["origin"][2])
            _require(
                cut == 0 or spec["group"] == "fittings", "Unexpected station normals"
            )
            verts.append(v)
            faces.append(f + total)
            total += len(v)
            splits += cut
    f = np.vstack(faces)
    _require(len(f) == ADDED, "Bad station triangle count")
    write_mesh(out, np.vstack(verts), f)
    return out.getvalue(), total, splits


def texture(stations, dest):
    from acr_map_generator.export import dds

    with Image.open(stations / "toll_finish.png") as image:
        _require(
            image.size == (2048, 2048) and image.mode == "RGB", "Invalid station atlas"
        )
        # Match the pinned MIC's 1.5 linear colour multiplier, including dark trim.
        srgb = np.array(image, dtype=float) / 255
        linear = (
            np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
            / 1.5
        )
        rgb = np.where(
            linear <= 0.0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - 0.055
        )
        dds.write_bc1_dds(dest, np.rint(255 * rgb).astype("u1"))
    header = dest.read_bytes()[:128]
    _require(
        header[:4] == b"DDS "
        and header[84:88] == b"DXT1"
        and struct.unpack_from("<I", header, 28) == (12,),
        "Unregistered native station texture",
    )


def prepare(prepared: Path, preview: Path, stations: Path):
    scene, models = toll_detail.sources(preview, stations)
    root = prepared / "render"
    _require(
        root.is_dir() and not any((root / f).exists() for f in FILES),
        "Existing toll station artifacts",
    )
    cap = toll_kerb.build(prepared)
    stream, n, splits = payload(
        json.loads((prepared / "stage.json").read_bytes()), stations, models, cap
    )
    with TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)
        texture(stations, folder / TILE)
        (folder / BINARY).write_bytes(stream)
        info = {
            "version": 1,
            "stage_sha256": scene["hashes"]["stage.json"],
            "collision_sha256": scene["hashes"]["collision.glb"],
            "model_sha256": toll_detail.MODEL,
            "binary_sha256": sha(folder / BINARY),
            "texture_sha256": sha(folder / TILE),
            "vertices": n,
            "leaf_normal_splits": splits,
            "triangles": ADDED,
            "removed": 584,
            "kerb_removed": 40,
            "kerb_added": 224,
            "delta": DELTA,
            "frame": models["frame"],
            "kerb": cap.report,
            "collision_changed": False,
        }
        (folder / MANIFEST).write_bytes(compact(info) + b"\n")
        info["sha256"] = sha(folder / MANIFEST)
        receipt(info)
        for name in FILES:
            (folder / name).rename(root / name)
    return info


def receipt(info):
    parent = dict(info)
    digest = parent.pop("sha256", None)
    _require(
        hashlib.sha256(compact(parent) + b"\n").hexdigest() == digest
        and info.get("model_sha256") == toll_detail.MODEL
        and info.get("collision_changed") is False
        and info.get("delta") == DELTA
        and info.get("triangles") == ADDED,
        "Bad station manifest",
    )
    _require(
        info.get("binary_sha256") == STREAM_PIN
        and info.get("texture_sha256") == TEXTURE_PIN
        and info.get("vertices") == 44080
        and info.get("removed") == 584
        and info.get("kerb_removed") == 40
        and info.get("kerb_added") == 224
        and info.get("kerb", {}).get("register_lf_sha256") == toll_kerb.REGISTER_PIN,
        "Changed registered station stream",
    )
    return {
        **{k: v for k, v in info.items() if k != "kerb"},
        "checked_after_wrap": True,
        "kerb_register": info["kerb"]["register_lf_sha256"],
    }


def edits(info):
    def pairs(values):
        return ", ".join(f'["{key}"] = {n}' for key, n in values.items())

    snippet = (
        Path(__file__).with_name("TollStations.cs").read_text(encoding="utf8").strip()
    )
    fields = {
        "STAGE": info["stage_sha256"],
        "COLLISION": info["collision_sha256"],
        "MANIFEST": info["sha256"],
        "BINARY": info["binary_sha256"],
        "TEXTURE": info["texture_sha256"],
        "VERTICES": str(info["vertices"]),
        "PARENT": pairs(PARENT),
        "RESULT": pairs(RESULT),
        "RECEIPT": compact(receipt(info)).decode(),
        "RANGES": ", ".join(
            f'("{key}", {first}, {n})'
            for key, ranges in REMOVE.items()
            for first, n in ranges
        ),
    }
    for key, value in fields.items():
        marker = "@" + key + "@"
        _require(snippet.count(marker) == 1, "Ambiguous station source marker")
        snippet = snippet.replace(marker, value)
    return [
        (START, "Action? tollStationFinish = null;\n        " + START),
        (HOOK, snippet.replace("\n", "\n            ") + "\n            " + HOOK),
        (
            END,
            '(tollStationFinish ?? throw new InvalidDataException("Missing toll stations"))();\n        '
            + END,
        ),
    ]


def adapt(text, info):
    text = text.replace("\r\n", "\n")
    _require(
        LAYER not in text
        and 0
        < text.find(START)
        < text.find('TrimMedian("touge_plaza_kerb", 2380, 220, 2720);')
        < text.find("pooledKerb.Idx.AddRange(")
        < text.find(HOOK)
        < text.rfind("UvWrap.Apply(")
        < text.find(END),
        "Expected pooled median and original station hooks",
    )
    for old, new in edits(info):
        _require(text.count(old) == 1, "Missing or repeated station hook")
        text = text.replace(old, new)
    return text


def verify_source(text, info):
    for _, new in edits(info):
        _require(
            text.replace("\r\n", "\n").count(new) == 1,
            "Lost or modified station adapter",
        )


def material(name):
    return ("objects:" + strip(name), "MI_strip_" + name)


def verify(visual, info):
    _require(visual.get(LAYER) == receipt(info), "Invalid station terminal receipt")
    obj = visual.get("objects") or {}
    sections = visual.get("sections", [])
    materials = visual.get("materials", [])
    _require(
        len(sections) == len(materials) == 39
        and obj.get("triangles") == OBJECTS + DELTA,
        "Wrong station or object counts",
    )
    expected = {role_name(k): n for k, n in RESULT.items()} | {LAYER: ADDED}
    required = [material(x) for x in expected]
    slots = list(zip(sections, materials, strict=True))
    _require(
        slots[25:30] == required[:5]
        and slots[35] == required[5]
        and all(
            sections.count(name) == materials.count(mat) == 1 for name, mat in required
        ),
        "Misplaced station material or section",
    )
    for name, count in expected.items():
        _require(
            obj.get(strip(name)) == description(name, count),
            "Wrong registered station strip",
        )
    for key in PARENT.keys() - RESULT.keys():
        name = role_name(key)
        _require(
            strip(name) not in obj
            and material(name)[0] not in sections
            and material(name)[1] not in materials,
            "Old station still present",
        )
    return visual[LAYER]


def restore_view(visual, info):
    """Reverse just this verified report delta for the lead's parent checks."""
    verify(visual, info)
    restored = copy.deepcopy(visual)
    del restored[LAYER]
    obj = restored["objects"]
    del obj[strip(LAYER)]
    obj["triangles"] -= DELTA
    original = []
    for key, count in PARENT.items():
        name = role_name(key)
        original.append(material(name))
        obj[strip(name)] = description(name, count)
    for k, which in enumerate(("sections", "materials")):
        del restored[which][35]
        restored[which][25:30] = [pair[k] for pair in original]
    return restored
