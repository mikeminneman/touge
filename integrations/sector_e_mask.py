"""Vertical mask samples against actual local masked triangles, without moving the lens."""

import json
from functools import lru_cache

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from integrations import sector_e_review as rev
from integrations.growth_audit_evidence import COVER, SHAPE, SURFACE, VIEW, mapped
from integrations.growth_weave import KIT, art
from integrations.sky_bamboo_road import PINS, ROAD


@lru_cache(maxsize=1)
def atlas():
    path = ROAD / "mat-alpha.bin"
    rev.check(path, PINS["road-visibility/v9/mat-alpha.bin"])
    return np.fromfile(path, "u1").reshape(1024, 1024)


@lru_cache(maxsize=9)
def mesh(name, lod):
    folder = art.KIT
    rev.check(folder / "hashes.json", KIT)
    relative = f"{name}/grass-{lod}.json"
    rev.check(
        folder / relative, json.loads((folder / "hashes.json").read_bytes())[relative]
    )
    geometry = json.loads((folder / relative).read_bytes())
    return (
        np.asarray(geometry["pos"]) * 0.01,
        np.asarray(geometry["uv"]),
        np.asarray(geometry["indices"]).reshape(-1, 3),
    )


def cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def hit(triangle, uv, target, alpha):
    """Above-ground alpha where a vertical line through the sample hits a leaf."""
    a = triangle[:, :, 0]
    u = triangle[:, :, 1] - a
    v = triangle[:, :, 2] - a
    p = target[:, None] - a
    det = cross(u, v)
    valid = np.abs(det) >= 1e-9
    b = cross(p, v) / np.where(valid, det, 1.0)
    c = cross(u, p) / np.where(valid, det, 1.0)
    valid &= (
        (b >= 0)
        & (c >= 0)
        & (b + c <= 1)
        & (b * u[:, :, 2] + c * v[:, :, 2] - p[:, :, 2] > 0.005)
    )
    i, j = np.where(valid)
    sample = (
        uv[j, 0] * (1 - b[i, j] - c[i, j])[:, None]
        + uv[j, 1] * b[i, j, None]
        + uv[j, 2] * c[i, j, None]
    )
    x, y = np.clip((sample * 1024).astype(int), 0, 1023).T
    success = np.zeros(len(target), bool)
    success[i[alpha[y, x] > 25]] = True
    return success


def probes():
    a = np.load(rev.SOURCE / "axis.npy")
    select = (a[:, 2] >= rev.START) & (a[:, 2] < rev.END)
    en = np.memmap(rev.SOURCE / "samples.bin", "<f4", "r", shape=(*SHAPE, 2))[select]
    obs = np.load(rev.SOURCE / "evidence.npy", mmap_mode="r")[select]
    f = mapped(rev.MAIN / "coverage.bin", COVER)[select]["flags"]
    opt = mapped(rev.PAIR / "coverage.bin", COVER)[select]["flags"]
    eye = mapped(rev.MAIN / "view.bin", VIEW)[select]
    trial = np.load(rev.SOURCE / "trial.npy", mmap_mode="r")[select]
    surface = mapped(rev.SOURCE / "surface.bin", SURFACE)[select]
    active = (trial == 5) & (eye["seen"] != 0) & (f & 514 == 0)
    i, j, k = np.where(active)
    return {
        "points": np.c_[en[active], surface["z"][active]].astype(float),
        "timed": a[select][i, 2],
        "left": j == 0,
        "offset": k * 0.5 + 0.25,
        "paired": opt[active] & 514 == 0,
        "direct": obs["signals"][active] & 12 != 0,
        "exposed": eye["plant"][active] == 0,
        "near": eye["seen"][active] & 1 != 0,
    }


def pairs(probes, xy, rows, origin_z, lod=0):
    points = probes["points"]
    tree = cKDTree(points[:, :2])
    contacts = []
    for key in np.unique(rows["role"]):
        xyz, uv, faces = mesh(str(key), lod)
        group = np.flatnonzero(rows["role"] == key)
        for j in range(0, len(group), 1500):
            idx = group[j : j + 1500]
            roots = xy[idx]
            sel = rows[idx]
            ids = tree.query_ball_point(roots, sel["radius"])
            a = np.repeat(idx, list(map(len, ids)))
            if not len(a):
                continue
            b = np.concatenate(ids).astype(int)
            for k in range(0, len(a), 1800):
                i, t = a[k : k + 1800], b[k : k + 1800]
                r = rows[i]
                w = r["width"]
                basis = (
                    Rotation.from_quat(r["quat"]).as_matrix()
                    * np.c_[w, w, r["scale"]][:, None, :]
                )
                vertices = (xyz @ basis.transpose(0, 2, 1)) * [1, -1, 1] + np.c_[
                    xy[i], r["pivot"] + origin_z
                ][:, None]
                passed = hit(vertices[:, faces], uv[faces], points[t], atlas())
                contacts.append(np.c_[i[passed], t[passed]])
    return np.vstack(contacts) if contacts else np.empty((0, 2), int)


def metrics(data, contacts):
    n = len(data["points"])
    improved = np.zeros(n, bool)
    improved[contacts[:, 1]] = True

    def summary(eligible):
        active = eligible & data["direct"]
        exposed = active & data["exposed"]
        both = active & data["paired"]
        return {
            name: [int(a.sum()), int((improved & a).sum())]
            for name, a in [
                ("visible_clear", eligible),
                ("direct", active),
                ("direct_both", both),
                ("exposed_direct", exposed),
            ]
        }

    out = {"all": summary(np.ones(n, bool))}
    for a, b in ((1, 8), (8, 16), (16, 30)):
        out[f"{a}-{b}"] = summary((data["offset"] >= a) & (data["offset"] < b))
    return out
