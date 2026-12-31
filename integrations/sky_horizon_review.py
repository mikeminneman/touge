"""Exact V2 ray contacts and independent pose holdouts. No graphics runtime."""

import argparse
import json
import re
import subprocess

import numpy as np

from integrations import sky_horizon as h
from integrations import sky_horizon_depth as depth
from integrations import sky_horizon_probe as original
from integrations import sky_horizon_raster as raster
from integrations.growth_audit_source import SOURCE
from integrations.growth_audit_summit import SIGHT_PIN
from touge.project import sha

APPROVED = "85a17de602d417d8ffa16cb1f7fa6cdf2e7ffad7384cba64f87f27ea0ff57337"
SEAM = ((4000, 633, 204), (4000, 651, 198.4), (4550, 705, 151.4))


def protected(doc, tiles):
    """Check every corridor tile, including ones absent from both selection sets."""
    source = SOURCE / "sight.bin"
    h.require(sha(source) == SIGHT_PIN, "Changed protected rays")
    rays = np.fromfile(source, "<f8").reshape(100609, 2, 3)
    rays[:, :, 2] -= doc["origin"][2]
    origin = rays[:, 0]
    delta = rays[:, 1] - origin
    for tile in tiles:
        box = np.array(tile["box"])
        ids = np.flatnonzero(original.intersects(origin, delta, box))
        if not len(ids):
            continue
        eye = origin[ids, :2]
        offset = np.maximum(0, np.maximum(box[:2] - eye, eye - box[3:5]))
        h.require(
            (np.linalg.norm(offset, axis=1) < h.OLD_END - 20).all(),
            "Possible sightline hit",
        )
    return {"summit": 69960, "lake": 30649, "tested_tiles": len(tiles), "contacts": 0}


def probes(doc, tiles, old, mask):
    lookup = {t["id"]: i for i, t in enumerate(tiles)}
    points = [*original.POINTS, *SEAM]
    cams = json.loads(
        subprocess.check_output(
            [
                "node",
                "--input-type=module",
                "-e",
                original.SCRIPT,
                *[str(m) for m, _, _ in points],
            ],
            input=h.trace.packet(doc["drive"]),
        )
    )
    out = []
    for (m, x, y), camera in zip(points, cams, strict=True):
        band = int(np.floor(camera["guide"] / h.STEP + 0.5))
        contacts = []

        def witness(name, slot, v, f, t, distance, *, band=band, contacts=contacts):
            if name == "sky" or distance <= h.OLD_END:
                first = second = True
                cell = None
            elif slot in h.GROUND:
                i = lookup[name]
                first = bool(old[band, i])
                cell = int(raster.bins(v, f[None, :], name)[0])
                rows = mask[band, i]
                second = bool(
                    rows.any()
                    if distance <= 1260
                    else rows[cell // 16] & (1 << (cell % 16))
                )
            else:
                return
            contacts.append((round(float(t), 4), name, slot, cell, first, second))

        original.trace(doc, *original.ray(camera, x, y), witness=witness)
        contacts.sort()
        target = next((r for r in contacts if r[5]), None)
        previous = next((r for r in contacts if r[4]), None)
        h.require(target and target == contacts[0], "Missing nearest ground at seam")
        if (m, x, y) in SEAM:
            h.require(previous is None, "Stale seam control")
        out.append({"m": m, "x": x, "y": y, "old": previous, "selected": target})
    return out


def review(folder):
    file = folder / depth.FOLDER
    h.require(sha(file) == APPROVED, "Unregistered V2")
    doc, tiles, _, _ = h.registered()
    _, old = depth.old_plan(tiles)
    mask = depth.decode(json.loads(file.read_bytes()), tiles)
    return {
        "id": APPROVED,
        "views": probes(doc, tiles, old, mask),
        "clear": protected(doc, tiles),
    }


def holdout(folder):
    """Quarter-step cameras at native review size, unseen by either selection."""
    scene, tiles, _, _ = h.registered()
    source = depth.CAMERAS.replace("1964,h:1104,fx:982", "982,h:552,fx:491")
    source = source.replace("let m=0;m<=13550", "let m=12.5;m<=13562.5")
    cameras = json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", source],
            input=h.trace.packet(scene["drive"]),
        )
    )
    test = raster.render(folder, "quarter", cameras, len(tiles))
    box = np.array([t["box"] for t in tiles])
    _, old = depth.old_plan(tiles)
    mask = depth.decode(json.loads((folder / depth.FOLDER).read_bytes()), tiles)
    before = depth.missing(
        cameras, box, test, np.where(old[:, :, None], 65535, 0).astype("<u2"), old
    )
    after = depth.missing(cameras, box, test, mask, old)
    return {"v1": before, "v2": after}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("label")
    cli.add_argument("--holdout", action="store_true")
    args = cli.parse_args()
    label = args.label
    h.require(re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", label), "Wrong study folder")
    path = h.OUT / label
    data = review(path)
    if args.holdout:
        data["holdout"] = holdout(path)
        print(data["holdout"])
    (path / "probes-v2.json").write_bytes((json.dumps(data, indent=2) + "\n").encode())
    print(data["views"][-3:], data["clear"])
