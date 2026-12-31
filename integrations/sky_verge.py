"""Optional surface detail atlas. All placement and terrain remain fixed."""

import argparse
import hashlib
import json

import numpy as np
import shapely as sh
from scipy.ndimage import distance_transform_edt, gaussian_filter, label

from integrations import sky_verge_survey as src
from touge.acr import _require
from touge.project import sha

HOME = src.HOME
SAMPLES = {
    "nagao": "c522f04d3834db31b7e231b23ebefdb7e8162269d080d619f461d06360163ee7",
    "hakone": "7cc4f64c91309014d58057c43cbcdf72771803093479f4b92b68f8d235927dc1",
}
WARNING = src.start.NOTICE
# Direct FY19 aerial keep-outs, expressed in forward / left metres.
# Keep all shaded vehicle and utility footprints out, including their edges.
KEEP_OUT = {
    "nagao": [(34.0, 3.25, 39.9, 9.7)],
    "hakone": [
        (12.0, 4.13, 20.65, 16.85),
        (20.0, 7.60, 27.6, 13.5),
        (22.87, 3.52, 28.15, 5.63),
        (28.75, 4.75, 35.65, 9.55),
        (37.65, 4.35, 39.60, 5.84),
    ],
}
RADIUS = 0.072  # greater than the half-diagonal of a 10 cm pixel
PADDING = 0.04
ROUTE = src.gl.ROOT


def checked(name):
    p = HOME / "survey1" / (name + ".npz")
    _require(sha(p) == SAMPLES[name], "Changed verge sampling")
    with np.load(p, allow_pickle=False) as f:
        return dict(f)


def holds():
    info = json.loads(src.gl._verified(ROUTE / "manifest.json", src.gl.MANIFEST))
    _require(
        info["mesh"] == src.gv.MESH and info["frame"] == src.gl.FRAME,
        "Civil frame mismatch",
    )
    groups = {}
    for layer in info["layers"]:
        key = layer["reason"]
        if layer["class"] == "soft" and key not in ("rail", "path"):
            continue
        raw = src.gl._verified(ROUTE / layer["file"], layer["sha256"])
        shapes = sh.from_wkb(
            [bytes.fromhex(v) for v in raw.decode("ascii").splitlines()]
        )
        groups.setdefault(key, []).append(shapes)
    return {k: sh.STRtree(np.concatenate(v)) for k, v in groups.items()}


def restrictions(name, d, groups):
    points = sh.points(d["xy"])
    blocked = np.zeros(len(points), bool)
    held = blocked.copy()
    for k, tree in groups.items():
        padding = 2.0 if k in ("event", "gantry", "parking") else PADDING
        take = tree.query(points, predicate="dwithin", distance=padding + RADIUS)[0]
        if k == "turnout":
            held[take] = True
        else:
            blocked[take] = True
    uv = sh.points(d["uv"])
    objects = sh.union_all([sh.box(*v) for v in KEEP_OUT[name]])
    blocked |= sh.dwithin(uv, objects, RADIUS + PADDING)
    return blocked, held


def warning_clear(d):
    """The entire cell, with tolerance, must remain clear of all three tests."""
    t = d["timed"]
    return (
        (abs(t - 21) > 6.05 + 0.16)
        & (d["near"] > 4.05 + RADIUS)
        & (d["sight"] > 0.05 + RADIUS)
        & ((t < -15 - 0.16) | ((t > -15 + 0.16) & (t < 55 - 0.16)) | (t > 55 + 0.16))
    )


def evidence(d):
    dist, count, quadrants, det, e, n, z, rms, low, upper = d["lp"].T
    terrain = d["plane"]
    error = abs(terrain[:, 2] - z)
    level = np.linalg.norm(terrain[:, :2], axis=1)
    slope_error = np.linalg.norm(terrain[:, :2] - np.c_[e, n], axis=1)
    r, g, b = d["rgb"].astype(float).T
    fits = (
        np.isin(terrain[:, -1], [1, 12])
        & (dist < 0.42)
        & (count >= 9)
        & (quadrants >= 3)
        & (det > 0.03)
        & (rms < 0.090)
        & (error < 0.16)
        & (slope_error < 0.60)
        & (level < 1.55)
    )
    # No blanket classification from the existing grass visual. Require the
    # aerial colour and repeated low and elevated returns on supported soil.
    plants = (
        (low >= 2)
        & (low + upper >= 6)
        & (r > b + 17)
        & (g > b + 12)
        & (g >= 0.74 * r)
        & (b >= 21)
        & (r < 175)
        & (level < 0.44)
    )
    # Material-neutral grain on dry banks or flat service ground. A flat
    # turnout cannot establish a mown surface or a new paved area.
    muted = (r >= 54) & (r < 178) & (g >= 0.74 * r) & (b >= 28) & (r - b < 76)
    flat = (level < 0.30) & (rms < 0.065) & (error < 0.105) & (upper <= 9)
    bank = (level >= 0.30) & (slope_error < 0.48) & (error < 0.14)
    return fits, plants, muted & (flat | bank)


def strength(selection, grid, weight):
    """Feather inward without broadcasting coverage across even a one-cell gap."""
    allowed = np.zeros(grid.shape, bool)
    allowed[grid] = selection
    groups, _ = label(allowed)
    allowed &= np.bincount(groups.ravel())[groups] >= 24
    gap = distance_transform_edt(allowed)
    density = gaussian_filter(allowed.astype(float), 2.2)
    raw = 127 * np.minimum(gap / 4.0, 1.0) ** 0.7 * density
    code = np.rint(raw[grid] * weight)
    return np.where((code >= 7) & selection, np.minimum(code, 127), 0).astype(np.uint8)


def layer(name, d, blocked, held):
    fits, green, muted = evidence(d)
    clear = warning_clear(d)
    if name == "nagao":
        # Keep the legacy reserve exception separate from ordinary route sites.
        clear &= (d["timed"] > -14.8) & (d["timed"] < 54.8)
    allowed = clear & fits & ~blocked & ~d["parking"]
    tips = allowed & green & ~held
    neutral = allowed & muted & ~tips
    # Fade toward the survey boundary and reduce duplication of existing V9
    # field shading. No area expansion by resampling or filtering.
    _, (x, y, a, b) = src.WINDOWS[name]
    u, w = d["uv"].T
    edge = np.minimum.reduce([u - x, w - y, a - u, b - w])
    weight = np.clip(edge / 1.0, 0.0, 1.0) * (1 - 0.26 * d["field"][:, 0])
    weight[edge <= RADIUS] = 0
    grit = strength(neutral, d["valid"], weight)
    grass = strength(tips, d["valid"], weight)
    mask = np.zeros(d["valid"].shape, "u1")
    mask[d["valid"]] = np.where(grass > 0, grass + 128, grit)
    return mask, allowed, tips, neutral


def atlas(maps):
    w = (max(m.shape[1] for m in maps.values()) + 3) // 4 * 4
    h = sum(m.shape[0] for m in maps.values())
    out = np.zeros((h, w), "u1")
    offsets = {}
    y = 0
    for name, m in maps.items():
        out[y : y + m.shape[0], : m.shape[1]] = m
        offsets[name] = [0, y]
        y += m.shape[0]
    return out, offsets


def manifest(image, offsets, records):
    stations = {}
    for name, (data, mask) in records.items():
        view = mask[data["valid"]]
        stations[name] = {
            "width": mask.shape[1],
            "height": mask.shape[0],
            "offset_px": offsets[name],
            "origin_xy": data["origin"].tolist(),
            "axis_xy": data["axis"][0].tolist(),
            "sha256": hashlib.sha256(mask.tobytes()).hexdigest(),
            "samples_sha256": SAMPLES[name],
            "neutral_cells": int(np.count_nonzero((view > 0) & (view < 128))),
            "tip_cells": int(np.count_nonzero(view > 128)),
            "sheets": data["codes"].tolist(),
        }
    return {
        "frame": src.gl.FRAME,
        "mesh": src.gv.MESH,
        "slots": [1, 12],
        "control": "bceeb93f22d4a11d",
        "width": image.shape[1],
        "height": image.shape[0],
        "pixel_m": src.PIXEL,
        "file": "verge.r8",
        "sha256": hashlib.sha256(image.tobytes()).hexdigest(),
        "stations": stations,
        "values": {"off": 0, "neutral": [1, 127], "unused": 128, "tips": [129, 255]},
        "sampling": "Unsigned nearest R8. Local EN metres. Lower-left outer origins. Row zero south, column zero west. No wrap or mips.",
        "scope": "Optional colour only. No changes to geometry, contact, clearance or planting permissions.",
        "nagao_warning": WARNING,
        "sources": src.FILES,
        "civil_sha256": src.gl.MANIFEST,
        "credit": "Processed by Touge from Shizuoka Prefecture VIRTUAL SHIZUOKA FY2019 LP and Ortho via AIGID, CC BY 4.0. Guide and mapped data © OpenStreetMap contributors, ODbL.",
    }


def build():
    src.registered()
    groups = holds()
    records = {}
    for name in src.WINDOWS:
        data = checked(name)
        blocked, held = restrictions(name, data, groups)
        mask, allowed, tips, neutral = layer(name, data, blocked, held)
        codes = mask[data["valid"]]
        _require(
            (codes > 0).any()
            and not (codes[~allowed] > 0).any()
            and not np.any(codes == 128),
            "Invalid verge patch",
        )
        _require(
            not np.any((codes > 128) & ~tips)
            and not np.any((codes > 0) & (codes < 128) & ~neutral),
            "Verge class mismatch",
        )
        records[name] = (data, mask)
    image, offsets = atlas({name: mask for name, (_, mask) in records.items()})
    return image, manifest(image, offsets, records)


def write(folder):
    file = folder / "verge.r8"
    register = folder / "verge.json"
    _require(
        not (file.exists() or register.exists()), "Refusing to replace a verge preview"
    )
    img, doc = build()
    folder.mkdir(parents=True, exist_ok=True)
    with file.open("xb") as f:
        f.write(img.tobytes())
    _require(sha(file) == doc["sha256"], "Corrupt verge image")
    with register.open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(doc, separators=(",", ":"), allow_nan=False) + "\n")
    print(sha(register), doc["sha256"], img.shape, doc["stations"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?")
    key = parser.parse_args().name
    _require(
        key is None or (key.isascii() and key.replace("-", "").isalnum()),
        "Invalid study folder",
    )
    write(HOME / key if key else HOME)
