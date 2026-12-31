"""CPU scope and camera audit for the optional ambient cut-face relief.

Use the original V9 terrain with no plants. Does not render the GLSL.
"""

import json
import subprocess
from pathlib import Path

import numpy as np

from integrations import sector_e as e
from integrations import sky_distance_raster as raster
from integrations.growth_sites import require
from touge.project import sha

SURFACE = e.guard.PACKETS / "surface.json"
PIN = "816d8528d09363ee56717357311ccc7ab3c2060c81860e9a361fe7ef8d143d87"
FILES = e.ROOT / "cut"
CAMERAS = (
    (5700, "L"),
    (5700, "R"),
    (8340, "L"),
    (8340, "R"),
    (9550, "L"),
    (9800, "L"),
    (10050, "L"),
    (10150, "L"),
    (10950, "R"),
    (11000, "R"),
    (11050, "R"),
    (11250, "L"),
    (11350, "L"),
    (11600, "R"),
)


def projection(n, derivatives):
    """Major/minor texture footprint of the dominant projection, before the blend."""
    du, dv = np.array([0.8, 0.6]), np.array([-0.6, 0.8])
    weight_a = np.abs(n[:, :2] @ du) < np.abs(n[:, :2] @ dv)
    u = []
    for dp in derivatives:
        x = dp @ du
        y = dp @ dv
        z = (
            -1.24
            * np.sum(n[:, :2] * dp, axis=1)
            / np.maximum(0.33, np.abs(n[:, 2]))
            * np.sign(n[:, 2])
        )
        u.append(
            np.where(
                weight_a[:, None],
                np.c_[x, z + 0.19 * x] * 0.274,
                np.c_[y, z - 0.16 * y] * 0.217,
            )
            * 512
        )
    a, b = u
    det = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    trace = np.sum(a * a + b * b, axis=1)
    length = 0.5 * (trace + np.sqrt(np.maximum(0.0, trace * trace - 4 * det * det)))
    return np.sqrt(length), length / np.maximum(det, 1.0e-7)


def frame(meta, m, s, diagnostics=None):
    width, height = 982, 552
    yaw = -31 if s == "L" else 31
    pose = {"m": m, "yaw": yaw, "pitch": -7, "fov": 94, "height": 1.4, "lateral": -1.45}
    drive = e.guard.packet(meta["drive"])
    eye, _, _ = raster.trace.rays(meta, (m, yaw, -7), np.zeros((1, 2)))
    parts, blocks = [], []
    for desc in meta["terrain"]:
        lo, hi = np.reshape(desc["box"], (2, 3))
        if np.linalg.norm(eye - np.clip(eye, lo, hi)) > 145:
            continue
        blocks.append(e.guard.packet(desc))
        parts.extend(row[:3] for row in desc["parts"])
    head = {
        "camera": pose,
        "width": width,
        "height": height,
        "mirror": None,
        "driveSize": len(drive),
        "parts": parts,
    }
    before = "raw.readFloatLE(pos+16),raw.readFloatLE(pos+20)"
    require(raster.RASTER.count(before) == 1, "Changed terrain packet layout")
    script = raster.RASTER.replace(before, "raw[pos+24]/255,raw[pos+27]/255")
    out = subprocess.check_output(
        ["node", "--input-type=module", "-e", script],
        input=b"".join([json.dumps(head).encode(), b"\n", drive, *blocks]),
    )
    axis = np.frombuffer(out, "<f8", count=14)
    origin, fwd, right, up = axis[:12].reshape(4, 3)
    require(np.allclose(origin, eye, rtol=0, atol=1e-6), "Wrong camera")
    v = np.frombuffer(out, "<f4", offset=112).reshape(height, width, 7)
    yy, xx = np.indices((height, width))
    ray = (
        fwd
        + ((2 * xx + 1 - width) / width * axis[12])[..., None] * right
        + ((height - 1 - 2 * yy) / height * axis[13])[..., None] * up
    )
    dis = v[:, :, 0] * np.linalg.norm(ray, axis=2)
    select = np.isin(v[:, :, 1], [1, 12]) & (dis < 82)
    pos = origin + ray * v[:, :, :1]
    # Neighbour differences approximate dFdx and dFdy. This is a scope check.
    step = np.maximum.reduce(
        [
            np.linalg.norm(
                np.diff(
                    pos[:, :, :2], axis=i, append=np.take(pos[:, :, :2], [-1], axis=i)
                ),
                axis=2,
            )
            for i in (0, 1)
        ]
    )
    n = v[:, :, 4:]
    nz = np.abs(n[:, :, 2]) / np.maximum(1e-5, np.linalg.norm(n, axis=2))
    if diagnostics is not None:
        near = select & (dis < 30) & (step < 0.08) & (nz < 0.905) & (v[:, :, 3] < 0.4)
        if near.any():
            dp = [
                np.diff(pos, axis=i, append=np.take(pos, [-1], axis=i))[near, :2]
                for i in (1, 0)
            ]
            unit = n[near] / np.maximum(1e-5, np.linalg.norm(n[near], axis=1))[:, None]
            length, ratio = projection(unit, dp)
            diagnostics.update(
                inclined_samples=len(length),
                median_ratio=float(np.median(ratio)),
                median_texels=float(np.median(length)),
                oblique_fraction=float(((length > np.sqrt(2)) & (ratio > 2)).mean()),
            )
    return pos[select], dis[select], nz[select], v[:, :, 2:4][select], step[select]


def sample(cells, points):
    def fetch(px):
        tile = px // 256
        xy = px % 256
        value = np.zeros((len(px), 3))
        for row in np.unique(tile, axis=0):
            if tuple(row) not in cells:
                continue
            mask = (tile == row).all(1)
            packet = e.guard.packet(cells[tuple(row)])
            value[mask] = (
                np.frombuffer(packet, "u1").reshape(256, 256, 3)[
                    xy[mask, 1], xy[mask, 0]
                ]
                / 255
            )
        return value

    raw = points * 2 - 0.5
    base = np.floor(raw).astype(int)
    x, y = (raw - base).T
    return sum(
        fetch(base + [i, j]) * ((x if i else 1 - x) * (y if j else 1 - y))[:, None]
        for i in range(2)
        for j in range(2)
    )


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def gain(nz, dist, red, rock, density, xy, reserves):
    cover = 1 - smooth(0.08, 0.60, np.maximum(red, rock))
    power = (
        (1 - smooth(0.76, 0.945, nz))
        * (1 - smooth(0.24, 0.60, rock))
        * (0.84 + 0.16 * cover)
    )
    power *= smooth(0.035, 0.46, density) * (1 - smooth(30, 82, dist))
    for box in reserves:
        q = np.maximum(np.maximum(box[:2] - xy, xy - box[2:]), 0)
        power *= smooth(0, 3, np.linalg.norm(q, axis=1))
    return power


def run():
    FILES.mkdir(exist_ok=True)
    e.review.check(e.V9, e.guard.art.V9_SHA)
    e.review.check(SURFACE, PIN)
    meta = json.loads(e.V9.read_bytes())
    surface = json.loads(SURFACE.read_bytes())
    require(
        all(surface[k] == meta[k] for k in ("frame", "ticket", "mesh")),
        "Surface registration",
    )
    cells = {tuple(c["xy"]): c for c in surface["cells"]}
    reserves = np.array(
        json.loads(
            subprocess.check_output(
                [
                    "node",
                    "--input-type=module",
                    "-e",
                    'import {reserves} from "./site/sky-bank.mjs";console.log(JSON.stringify(reserves))',
                ]
            )
        )
    )
    require(reserves.shape == (6, 4), "New reservations")
    results = {}
    for m, s in CAMERAS:
        diagnostics = {}
        p, d, n, weights, step = frame(meta, m, s, diagnostics)
        red, rock = weights.T
        density = sample(cells, p[:, :2])[:, 0]
        power = gain(n, d, red, rock, density, p[:, :2], reserves)
        active = power > 0.05
        require(
            not active[(rock >= 0.6) | (n >= 0.945) | (density <= 0.035)].any(),
            "Ungated face",
        )
        report = {
            "potential": int(active.sum()),
            "strong": int((power > 0.5).sum()),
            "close": int((active & (d < 25) & (step < 0.06)).sum()),
            "slots_1_12": len(p),
            "dominant_footprint": diagnostics,
        }
        results[f"{m}{s}"] = report
        print(m, s, report, flush=True)
    doc = {
        "inputs": [PIN, e.guard.art.V9_SHA, sha(Path("site/sky-cutface.mjs"))],
        "scope": "Before gradient fade and plant occlusion. Counts are upper estimates on original controls.",
        "cameras": results,
    }
    (FILES / "scope.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf8")


if __name__ == "__main__":
    run()
