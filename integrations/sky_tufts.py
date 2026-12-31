"""Prove the WebGL tuft option on the private 4.201 V7 draw packets.

Use the unmodified V9 road rays and the V7 registered plant cylinders. All
sizes are metres, local E,S,U before placement and E,N,U afterwards. The
road rays alone use absolute survey Z. Nothing is written to the viewer.
"""

import argparse
import json
import subprocess

import numpy as np
from scipy.spatial import ConvexHull

from integrations import growth_surface, sector_c_sites
from integrations import sky_wind_pins as wind
from touge.acr import _require
from touge.project import sha

LAB = wind.src.WORK / "lab/tufts"
ELIGIBLE = (26, 27, 28, 0, 2)
LIMIT = 0.014
# The second study inherits the first study's unresolved contacts and
# identifies two further roots at 7,400 and 7,800 m.
SECOND = {(0, 746428736), (27, 1600711040)}
LOADER = """
import {tuftProfiles,tuftMesh,tuftGLSL,tuftHolds} from "./site/sky-tufts.mjs";
import {windPins} from "./site/sky-wind-pins.mjs";
import {bladeTuft} from "./site/sky-blades.mjs";
import fs from "node:fs";
const models=JSON.parse(fs.readFileSync(0,"utf8"));
const fine=process.argv.includes("fine");
const kit=Object.fromEntries(tuftProfiles.map(([m])=>[m,tuftMesh(models[m],m,fine)]));
const held=Object.fromEntries([...windPins].map(([k,v])=>[k,[...v]]));
const extra=[...tuftHolds].flatMap(([m,v])=>[...v].map(seed=>[m,seed]));
process.stdout.write(JSON.stringify({kit,held,extra,glsl:tuftGLSL,old:bladeTuft(models[26])}));
"""


def overlay_holds(rows, extra):
    seeds = rows["seed"].astype("<f4").astype(float)
    held = np.zeros(len(rows), bool)
    for model, seed in extra:
        match = (rows["model"] == model) & (seeds == seed)
        _require(match.sum() == 1 and not held[match].any(), "Non-unique tuft hold")
        held |= match
    return held


def read(before=False, fine=False):
    """Retain the exact GPU order and frozen sign bits in a separate mask."""
    web = wind.WEB
    _require(sha(web / "index.json") == wind.PROFILE["index"], "Changed V7 viewer")
    meta = json.loads((web / "index.json").read_bytes())
    original = (
        json.loads(wind.packet(web, meta["lod"]))
        + [None] * 18
        + json.loads(wind.packet(web, meta["mats"]["lod"]))
    )
    kit = {i: original[i][0] for i in ELIGIBLE}
    data = json.loads(
        subprocess.run(
            [
                "node",
                "--input-type=module",
                "-e",
                LOADER,
                "--",
                "fine" if fine else "mixed",
            ],
            input=json.dumps(kit).encode(),
            capture_output=True,
            check=True,
        ).stdout
    )
    _require(
        set(map(int, data["kit"])) == set(ELIGIBLE) and "slack=.014*" in data["glsl"],
        "Changed candidate models or movement",
    )
    cells = meta["proposal"]["cells"]
    rows = np.concatenate(
        [np.frombuffer(wind.packet(web, c), wind.INSTANCE) for c in cells]
    )
    pinned = np.zeros(len(rows), bool)
    start = 0
    for c in cells:
        ids = data["held"].get(c["file"], [])
        if ids:
            _require(all(0 <= i < c["n"] for i in ids), "Unregistered wind hold")
            pinned[start + np.asarray(ids)] = True
        start += c["n"]
    _require(
        len(rows) == start == 1216033 and pinned.sum() == 2518,
        "Missing roots or changed holds",
    )
    extra = overlay_holds(rows, data["extra"])
    _require(extra.sum() == 11 and not (extra & pinned).any(), "Changed tuft holds")
    first = {tuple(s) for s in data["extra"]} - SECOND
    _require(len(first) == 9, "Changed second pass")
    if before:
        data["extra"] = SECOND if fine else first
        if fine:
            pinned |= overlay_holds(rows, first)
    else:
        pinned |= extra
    return meta, rows, pinned, kit, data


def fan(raw):
    attr = np.asarray(raw["vertices"], "<f4").reshape(-1, 6).astype(float)
    faces = np.asarray(raw["indices"], int).reshape(-1, 3)
    _require(
        len(attr) > 0
        and np.isfinite(attr).all()
        and 0 <= faces.min()
        and faces.max() < len(attr)
        and len(np.unique(faces)) == len(attr),
        "Incomplete plume",
    )
    a, b, c = attr[faces, :3].transpose(1, 0, 2)
    _require(
        np.all(np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-8),
        "Degenerate plume",
    )
    return attr[:, :3], faces


def validate(original, points, faces):
    """The affine map followed by a rotation preserves a convex enclosure.

    The wind limiter multiplies the local cap by the smallest of the three
    instance scales. Even its largest inverse transform fits this local ball.
    """
    hull = ConvexHull(original).equations
    slack = -(points @ hull[:, :3].T + hull[:, 3]).max(1)
    feet = points[:, 2] < 0
    _require(
        feet.any()
        and (~feet).any()
        and np.allclose(points[feet, 2], original[:, 2].min(), atol=1e-7, rtol=0)
        and slack[feet].min() >= -1e-7,
        "Detached basal point",
    )
    margin = slack[~feet].min()
    _require(margin > LIMIT + 0.006, "Insufficient 3-D wind reserve")
    # Every connected component must have a foot. Merely staying inside a
    # plant envelope is insufficient to prevent free-floating leaf tips.
    attached = feet.copy()
    while True:
        count = attached.sum()
        attached[faces[attached[faces].any(1)]] = True
        if attached.sum() == count:
            break
    _require(attached.all(), "Unrooted leaf")
    return float(margin), np.unique(points[feet], axis=0)


def contact(rows, feet, query):
    """Every distinct basal point must be behind the signed terrain."""
    minimum = np.inf
    for offset in range(0, len(rows), 16384):
        part = rows[offset : offset + 16384]
        p = wind.oriented(part, feet)[1] + part["xyz"][:, None]
        h = query(p[:, :, :2].reshape(-1, 2)).reshape(p.shape[:2])
        depth = h - p[:, :, 2]
        _require(
            np.isfinite(depth).all() and depth.min() >= 0.001,
            "Unknown or exposed tuft foot",
        )
        minimum = min(minimum, float(depth.min()))
    return minimum


def in_range(model, seed, distance, pad=0.005):
    reach = 22 if model in (0, 2, 27) else 18
    return distance < reach - 3 * seed + pad


def test_lines(model, rows, pinned, points, faces, rays, hits, up):
    """Test every face against open rays even behind other foliage."""
    line, index = hits.T
    p = rows[index]
    d = np.linalg.norm(p["xyz"] + [0, 0, up] - rays[line, 0], axis=1)
    keep = (
        (p["model"] == model)
        & ~pinned[index]
        & in_range(model, p["seed"] / 4294967296, d)
    )
    active = hits[keep]
    for offset in range(0, len(active), 64):
        line, index = active[offset : offset + 64].T
        inst = rows[index]
        eye, end = rays[line].transpose(1, 0, 2)
        _, world, s = wind.oriented(inst, points)
        sweep = LIMIT * s[:, :3].min(1)[:, None] * (points[:, 2] >= 0)
        collision = wind.possible(
            world + (inst["xyz"] + [0, 0, up] - eye)[:, None], faces, end - eye, sweep
        )
        _require(not collision.any(), "Possible open road obstruction")
    return len(active)


def proof(fine=False):
    folder = LAB / "fine" if fine else LAB
    folder.mkdir(exist_ok=True, parents=True)
    meta, rows, pinned, kit, data = read(fine=fine)
    up = meta["origin"][2]
    name, raw_sha, bound_sha = wind.PROFILE["layers"]["proposal"]
    root = wind.src.ROOT / name
    _require(
        sha(root / "declared.bin") == raw_sha and sha(root / "bounds.bin") == bound_sha,
        "Changed plant extents",
    )
    bounds = wind.register(
        rows,
        np.fromfile(root / "declared.bin", "<f8").reshape(-1, 5),
        np.fromfile(root / "bounds.bin", "<f8").reshape(-1, 5),
        up,
    )
    rays, total = wind.endpoints(wind.LAB / "probe", wind.PROFILE, False)
    ix = np.flatnonzero(np.isin(rows["model"], ELIGIBLE))
    hits = wind.broad_phase(rays, bounds[ix])
    hits[:, 1] = ix[hits[:, 1]]
    result = {
        "frame": meta["frame"],
        "mesh": meta["mesh"],
        "index": wind.PROFILE["index"],
        "line_count": total,
        "open_lines": len(rays),
        "extra_holds": len(data["extra"]),
        "models": {},
    }
    with growth_surface.open_surface(
        sector_c_sites.display(), folder / "sampler"
    ) as query:
        for m, original in kit.items():
            pts, faces = fan(data["kit"][str(m)])
            margin, feet = validate(wind.shape(original)[0], pts, faces)
            chosen = rows["model"] == m
            active = chosen & ~pinned
            depth = contact(rows[active], feet, query)
            # Testing the original LOD0 hull also proves the smaller tuft
            # volume for all three instance LOD choices without round trips.
            wind.check_sizes(rows[active], bounds[active], {m: [original] * 3}, up)
            count = test_lines(m, rows, pinned, pts, faces, rays, hits, up)
            result["models"][str(m)] = {
                "eligible": int(active.sum()),
                "held": int((chosen & pinned).sum()),
                "faces": len(faces),
                "feet": int(len(feet) * active.sum()),
                "min_depth_m": depth,
                "wind_clearance_m": margin - LIMIT,
                "open_ray_candidates": count,
            }
            print(m, result["models"][str(m)], flush=True)
    out = folder / "proof.json"
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n")
    print(sha(out))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fine", action="store_true", help="Alternate tapered leaf geometry"
    )
    proof(parser.parse_args().fine)


if __name__ == "__main__":
    main()
