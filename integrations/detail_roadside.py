"""Opt-in local 4.196 roadside material bake. No geometry or package writes.

NativeGround.Blend.Colour serializes BGRA, R=255. GroundMic lays Uncut
Grass, Trampled Soil and Stones on Soil over Tall Grass using G, B, A.
These are conditional layer opacities, not RGB. GroundMic samples by world
position. Browser tiles, second projections and view fog have no direct slot.
"""

import hashlib
import json
import math
import mmap
import struct
from pathlib import Path

import numpy as np

from integrations import art_bank, art_control, art_review
from touge.acr import _require
from touge.project import sha

ROOT = Path(".work/skyline/detail-roadside")
PARENT = Path(
    ".work/skyline/event-native/rally/dist/zz_touge_s_tougeskylinepilot_P.ucas"
)
START = 168670039
SIZE = 337915118
MESH = "461bc7a0866b921010fe23a4e088e31b407975083d35134f9d19cd7ad485d75b"
SITE = art_control.WEB
BASE = "73eaa5f72107af37b117eaa989319637ce53e2bc5e4587eebd45debd16406c6d"
BANK = "484f2d4545a84684e97427b1607147a1f34b75a6bc6858360c86a58c8f6daf0d"
TOE = "98dddf837207f9447c5195ac10f1adb9142deda4ab85c46b8c5b1c6a855b8a7e"
WINDOWS = {1: (340, 80663495), 5: (151514749, 155124530), 12: (226799808, 255240734)}
KEYS = {1: "mixed", 5: "rock", 12: "grass"}
SIZES = (703281, 32940, 182128)


def _digest(blob):
    return hashlib.sha256(blob).hexdigest()


def _sparse(tags, toe, sizes):
    n, r, g = sizes
    ids = tags >> 8
    val = tags & 255
    _require(
        np.all(ids[1:] > ids[:-1])
        and np.all(ids < n + r)
        and np.all((val != 0) & (val != 128)),
        "Invalid bank tags",
    )
    mask = np.zeros(n + r, "u1")
    mask[ids] = val
    ids = toe[:, 0]
    rows = toe[:, 1].copy().view("i1").reshape(-1, 4)
    _require(
        np.all(ids[1:] > ids[:-1])
        and np.all(ids < n + g)
        and np.all(rows[:, 2:] > 0)
        and np.all(abs(np.linalg.norm(rows[:, :3].astype(float), axis=1) - 127) <= 1),
        "Invalid bank normals",
    )
    target = np.zeros((n + g, 4), "i1")
    target[ids] = rows
    return mask[:n], target[:n], target[n:]


def _artists():
    model = art_review.pinned(SITE / "art-pass/index.json", BASE)
    bank = art_review.pinned(SITE / "art-bank/index.json", BANK)
    folder = SITE / "art-toe" / TOE[:16]
    toe = art_review.pinned(folder / "index.json", TOE)
    weights = SITE / "art-bank" / bank["id"] / "weights.bin"
    normals = folder / "bank.bin"
    _require(
        model["registration"] == bank["registration"] == MESH
        and model["id"] == bank["ground"] == toe["ground"]
        and bank["slots"] == list(SIZES[:2])
        and toe["slots"] == [SIZES[0], SIZES[2]]
        and sha(weights) == bank["sparse"]
        and sha(normals) == toe["sha256"],
        "Changed art buffers",
    )
    masks = _sparse(
        np.fromfile(weights, "<u4"), np.fromfile(normals, "<u4").reshape(-1, 2), SIZES
    )
    return model, masks


def _smooth(a):
    a = np.clip(a, 0.0, 1.0)
    return a * a * (3 - 2 * a)


def _shares(bgra):
    b, g, _, a = bgra.astype(float).T / 255.0
    under = (1 - b) * (1 - a)
    return np.column_stack(((1 - g) * under, g * under, b * (1 - a), a))


def _paint(bgra, field, tag, proxy):
    """Approximate display materials as shares of the four registered native looks.

    Mix in contribution space to avoid exposing formerly invisible layers.
    Herb cover favours uncut grass, canopy favours loam. Dry mat favours
    the pale stock grass and warmer soil. A full rim uses the same stone
    asset as native rock. The outer fade uses a muted soil/mineral blend.
    """
    live, shade, straw, rim = field.astype(float).T / 255.0
    base = _shares(bgra)

    def layer(share, target):
        base[:] += share[:, None] * (np.asarray(target) - base)

    layer(0.81 * live, (0.10, 0.76, 0.11, 0.03))
    layer(0.75 * shade, (0.05, 0.20, 0.53, 0.22))
    layer(_smooth((straw - 0.19) / 0.62), (0.57, 0.02, 0.39, 0.02))
    layer(0.89 * np.maximum(tag.astype(float) - 128, 0) / 127, (0.07, 0.63, 0.20, 0.10))
    layer(0.79 * _smooth(np.where(tag < 128, tag / 127, 0)), (0.11, 0.14, 0.35, 0.40))
    layer(0.91 * proxy[:, 3] / 127.0, (0.06, 0.12, 0.49, 0.33))
    layer(_smooth(rim / 0.87), (0, 0, 0, 1))
    _require(
        np.isfinite(base).all()
        and np.allclose(base.sum(1), 1)
        and base.min() >= -1e-8
        and base.max() < 1.000001,
        "Invalid texture shares",
    )
    # A covers B which covers G. Hidden channels are matched at coincident
    # copies by setting a fully hidden lower layer to zero.
    out = bgra.copy()
    a = base[:, 3]
    b = base[:, 2] / np.maximum(1 - a, 1e-10)
    g = base[:, 1] / np.maximum(base[:, 0] + base[:, 1], 1e-10)
    out[:, [0, 1, 3]] = np.rint(np.clip(np.column_stack((b, g, a)), 0, 1) * 255).astype(
        "u1"
    )
    return out


def _normal(x):
    norm = np.linalg.norm(x, axis=1, keepdims=True)
    _require(np.isfinite(norm).all() and np.all(norm > 0.1), "Invalid shading vector")
    return x / norm


def _shade(n, t, proxy, theta):
    """Blend the artist's ENU normal in UE space and preserve tangent handedness."""
    c, s = math.cos(theta), math.sin(theta)
    target = _normal(proxy[:, :3].astype(float)) @ np.array(
        [[c, -s, 0], [-s, -c, 0], [0.0, 0.0, 1.0]]
    )
    weight = 0.79 * proxy[:, 3:4].astype(float) / 127.0
    n0, t0 = _normal(n), _normal(t)
    _require(
        (target * n0).sum(1).min() > 0.75 and np.all((weight > 0) & (weight <= 0.79)),
        "Unregistered normal angle",
    )
    normal = _normal(n0 * (1 - weight) + target * weight).astype("f4").astype(float)
    tangent = (
        _normal(t0 - (t0 * normal).sum(1)[:, None] * normal).astype("f4").astype(float)
    )
    angle = np.degrees(np.arccos((normal * n0).sum(1).clip(-1, 1)))
    dot = abs((normal * tangent).sum(1))
    err = max(abs(np.linalg.norm(vec, axis=1) - 1).max() for vec in (normal, tangent))
    _require(
        np.all(normal[:, 2] > 0.3)
        and angle.max() < 30
        and dot.max() < 1e-6
        and err < 1e-6
        and np.all((tangent * t0).sum(1) > 0.9),
        "Invalid tangent frame",
    )
    return (
        normal,
        tangent,
        {
            "rows": len(n),
            "max_angle_deg": float(angle.max()),
            "max_abs_dot": float(dot.max()),
            "max_length_error": float(err),
        },
    )


def _addresses(section, count, nfaces, slot):
    _require(
        section[:3] == b"\x80\x0b\x08"
        and struct.unpack_from("<I", section, 3) == (count,),
        "Changed section",
    )
    if slot == 12:
        starts = np.empty(count, np.int64)
        pos = 7
        for i in range(count):
            if section[pos] == 0:
                starts[i] = pos + 2
                pos += 145
            else:
                _require(
                    section[pos : pos + 3] in (b"\x80\x11\x10", b"\x80\x11\x20"),
                    "Bad verge vertex",
                )
                starts[i] = pos + 3
                pos += 130
    else:
        starts = 10 + 98 * np.arange(count)
        pos = 7 + 98 * count
    _require(
        pos + 54 + 12 * nfaces == len(section)
        and struct.unpack_from("<I", section, pos) == (3 * nfaces,),
        "Changed terrain layout",
    )
    return starts, np.frombuffer(section, "<u4", 3 * nfaces, pos + 4).reshape(-1, 3)


def _keys(xyz):
    return np.ascontiguousarray(xyz).view("V12").ravel()


def _modify(section, slot, points, proxy, tags, lock_col, lock_n, pl):
    n = len(points)
    face_count = {1: 978463, 12: 169360}[slot]
    starts, faces = _addresses(section, n, face_count, slot)
    data = bytearray(section)
    raw = np.frombuffer(data, "u1")
    xyz = raw[starts[:, None] + np.arange(24)].view("<f8")
    local = art_control.local(xyz, pl)
    _require(np.array_equal(local.astype("<f4"), points["xyz"]), "Changed vertex order")
    proxy = proxy.copy()
    proxy[lock_n] = 0
    normal_ids = np.flatnonzero(proxy[:, 3])
    anchor = starts[normal_ids]
    _require(
        np.all(raw[anchor + 48] == 128)
        and np.all(raw[anchor + 49] == 5)
        and np.all(raw[anchor + 50] == 2),
        "Unexpected tangent layout",
    )
    ni = anchor[:, None] + 24 + np.arange(24)
    ti = anchor[:, None] + 51 + np.arange(24)
    normal, tangent, stats = _shade(
        raw[ni].view("<f8"),
        raw[ti].view("<f8"),
        proxy[normal_ids],
        math.radians(pl["theta_deg"]),
    )
    raw[ni] = normal.astype("<f8").view("u1")
    raw[ti] = tangent.astype("<f8").view("u1")
    mask = np.zeros((n, 4), "u1")
    mask[normal_ids, 0] = 1
    report = {"normals": stats, "vertices": n, "faces": face_count}
    if slot == 1:
        _require(
            np.all(raw[starts + 77] == 255) and np.all(raw[starts + 50] == 2),
            "Unexpected colour layout",
        )
        eligible = (points["mix"].any(1) | (tags > 0) | (proxy[:, 3] > 0)) & ~lock_col
        selected = np.flatnonzero(eligible)
        addresses = starts[selected, None] + 75 + np.arange(4)
        old = raw[addresses]
        new = _paint(old, points["mix"][selected], tags[selected], proxy[selected])
        # Existing UV splits can have different inactive underlayers. Require
        # the new values to agree exactly at every duplicate position.
        _, first, inv = np.unique(
            _keys(points["xyz"][selected]), return_index=True, return_inverse=True
        )
        new = new[first[inv.ravel()]]
        _require(np.array_equal(new[:, 2], old[:, 2]), "Overwrote fixed red")
        raw[addresses] = new
        edited = (new != old).any(1)
        mask[selected[edited], 0] = 1
        report.update(
            colours=int(edited.sum()),
            layers=np.count_nonzero(points["mix"][selected], axis=0).tolist(),
            bamboo=int((tags[selected] > 128).sum()),
            outer=int(((tags[selected] > 0) & (tags[selected] < 128)).sum()),
            preserved_contacts=int(lock_col.sum()),
            mean_before=_shares(old).mean(0).tolist(),
            mean_after=_shares(new).mean(0).tolist(),
        )
    # Restore only the exact permitted byte ranges in a verification copy.
    # Equality covers faces, UVs, bounds, positions, headers and tangent flip.
    result = bytes(data)
    orig = np.frombuffer(section, "u1")
    raw[ni], raw[ti] = orig[ni], orig[ti]
    if slot == 1:
        raw[addresses] = old
    _require(data == section, "Mutation outside accepted fields")
    report.update(sha256=_digest(result), bytes=len(result))
    return result, report, mask, (local, faces)


def bake(mesh, *, verge=False):
    """Return exactly slots 1, 5 and optionally 12, keyed by integer."""
    _require(len(mesh) == SIZE and _digest(mesh) == MESH, "Wrong rally visual export")
    model, (tags, mixed_norm, verge_norm) = _artists()
    _, _, pl, vis, _ = art_control._control(art_control.RELEASE)
    section = vis["native_ground"]["sections"][0]
    _require(
        [p.split("/")[-1] for p in [section["look"], *section["channels"]]]
        == [
            "T_TallGrass_00_BC",
            "T_Uncut_Grass_B",
            "T_TrampledSoil_BC",
            "T_Stones_On_Soil_B",
        ],
        "Changed native material binding",
    )
    folder = SITE / "art-pass" / model["id"]

    def preview(k):
        return art_bank.read(folder, model, k)[0]

    mixed = preview("mixed")
    grass = preview("grass")
    # The identical world-position stream includes UV-split rows. Freeze all
    # touched copies along any untreated material, including the verge lip.
    other = np.unique(
        np.concatenate(
            [
                _keys(preview(k)["xyz"])
                for k in (
                    "dirt",
                    "rock_verge",
                    "road",
                    "edge",
                    "gutter",
                    "flank",
                    "red",
                    "apron",
                    "paint",
                )
            ]
        )
    )
    fixed = np.concatenate([other, _keys(preview("rock")["xyz"])])

    def locked(pts):
        return np.isin(_keys(pts["xyz"]), fixed)

    lock = locked(mixed)
    # Rock is drawn as its own unblended asset. Bring mixed material up to it.
    lock_colour = np.isin(
        _keys(mixed["xyz"]), np.concatenate([other, _keys(grass["xyz"])])
    )
    _, _, _, _, _, holds = art_review.bind()
    a, b = WINDOWS[5]
    blocks = {5: bytes(mesh[a:b])}
    report = {
        "parent": MESH,
        "art": BASE,
        "bank": BANK,
        "toe": TOE,
        "sections": {
            "5": {"sha256": _digest(blocks[5]), "bytes": b - a, "unchanged": True}
        },
    }
    for slot, data, proxy, exclude in [
        (1, mixed, mixed_norm, lock if verge else lock | lock_colour),
        (12, grass, verge_norm, locked(grass)),
    ]:
        if slot == 12 and not verge:
            break
        a, b = WINDOWS[slot]
        buf, info, mask, geo = _modify(
            mesh[a:b], slot, data, proxy, tags, lock_colour, exclude, pl
        )
        name = KEYS[slot]
        info["protected"] = art_review.verify_masks(
            {name: geo}, {name: (mask, None)}, holds
        )[name]
        blocks[slot] = buf
        report["sections"][str(slot)] = info
    return blocks, report


def main():
    with (
        PARENT.open("rb") as file,
        mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data,
    ):
        blocks, report = bake(data[START : START + SIZE], verge=True)
    ROOT.mkdir(exist_ok=True, parents=True)
    for key, value in blocks.items():
        (ROOT / f"{key}.bin").write_bytes(value)
    (ROOT / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report))


if __name__ == "__main__":
    main()
