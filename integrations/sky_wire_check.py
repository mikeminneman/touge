"""Independent projected area audit for the private cable coverage study.

The browser supplies the registered camera and selected record numbers. GEOS
clips the original quadrilaterals to exact 1x1 boxes and unions overlaps.
No lighting, depth occlusion, image export or browser rendering is involved.
"""

import argparse
import hashlib
import json
import zlib
from io import BytesIO

import numpy as np
import shapely as sh
from PIL import Image

from integrations import sky_canopy as art
from integrations import sky_wire as wire
from integrations.sky_transition import signature
from touge.acr import _require

SELECT = """
import {readFileSync} from "node:fs";
import {inflateSync} from "node:zlib";
import {createHash} from "node:crypto";
import {drive,viewpoint,sideDistance} from "./site/growth-model.mjs";
import {visible} from "./site/art-pass-model.mjs";
import {wireIndex,wireRecords,wireRanges,wireDigest} from "./site/sky-wire.mjs";
const base="site/generated/projects/skyline/growth/",study=".work/skyline/lab/wire/";
const digest=b=>createHash("sha256").update(b).digest("hex");
function checked(path,id){
 const b=readFileSync(path);
 if(digest(b)!==id)throw Error("Changed wire or terrain input");
 return b;
}
const doc=JSON.parse(checked(study+"lab-wire.json",wireDigest));
const meta=JSON.parse(checked(base+"index.json",doc.control));
function bytes(dir,r){
 const buf=checked(dir+r.file,r.file.slice(0,64));
 const raw=r.compressed?inflateSync(buf,{maxOutputLength:r.size}):buf;
 if(raw.length!==r.size||buf.length!==r.bytes)throw Error("Incomplete packet");
 return raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength);
}
const path=drive(bytes(base,meta.drive)),rows=wireRecords(bytes(study,doc.packet),doc.count);
const index=wireIndex(meta,doc),out=[];
for(const state of JSON.parse(readFileSync(0))){
 const v=viewpoint(path,state,state.w/state.h),ids=[];
 for(const tile of meta.terrain){
  const entry=index.get(tile.id);if(!entry||sideDistance(...v.eye.slice(0,2),entry.box)>150)continue;
  const [slot,n,count,...bb]=tile.parts.find(p=>p[0]===31);
  if(!visible([0,count,...bb],v.clip))continue;
  const split=wireRanges(entry,{slot,first:0,count},v,rows);
  if(split.regular.reduce((a,b)=>a+b[1],0)+12*split.selected.length!==count)
    throw Error("Missing original depth indices");
  ids.push(...split.selected.map(r=>r.index));
 }
 out.push({state,ids,pose:[...v.eye,...v.forward,...v.right,...v.up,v.tx,v.ty]});
}
console.log(JSON.stringify({out,file:doc.packet.file}));
"""


def cases():
    for group, locations, steps in [
        ("approaches", [3995, 4405, 4445], range(-3, 4)),
        ("other", [3430, 3970, 4220, 4500, 4750, 7500], [-6, 0, 7]),
    ]:
        for centre in locations:
            for step in steps:
                yield {
                    "group": group,
                    "m": centre + step * 20 / 24,
                    "yaw": 31,
                    "pitch": -7,
                    "lateral": -1.45,
                    "height": 1.4,
                    "fov": 81,
                    "w": 982,
                    "h": 552,
                }
    for m in [0, 2500, 3995, 4445, 5990, 8670, 11250, 13400]:
        yield {
            "group": "reverse",
            "m": m,
            "yaw": -150,
            "pitch": -5,
            "lateral": 1.45,
            "height": 1.2,
            "fov": 94,
            "w": 1408,
            "h": 792,
        }


def project(records, camera, w, h):
    """Project all four original positions into the framebuffer's pixel grid."""
    xyz = np.stack(
        [records[:, pos] for pos in [[0, 1, 2], [4, 5, 6], [4, 5, 7], [0, 1, 3]]],
        axis=1,
    )
    d = xyz - camera[:3]
    z = d @ camera[3:6]
    _require(np.all((z > 9) & (z < 70)), "Unprotected depth")
    return np.stack(
        [
            w * 0.5 * (1 + (d @ camera[6:9]) / z / camera[12]),
            h * 0.5 * (1 + (d @ camera[9:12]) / z / camera[13]),
        ],
        axis=-1,
    )


def integral(p):
    """Evaluate the shader's compact integral in 32-bit floating point."""
    x, y = p.astype("f4").transpose(2, 0, 1)
    b, c = np.roll(x, -1, axis=1), np.roll(y, -1, axis=1)
    left, right = x.clip(0, 1), b.clip(0, 1)
    slope = (c - y) / np.where(b == x, 1, b - x)
    fy, gy = y + (left - x) * slope, y + (right - x) * slope
    lo = np.minimum(fy, gy)
    hi = np.maximum(fy, gy)
    t, u = lo.clip(0, 1), hi.clip(0, 1)
    avg = (0.5 * (u * u - t * t) + np.maximum(hi - 1, 0)) / np.maximum(1e-7, hi - lo)
    avg = np.where(hi - lo < 1e-5, 0.5 * (t + u), np.where(lo >= 1, 1, avg))
    return np.abs(((right - left) * avg).sum(axis=1)).clip(0, 1)


def sample(p, x, y):
    """Accept either winding. Exactly one hit per pixel sample matters."""
    edge = np.roll(p, -1, axis=1) - p
    cross = edge[..., 0] * (y - p[..., 1]) - edge[..., 1] * (x - p[..., 0])
    return (cross >= 0).all(axis=1) | (cross <= 0).all(axis=1)


def reference(p, inv):
    """Union exact intersections at shared strip endpoints before measuring."""
    parts = sh.intersection(sh.polygons(p), sh.box(0, 0, 1, 1))
    result = np.bincount(inv, sh.area(parts))
    overlap = np.bincount(inv) > 1
    groups = {}
    for i in np.flatnonzero(overlap[inv]):
        groups.setdefault(inv[i], []).append(i)
    for pixel, ids in groups.items():
        result[pixel] = sh.area(sh.union_all(parts[ids]))
    return result


def pixels(q, w, h):
    """Build a list of candidate fragment invocations, including empty support."""
    lo = np.floor(q.min(axis=1)).astype(int).clip([0, 0], [w, h])
    hi = np.ceil(q.max(axis=1)).astype(int).clip([0, 0], [w, h])
    size = hi - lo
    area = np.prod(size, axis=1)
    n = int(area.sum())
    _require(n < 1_000_000, "Excessive support")
    if n == 0:
        return None
    k = np.repeat(np.arange(len(area)), area)
    seq = np.arange(n) - (area.cumsum() - area)[k]
    x = lo[k, 0] + seq % size[k, 0]
    y = lo[k, 1] + seq // size[k, 0]
    _, inv = np.unique(y * w + x, return_inverse=True)
    return q[k] - np.column_stack([x, y])[:, None, :], inv.ravel()


def evaluate(p, inv):
    truth = reference(p, inv)

    def combine(q):
        out = np.ones(len(truth))
        np.multiply.at(out, inv, 1 - q)
        return 1 - out

    centre = combine(sample(p, 0.5, 0.5))
    rotated = (
        sum(
            combine(sample(p, u / 8, v / 8))
            for u, v in [(3, 1), (7, 3), (1, 5), (5, 7)]
        )
        / 4
    )
    blended = combine(integral(p))

    def measure(q):
        e = q - truth
        return [
            np.abs(e).sum(),
            e.sum(),
            np.count_nonzero((q < 0.01) & (truth > 0.15)),
            np.abs(e).max(),
        ]

    return np.array([measure(v) for v in (centre, rotated, blended)]), float(
        truth.sum()
    )


def read(views):
    plan = json.loads(art.node(SELECT, wire.gv.encode(views)))
    data = (wire.OUTPUT / plan["file"]).read_bytes()
    _require(
        hashlib.sha256(data).hexdigest() == plan["file"][:64], "Changed cable packet"
    )
    records = np.frombuffer(zlib.decompress(data), dtype="<f4").reshape(-1, 11)
    return plan["out"], records


def run():
    plan, records = read(list(cases()))
    groups = {}
    for item in plan:
        state = item["state"]
        group = groups.setdefault(state["group"], [])
        group.append(None)
        if not item["ids"]:
            continue
        w, h = state["w"], state["h"]
        q = project(records[item["ids"]], np.asarray(item["pose"]), w, h)
        pairs = pixels(q, w, h)
        if pairs is not None:
            group[-1] = evaluate(*pairs)
    result = {}
    for name, values in groups.items():
        used = [v for v in values if v is not None]
        data, areas = zip(*used, strict=True)
        size = sum(areas)
        output = {"frames": len(values), "active": len(used), "area_px": size}
        for i, key in enumerate(["centre", "rotated4", "analytic"]):
            q = np.stack(data)[:, i, :]
            output[key] = {
                "absolute_ratio": q[:, 0].sum() / size,
                "signed_ratio": q[:, 1].sum() / size,
                "missed": int(q[:, 2].sum()),
                "peak_error": q[:, 3].max(),
            }
        result[name] = output
    return result


CAPTURE_PIN = "72fb72554c4413e6f02811f99ea579544a34487de405848ad5cfe1ffd81096e8"
CAPTURE_IDS = (4445, 3995, 4405, 330, 7495, 13550, 6, 8520, 11970, 13150, 6450, 11250)


def first_outside(a, b, q):
    """Count changes outside the projected polygons at the exact framebuffer size."""
    _require(
        a.shape == b.shape and a.ndim == 3 and a.shape[2] == 3, "Mismatched wire images"
    )
    delta = np.abs(a.astype(np.int16) - b).max(axis=-1)
    y, x = np.where(delta > 0)
    if not len(x):
        return 0, 0, 0
    px = np.column_stack([x, a.shape[0] - 1 - y])
    lower, upper = np.floor(q.min(axis=1)), np.ceil(q.max(axis=1))
    matched = np.zeros(len(px), bool)
    for k in range(0, len(px), 1024):
        subset = px[k : k + 1024]
        owners, edges = np.where(
            ((subset[:, None] >= lower) & (subset[:, None] < upper)).all(2)
        )
        if not len(edges):
            continue
        areas = sh.area(
            sh.intersection(
                sh.polygons(q[edges] - subset[owners, None, :]), sh.box(0, 0, 1, 1)
            )
        )
        matched[k + owners[areas > 0]] = True
    return len(x), int((~matched).sum()), int(delta.max())


def captures():
    folder = wire.OUTPUT.parent / "wire1"
    files = {
        k: (folder / k).read_bytes()
        for k in [
            "stats.json",
            *(f"{i}-{m}.png" for i in range(3) for m in CAPTURE_IDS),
        ]
    }
    _require(signature(files) == CAPTURE_PIN, "Changed wire screenshots")
    rows = json.loads(files["stats.json"])
    _require(len(rows) == 3 * len(CAPTURE_IDS), "Incomplete hardware check")
    views = []
    for m in CAPTURE_IDS:
        # The private capture uses index 6 to select the Fuji preset.
        views.append(
            {
                "id": m,
                "m": 3430 if m == 6 else m,
                "yaw": 33 if m == 6 else 31,
                "pitch": 2 if m == 6 else -7,
                "lateral": -1.45,
                "height": 1.4,
                "fov": 81,
                "w": 1002,
                "h": 564,
            }
        )
    plan, records = read(views)
    result = []
    for item in plan:
        state = item["state"]
        m = state["id"]
        a, b, c = [
            {key: value for key, value in row.items() if key != "j"}
            for row in rows
            if row["i"] == m
        ]
        _require(
            a == c and all(a[k] == b[k] for k in a if k not in ("calls", "t")),
            "Unstable plant or draw controls",
        )
        _require(b["t"] - a["t"] == 2 * len(item["ids"]), "Unexpected wire draw count")
        rgb = []
        for j in range(3):
            with Image.open(BytesIO(files[f"{j}-{m}.png"])) as im:
                _require(
                    im.format == "PNG" and im.size == (1002, 564),
                    "Changed wire viewport",
                )
                rgb.append(np.asarray(im.convert("RGB")))
        _require(np.array_equal(rgb[0], rgb[2]), "Changed baseline on restore")
        q = project(records[item["ids"]], np.asarray(item["pose"]), 1002, 564)
        changed, outside, peak = first_outside(*rgb[:2], q)
        _require(not outside, "Cable change outside projected footprint")
        result.append(
            {
                "m": state["m"],
                "quads": len(q),
                "extra_calls": b["calls"] - a["calls"],
                "changed": changed,
                "outside": outside,
                "peak": peak,
            }
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--captures", action="store_true")
    print(json.dumps(captures() if parser.parse_args().captures else run(), indent=2))
