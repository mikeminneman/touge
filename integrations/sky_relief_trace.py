"""CPU-only z buffer for the registered shoulder cameras."""

import json
import subprocess

import numpy as np
from PIL import Image

from integrations import sky_distance as sky
from integrations import sky_relief_sweep as sweep
from scripts.ground_survey import require
from touge.project import sha

trace = sky.camera.trace
HOME = sweep.HOME

CAMERAS = r"""
import {readFileSync} from "node:fs";
import {viewpoint,drive} from "./site/growth-model.mjs";
const raw=readFileSync(0),idx=raw.indexOf(10)+1;
const poses=JSON.parse(raw.subarray(0,idx));
const path=drive(raw.buffer.slice(raw.byteOffset+idx,raw.byteOffset+raw.byteLength));
process.stdout.write(JSON.stringify(poses.map(c=>viewpoint(path,c,982/552))));
"""


def poses(doc, cameras):
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e", CAMERAS],
        input=json.dumps(cameras).encode() + b"\n" + trace.packet(doc["drive"]),
    )
    return json.loads(raw)


def visible(planes, boxes):
    p = np.asarray(planes)
    test = np.zeros((len(boxes), len(p))) + p[:, 3]
    for i in range(3):
        test += boxes[:, p[:, 4 + i].astype(int) - 2] * p[:, i]
    return np.min(test, axis=1) >= -0.05


def fragments(doc):
    meta = []
    for item in doc["terrain"]:
        for row in item["parts"]:
            meta.append(row[3:])
    return np.asarray(meta)


def frame(doc, camera, pose, boxes, w=327, h=184):
    drive = trace.packet(doc["drive"])
    active = visible(pose["clip"], boxes)
    pieces = [drive]
    parts = []
    eye = np.array(pose["eye"])
    base = 0
    for item in doc["terrain"]:
        rows = item["parts"]
        used = active[base : base + len(rows)]
        base += len(rows)
        if not used.any():
            continue
        lo, hi = np.asarray(item["box"]).reshape(2, 3)
        if item["id"] != "sky" and np.linalg.norm(eye - np.clip(eye, lo, hi)) > 1220:
            continue
        b = trace.packet(item)
        start = 0
        for keep, row in zip(used, rows, strict=True):
            end = start + row[1] * 28 + row[2] * 4
            if keep:
                parts.append(row[:3])
                pieces.append(b[start:end])
            start = end
        require(start == len(b), "Wrong part extent")
    spec = {
        "width": w,
        "height": h,
        "mirror": None,
        "camera": camera,
        "driveSize": len(drive),
        "parts": parts,
    }
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e", sky.camera.RASTER],
        input=b"".join([json.dumps(spec).encode(), b"\n", *pieces]),
    )
    axis = np.frombuffer(raw, "<f8", count=14)
    origin, fwd, right, up = axis[:12].reshape(4, 3)
    require(np.allclose(eye, origin, rtol=0, atol=1e-6), "Different camera")
    v = np.frombuffer(raw, "<f4", offset=112).reshape(-1, 7)
    y, x = np.indices((h, w)).reshape(2, -1)
    ray = (
        fwd
        + ((2 * x + 1 - w) / w * axis[12])[:, None] * right
        + ((h - 2 * y - 1) / h * axis[13])[:, None] * up
    )
    n = v[:, 4:7]
    length = np.linalg.norm(ray, axis=1)
    return {
        "eye": eye,
        "slot": v[:, 1],
        "xyz": eye + ray * v[:, :1],
        "dist": v[:, 0] * length,
        "uv": v[:, 2:4],
        "ray": ray / length[:, None],
        "norm": n / np.maximum(1.0e-5, np.linalg.norm(n, axis=1, keepdims=True)),
    }


def screen(entry):
    masks = []
    for sub in sweep.survey.VIEWS:
        with Image.open(sweep.SWEEP / sub / entry["file"]) as im:
            reduced = np.array(im.resize((327, 184), Image.Resampling.BOX))
        masks.append(sweep.screening(reduced[22:113]))
    return np.pad(
        masks[1] & sweep.nd.maximum_filter(masks[0], size=3), ((22, 71), (0, 0))
    ).ravel()


def run():
    # A second invocation may validate the old sweep. Do not regenerate a
    # partially changed set or reinterpret it under a new geometry registration.
    receipt = HOME / "depth.json"
    archived = None
    if receipt.exists():
        from integrations.sky_relief_review import DEPTH

        require(sha(receipt) == DEPTH, "Changed depth inventory")
        archived = json.loads(receipt.read_bytes())
    doc = trace.control()
    entries = sweep.ordered()
    boxes = fragments(doc)
    views = poses(doc, entries)
    result = []
    for i, (row, view) in enumerate(zip(entries, views, strict=True)):
        sweep.survey.verify_frame(row, sweep.SWEEP)
        require(abs(view["guide"] - row["views"][0]["guide"]) < 0.0001, "Guide drift")
        name = f"{row['m']}-{row['side']}"
        target = HOME / "depth" / (name + ".npz")
        if archived is None:
            require(not target.exists(), "Partial sweep already exists")
            data = frame(doc, row, view, boxes)
            region = (
                (data["slot"] == 38)
                & (data["dist"] > 225)
                & (data["dist"] < 6200)
                & (data["uv"][:, 0] < 0.5)
            )
            with target.open("xb") as stream:
                np.savez_compressed(
                    stream,
                    eye=data["eye"],
                    idx=np.flatnonzero(region).astype("u2"),
                    matched=screen(row)[region],
                    water=int((data["slot"] == 21).sum()),
                    **{
                        k: data[k][region].astype("f4")
                        for k in ["xyz", "norm", "uv", "dist"]
                    },
                )
        digest = sha(target)
        if archived is not None:
            require(archived[i] == [name, digest], "Stale camera file")
        result.append((name, digest))
        if i % 50 == 0:
            print(i, name, flush=True)
    if archived is None:
        with receipt.open("x", encoding="utf8") as out:
            json.dump(result, out)
    print(sha(receipt))


if __name__ == "__main__":
    (HOME / "depth").mkdir(exist_ok=True, parents=True)
    run()
