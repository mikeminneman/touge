"""Build a guarded, non-default horizon candidate from the frozen V1 and V2 studies."""

import argparse
import json
import re
import subprocess

import numpy as np

from integrations import sky_horizon as h
from integrations import sky_horizon_depth as depth
from integrations import sky_horizon_guard as guard
from integrations import sky_horizon_review as review
from touge.project import sha

FILE = "lab-horizon-v3.json"
V2_RECEIPT = "a7696e1d0689adb72a81f789e3da041eab06a3900fde8bae5d6e09bab0e8c928"
QUARTER = "1d2a4ff3fe96a77bdd79472f13d492341d82160a052ae1f2a250e029d706c093"
CERTIFICATE = {
    "land.bin": "8ee98875e11d477d9a657468069161b6571cdf8cdd206ee4f8eebf31ccf3bd03",
    "ids.bin": "57e5cd71026a3d7c4f016dc5870d2009df1b0bef7c55d44737baac18dd820cc4",
    "boxes.bin": "34236280137038dd76521f469fc792cbca4fecc788303aaad44e831478cd9f7b",
    "eyes.bin": "c4c2520a844ab86d3033b329a37296c7017ecd4509635cb9ee3c93d3225af914",
    "occluded.bin": "039f0d6f7e5e2263f22de046642280fed3ca2e719a0a95e78dca24794df18037",
}


def inputs(base, tiles):
    h.require(
        sha(base / "visibility.json") == V2_RECEIPT
        and sha(base / depth.FOLDER) == review.APPROVED
        and sha(base / "quarter.hits") == QUARTER,
        "V2 study or camera records changed",
    )
    source = json.loads((base / "visibility.json").read_bytes())
    for name, expected in source["sources"].items():
        h.require(sha(base / name) == expected, "V2 sampler changed")
    return depth.decode(json.loads((base / depth.FOLDER).read_bytes()), tiles)


def quarter(base, scene, tiles):
    source = depth.CAMERAS.replace("1964,h:1104,fx:982", "982,h:552,fx:491")
    source = source.replace("let m=0;m<=13550", "let m=12.5;m<=13562.5")
    poses = json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", source],
            input=h.trace.packet(scene["drive"]),
        )
    )
    hits = np.fromfile(base / "quarter.hits", "<i4").reshape(len(poses), len(tiles), 9)
    return poses, hits


def generate(folder, base):
    scene, tiles, _, _ = h.registered()
    original, old = depth.old_plan(tiles)
    boxes = np.array([t["box"] for t in tiles])
    v2 = inputs(base, tiles)
    for name, expected in CERTIFICATE.items():
        h.require(sha(folder / name) == expected, "Unregistered relief certificate")
    cameras, hits = quarter(base, scene, tiles)
    trial = guard.combine(folder, v2) | depth.visibility(
        old.shape, cameras, boxes, hits
    )
    h.require(not (v2 & ~trial).any(), "Dropped a V2 selection")
    doc = depth.record(original, tiles, trial)
    doc.update(
        schema=3,
        original=depth.PIN,
        predecessor=review.APPROVED,
        certificate=CERTIFICATE["occluded.bin"],
        eye_bounds=[-4, 4, 0.55, 14],
    )
    checks = {}
    for name in ("views", "centre", "unseen", "quarter"):
        poses, coverage = (
            (cameras, hits) if name == "quarter" else depth.observed(base, name)
        )
        checks[name] = depth.missing(poses, boxes, coverage, trial, old)
        h.require(checks[name]["misses"] == 0, "Lost recorded nearest surface")
    centre, _ = depth.observed(base, "centre")
    witness = review.probes(scene, tiles, old, trial)
    clear = review.protected(scene, tiles)
    hidden = np.fromfile(folder / "occluded.bin", "u1")
    result = {
        "predecessor": review.APPROVED,
        "certificate": CERTIFICATE,
        "tiles": len(doc["tiles"]),
        "masks": len(doc["masks"]),
        "candidates": len(hidden),
        "occluded": int(hidden.sum()),
        "fit": checks,
        "probes": witness,
        "clear": clear,
        "costs": depth.summary(tiles, centre, boxes, old, trial),
    }
    with (folder / FILE).open("xb") as out:
        out.write((json.dumps(doc, separators=(",", ":")) + "\n").encode())
    result.update(
        sha256=sha(folder / FILE),
        index_bytes=(folder / FILE).stat().st_size,
    )
    with (folder / "fit-v3.json").open("xb") as out:
        out.write((json.dumps(result, indent=2) + "\n").encode())
    return result


def study_folder(label):
    h.require(re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", label), "Wrong study folder")
    return h.OUT / label


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label")
    parser.add_argument("--base", default="depth02")
    args = parser.parse_args()
    base, folder = study_folder(args.base), study_folder(args.label)
    _, tiles, _, _ = h.registered()
    _, old = depth.old_plan(tiles)
    guard.prepare(folder, old, inputs(base, tiles))
    guard.certify(folder)
    result = generate(folder, base)
    print(result["sha256"], result["index_bytes"], result["costs"])
