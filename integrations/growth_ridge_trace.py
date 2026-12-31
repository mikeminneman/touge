"""Offline sparse projection on the actual growth viewer terrain and UVs.

All geometry layers are depth-tested before vegetation. The geometry probe
does not simulate leaf occlusion, hardware mip selection or antialiasing.
The optional colour measurement uses the actual matched local viewer captures.
"""

import argparse
import hashlib
import json
import subprocess
import zlib
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

from integrations import growth_hills_data as g
from integrations import growth_ridge as ridge
from scripts import growth_view as view
from scripts.ground_survey import require
from touge.project import sha

TERRAIN = "982f0cd528aa3e2eb2f2678da9ca7263b721f0c0ecde065a428408bee3990c25"
DRIVE = "57579fde7dd335e6532889e8980fb97499d246608603b3ce4f9d2cca64d09dc4"
MASK = "bff426f234c8fa1030b024b6c6bc38bcfa97ee4b6e2c5430b58eb623a5286304"
CAMERA = """
import {viewpoint,drive} from "./site/growth-model.mjs";
import {readFileSync} from "node:fs";
const b=readFileSync(0),d=drive(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));
const [m,yaw,pitch]=process.argv.slice(1).map(Number);
console.log(JSON.stringify(viewpoint(d,{m,yaw,pitch,fov:81,height:1.4,lateral:-1.45},1056/594)));
"""


def packet(desc):
    filename = desc["file"]
    require(
        len(filename) == 68 and Path(filename).name == filename,
        "Unexpected packet path",
    )
    raw = view.checked(view.SITE / filename, filename[:-4])
    buf = zlib.decompress(raw) if desc["compressed"] else raw
    require(
        len(raw) == desc["bytes"] and len(buf) == desc["size"], "Invalid packet size"
    )
    return buf


def control():
    doc = json.loads((view.SITE / "index.json").read_bytes())
    require(
        doc["mesh"] == view.MESH
        and doc["frame"] == g.ac.FRAME
        and doc["origin"] == list(g.ORIGIN)
        and doc["textures"]["38"]["file"] == view.VISTA + ".dds"
        and doc["drive"]["file"] == DRIVE + ".bin"
        and hashlib.sha256(
            json.dumps(doc["terrain"], sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        == TERRAIN,
        "Changed projection control",
    )
    return doc


def rays(doc, pose, sites):
    c = json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", CAMERA, *map(str, pose)],
            input=packet(doc["drive"]),
        )
    )
    eye = np.array(c["eye"])
    x, y = sites.T
    d = np.array(c["forward"]) + ((x + 0.5 - 528) / 528 * c["tx"])[:, None] * np.array(
        c["right"]
    )
    d += ((296.5 - y) / 297 * c["ty"])[:, None] * np.array(c["up"])
    return eye, d / np.linalg.norm(d, axis=1)[:, None], c["guide"]


def inside(eye, dirs, box, depth):
    # A parallel ray hits an axis slab exactly when the eye is inside it.
    zero = dirs == 0
    a, b = np.reshape(box, (2, 3)) - eye
    denom = np.where(zero, 1, dirs)
    lo, hi = a / denom, b / denom
    first = np.maximum(0.12, np.where(zero, -np.inf, np.minimum(lo, hi)).max(1))
    last = np.minimum(depth, np.where(zero, np.inf, np.maximum(lo, hi)).min(1))
    return np.flatnonzero((first <= last) & ~(zero & ((a > 0) | (b < 0))).any(1))


def project(eye, d, a, b, c, far):
    """Nearest two-sided triangle and its barycentric coordinates."""
    ab = b - a
    ac = c - a
    norm = np.cross(ab, ac)
    u = norm @ d
    t = np.einsum("ij,ij->i", a - eye, norm) / np.where(abs(u) > 1e-12, u, np.inf)
    ids = np.flatnonzero((t > 0.12) & (t < far))
    if not len(ids):
        return None
    r = np.cross(d, eye - a[ids]) / u[ids, None]
    v = (r * ac[ids]).sum(1)
    w = -(r * ab[ids]).sum(1)
    valid = np.flatnonzero((v >= -1e-9) & (w >= -1e-9) & (v + w <= 1 + 1e-9))
    if not len(valid):
        return None
    j = valid[t[ids[valid]].argmin()]
    i = ids[j]
    return i, t[i], np.array([1 - v[j] - w[j], v[j], w[j]])


def trace(doc, pose, sites):
    eye, dirs, station = rays(doc, pose, sites)
    depth = np.full(len(sites), 45000.0)
    slot = np.full(len(sites), -1)
    uv = np.zeros((len(sites), 2))
    normal = np.zeros((len(sites), 3))
    for desc in doc["terrain"]:
        if not len(inside(eye, dirs, desc["box"], depth)):
            continue
        buf = packet(desc)
        pos = 0
        for surface, n, k, *box in desc["parts"]:
            vertices = np.frombuffer(buf, dtype=view.VERTEX, count=n, offset=pos)
            pos += n * 28
            tri = np.frombuffer(buf, dtype="<u4", count=k, offset=pos).reshape(-1, 3)
            pos += k * 4
            which = inside(eye, dirs, box, depth)
            if not len(which):
                continue
            a, b, c = vertices["xyz"][tri].transpose(1, 0, 2).astype(float)
            for j in which:
                hit = project(eye, dirs[j], a, b, c, depth[j])
                if hit:
                    i, depth[j], weights = hit
                    slot[j] = surface
                    uv[j] = weights @ vertices["uv"][tri[i]]
                    normal[j] = weights @ vertices["normal"][tri[i]]
        require(pos == len(buf), "Wrong packet stride")
    return station, slot, depth, eye + dirs * depth[:, None], uv, normal


def sample(field, xy):
    col = (xy - ridge.ORIGIN) / ridge.CELL - 0.5
    return (
        np.column_stack(
            [
                map_coordinates(a.astype(float), col.T[::-1], order=1, mode="nearest")
                for a in field.transpose(2, 0, 1)
            ]
        )
        / 255
    )


def support(field, slot, d, xyz, uv):
    v = sample(field, xyz[:, :2])
    w = v[:, 0] * ridge.smooth(100, 175, d) * (1 - ridge.smooth(660, 950, d))
    return np.where((slot == 38) & (uv[:, 0] < 0.5), w, 0.0), v[:, 1]


def measure(doc, field, pose, sites):
    station, slot, d, xyz, uv, _ = trace(doc, pose, sites)
    w, wood = support(field, slot, d, xyz, uv)
    eligible = w > 0

    def q(a):
        return np.percentile(a, [5, 50, 95]).round(3).tolist()

    return {
        "timed": pose[0],
        "guide": round(station, 3),
        "probes": len(slot),
        "slot38": int((slot == 38).sum()),
        "regional_range_m": q(d[slot == 38]) if (slot == 38).any() else None,
        "active": int(eligible.sum()),
        "unique_texels": len(np.unique(np.floor(4096 * uv[slot == 38]), axis=0)),
        "strength": q(w),
        "wood": q(wood[eligible]) if eligible.any() else None,
    }


def read_mask():
    doc = g.ar.pinned(
        ridge.HOME / "ridge/ridge.json",
        "126d1ded56f89251639deb9a5ed9beaa8f5512d051e769bdb0113c49e42d88be",
    )
    file = ridge.HOME / "ridge" / doc["packet"]["file"]
    require(sha(file) == MASK, "Changed mask")
    return np.frombuffer(zlib.decompress(file.read_bytes()), "u1").reshape(
        ridge.HEIGHT, ridge.WIDTH, 2
    )


def pair_stats(before, after):
    require(
        before.shape == after.shape == (554, 982, 3),
        "Wrong dimensions for matched windows",
    )
    floor = np.s_[260:462, 100:880]
    require(np.array_equal(before[floor], after[floor]), "Road control changed")

    def stats(a):
        sample = a[194:209, 416:498].astype(float)
        return {
            "rgb": sample.mean(axis=(0, 1)).round(2).tolist(),
            "luma_std": round(float((sample @ [0.21, 0.72, 0.07]).std()), 2),
        }

    return {"before": stats(before), "after": stats(after), "road_changed": 0}


def captures():
    samples = []
    home = view.PRIVATE
    runs = []
    for label, digest in (
        ("v8-flat", "93538e0da5afea2df02e1e641882fcc44f9208d88c4c2ec1f42ee4acd70f784a"),
        ("v8", "de98c057e45707e3a5e0bcc240d1dae3ab963195340e7b91775e8bed1fa6f876"),
    ):
        folder = home / label
        matched = [
            r["after"]
            for r in json.loads((folder / "captures.json").read_bytes())
            if r["i"] == 11742
        ]
        require(len(matched) == 1, "Changed review pose")
        runs.append(matched[0])
        file = folder / "after11742.jpg"
        require(sha(file) == digest, "Changed review capture")
        with Image.open(file) as image:
            samples.append(np.asarray(image.convert("RGB")))
    first, last = runs
    require(
        "&ridge=0" in first["url"]
        and first["url"].replace("&ridge=0", "") == last["url"]
        and first["faces"] == last["faces"]
        and first["roots"] == last["roots"],
        "Unmatched review controls",
    )
    return {"faces": first["faces"], "roots": first["roots"], **pair_stats(*samples)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", action="store_true")
    if parser.parse_args().captures:
        print(captures(), flush=True)
    doc = control()
    field = read_mask()
    for m, yaw, pitch, x, y in [
        (11742, 0, -4, (420, 631, 7), (208, 229, 4)),
        (13540, -50, -2, (360, 621, 8), (296, 329, 5)),
    ]:
        sites = np.array(np.meshgrid(np.arange(*x), np.arange(*y))).reshape(2, -1).T
        for delta in (-12, 0, 12):
            print(measure(doc, field, (m + delta, yaw, pitch), sites), flush=True)
