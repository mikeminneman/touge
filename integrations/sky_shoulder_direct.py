"""Verify display corners and centroids against a single global LAS neighbourhood."""

import hashlib
import json

import numpy as np
from scipy.spatial import cKDTree

from integrations import sky_shoulder as base
from integrations import sky_shoulder_las as las
from touge.acr import _require
from touge.project import sha

HOME = las.HOME
LAS = "a1eceef0b13cfe4436a07ebb86fdf87acc8028c13201eb378f35f96324e04240"


def cloud():
    path = HOME / "las.json"
    _require(sha(path) == LAS, "Change to direct measurement register")
    reg = json.loads(path.read_bytes())
    _require(
        reg["parent"] == base.SUPPORT and reg["registry"] == las.sheets.av.SHEETS,
        "Unexpected direct parent",
    )
    chunks = []
    check = hashlib.sha256()
    for code, doc in reg["sheets"].items():
        p = HOME / "class2" / (code + ".npy")
        _require(sha(p) == doc["cache"], "Changed direct measurement tile")
        a = np.load(p)
        _require(a.shape == (doc["points"], 3) and a.dtype == "<i4", "Invalid crop")
        check.update(a.tobytes())
        chunks.append(a)
    _require(check.hexdigest() == reg["xyz_mm"], "Unregistered LAS position")
    return np.vstack(chunks).astype(float) / 1000 - base.src.ac.ORIGIN


def halo(vertices, queries):
    # The cache stores all 3x3 metre cells around every verge vertex. A face
    # centre near the outside of that footprint needs its own completeness test.
    origin = np.array(base.src.ac.ORIGIN[:2])
    cells = np.floor(vertices[:, :2] + origin).astype(int)
    key = np.unique(cells[:, 0] * 100000 + cells[:, 1])
    offsets = np.arange(-1, 2)
    neighbour = (offsets * 100000 + offsets[:, None]).ravel()
    available = np.unique((key[:, None] + neighbour).ravel())
    centre = queries[:, :2] + origin
    low = np.floor(centre - 0.85).astype(int)
    high = np.floor(centre + 0.85).astype(int)
    ok = np.ones(len(queries), bool)
    for dx, dy in np.ndindex(3, 3):
        p = np.minimum(low + [dx, dy], high)
        ok &= np.isin(p[:, 0] * 100000 + p[:, 1], available)
    return ok


def normals(xyz, faces):
    p = xyz[faces]
    cross = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    cross[cross[:, 2] < 0] *= -1
    node = np.zeros_like(xyz, dtype=float)
    for col in faces.T:
        np.add.at(node, col, cross)
    n = np.vstack([node, cross])
    return n / np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-10)


def fit(tree, ground, xyz, displayed):
    # The earlier direct verge diagnostic uses identical 0.85 m / 32 nearest
    # support. No above-ground returns or vegetation evidence are used here.
    dist, idx = tree.query(xyz[:, :2], k=32, distance_upper_bound=0.85, workers=1)
    valid = np.isfinite(dist)
    count = valid.sum(axis=1)
    offset = ground[np.where(valid, idx, 0)] - xyz[:, None, :]
    quadrant = (offset[:, :, 0] > 0) + 2 * (offset[:, :, 1] > 0)
    sectors = sum(((quadrant == j) & valid).any(axis=1) for j in range(4))
    z = offset[:, :, 2].copy()
    offset[:, :, 2] = 1
    offset *= valid[:, :, None]
    transpose = offset.transpose(0, 2, 1)
    gram = transpose @ offset
    plane = np.linalg.solve(gram + np.eye(3) * 1e-10, transpose @ z[:, :, None])[
        :, :, 0
    ]
    residual = (z - np.einsum("ijk,ik->ij", offset, plane)) * valid
    rms = np.sqrt((residual**2).sum(axis=1) / np.maximum(1, count))
    norm = np.c_[-plane[:, :2], np.ones(len(plane))]
    norm /= np.linalg.norm(norm, axis=1)[:, None]
    angle = np.rad2deg(np.arccos(np.clip((norm * displayed).sum(axis=1), -1, 1)))
    return np.c_[dist[:, 0], count, sectors, np.linalg.det(gram), plane, rms, angle]


def measure(d):
    xyz, faces = d["xyz"].astype(float), d["faces"]
    samples = np.vstack([xyz, xyz[faces].mean(axis=1)])
    complete = halo(xyz, samples)
    _require(complete[: len(xyz)].all(), "Missing vertex halo")
    normal = normals(xyz, faces)
    ground = cloud()
    tree = cKDTree(ground[:, :2])
    fitted = np.vstack(
        [
            fit(tree, ground, samples[rows], normal[rows])
            for rows in np.array_split(np.arange(len(samples)), 48)
        ]
    )
    return np.c_[fitted, complete]


def supported(q):
    dist, count, sectors, det, _, _, height, rms, angle, complete = q.T
    return (
        np.isfinite(q).all(1)
        & (dist < 0.42)
        & (count >= 9)
        & (sectors >= 3)
        & (det > 0.03)
        & (abs(height) < 0.16)
        & (rms < 0.10)
        & (angle < 15)
        & (complete == 1)
    )


def candidate(d, q):
    """Reopen failed coarse-plane decisions only, with a second face-centre check."""
    n, faces = len(d["xyz"]), d["faces"]
    _require(q.shape == (n + len(faces), 10), "Unexpected direct sample order")
    passed = supported(q)
    coarse = base.blend.supported(d)["ground"]
    use = ~coarse & passed[:n]
    failed_face = (~coarse[faces].all(1)) & ~passed[n:]
    # Ephemeral fit table consumed by the original material rule. The original
    # metre grid stays immutable. Only actual 32-neighbour statistics are inserted.
    obs = d["survey"].copy()
    dz = d["dz"].copy()
    raw = q[:n][use]
    obs["ok"][use] = True
    for key, col in (("ground", 1), ("u", 4), ("v", 5), ("rms", 7)):
        obs[key][use] = raw[:, col]
    dz[use] = -raw[:, 6]
    proposed = {**d, "protected": d["protected"] | failed_face, "survey": obs, "dz": dz}
    flags = base.blend.supported(proposed)
    _require((~flags["ground"] | coarse | passed[:n]).all(), "Unsupported rescue")
    return proposed
