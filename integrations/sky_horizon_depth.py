"""Second optional horizon index. CPU depth sampling selects original faces."""

import argparse
import json
import re
import subprocess

import numpy as np
from scipy.ndimage import maximum_filter

from integrations import sky_horizon as h
from integrations import sky_horizon_raster as raster
from integrations.sky_horizon_probe import PIN
from touge.project import sha

CAMERAS = r"""import {viewpoint,drive} from "./site/growth-model.mjs";
import {readFileSync} from "node:fs";
const b=readFileSync(0),d=drive(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));
let results=[];
for(const [yaw,pitch,fov,lateral] of [[-31,-7,94,-1.45],[31,-7,94,-1.45],[0,-4,81,-1.45],[180,-4,81,1.45],[180,-7,94,1.45]]){
 for(let m=0;m<=13550;m+=50){
   const v=viewpoint(d,{m,yaw,pitch,fov,height:1.4,lateral},982/552);
   results.push({...v,w:1964,h:1104,fx:982/v.tx,yaw,pitch,fov,lateral,m});
 }
}
console.log(JSON.stringify(results));"""
PANORAMA = r"""import {viewpoint,drive} from "./site/growth-model.mjs";
import {readFileSync} from "node:fs";
const b=readFileSync(0),d=drive(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));
const poses=[];
for(let m=0;m<=13575;m+=25){
 const lateral=m%50===0?-1.45:1.45;
 const p=viewpoint(d,{m,yaw:0,pitch:0,fov:90,height:1.65,lateral},4);
 for(const [x,y] of [[1,0],[-1,0],[0,1],[0,-1]]){
  poses.push({w:2052,h:512,fx:1024,eye:p.eye,forward:[x,y,0],right:[y,-x,0],up:[0,0,1],m,lateral,guide:p.guide});
 }
}
console.log(JSON.stringify(poses));"""
FOLDER = "lab-horizon-v2.json"


def poses(drive):
    def generate(script):
        return json.loads(
            subprocess.check_output(
                ["node", "--input-type=module", "-e", script], input=drive
            )
        )

    samples, whole = generate(CAMERAS), generate(PANORAMA)
    h.require(len(samples) == 1360 and len(whole) == 2176, "Missing camera samples")
    return samples, whole


def sample(label):
    h.require(re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", label), "Use a fresh local label")
    folder = h.OUT / label
    doc, tiles, sky, _ = h.registered()
    matched, whole = poses(h.trace.packet(doc["drive"]))
    folder.mkdir(parents=True, exist_ok=False)
    raster.build(folder)
    raster.geometry(folder / "world.bin", tiles, sky)
    (folder / "views.json").write_bytes(
        json.dumps(matched + whole, separators=(",", ":")).encode()
    )
    raster.render(folder, "sample", matched, len(tiles))
    raster.render(folder, "whole", whole, len(tiles))
    script = CAMERAS.replace("1964,h:1104,fx:982", "982,h:552,fx:491")
    for name, source in [
        ("centre", script),
        ("unseen", script.replace("let m=0;m<=13550", "let m=25;m<=13575")),
    ]:
        views = json.loads(
            subprocess.check_output(
                ["node", "--input-type=module", "-e", source],
                input=h.trace.packet(doc["drive"]),
            )
        )
        (folder / f"{name}.json").write_bytes(
            json.dumps(views, separators=(",", ":")).encode()
        )
        raster.render(folder, name, views, len(tiles))


def ranges(poses, boxes):
    """Pool actual nearest hits on the original 8 m face-centroid lattice."""
    eye = np.array([p["eye"] for p in poses])
    bands = np.floor(np.array([p["guide"] for p in poses]) / h.STEP + 0.5).astype(int)
    distance = np.linalg.norm(
        np.maximum(
            0,
            np.maximum(
                boxes[None, :, :2] - eye[:, None, :2],
                eye[:, None, :2] - boxes[None, :, 3:5],
            ),
        ),
        axis=-1,
    )
    return bands, distance


def cells_for(hits):
    """Each raster record is one sample count plus 256 bits in row-major order."""
    return np.ascontiguousarray(hits[..., 1:]).view("<u2")


def visibility(shape, poses, boxes, counts, delay=1, radius=2):
    """Pad each witness in route distance, then in XY within its signed source tile."""
    band, distance = ranges(poses, boxes)
    h.require(
        distance.max() < 10000 and counts.shape == (len(poses), len(boxes), 9),
        "Wrong V9 extent",
    )
    p, t = np.nonzero((distance > h.OLD_END - 70) & (counts[:, :, 0] > 0))
    flags = np.zeros((*shape, 16), "<u2")
    np.bitwise_or.at(flags, (band[p], t), cells_for(counts[p, t]))
    padded = np.zeros_like(flags)
    for shift in range(-delay, delay + 1):
        padded |= flags[np.clip(np.arange(len(flags)) + shift, 0, len(flags) - 1)]
    a, b = np.nonzero(padded.any(2))
    rows = np.unpackbits(padded[a, b].view("u1"), axis=1, bitorder="little").reshape(
        -1, 16, 16
    )
    extended = maximum_filter(
        rows, size=(1, 2 * radius + 1, 2 * radius + 1), mode="nearest"
    )
    padded[a, b] = (
        np.packbits(extended, axis=2, bitorder="little").view("<u2").reshape(-1, 16)
    )
    h.require(not np.any(flags & ~padded), "Lost captured terrain")
    return padded


def missing(poses, boxes, counts, mask, old):
    band, distance = ranges(poses, boxes)
    p, t = np.nonzero((distance > h.OLD_END) & (counts[:, :, 0] > 0))
    retained = mask[band[p], t].copy()
    # The near streamer lends the original untrimmed geometry for 40 m.
    retained[(distance[p, t] <= 1260) & retained.any(1)] = 65535
    lost = (cells_for(counts[p, t]) & ~retained).any(1)
    original = old[band[p], t]
    return {
        "poses": len(poses),
        "visible_tile_pairs": len(p),
        "old_pairs": int(original.sum()),
        "misses": int(lost.sum()),
        "v1_misses": int((lost & original).sum()),
        "max_samples_in_missing_pair": int(counts[p[lost], t[lost], 0].max(initial=0)),
    }


def old_plan(tiles):
    source = h.OUT / "original02/lab-horizon.json"
    h.require(sha(source) == PIN, "First study changed")
    doc = json.loads(source.read_bytes())
    h.verify(doc, tiles)
    order = {t["id"]: i for i, t in enumerate(tiles)}
    old = np.zeros((len(doc["adjacent"]), len(tiles)), bool)
    for i, ids in enumerate(doc["adjacent"]):
        old[i, [order[doc["tiles"][j]["id"]] for j in ids]] = True
    return doc, old


def digest_inputs(folder):
    return {
        k: sha(folder / k)
        for k in ("world.bin", "views.json", "sample.hits", "whole.hits")
    }


def observed(folder, key):
    names = ["sample", "whole"] if key == "views" else [key]
    data = json.loads((folder / f"{key}.json").read_bytes())
    chunks = [
        np.fromfile(folder / (name + ".hits"), "<i4").reshape(-1, 282, 9)
        for name in names
    ]
    hits = np.concatenate(chunks)
    h.require(
        hits.shape == (len(data), 282, 9)
        and np.array_equal(hits[:, :, 0] > 0, hits[:, :, 1:].any(2)),
        "Bad hit registry",
    )
    return data, hits


def record(original, tiles, mask):
    """Deduplicate repeated 16-row masks without changing source byte spans."""
    keep = mask.any((0, 2))
    use = mask[:, keep]
    selected = use.any(2)
    unique, ids = np.unique(use[selected], axis=0, return_inverse=True)
    ref = np.zeros(selected.shape, int)
    ref[selected] = ids
    doc = dict(original)
    doc.update(
        schema=2,
        predecessor=PIN,
        lookahead=10000,
        cell=8,
        tiles=[h.index_row(tiles[i]) for i in np.flatnonzero(keep)],
        adjacent=[np.flatnonzero(s).tolist() for s in selected],
        windows=[r[s].tolist() for r, s in zip(ref, selected, strict=True)],
        masks=unique.tolist(),
    )
    h.verify(doc, tiles)
    h.require(np.array_equal(decode(doc, tiles), mask), "Lost face groups")
    return doc


def decode(doc, tiles):
    order = {t["id"]: i for i, t in enumerate(tiles)}
    mask = np.zeros((282, len(tiles), 16), "<u2")
    h.verify(doc, tiles)
    lookup = np.asarray(doc["masks"])
    h.require(
        lookup.ndim == 2
        and lookup.dtype.kind in "ui"
        and len(lookup) > 0
        and lookup.shape[1] == 16
        and (lookup >= 0).all()
        and (lookup < 65536).all()
        and lookup.any(1).all(),
        "Invalid horizon mask",
    )
    h.require(
        len(doc["adjacent"]) == 282 and len(doc["windows"]) == 282,
        "Unregistered horizon guide",
    )
    used = set()
    for k, (selected, windows) in enumerate(
        zip(doc["adjacent"], doc["windows"], strict=True)
    ):
        for i, w in zip(selected, windows, strict=True):
            h.require(
                type(w) is int and 0 <= w < len(lookup), "Horizon mask outside register"
            )
            used.add(w)
            mask[k, order[doc["tiles"][i]["id"]]] = lookup[w]
    h.require(len(used) == len(lookup), "Unused horizon masks")
    return mask


def summary(tiles, poses, boxes, old, mask):
    """Frustum and borrowed-geometry cost estimate matching the V9 viewer."""
    parts = []
    for i, t in enumerate(tiles):
        for part, xyz, f, _ in h.parts(t, h.trace.packet(t)):
            if part[0] in h.GROUND:
                counts = np.bincount(raster.bins(xyz, f, t["id"]), minlength=256)
                parts.append((i, counts, part[3:]))
    ids = np.array([p[0] for p in parts])
    freq = np.array([p[1] for p in parts])
    extent = np.array([p[2] for p in parts])
    trimmed = np.zeros((len(old), len(parts)), int)
    active = mask.any(2)
    for i in range(len(tiles)):
        ix = np.flatnonzero(active[:, i])
        bits = np.unpackbits(mask[ix, i].view("u1"), axis=1, bitorder="little")
        trimmed[np.ix_(ix, ids == i)] = bits @ freq[ids == i].T
    intact = freq.sum(1)
    band, dist = ranges(poses, boxes)
    costs = []
    for pose, k, row in zip(poses, band, dist, strict=True):
        shown = row[ids] > h.OLD_END
        for a, b, c, d, x, y, z in pose["clip"]:
            shown &= (
                a * extent[:, x - 2] + b * extent[:, y - 2] + c * extent[:, z - 2] + d
                >= -0.05
            )
        initial = intact * (shown & old[k, ids])
        revised = np.where(row[ids] <= 1260, intact, trimmed[k]) * (
            shown & active[k, ids]
        )
        costs.append(
            [initial.sum(), revised.sum(), (initial > 0).sum(), (revised > 0).sum()]
        )

    def stats(v):
        return {
            "mean": round(float(v.mean()), 1),
            "peak": int(v.max()),
            "p90": int(np.percentile(v, 90)),
            "views": int((v > 0).sum()),
        }

    counts = np.array(costs)
    keys = ("original", "revised", "original_calls", "revised_calls")
    return {
        label: dict(zip(keys, map(stats, arr.T), strict=True))
        for label, arr in [
            ("paired94", counts[:544]),
            ("forward81", counts[544:816]),
            ("reverse81", counts[816:1088]),
            ("reverse94", counts[1088:1360]),
        ]
    }


def generate(folder):
    _, tiles, _, _ = h.registered()
    original, old = old_plan(tiles)
    box = np.array([t["box"] for t in tiles])
    projected, counts = observed(folder, "views")
    centre, cc = observed(folder, "centre")
    held, hc = observed(folder, "unseen")
    first = visibility(old.shape, projected, box, counts)
    selected = visibility(
        old.shape, projected + centre + held, box, np.concatenate([counts, cc, hc])
    )
    checks = {}
    for k, camera, hits in [
        ("full", projected, counts),
        ("centre", centre, cc),
        ("offset25", held, hc),
    ]:
        checks[k] = {
            "initial": missing(camera, box, hits, first, old),
            "final": missing(camera, box, hits, selected, old),
        }
        h.require(checks[k]["final"]["misses"] == 0, "Omitted samples")
    doc = record(original, tiles, selected)
    with (folder / FOLDER).open("xb") as out:
        out.write((json.dumps(doc, separators=(",", ":")) + "\n").encode())
    costs = summary(tiles, centre, box, old, selected)
    receipt = {
        "sha256": sha(folder / FOLDER),
        "index_bytes": (folder / FOLDER).stat().st_size,
        "tiles": len(doc["tiles"]),
        "groups": len(doc["masks"]),
        "checks": checks,
        "costs": costs,
        "sources": digest_inputs(folder),
    }
    receipt["sources"].update(
        {
            f: sha(folder / f)
            for f in ("centre.json", "centre.hits", "unseen.json", "unseen.hits")
        }
    )
    (folder / "visibility.json").write_bytes(
        (json.dumps(receipt, indent=2) + "\n").encode()
    )
    print(receipt["sha256"], receipt["index_bytes"], costs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("label")
    name = cli.parse_args().label
    sample(name)
    generate(h.OUT / name)
