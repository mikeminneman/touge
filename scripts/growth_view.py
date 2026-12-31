"""Build the local drive comparison from registered Skyline Detailed display data.

Run python -m scripts.growth_view once for the control. Append one or more
JSONL proposal files with --candidate PATH [PATH ...]. Each line is
[id, template, east, absolute_up, south, qx, qy, qz, qw, sx, sy, sz, radius_m,
height_m, layer, role]. Stage IR quaternions are xyzw. Output uses the local
ENU frame in metres, including heights relative to the registered origin.
Use --ticket PATH for the exact per-layer native culling distances.
Append --habitat PATH [PATH ...] or --habitat-ticket PATH for a separate,
opt-in summit-screen study. Those rows never enter the strict proposal.
Run --decisions alone to build the optional, independent first-pass diagnostic.
Run --woods for the independent east-shore mask. Open growth.html?woods=1
to shade woody roots and modulate the distant east-bank woods in both views.
The same switch enables ridge.json on the candidate's Minami hillside if
that independent mask is present. Add &ridge=0 for the earlier woodland look.
After generating a registered planting ticket, run integrations.growth_surface_tone
for that ticket to build surface.json. Open growth.html?fields=1 to sample
confidence, dry fraction and shelter on the candidate terrain. The field
is optional, registered against the ticket and independent of --habitat.
An independent hardstanding.json provides two 10 cm plaza masks using
zero for no change, 128 for paving and 255 for white markings. The analytic
Minami lines require exact agreement at each white sample centre. Only slots
1 and 12 can receive this treatment. Use ?woods=1&fields=1&paving=1 for
the combined preview. These options leave placements, collision, stage
geometry, evidence and the packaged game unchanged.
Append &botany=1 to compare the optional grass and hedge palette from
botany.json on both sides. All BC3 alpha blocks must match the originals.
No game assets are exported. Stock vegetation uses original proxy geometry.
"""

import argparse
import hashlib
import json
import math
import struct
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import art_control as control
from integrations import detail_roadside, detail_vista, event_ground
from integrations import sward_native as native
from integrations import sward_readback as baseline
from touge.acr import _require
from touge.project import sha

WORK = Path(".work/skyline")
SITE = control.WEB / "growth"
PRIVATE = WORK / "growth-view"
DETAILED = WORK / "detail-review/detailed"
RELEASE = WORK / "detail-native/detailed/summary.json"
RECEIPT = "384cfe7cbd0460ca1a60b197595e113f94cba640d4e2b715a0af839ce367de58"
TICKET = "24afbc1447c45e8361b0a4e8363dbdcb29255f551205adf5ee4bd62537dcf78f"
MESH = "6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"
VISTA = "14901a645febf3e1ad00a5011bf7880f53cf939a51c19dacddce0a5d294ccef6"
PREVIEW = "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58"
MOUNTED = "5b104519ae2c43aeddfbf8695ddf9f3b18828f45e12acd521b3e5812bd403ef7"
CELL = 128
LAYERS = ("grass", "shrub", "tree")
REFERENCES = (
    "grasstall_01",
    "highgrass_01",
    "willow_01",
    "blackmaple01",
    "blackmaple02",
    "blackmaple03",
    "blackmaple06",
    "blackpine03",
    "blackpine06",
    "silverbirch01",
    "silverbirch03",
    "silverbirch04",
    "silverbirch11",
    "silverbirch12",
    "silverbirch13",
    "silverbirch14",
)
MODELS = tuple(native.MESH) + tuple("acrmg_decor_" + name for name in REFERENCES)
HEDGES = ("touge_hedge_bamboo", "touge_hedge_coppice")
MATS = ("touge_mat_skirt", "touge_mat_leaf", "touge_mat_straw")
TEMPLATES = MODELS + HEDGES + MATS
MAT_SHA = "37e2c02d470f96f7f181ab8e300f4542c3d9653eb76a8d21d953af79f8a97e37"
HEDGE_SHA = "359d8c406dddb69a7b7c36f9b01d8ce0f844181f25a3fd5e34b12c0f56171cf8"
FIRST_SITES = "f2e8b6bd20d8cba2731dc3f9f8fac3309c837725bf67900ca7a4fc631a9fb244"
FIRST_PLAN = "106677a2d655287c8552bd1b2b752eb0a257571811e4814bab0b0c2744b58a5c"
FIRST_LIMITS = "6a2d284177f9322f9cc962c93785a33ece07f2a60e102d1b9a48daee55acc7e9"
REASONS = (
    "accepted",
    "rock",
    "steep",
    "survey",
    "reserve",
    "existing",
    "built",
    "hard",
    "contact",
    "soft",
    "spacing",
    "summit",
    "lake",
    "manual",
)
# Eight signed quaternion bytes, five binary16 dimensions, stable seed.
INSTANCE = struct.Struct("<3f4h5eBBI")
# Exact common float32 position lattice across all cell and material boundaries.
VERTEX = np.dtype(
    [
        ("xyz", "<3f4"),
        ("normal", "i1", 3),
        ("slot", "u1"),
        ("uv", "<2f4"),
        ("bgra", "4u1"),
    ]
)
VERSION = 1


def checked(path, digest):
    raw = path.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == digest, "Changed " + path.name)
    return raw


def publish(data, ext="bin", compress=False, root=SITE):
    """Immutable content files. Publish the manifest last to avoid partial reloads."""
    packet = zlib.compress(data, 3) if compress else data
    digest = hashlib.sha256(packet).hexdigest()
    file = root / (digest + "." + ext)
    if not file.exists():
        temp = PRIVATE / (file.name + ".tmp")
        temp.write_bytes(packet)
        temp.replace(file)
    else:
        _require(sha(file) == digest, "Changed preview cache")
    return {
        "file": file.name,
        "size": len(data),
        "bytes": len(packet),
        "compressed": compress,
    }


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).encode()


def section(raw, slot, at):
    """Decode the original Touge ProceduralMesh vertex masks and corner order."""
    _require(raw[at : at + 3] == b"\x80\x0b\x08", "Section boundary mismatch")
    count = struct.unpack_from("<I", raw, at + 3)[0]
    _require(0 < count <= 710000, "Invalid vertex count")
    starts = np.empty(count, dtype="i4")
    include = np.empty(count, bool)
    at += 7
    for i in range(count):
        if raw[at] == 0:
            _require(raw[at + 1] == 17, "Invalid multi-UV header")
            starts[i] = at + 2
            include[i] = True
            at += 145
        else:
            mask = raw[at + 2]
            _require(
                raw[at : at + 2] == b"\x80\x11" and mask in (16, 32, 224, 240),
                "Invalid UV mask",
            )
            starts[i] = at + 3
            include[i] = not mask & 16
            at += 146 - 16 * mask.bit_count()
    n = struct.unpack_from("<I", raw, at)[0]
    last = at + 54 + n * 4
    _require(
        n and n % 3 == 0 and last <= len(raw) and raw[last - 2 : last] == b"\x01\x01",
        "Truncated triangle data",
    )
    faces = np.frombuffer(raw, "<u4", n, offset=at + 4).reshape(-1, 3).copy()
    _require(faces.max() < count, "Invalid native index")
    data = np.frombuffer(raw, np.uint8)

    def vector(delta, length):
        return data[starts[:, None] + delta + np.arange(length * 8)].view("<f8")

    points = np.empty(count, VERTEX)
    points["xyz"] = event_ground._position(vector(0, 3)) - [0, 0, control.ORIGIN[2]]
    points["slot"] = slot
    points["uv"] = 0
    points["uv"][include] = vector(79, 2)[include]
    points["bgra"] = data[starts[:, None] + 75 + np.arange(4)]
    u, v, w = vector(24, 3).T
    angle = math.radians(event_ground.toll_kerb.PLACEMENT["theta_deg"])
    s, c = math.sin(angle), math.cos(angle)
    normal = np.column_stack([c * u - s * v, -s * u - c * v, w])
    _require(
        np.isfinite(normal).all()
        and np.isfinite(points["xyz"]).all()
        and np.isfinite(points["uv"]).all(),
        "Invalid visual values",
    )
    points["normal"] = np.rint(np.clip(normal, -1, 1) * 127).astype("i1")
    return points, faces, last


def split(points, faces, span=CELL):
    """Assign whole triangles once. Duplicate only records crossing a cell boundary."""
    middle = points["xyz"][faces, :2].mean(axis=1)
    xy = np.floor(middle / span).astype("i4")
    code = xy[:, 0] * 100000 + xy[:, 1]
    order = code.argsort(kind="stable")
    for batch in np.split(order, np.flatnonzero(np.diff(code[order])) + 1):
        key = tuple(map(int, xy[batch[0]]))
        used, local = np.unique(faces[batch].ravel(), return_inverse=True)
        _require(
            np.array_equal(used[local], faces[batch].ravel()), "Cell topology changed"
        )
        yield key, points[used], local.astype("<u4")


def world():
    receipt = json.loads(checked(RELEASE, RECEIPT))
    ticket = json.loads(checked(DETAILED / "ticket.json", TICKET))
    path = DETAILED / "visuals.bin"
    _require(
        receipt["mesh_sha256"] == ticket["mesh"]["sha256"] == MESH == sha(path),
        "Wrong control mesh",
    )
    files = defaultdict(list)
    work = PRIVATE / "chunks"
    work.mkdir(exist_ok=True)
    start = 21
    total = 0
    raw = np.memmap(path, dtype="u1", mode="r")
    with memoryview(raw) as data:
        for slot in range(39):
            pts, faces, start = section(data, slot, start)
            total += len(faces)
            # The two one-triangle sentinel sections carry no visible surface.
            if slot in (0, 4):
                _require(len(faces) == 1, "Changed placeholders")
                continue
            # Landscape and water are resident with large cull boxes.
            distant = slot in (15, 21, 38)
            for (i, j), vertices, indices in split(
                pts, faces, 1536 if distant else CELL
            ):
                key = "sky" if distant else f"{i}_{j}"
                info = files[key]
                lower, upper = (
                    func(vertices["xyz"], axis=0).tolist() for func in (np.min, np.max)
                )
                with (work / (key + ".bin")).open("ab" if info else "wb") as f:
                    f.write(vertices.tobytes())
                    f.write(indices.tobytes())
                info.append([slot, len(vertices), len(indices), *lower, *upper])
        _require(
            start == len(raw) - 234 and total == 2985779, "Incomplete control geometry"
        )
    cells = []
    for key, info in sorted(files.items()):
        packet = publish((work / (key + ".bin")).read_bytes(), compress=True)
        bounds = np.array([row[3:] for row in info])
        cells.append(
            {
                **packet,
                "id": key,
                "parts": info,
                "box": bounds[:, :3].min(0).tolist() + bounds[:, 3:].max(0).tolist(),
            }
        )
    _require(
        sum(row[2] for cell in cells for row in cell["parts"]) == 3 * (total - 2),
        "Lost preview faces",
    )
    return cells


def model_id(name):
    _require(name in TEMPLATES, "Unregistered plant template " + str(name)[:64])
    return TEMPLATES.index(name)


def encode_patch(item):
    """Stage IR E,U,S pivot to ENU pivot. Model axes, q and scale use UE ESU."""
    _require(len(item) == 16, "Invalid placement length")
    uid, model, x, h, south, a, c, b, w, sx, sz, sy, radius, height, layer, role = item
    _require(
        isinstance(uid, str)
        and uid
        and layer in LAYERS
        and (model not in HEDGES or layer == "shrub")
        and (model not in MATS or layer != "tree")
        and isinstance(role, str)
        and role,
        "Invalid plant label",
    )
    _require(
        all(type(i) in (int, float) and math.isfinite(i) for i in item[2:14])
        and abs(math.hypot(a, b, c, w) - 1) < 0.0001
        and min(sx, sy, sz, radius, height) > 0
        and max(sx, sy, sz, radius, height) < 100,
        "Invalid transform",
    )
    q = tuple(round(k * 32767) for k in (-a, -b, -c, w))
    seed = zlib.crc32(uid.encode())
    return INSTANCE.pack(
        x,
        -south,
        h - control.ORIGIN[2],
        *q,
        sx,
        sy,
        sz,
        radius,
        height,
        model_id(model),
        LAYERS.index(layer),
        seed,
    )


def control_rows():
    doc = json.loads(checked(WORK / "sward-toll/field.json", baseline.FIRST_FIELD))
    for row in doc["instances"]:
        tr = row["transform"]
        _require(
            tr["matrix"] is None and row["template"] in native.MESH,
            "Wrong grass source",
        )
        sx, sz, sy = tr["scale"]
        yield [
            row["id"],
            row["template"],
            *tr["position"],
            *tr["rotation"],
            *tr["scale"],
            1.8 * max(sx, sy),
            1.6 * sz,
            "grass",
            "installed",
        ]
    # Match actual component types to the registered review envelope, not a random species.
    scene = json.loads(checked(control.WEB / "history/b43/index.json", PREVIEW))
    source = json.loads(checked(baseline.REFERENCE, MOUNTED))
    families = [np.asarray(scene[key]) for key in ("cover", "trees")]
    trees = [cKDTree(r[:, :2]) for r in families]
    seen = set()
    for k, row in enumerate(source[:16]):
        name = row["name"].split("_SM_")[1].lower()
        _require(name == REFERENCES[k], "Original foliage changed")
        group = int(k >= 3)
        xyz = event_ground._position(
            np.array([[m["Translation"][ax] for ax in "XYZ"] for m in row["matrices"]])
        )
        d, indices = trees[group].query(xyz[:, :2])
        _require(
            d.max() < 0.001
            and np.abs(
                families[group][indices, 2] - xyz[:, 2] + control.ORIGIN[2]
            ).max()
            < 0.001,
            "Shifted envelope",
        )
        for p, ix in zip(xyz, indices, strict=True):
            _require((group, ix) not in seen, "Duplicate envelope")
            seen.add((group, ix))
            a, b = map(float, families[group][ix, 3:5])
            radius, height = (b, a) if group else (a, b)
            yield [
                f"original_{group}_{ix}",
                "acrmg_decor_" + name,
                float(p[0]),
                float(p[2]),
                float(-p[1]),
                0,
                0,
                0,
                1,
                1,
                1,
                1,
                radius,
                height,
                "tree" if group else "shrub" if k == 2 else "grass",
                "installed",
            ]
    _require(len(seen) == 4850, "Missing reference roots")


def candidates(paths):
    for path in paths:
        with path.open(encoding="utf-8") as file:
            for i, line in enumerate(file, 1):
                try:
                    row = json.loads(line)
                    _require(
                        isinstance(row, list) and len(row) == 16, "Expected 16 columns"
                    )
                except ValueError as e:
                    raise ValueError(f"Bad plant line {i} in {path.name}") from e
                yield row


def histogram(tiles, path):
    """Fifty-metre timed fields, left then right. Keep only roots within 35 m."""
    axis = cKDTree(path[:, 1:3])
    tangent = np.gradient(path[:, 1:3], axis=0)
    values = np.zeros((272, 2, 3), dtype=np.int64)
    for raw in tiles.values():
        count = len(raw) // INSTANCE.size
        points = np.ndarray((count, 2), "<f4", raw, strides=(INSTANCE.size, 4))
        layer = (
            np.ndarray((count,), "<u1", raw, offset=31, strides=(INSTANCE.size,)) & 3
        )
        distance, idx = axis.query(points)
        x, y = (points - path[idx, 1:3]).T
        along = path[idx, 4]
        keep = (along >= 0) & (along <= 13596.883177445034) & (distance <= 35)
        side = (x * tangent[idx, 1] - y * tangent[idx, 0] > 0).astype(int)
        np.add.at(values, ((along[keep] // 50).astype(int), side[keep], layer[keep]), 1)
    return values.tolist()


def fields(rows, culls=(), ids=None):
    tiles = defaultdict(bytearray)
    counts, roles, models = Counter(), Counter(), Counter()
    if ids is None:
        ids = set()
    start = len(ids)
    for row in rows:
        item, index = row if culls else (row, 0)
        data = encode_patch(item)
        _require(item[0] not in ids, "Repeated plant ID")
        ids.add(item[0])
        x, y, _z = struct.unpack_from("<3f", data)
        layer, role = item[-2:]
        distant = layer == "tree"
        tile = tiles[(math.floor(x / CELL), math.floor(y / CELL), distant)]
        tile.extend(data)
        if culls:
            tile[-5] |= index << 2
        counts[layer] += 1
        roles[role] += 1
        models[item[1]] += 1
    packets = []
    for (i, j, trees), data in sorted(tiles.items()):
        extra = {}
        if culls:
            extra["reach"] = max(culls[k >> 2][1] for k in set(data[31::36]))
        packets.append(
            {
                **publish(data, compress=True),
                **extra,
                "xy": [i, j],
                "trees": trees,
                "n": len(data) // INSTANCE.size,
            }
        )
    art = json.loads(checked(control.WEB / "art-pass/index.json", detail_roadside.BASE))
    path = np.frombuffer(
        checked(
            control.WEB / "art-pass" / art["id"] / "drive.bin", art["drive"]["sha256"]
        ),
        "<f8",
    ).reshape(-1, 6)
    return {
        "density": histogram(tiles, path),
        "ranges": culls,
        "cells": packets,
        "counts": dict(counts),
        "models": dict(models),
        "roles": dict(roles),
        "total": len(ids) - start,
    }


def textures():
    _, meta, _, visual, _ = control._control(control.RELEASE)
    folder = Path(meta["stage"]) / "render"
    digest = hashlib.sha256()
    for entry in sorted(folder.glob("touge*.dds")):
        if entry.name != "touge_vista.dds":
            digest.update(entry.name.encode() + entry.read_bytes())
    _require(
        digest.hexdigest()
        == "e05f7dee494cac3019fd60a963e2e25f95b41c1611226b678f70039278dba2ad",
        "Changed roadside artwork",
    )
    tex = {}
    for i, slot in enumerate(visual["sections"]):
        if i in (0, 1, 2, 3, 4, 5, 11, 12, 13, 14, 37):
            continue
        if i == 38:
            data = checked(detail_vista.ROOT / "final/touge_vista.dds", VISTA)
        elif i == 21:
            data = checked(
                folder.parents[2] / "render/touge_lake_finish.dds",
                "ca39d52713283e3097a805ceaad1794d1ad61ac738f37f6121f1ebd06191894b",
            )
        else:
            name = {
                6: "touge_white",
                7: "touge_apron",
                8: "touge_gutter",
                9: "touge_flank",
                10: "touge_vermilion",
                15: "touge_grove",
                36: "touge_island_kerb",
            }.get(i)
            if not name:
                _require(
                    slot.startswith("objects:strip:render/touge_"),
                    "Unrecognized artwork",
                )
                name = Path(slot.split("/")[-1]).stem
            data = (folder / (name + ".dds")).read_bytes()
        tex[str(i)] = publish(data, "dds")
    art = json.loads(checked(control.WEB / "art-pass/index.json", detail_roadside.BASE))
    home = control.WEB / "art-pass" / art["id"]
    for key in ("forest", "soil", "straw", "rock"):
        tex[key] = publish(
            checked(home / (key + ".dds"), art["tiles"][key]["hash"]), "dds"
        )
    kit = json.loads(checked(native.ASSETS / "hashes.json", native.KIT_SHA))

    def read(name):
        return checked(native.ASSETS / name, kit[name])

    for name in ("color", "normal", "spec"):
        tex[name] = publish(read(name + ".dds"), "dds")
    models = [
        [json.loads(read(f"{shape}/grass-{i}.json")) for i in range(3)]
        for shape in native.VARIANTS
    ]
    return {
        "textures": tex,
        "lod": publish(encode(models), compress=True),
        "drive": publish(
            checked(home / "drive.bin", art["drive"]["sha256"]), compress=True
        ),
        "windows": art["windows"],
    }


def read_kit(directory, digest, shapes):
    """Read all three exact LODs per template. No fallback to the main grass map."""
    hashes = json.loads(checked(directory / "hashes.json", digest))

    def read(file):
        return checked(directory / file, hashes[file])

    kit = []
    for shape in shapes:
        lods = []
        for i in range(3):
            model = json.loads(read(f"{shape}/grass-{i}.json"))
            pos, uv, ids = (np.asarray(model[k]) for k in ("pos", "uv", "indices"))
            _require(
                pos.ndim == 2
                and pos.shape[1] == 3
                and 3 <= len(pos) < 65536
                and uv.shape == (len(pos), 2)
                and np.isfinite(pos).all()
                and np.isfinite(uv).all()
                and ids.ndim == 1
                and len(ids)
                and len(ids) % 3 == 0
                and ids.dtype.kind in "iu"
                and ids.min() >= 0
                and ids.max() < len(pos),
                "Malformed plant LOD",
            )
            lods.append(model)
        kit.append(lods)
    return {
        "sha256": digest,
        "lod": publish(encode(kit), compress=True),
        "maps": {
            name: publish(read(name + ".dds"), "dds")
            for name in ("color", "normal", "spec")
        },
    }


def hedges():
    return read_kit(WORK / "growth/hedge-kit", HEDGE_SHA, ("Bamboo", "Coppice"))


def mats():
    return read_kit(WORK / "growth/mat-kit", MAT_SHA, ("Skirt", "Leaf", "Straw"))


def forest_pixels(rgb, scl, east):
    """Conservative dark-green Sentinel support. No new vegetation classifications."""
    from scipy import ndimage as nd

    _require(
        rgb.shape == (*scl.shape, 3) and east.shape == scl.shape and scl.ndim == 2,
        "Wrong source window",
    )

    def ramp(low, high, value):
        t = np.clip((value - low) / (high - low), 0, 1)
        return t * t * (3 - 2 * t)

    r, g, b = np.moveaxis(rgb.astype("f4"), -1, 0)
    y = 0.21 * r + 0.72 * g + 0.07 * b
    ok = (scl == 4) & (y < 94) & (g - r >= 10) & (g - b >= 9)
    stop = nd.distance_transform_edt(ok)
    dark = 1 - ramp(72, 94, y)
    green = ramp(10, 25, g - np.maximum(r, b))
    mask = dark * green * ramp(1, 3, stop) * ramp(55, 135, east)
    mask[:, [0, -1]] = 0
    mask[[0, -1], :] = 0
    # Use only dark-vegetation neighbours to compute broad contrast. Bright
    # shores, buildings and roads must not leak into the signal by blurring.
    weight = ok.astype("f4")

    def local(sigma):
        return nd.gaussian_filter(y * weight, sigma) / np.maximum(
            0.001, nd.gaussian_filter(weight, sigma)
        )

    broad = 0.65 * (local(1) - local(8)) + 0.35 * (local(2.5) - local(15))
    detail = np.clip(broad / 8.0, -1.0, 1.0)
    tone = np.where(mask > 0, 128 + 127 * detail, 128)
    return np.rint(np.dstack((255 * mask, tone))).astype(np.uint8)


def woods(*, manifests=SITE):
    """Opt-in experimental RG8 mask in east/north metres, 10 m grid."""
    import shapely as sh
    from pyproj import Transformer

    from integrations import art_vista
    from touge import satellite

    tile = "S2A_T54SUE_20230517T013459_L2A"
    source = Path("data/raw/sentinel") / (
        tile + "_32654_302000_3887600_329000_3914400.npz"
    )
    digest = "865ae72e63acf2cf539f81a348d9d606913bd073b9a48fa7b72f752c6b8bf0c7"
    with np.load(source) as arrays:
        rgb = arrays["rgb"]
        scl = arrays["scl"]
    _require(satellite._digest(rgb, scl) == digest, "Changed Sentinel pass")
    _, _, lake, _, _ = art_vista.register()
    x0, y0, step = 1600, -8000, 10
    width, height = 672, 608
    y, x = np.mgrid[:height, :width]
    e = x0 + (x + 0.5) * step + control.ORIGIN[0]
    n = y0 + (y + 0.5) * step + control.ORIGIN[1]
    # No intervention west of the easternmost lake crossing on each row.
    sh.prepare(lake)
    water = sh.contains_xy(lake, e, n)
    east = e - np.where(water, e, -np.inf).max(axis=1)[:, None]
    east[~water.any(axis=1), :] = 0
    utm = Transformer.from_crs(6676, 32654, always_xy=True)
    ux, uy = utm.transform(e, n, errcheck=True)
    i = ((3914400 - uy) // 10).astype(int)
    j = ((ux - 302000) // 10).astype(int)
    _require(
        0 <= i.min()
        and i.max() < rgb.shape[0]
        and 0 <= j.min()
        and j.max() < rgb.shape[1],
        "Outside Sentinel crop",
    )
    classes = scl[i // 2, j // 2]
    result = forest_pixels(rgb[i, j], classes, east)
    mask = result[:, :, 0] > 0
    _require(
        mask.any() and np.all(classes[mask] == 4) and np.all(east[mask] > 55),
        "Unsafe east-bank mask",
    )
    doc = {
        "frame": control.FRAME,
        "mesh": MESH,
        "origin": [x0, y0],
        "cell": step,
        "size": [width, height],
        "sentinel": digest,
        "shore": art_vista.SHORE,
        "cells": int(mask.sum()),
        "source": tile,
        "credit": "Contains modified Copernicus Sentinel data 2023. Lake © OpenStreetMap contributors.",
        "packet": publish(result.tobytes(), compress=True),
    }
    file = PRIVATE / "woods.json"
    file.write_bytes(encode(doc))
    file.replace(manifests / file.name)
    return doc


def decision_points(xy, terrain_z, timed, left, state, limits):
    """Pack exact site locations separately from the evolving proposals."""
    n = len(state)
    _require(
        xy.shape == (n, 2)
        and all(v.shape == (n,) for v in (terrain_z, timed, left, state, limits))
        and np.isfinite(xy).all()
        and np.isfinite(terrain_z).all()
        and np.isfinite(timed).all()
        and n
        and 0 <= state.min()
        and state.max() < len(REASONS),
        "Misaligned screening evidence",
    )
    records = np.zeros(
        n, [("xyz", "<3f4"), ("why", "u1"), ("limit", "u1"), ("band", "<u2")]
    )
    records["xyz"][:, :2] = xy
    records["xyz"][:, 2] = terrain_z
    records["why"] = state
    names, values = np.unique(limits, return_inverse=True)
    _require(len(names) < 256, "Unknown constraint catalogue")
    records["limit"] = values
    records["band"] = 65535
    on_stage = (timed >= 0) & (timed <= 13596.883177445034)
    records["band"][on_stage] = np.floor(timed[on_stage] / 50).astype("<u2")
    counts = np.zeros((272, 2, len(REASONS)), dtype=int)
    np.add.at(
        counts,
        (records["band"][on_stage], (~left[on_stage]).astype(int), state[on_stage]),
        1,
    )
    _require(int(counts.sum()) == int(on_stage.sum()), "Missing decision")
    return records, names.tolist(), counts.tolist()


def diagnostic(*, manifests=SITE):
    """Read the registered first pass. Never substitute a successor field."""
    home = WORK / "growth"
    for name, digest in (
        ("sites", FIRST_SITES),
        ("field", FIRST_PLAN),
        ("limits", FIRST_LIMITS),
    ):
        _require(sha(home / (name + ".npz")) == digest, "Changed first-pass " + name)
    with (
        np.load(home / "sites.npz") as data,
        np.load(home / "field.npz") as plan,
        np.load(home / "limits.npz") as limits,
    ):
        state = plan["state"]
        _require(
            str(limits["sites"]) == FIRST_SITES
            and len(state) == 875677
            and (state == 0).sum() == 406306,
            "Wrong screening register",
        )
        reasons = np.where(state == REASONS.index("hard"), limits["hard_reason"], "")
        soft = state == REASONS.index("soft")
        reasons[soft] = limits["soft_reason"][soft]
        points, names, counts = decision_points(
            data["xy"],
            data["terrain"][:, 0],
            data["timed"],
            data["left"],
            state,
            reasons,
        )
    coords = np.floor(points["xyz"][:, :2] / CELL).astype(np.int32)
    code = coords[:, 0] * 100000 + coords[:, 1]
    order = np.argsort(code, kind="stable")
    cells = []
    for ids in np.split(order, np.flatnonzero(np.diff(code[order])) + 1):
        cells.append(
            {
                **publish(points[ids].tobytes(), compress=True),
                "n": len(ids),
                "xy": coords[ids[0]].tolist(),
            }
        )
    doc = {
        "release": "4.201",
        "mesh": MESH,
        "frame": control.FRAME,
        "sites": FIRST_SITES,
        "field": FIRST_PLAN,
        "limits": FIRST_LIMITS,
        "reasons": REASONS,
        "constraints": names,
        "density": counts,
        "cells": cells,
    }
    file = PRIVATE / "decisions.json"
    file.write_bytes(encode(doc))
    file.replace(manifests / file.name)
    return {"sites": len(points), "cells": len(cells)}


def ticket_layers(file):
    from integrations import foliage_native

    raw = json.loads(file.read_bytes())
    _require(raw.get("hedge_kit_sha256", HEDGE_SHA) == HEDGE_SHA, "Changed ticket kit")
    if "mat_kit_sha256" in raw:
        from integrations import foliage_native_mat

        _require(raw["mat_kit_sha256"] == MAT_SHA, "Changed mat kit")
        layers = foliage_native_mat.layers(raw["layers"])
    else:
        layers = foliage_native._layers(raw["layers"], MODELS + HEDGES)
    culls = []
    for layer in layers:
        indices = {}
        for name, distances in layer["cull_cm"].items():
            pair = [x / 100 for x in distances]
            if pair not in culls:
                culls.append(pair)
            indices[name] = culls.index(pair)
        layer["indices"] = indices
    _require(len(culls) <= 64, "Too many distinct fade ranges")

    def placements():
        for layer in layers:
            for item in candidates([Path(layer["path"])]):
                _require(item[1] in layer["indices"], "Unbound model")
                yield item, layer["indices"][item[1]]

    return tuple(Path(row["path"]) for row in layers), placements(), culls


def proposal(paths, ticket, ids, *, habitat=False):
    """Read a frozen selection, sharing only the ID registry across selections."""
    digest = None
    if ticket:
        _require(not paths, "Choose a ticket or JSONL paths")
        digest = sha(ticket)
        paths, rows, culls = ticket_layers(ticket)
    elif habitat:
        culls = [[140, 205], [70, 105]]
        rows = ((item, int(item[1] in MATS)) for item in candidates(paths))
    else:
        rows, culls = candidates(paths), ()
    sources = [{"name": p.name, "sha256": sha(p)} for p in paths]
    layer = fields(rows, culls, ids)
    if habitat:
        _require(
            set(layer["models"]) <= set(HEDGES + MATS), "Unexpected study template"
        )
    _require(
        layer["total"] > 0
        and (not ticket or sha(ticket) == digest)
        and all(sha(p) == m["sha256"] for p, m in zip(paths, sources, strict=True)),
        "Changed or empty proposal",
    )
    return layer, sources, digest


def generate(
    reset=False,
    candidate=(),
    ticket=None,
    habitat=(),
    habitat_ticket=None,
    *,
    manifests=SITE,
):
    _require(
        (candidate or ticket) or not (habitat or habitat_ticket),
        "The habitat study needs a strict proposal",
    )
    PRIVATE.mkdir(parents=True, exist_ok=True)
    SITE.mkdir(parents=True, exist_ok=True)
    file = PRIVATE / "base.json"
    if not reset and file.exists():
        meta = json.loads(file.read_bytes())
        _require(
            meta["version"] == VERSION
            and meta["mesh"] == MESH
            and meta["models"] == list(MODELS),
            "Stale baseline",
        )
    else:
        meta = {
            "version": VERSION,
            "release": "4.201",
            "frame": control.FRAME,
            "origin": control.ORIGIN,
            "mesh": MESH,
            "models": MODELS,
            "stride": INSTANCE.size,
            "cell": CELL,
            "length": 13596.883177445034,
            "vertices": VERTEX.itemsize,
            **textures(),
        }
        meta["parent"] = fields(control_rows())
        # Preserve the original control manifest on a clean rebuild. Only
        # additive cohorts carry model inventories and ticket cull tables.
        meta["parent"].pop("models")
        meta["parent"].pop("ranges")
        _require(meta["parent"]["total"] == 26632, "Missing control vegetation")
        meta["terrain"] = world()
        file.write_bytes(encode(meta))
    if candidate or ticket:
        ids = set()
        layer, sources, digest = proposal(candidate, ticket, ids)
        if digest:
            meta["ticket"] = digest
        meta["sources"] = sources
        meta["proposal"] = layer
        selected = set(layer["models"])
        if habitat or habitat_ticket:
            extra, inputs, stamp = proposal(habitat, habitat_ticket, ids, habitat=True)
            meta["habitat"] = {
                **extra,
                "sources": inputs,
                "ticket": stamp,
                "default": False,
                "type": "summit-review",
            }
            selected.update(extra["models"])
        if selected.intersection(HEDGES):
            meta["hedges"] = hedges()
            meta["models"] = MODELS + HEDGES
        if selected.intersection(MATS):
            meta["mats"] = mats()
            meta["models"] = TEMPLATES
    meta["id"] = hashlib.sha256(encode(meta)).hexdigest()[:16]
    index = PRIVATE / "index.json"
    index.write_bytes(encode(meta))
    index.replace(manifests / "index.json")
    return {k: meta[k]["total"] for k in ("parent", "proposal", "habitat") if k in meta}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--candidate", nargs="+", type=Path, default=[])
    sources.add_argument("--ticket", type=Path, help="Registered native layer ticket")
    extra = parser.add_mutually_exclusive_group()
    extra.add_argument("--habitat", nargs="+", type=Path, default=[])
    extra.add_argument("--habitat-ticket", type=Path)
    parser.add_argument(
        "--woods", action="store_true", help="Generate the optional Ashi woodland study"
    )
    parser.add_argument(
        "--decisions",
        action="store_true",
        help="Generate the optional first-pass diagnostic",
    )
    parser.add_argument(
        "--reset", action="store_true", help="Rebuild the pinned Detailed control"
    )
    args = parser.parse_args()
    if (
        args.reset
        or args.candidate
        or args.ticket
        or args.habitat
        or args.habitat_ticket
        or not (args.decisions or args.woods)
    ):
        print(
            generate(
                args.reset,
                args.candidate,
                args.ticket,
                args.habitat,
                args.habitat_ticket,
            )
        )
    if args.decisions:
        PRIVATE.mkdir(parents=True, exist_ok=True)
        SITE.mkdir(parents=True, exist_ok=True)
        print(diagnostic())
    if args.woods:
        PRIVATE.mkdir(parents=True, exist_ok=True)
        SITE.mkdir(parents=True, exist_ok=True)
        print(woods())
