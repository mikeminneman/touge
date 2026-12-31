"""Private matched-camera probes of Skyline's southern terrain, before plant draws."""

import hashlib
import json
import subprocess

import numpy as np

from integrations import growth_ridge_trace as trace
from integrations import sector_f as sector
from integrations import sector_f_shelf as shelf
from integrations import sky_distance as sky
from integrations import sky_distance_raster as camera
from scripts.ground_survey import require


def camera_spec(m, side, width):
    require(
        m in range(11200, 13600, 50) and side in ("L", "R"), "Unexpected drive sample"
    )
    require(width in (491, 982), "Use the original sweep aspect")
    return {
        "width": width,
        "height": width * 552 // 982,
        "mirror": None,
        "camera": {
            "m": m,
            "yaw": -31 if side == "L" else 31,
            "pitch": -7,
            "fov": 94,
            "height": 1.4,
            "lateral": -1.45,
        },
    }


def frame(doc, m, side, width=491):
    meta = camera_spec(m, side, width)
    pose = (m, meta["camera"]["yaw"], -7)
    drive = trace.packet(doc["drive"])
    eye, _, guide = trace.rays(doc, pose, np.zeros((1, 2)))
    parts, blocks = [], []
    for desc in doc["terrain"]:
        lo, hi = np.reshape(desc["box"], (2, 3))
        if desc["id"] != "sky" and np.linalg.norm(eye - np.clip(eye, lo, hi)) > 1220:
            continue
        blocks.append(trace.packet(desc))
        parts.extend(row[:3] for row in desc["parts"])
    meta.update(driveSize=len(drive), parts=parts)
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e", camera.RASTER],
        input=b"".join([json.dumps(meta).encode(), b"\n", drive, *blocks]),
    )
    axis = np.frombuffer(raw, "<f8", count=14)
    origin, fwd, right, up = axis[:12].reshape(4, 3)
    require(np.allclose(origin, eye, rtol=0, atol=1e-6), "Misregistered camera")
    h = meta["height"]
    v = np.frombuffer(raw, "<f4", offset=112).reshape(h * width, 7)
    y, x = np.indices((h, width), dtype="f4").reshape(2, -1)
    ray = fwd + ((2 * x + 1 - width) / width * axis[12])[:, None] * right
    ray += ((h - 2 * y - 1) / h * axis[13])[:, None] * up
    n = v[:, 4:7]
    length = np.linalg.norm(ray, axis=1)
    return {
        "eye": eye,
        "guide": guide,
        "slot": v[:, 1],
        "xyz": eye + ray * v[:, :1],
        "dist": v[:, 0] * length,
        "uv": v[:, 2:4],
        "ray": ray / length[:, None],
        "norm": n / np.maximum(1e-5, np.linalg.norm(n, axis=1, keepdims=True)),
    }


def compare(view, fields, terrain, sun=shelf.OVERHEAD):
    slot = view["slot"]
    take = (slot == 38) & (view["dist"] > 72) & (view["dist"] < 1390)
    rgb = camera.sample(terrain, view["uv"][take])
    args = [view[k][take] for k in ("xyz", "norm", "dist", "uv")]
    before = sky.original(rgb, *args, fields, light=sun)
    control = sky.trial(before, rgb, *args, view["eye"], fields[0], light=sun)
    test = shelf.shade(control, *args, fields[1], sun)
    delta = np.zeros(len(take))
    delta[take] = (test - control) @ sky.LUMA * 255
    require(
        np.isfinite(delta).all() and not delta[slot != 38].any(),
        "Unexpected material scope",
    )
    changed = abs(delta) >= 1.0
    return {
        "samples": len(take),
        "regional": int((slot == 38).sum()),
        "water": int((slot == 21).sum()),
        "changed": int(changed.sum()),
        "strong": int((abs(delta) > 5).sum()),
        "mean_changed": float(delta[changed].mean()) if changed.any() else 0.0,
        "change95": float(np.percentile(abs(delta[changed]), 95))
        if changed.any()
        else 0.0,
        "early_ground": int(np.isin(slot, [1, 12]).sum()),
        "changed_outside_slot": int(changed[slot != 38].sum()),
        "changed_local_chart": int((changed & (view["uv"][:, 0] >= 0.5)).sum()),
        "visibility_digest": hashlib.sha256(slot.astype("<u2").tobytes()).hexdigest(),
    }


def replay():
    _, frames = sector.inputs()
    receipt = shelf.proof()
    d = trace.control()
    fields = sky.masks(d)
    tex = camera.textures(d)[38]
    entries = []
    for m, side in sector.stations(sector.BEGIN - 100):
        view = frame(d, m, side)
        expected = frames[m, side]["views"][0]["guide"]
        require(abs(view["guide"] - expected) < 1e-6, "Camera guide drift")
        entry = {"m": m, "side": side, "guide": expected, **compare(view, fields, tex)}
        entries.append(entry)
        if len(entries) % 16 == 0:
            print(len(entries), "of", len(frames), flush=True)
    return {
        **receipt,
        "sweep": sector.REPORT,
        "resolution": [491, 276],
        "sun": shelf.OVERHEAD.tolist(),
        "views": entries,
        "limits": "Terrain before plant occlusion. No mip filter or tree shadows. Changes are luma estimates of at least 1 display value.",
    }


if __name__ == "__main__":
    sector.write(sector.HOME / "shelf.json", replay())
