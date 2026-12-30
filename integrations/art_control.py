"""Local, read-only terrain measurements from two approved Touge exports.

No source meshes or native buffers are written. load() returns only copied
local east, north, up coordinates in metres and triangle indices. The reader
is deliberately specific to the two registered receipts and layouts. It fails
closed on other cases. All analyses below this adapter use ordinary arrays.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
from pathlib import Path
from typing import NamedTuple

import numpy as np

from integrations import toll_grass
from scripts import scenery_trial
from touge.acr import _require
from touge.project import sha

CHECKS = Path(".work/acr/checks")
WEB = Path("site/generated/projects/skyline")
ORIGIN = (43072.8238889594, -82134.17447920142, 907.9273217012517)
FRAME = "a4d5ebe7fbf8424ccc68"
RELEASE = "4.196"
RECORDS = {
    RELEASE: (
        CHECKS / "ab98becbf6994db8ae8c4964e4ff42e7/scenery-approved.json",
        "463e8759b3ed5e8e6c699498d00a5ca8454138265d337a778c6179248f573d6f",
        98,
    ),
    "civil": (
        CHECKS / "897afa2d9b5f44bbb8fc33d3701e77ce/building-approved.json",
        "e2a5f0155401c217d423314abc7f5482d98c74046dd0a112dd34b8f916393796",
        0,
    ),
}


class Mesh(NamedTuple):
    xyz: np.ndarray
    faces: np.ndarray


def _json(file, digest):
    _require(sha(file) == digest, f"Wrong {file.name}")
    return json.loads(file.read_bytes())


def path():
    """Ride sample columns 1:4 local E,N,U m, 7 guide metres. Never use 0 as guide."""
    ride = _json(
        WEB / "ride/index.json",
        "2eb62db44ef388b447e1f178324dee1d30ce68ca8fbd99ea01dc7d64c6228f51",
    )
    _require(ride["frame"] == FRAME, "Wrong route frame")
    a = np.asarray(ride["path"], dtype=float)
    _require(a.shape == (17491, 8) and np.all(np.diff(a[:, 7]) > 0), "Wrong ride guide")
    return a


def _control(variant):
    file, ticket, shift = RECORDS[variant]
    meta = _json(file, ticket)
    src = Path(meta["stage"])
    st = _json(
        src / "stage.json",
        "15717756816a39d005d6e565bf742f14b2639dee04fcb3bbf053cfa8dffa268f",
    )
    src0 = st["coordinates"]["origin"]
    _require(
        st["id"] == "skyline"
        and src0["crs"] == "EPSG:6676"
        and (src0["easting"], src0["northing"], st["centreline"][0][1]) == ORIGIN,
        "Wrong survey placement",
    )
    preview = _json(
        WEB / "history/b43/index.json",
        "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58",
    )
    _require(
        preview["frame"] == FRAME and tuple(preview["origin"]) == ORIGIN, "Wrong origin"
    )
    folder = Path(meta["work"]) / "acr/additive"
    report = _json(folder / scenery_trial.gates.REPORT, meta["report_sha256"])
    vis = report["cell"]["visuals"]
    _require(
        report["stage"] == "skyline"
        and report["placement"]["ground_offset_m"] == 0
        and vis["triangles_total"] == meta["mesh"]["triangles"] == 2_985_779
        and vis["native_ground"]["sections"][0]["triangles"] == 978463 + 3042
        and vis["native_ground"]["sections"][1]["triangles"] == 31800
        and vis["sections"][37] == "ground:service_park",
        "Unexpected section controls",
    )
    return folder / "dist", meta, report["placement"], vis, shift


def local(ue_cm, placement, z_origin=ORIGIN[2]):
    """Undo placed UE XYZ centimetres. Height returned is relative to origin."""
    src = np.asarray(ue_cm)
    _require(
        src.ndim == 2
        and src.shape[1] == 3
        and np.isfinite(src).all()
        and placement["ground_offset_m"] == 0
        and np.isfinite(
            [z_origin]
            + [placement[k] for k in ("theta_deg", "tx", "tz", "dy", "cx", "cz")]
        ).all(),
        "Expected finite placed vertex triplets with unshifted ground",
    )
    theta = math.radians(placement["theta_deg"])
    c, s = math.cos(theta), math.sin(theta)
    x = np.asarray(src[:, 0], float) / 100 - placement["tx"]
    z = np.asarray(src[:, 1], float) / 100 - placement["tz"]
    y = np.asarray(src[:, 2], float) / 100 - placement["dy"]
    return np.column_stack(
        (
            c * x - s * z + placement["cx"],
            -s * x - c * z - placement["cz"],
            y - z_origin,
        )
    )


def _road(raw, start, count, nfaces):
    """Copy position triplets from generated road and edge UV streams.

    For this export each row uses four UV pairs or omits one zero pair.
    A reduced row occupies 130 bytes instead of 145. Header bits identify
    the omission. Even a single reduced row prevents use of a flat stride.
    """
    _require(
        start >= 0
        and count > 0
        and nfaces > 0
        and len(raw) >= start + 7 + 130 * count + 54 + 12 * nfaces
        and raw[start : start + 3] == b"\x80\x0b\x08"
        and struct.unpack_from("<I", raw, start + 3)[0] == count,
        "Wrong strip vertex count",
    )
    at = start + 7
    rows = np.empty((count, 3), float)
    # Validate bounded, contiguous blocks before copying coordinates. Restart
    # at an exceptional vertex when a zero UV was omitted.
    i = 0
    while i < count:
        _require(at + 130 <= len(raw), "Truncated road record")
        if raw[at] == 0x80:
            _require(
                raw[at : at + 3] in (b"\x80\x11\x10", b"\x80\x11\x20")
                and raw[at + 51 : at + 54] == b"\x80\x05\x02",
                "Unexpected reduced UV row",
            )
            rows[i] = struct.unpack_from("<3d", raw, at + 3)
            at += 130
            i += 1
            continue
        n = min(count - i, 65536, (len(raw) - at) // 145)
        _require(n > 0, "Truncated road stream")
        head = np.ndarray((n,), dtype="<u2", buffer=raw, offset=at, strides=(145,))
        tan = np.ndarray((n,), dtype="V3", buffer=raw, offset=at + 50, strides=(145,))
        bad = np.flatnonzero((head != 0x1100) | (tan != np.void(b"\x80\x05\x02")))
        if len(bad):
            n = int(bad[0])
        _require(n > 0, "Unexpected road UV row")
        rows[i : i + n] = np.ndarray(
            (n, 3), dtype="<f8", buffer=raw, offset=at + 2, strides=(145, 8)
        )
        at += 145 * n
        i += n
    end = at + 54 + nfaces * 12
    _require(
        end <= len(raw)
        and struct.unpack_from("<I", raw, at)[0] == 3 * nfaces
        and raw[end - 2 : end] == b"\x01\x01"
        and np.isfinite(rows).all(),
        "Unregistered road topology",
    )
    faces = np.frombuffer(raw, dtype="<u4", offset=at + 4, count=3 * nfaces).reshape(
        -1, 3
    )
    _require(faces.max() < count, "Out-of-range road index")
    return rows, faces, end


# Each entry is (slot, registered control offset, offset multiplier,
# visible post-UV count, count shift, triangle count, section label).
_WINDOWS = {
    "mixed": (1, 340, 0, 703282, -1, 978463, "terrain"),
    "road": (2, 80663593, -1, 432868, 0, 586734, "road"),
    "rock": (5, 151514847, -1, 32938, 2, 31800, "terrain:native_rock_0"),
    "paint": (6, 155124432, 1, 233257, 0, 238910, "terrain:lining_paint"),
    "apron": (7, 180850599, 1, 42873, 0, 71189, "terrain:lining_touge_apron"),
    "gutter": (8, 185906482, 1, 394, 0, 389, "terrain:lining_touge_gutter"),
    "flank": (9, 185949823, 1, 7184, 0, 7188, "terrain:lining_touge_flank"),
    "red": (10, 186740172, 1, 1380, 0, 1388, "terrain:lining_touge_vermilion"),
    "edge": (11, 186892129, 1, 255638, 0, 236670, "road:edge_tarmac_alsace_dark"),
    "grass": (
        12,
        226799710,
        1,
        182128,
        0,
        169360,
        "road:verge_tarmac_alsace_dark_grass_0",
    ),
    "dirt": (13, 255240636, 1, 49267, 0, 26628, "road:verge_tarmac_alsace_dark_dirt_0"),
    "rock_verge": (
        14,
        262703948,
        1,
        17805,
        0,
        6291,
        "road:verge_tarmac_alsace_dark_rock_0",
    ),
}


def _read_window(raw, name, pl, vis, shift):
    slot, at, change, count, delta, ntri, label = _WINDOWS[name]
    start, vertices = at + shift * change, count + delta * (shift // 98)
    _require(vis["sections"][slot] == label, "Incorrect section slot")
    if slot >= 11:
        strip = vis["road_edges"]["strips"][slot - 11]
        _require(
            strip["name"] == label and strip["triangles"] == ntri, "Wrong road strip"
        )
    if slot == 2 or slot >= 11:
        p, t, last = _road(raw, start, vertices, ntri)
    else:
        p, t, last = scenery_trial._stream(raw, start, ntri)
    _require(
        p.shape == (vertices, 3)
        and t.shape == (ntri, 3)
        and raw[last : last + 3] == b"\x80\x0b\x08",
        "Unregistered terrain window",
    )
    return Mesh(local(p, pl), t.copy())


def load(
    names=("mixed", "rock", "edge", "grass", "dirt", "rock_verge"), *, variant=RELEASE
):
    """Read selected actual generated terrain sections from the approved offline stage.

    Returns {name: Mesh(xyz,faces)}. Only local ENU metres and triangle indices
    survive the read-only mapping. No material, texture, or mesh outputs.
    """
    names = (names,) if isinstance(names, str) else tuple(names)
    _require(
        bool(names)
        and len(set(names)) == len(names)
        and set(names) <= _WINDOWS.keys()
        and variant in RECORDS,
        "Unknown terrain selection",
    )
    folder, meta, placement, vis, shift = _control(variant)
    for n in (toll_grass.pilot.DATA, toll_grass.pilot.TOC):
        _require(sha(folder / n) == meta["files"][n], "Changed registered stage file")
    with toll_grass._read(folder) as (data, index):
        start, _, table, _, _ = toll_grass._cell(data, index, 1866)
        offset, size, _ = table[882]
        _require(size == meta["mesh"]["mesh_bytes"], "Generated export length changed")
        with memoryview(data)[start + offset : start + offset + size] as raw:
            _require(
                hashlib.sha256(raw).hexdigest() == meta["mesh"]["mesh_sha256"],
                "Generated export hash mismatch",
            )
            return {
                name: _read_window(raw, name, placement, vis, shift) for name in names
            }


def anchors(meshes):
    """Compare expanded corners with the three unchanged display sections.

    Changed sections (apron, road, paint, earth) are not registration anchors.
    """
    from integrations.verge_sites import _mesh

    folder = WEB / "history/b43"
    idx = _json(
        folder / "index.json",
        "33071123a5d615029ea09efd55387ce42f9ccc182cd91c352aea24b511bb0a58",
    )
    results = {}
    for key, name in (
        ("red", "touge_vermilion"),
        ("gutter", "touge_gutter"),
        ("flank", "touge_flank"),
    ):
        v, f = _mesh(folder, idx, name)
        p, t = meshes[key]
        _require(f.shape == t.shape, "Anchor face count mismatch")
        delta = np.linalg.norm(v[f] - p[t], axis=2)
        _require(
            np.max(delta) < 0.0002, "Unexpected location of registered terrain anchor"
        )
        results[key] = {"faces": len(f), "max_error_mm": float(delta.max() * 1000)}
    return results
