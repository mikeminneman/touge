"""Read only the original procedural viewer trees and V9 review lenses."""

import json
import subprocess
from pathlib import Path

import numpy as np

from integrations import sky_bamboo as kit
from integrations import sky_bamboo_guard as guard
from integrations.growth_sites import require

HOME = kit.WORK / "lab/canopy"
BASE = "a56cc0ecde65b89edcda8cf77ef0b456aa653eb157dc0910c1d44deab0d0424e"
ATLAS = "00f2c31a5ba6203426fe07b8ed5afc4d253c5bfde027c915c40a3ccb58010c9b"
SHAPES = tuple(range(17, 23))
LEDGER = "8c2ea0f8a8097329cd2459bf51e853e171c7a39c1905f0e8a66eee63df74943f"


def node(js, src=b""):
    return subprocess.check_output(["node", "--input-type=module", "-e", js], input=src)


def meshes():
    kit.checked(Path("site/growth-crown.mjs"), BASE)
    js = """
import{crown}from"./site/growth-crown.mjs";
import{canopy}from"./site/sky-canopy.mjs";
const result=[];
for(let s=17;s<=22;s++) result.push([crown(s,0),canopy(s)]);
console.log(JSON.stringify(result));
"""
    return json.loads(node(js))


def arrays(mesh):
    v = np.array(mesh["vertices"], dtype="f4").reshape(-1, 6).astype(float)
    idx = np.asarray(mesh["indices"])
    require(idx.dtype.kind in "ui" and idx.ndim == 1, "Expected integer face indices")
    f = idx.astype(int).reshape(-1, 3)
    return v, f


def registry():
    doc = json.loads(kit.checked(kit.V9 / "index.json", kit.V9_SHA))
    packets = []
    for layer in ("parent", "proposal", "habitat"):
        for packet in doc[layer]["cells"]:
            if packet["trees"]:
                packets.append((layer, packet))
    require(
        len(packets) == 541 and len({p["file"] for _, p in packets}) == 541,
        "Missing tree packet",
    )
    binary = b"".join(guard.packet(p) for _, p in packets)
    rows = np.frombuffer(binary, guard.DTYPE)
    require(len(rows) == sum(p["n"] for _, p in packets) == 52761, "Shifted V9 roots")
    require(
        np.all((rows["flags"] & 3) == 2)
        and np.all(np.isin(rows["model"], np.arange(11, 24))),
        "Changed tree type",
    )
    return doc, packets, rows


def shapes(rows):
    even = (rows["seed"].astype(float) / 2**32).astype("f4") >= 0.5
    return 17 + 2 * np.searchsorted([15, 17], rows["model"], side="right") + even


def bounds(rows, origin):
    radius = rows["radius"].astype(float)
    height = rows["height"].astype(float)
    xyz = rows["xyz"].astype(float)
    xyz[:, 2] += origin[2]
    return xyz, radius, height


DECODE = """
import {readFileSync} from "node:fs";
import {roots} from "./site/growth-model.mjs";
import {species} from "./site/growth-crown.mjs";
import {canopyIndex} from "./site/sky-canopy.mjs";
const raw=readFileSync(0);
let start=raw.indexOf(10)+1;
const {packets,ranges}=JSON.parse(raw.subarray(0,start));
for(const [layer,p] of packets){
 const offset=raw.byteOffset+start;
 start+=p.size;
 const source=layer==="parent"?0:1;
 const r=roots(raw.buffer.slice(offset,offset+p.size),p,source,false,source?ranges:[]);
 const ids=new Int8Array(p.n);
 for(let n=0;n<p.n;n++){
  const i=n*16,j=species(r[i+13],r[i+3])*3;
  ids[n]=canopyIndex(j,p.file,n);
  if(canopyIndex(j+1,p.file,n)!==-1||canopyIndex(j+2,p.file,n)!==-1)throw Error("LOD leak");
 }
 process.stdout.write(Buffer.from(r.buffer));
 process.stdout.write(Buffer.from(ids.buffer));
}
if(start!==raw.length)throw Error("Unmatched packet");
"""


def readback(data, extra=None):
    """Compare WebGL input floats with independent binary decoding, including held rows."""
    doc, packets, rows = data[:3]
    ledger = json.loads(kit.checked(HOME / "rows.json", LEDGER))
    control = {key: (n, held) for key, n, held in ledger}
    require(len(control) == len(packets), "Missing canopy control")
    head = {"packets": packets, "ranges": doc["proposal"]["ranges"]}
    js = DECODE
    if extra is not None:
        js = js.replace(
            'import {canopyIndex} from "./site/sky-canopy.mjs";',
            'import {canopyFineIndex as canopyIndex} from "./site/sky-canopy-fine.mjs";',
        )
    buf = node(js, json.dumps(head).encode() + b"\n" + rows.tobytes())
    index = offset = 0
    keep = np.zeros(len(rows), bool)
    root_arrays = []
    choices = []
    for layer, p in packets:
        n, held = control[p["file"]]
        require(
            n == p["n"] and all(0 <= j < n for j in held) and held == sorted(set(held)),
            "Invalid exception",
        )
        span = slice(index, index + n)
        root_arrays.append(np.frombuffer(buf, "<f4", 16 * n, offset).reshape(n, 16))
        offset += 64 * n
        choices.append(np.frombuffer(buf, "i1", n, offset))
        offset += n
        keep[span][np.array(held, int)] = True
        index += n
    require(index == len(rows) and offset == len(buf), "Tree packet mismatch")
    seed = rows["seed"].astype(float) / 2**32
    expected = np.column_stack(
        [
            rows["xyz"],
            seed,
            rows["q"].astype(float) / 32767,
            rows["scale"],
            rows["radius"],
            rows["height"],
            rows["model"],
            rows["flags"] & 3,
        ]
    ).astype("<f4")
    require(
        np.array_equal(np.vstack(root_arrays)[:, :15], expected),
        "Tree pivot, pose or model changed",
    )
    if extra is not None:
        require(
            extra.shape == keep.shape and extra.dtype == bool,
            "Invalid additional exceptions",
        )
        keep |= extra
    want = np.where(keep, -1, shapes(rows) - 17)
    require(np.array_equal(want, np.concatenate(choices)), "Tree variant mismatch")
    return keep


def validate(s, ref, candidate):
    require(s in SHAPES, "Unknown tree shape")
    old, faces = arrays(ref)
    v, f = arrays(candidate)
    pine = s in (19, 20)
    leaves = 0 if pine else 3 + (s - 17) % 2
    stem = 6 if s >= 21 else 8
    n = 50 + 6 * leaves + 4 * (stem + 1)
    nf = 40 + 4 * leaves + 4 * stem
    require(
        np.array_equal(old[:n], v[:n]) and np.array_equal(faces[:nf], f[:nf]),
        "Changed tree base",
    )
    require(
        nf < len(f) <= 1240
        and len(v) > n
        and np.min(f[nf:]) >= n
        and np.array_equal(np.unique(f), np.arange(len(v)))
        and np.isfinite(v).all(),
        "Invalid topology",
    )
    require(
        np.max(np.linalg.norm(v[:, :2], axis=1)) <= 1.0000001
        and np.all((v[:, 2] >= -0.007001) & (v[:, 2] <= 1.0))
        and v[n:, 2].min() > 0.001,
        "Outside admitted volume",
    )
    tiles = np.floor(4 * v[:, 3:5])
    kind = (s - 17) // 2
    require(
        np.all((tiles >= 0) & (tiles <= 3)) and np.all(np.ptp(tiles[f], axis=1) == 0),
        "Atlas crossing",
    )
    require(
        np.all(
            np.where(
                tiles[:, 1] == 3,
                tiles[:, 0] == kind,
                (tiles[:, 1] == kind) & (tiles[:, 0] < 3),
            )
        ),
        "Wrong atlas family",
    )
    a, b, c = v[f, :3].transpose(1, 0, 2)
    require(
        np.min(np.linalg.norm(np.cross(b - a, c - a), axis=1)) > 1e-8, "Collapsed leaf"
    )
    return {
        "control": len(faces),
        "canopy": len(f),
        "radius": float(np.max(np.linalg.norm(v[:, :2], axis=1))),
        "height": float(v[:, 2].max()),
    }


if __name__ == "__main__":
    data = registry()
    verified = readback(data)
    result = [validate(s, *pair) for s, pair in zip(SHAPES, meshes(), strict=True)]
    print(len(verified), int(verified.sum()), result)
