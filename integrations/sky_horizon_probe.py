"""Sparse registered ray replay. This checks missing faces, not an entire skyline."""

import argparse
import json
import subprocess

import numpy as np

from integrations import sky_horizon as h
from touge.project import sha

PIN = "cd2db6648a5e565c3fe3d6c6387f92b12b16574e1b8caecc4bbd60abfee5a2da"
# Right-facing sector camera, timed metres and integer pixels in a 982 x 552 image.
POINTS = [
    (2550, 625, 221),
    (2700, 496, 182),
    (4000, 652, 193),
    (4300, 732, 144),
    (4550, 728, 138),
    (4600, 650, 121),
    (7500, 684, 190),
    (7500, 773, 185),
    (7600, 744, 194),
]
SCRIPT = """
import {viewpoint,drive} from "./site/growth-model.mjs";
import {readFileSync} from "node:fs";
const b=readFileSync(0),d=drive(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));
const poses=process.argv.slice(1).map(Number).map(m=>viewpoint(
  d,{m,yaw:31,pitch:-7,fov:94,height:1.4,lateral:-1.45},982/552));
console.log(JSON.stringify(poses));
"""


def ray(camera, x, y):
    direction = np.asarray(camera["forward"])
    direction += (x + 0.5 - 491) / 491 * camera["tx"] * np.asarray(camera["right"])
    direction += (275.5 - y) / 276 * camera["ty"] * np.asarray(camera["up"])
    return np.asarray(camera["eye"]), (direction / np.linalg.norm(direction))[None, :]


def trace(doc, eye, d, *, witness=None):
    far = np.array([90000.0])
    results = []
    for record in doc["terrain"]:
        if not len(h.trace.inside(eye, d, record["box"], far)):
            continue
        raw = None
        offset = 0
        for slot, n, k, *bbox in record["parts"]:
            if len(h.trace.inside(eye, d, bbox, far)):
                if raw is None:
                    raw = h.trace.packet(record)
                v = np.frombuffer(raw, h.trace.view.VERTEX, count=n, offset=offset)
                f = np.frombuffer(raw, "<u4", count=k, offset=offset + n * 28).reshape(
                    -1, 3
                )
                a, b, c = v["xyz"][f].transpose(1, 0, 2).astype(float)
                hit = h.trace.project(eye, d[0], a, b, c, far[0])
                if hit:
                    distance = float(h.distance(eye, np.array([record["box"]]))[0])
                    if witness is not None:
                        witness(
                            record["id"], slot, v["xyz"], f[hit[0]], hit[1], distance
                        )
                    results.append(
                        (round(float(hit[1]), 4), record["id"], slot, distance)
                    )
            offset += n * 28 + k * 4
    return sorted(results)


def check(label):
    h.require(label.isalnum(), "Use a local replay folder")
    file = h.OUT / label / "lab-horizon.json"
    h.require(sha(file) == PIN, "Expected registered V9 visibility table")
    table = json.loads(file.read_bytes())
    doc, tiles, _, _ = h.registered()
    h.verify(table, tiles)
    cameras = json.loads(
        subprocess.check_output(
            [
                "node",
                "--input-type=module",
                "-e",
                SCRIPT,
                *[str(m) for m, _, _ in POINTS],
            ],
            input=h.trace.packet(doc["drive"]),
        )
    )
    out = []
    for (m, x, y), cam in zip(POINTS, cameras, strict=True):
        eye, d = ray(cam, x, y)
        contacts = trace(doc, eye, d)
        i = int(np.floor(cam["guide"] / h.STEP + 0.5))
        active = {table["tiles"][j]["id"] for j in table["adjacent"][i]}
        ground = [r for r in contacts if r[2] in h.GROUND]
        old = [r for r in contacts if r[1] == "sky" or r[3] <= h.OLD_END]
        new = [r for r in contacts if r in old or (r[1] in active and r[2] in h.GROUND)]
        out.append(
            {
                "m": m,
                "x": x,
                "y": y,
                "guide": cam["guide"],
                "full": next(iter(contacts), None),
                "nearest_ground": next(iter(ground), None),
                "near": next(iter(old), None),
                "with_horizon": next(iter(new), None),
            }
        )
    h.require(
        all(
            r["nearest_ground"] and r["nearest_ground"] == r["with_horizon"]
            for r in out
        ),
        "A probe is still missing its nearest terrain",
    )
    return out


def intersects(origin, delta, box, margin=0.30):
    """Conservative finite segment vs padded box. Include grazing and parallel."""
    low, high = np.asarray(box).reshape(2, 3)
    enter = np.zeros(len(origin))
    leave = np.ones(len(origin))
    for j in range(3):
        a = low[j] - margin - origin[:, j]
        b = high[j] + margin - origin[:, j]
        zero = delta[:, j] == 0
        scale = 1.0 / np.where(zero, 1, delta[:, j])
        lo, hi = a * scale, b * scale
        enter = np.maximum(enter, np.where(zero, -np.inf, np.minimum(lo, hi)))
        leave = np.minimum(leave, np.where(zero, np.inf, np.maximum(lo, hi)))
        leave[zero & ((a > 0) | (b < 0))] = -1
    return enter <= leave


def protected(label):
    """No azimuth or guide filtering. Include 20 m grace for the moving stream."""
    from integrations.growth_audit_source import SOURCE
    from integrations.growth_audit_summit import SIGHT_PIN

    h.require(label.isalnum(), "Use a local replay folder")
    file = h.OUT / label / "lab-horizon.json"
    h.require(sha(file) == PIN, "Expected registered V9 visibility table")
    table = json.loads(file.read_bytes())
    doc, tiles, _, _ = h.registered()
    h.verify(table, tiles)
    source = SOURCE / "sight.bin"
    h.require(sha(source) == SIGHT_PIN, "Changed sightlines")
    lines = np.fromfile(source, "<f8").reshape(100609, 2, 3)
    lines[:, :, 2] -= doc["origin"][2]
    origin = lines[:, 0]
    delta = lines[:, 1] - origin
    touched = np.zeros(len(lines), dtype=bool)
    for row in table["tiles"]:
        box = np.asarray(row["box"])
        indices = np.flatnonzero(intersects(origin, delta, box))
        if len(indices):
            eye = origin[indices, :2]
            to_box = np.maximum(0, np.maximum(box[:2] - eye, eye - box[3:5]))
            possible = np.linalg.norm(to_box, axis=1) >= h.OLD_END - 20
            touched[indices[possible]] = True
    h.require(not touched.any(), "Possible protected ray contact. Inspect exact faces.")
    return {
        "sight_sha256": SIGHT_PIN,
        "tiles": len(table["tiles"]),
        "summit": 69960,
        "lake": 30649,
        "possible_contacts": int(touched.sum()),
        "box_margin_m": 0.30,
        "near_stream_allowance_m": 20,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("label")
    tag = cli.parse_args().label
    report = check(tag)
    proof = protected(tag)
    (h.OUT / tag / "protected.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(proof)
    (h.OUT / tag / "probes.json").write_text(json.dumps(report, indent=2) + "\n")
    for p in report:
        print(p["m"], p["x"], p["y"], p["near"], p["with_horizon"])
