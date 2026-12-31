"""Approximate leaf-card range in private, registered V9 camera captures.

Reuse the browser's deterministic species, LOD selection, root projection and
crown mesh. Trace opaque terrain and whole leaf cards. Transparent spaces
within each card and all ground-cover packets are deliberately excluded from
this diagnostic, so it estimates possible tree distance, never exact coverage.
"""

import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

from integrations import growth_ridge_trace as trace
from integrations import sky_distance_raster as raster
from scripts.ground_survey import require
from touge.project import sha

HOME = Path(".work/skyline/lab/foliage")
VIEWS = (6, 15, 13, 9, 12, 0, 3, 7, 10, 14, 16, 17)
SIZE = (1002, 564)
LAYERS = {
    "parent": "442042375428d5cee6faf6214be882911e01b39cbc4d65fbcb0b8a91504ebab3",
    "proposal": "76ff13318a46191e30b968bc4a5a82c3df3da0c8b789e05582979524edcbedd5",
}
SOURCES = {
    "growth-crown.mjs": "a56cc0ecde65b89edcda8cf77ef0b456aa653eb157dc0910c1d44deab0d0424e",
    "growth-plants.mjs": "14ab1ce7c8791aa610761a1fb3f8b8e2763b0861b5d05a4b969041e6aef0677e",
    "stage-model.mjs": "90579d4ff78e78a9e3783378abae925345c12471a0c8faa88b44edeee400f052",
}

CARDS = r"""
import {readFileSync} from "node:fs";
import {drive,viewpoint,roots,stations} from "./site/growth-model.mjs";
import {selection} from "./site/growth-plants.mjs";
import {crown} from "./site/growth-crown.mjs";
const input=readFileSync(0);
let i=input.indexOf(10)+1;
const {width,height,view,route,packets,ranges}=JSON.parse(input.subarray(0,i));
const read=k=>{const at=input.byteOffset+i;i+=k;return input.buffer.slice(at,at+k)};
const [,m,yaw,pitch]=stations[view],camera={m,yaw,pitch,fov:81,height:1.4,lateral:-1.45};
const pose=viewpoint(drive(read(route)),camera,width/height);
const kits=new Map(),blocks=[],parts=[];
let count=0;
for(const [which,p] of packets){
  const cuts=which===1?ranges:[];
  const r=roots(read(p.size),p,which,false,cuts);
  for(let j=0;j<r.length;j+=16){
    const id=selection(pose,r,j,false,cuts,true);
    if(id<0)continue;
    if(!kits.has(id)){
      const mesh=crown(Math.floor(id/3),id%3);
      // Exclude trunk faces. Interpolated UV.y >= .75 is always bark.
      const verts=new Float32Array(mesh.vertices),idx=[];
      for(let k=0;k<mesh.indices.length;k+=3){
        if(verts[mesh.indices[k]*6+4]<.75)idx.push(...mesh.indices.slice(k,k+3));
      }
      kits.set(id,[verts,Buffer.from(new Uint32Array(idx).buffer)]);
    }
    const [v,idx]=kits.get(id);
    const n=v.length/6,buf=Buffer.alloc(28*n);
    const angle=6.283185*r[j+3],sn=Math.sin(angle),cs=Math.cos(angle);
    const R=r[j+11],H=r[j+12];
    for(let k=0,b=0;k<v.length;k+=6,b+=28){
      const x=sn*v[k]-cs*v[k+1],y=cs*v[k]+sn*v[k+1],z=v[k+2];
      buf.writeFloatLE(r[j]+R*x,b);buf.writeFloatLE(r[j+1]+R*y,b+4);
      buf.writeFloatLE(r[j+2]+H*z,b+8);
      buf.writeFloatLE(z,b+16);buf.writeFloatLE(r[j+2],b+20);
    }
    parts.push([100+r[j+13],n,idx.length/4]);
    blocks.push(buf,idx);count++;
  }
}
if(i!==input.length)throw Error("Tree packet remainder");
process.stdout.write(JSON.stringify({camera,parts,count})+"\n");
process.stdout.write(Buffer.concat(blocks));
"""


def node(program, meta, blocks):
    return subprocess.check_output(
        ["node", "--input-type=module", "-e", program],
        input=b"".join(
            [json.dumps(meta, separators=(",", ":")).encode(), b"\n", *blocks]
        ),
    )


def registered_layers():
    for name, pin in SOURCES.items():
        require(sha(Path("site") / name) == pin, "Changed crown source")
    doc = trace.control()
    for layer, pin in LAYERS.items():
        record = doc[layer]
        key = hashlib.sha256(
            json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        require(key == pin, "Changed plant release")
    return doc


def registered():
    doc = registered_layers()
    packets = []
    blocks = []
    for i, layer in enumerate(LAYERS):
        for p in doc[layer]["cells"]:
            if p["trees"]:
                packets.append([i, p])
                blocks.append(trace.packet(p))
    return doc, trace.packet(doc["drive"]), packets, blocks


def ranges(data, index):
    doc, guide, packets, trees = data
    width, height = SIZE
    require(index in VIEWS, "Unregistered view")
    raw = node(
        CARDS,
        {
            "width": width,
            "height": height,
            "view": index,
            "route": len(guide),
            "packets": packets,
            "ranges": doc["proposal"]["ranges"],
        },
        [guide, *trees],
    )
    head, leaves = raw.split(b"\n", 1)
    header = json.loads(head)
    camera = header["camera"]
    eye, _, _ = trace.rays(
        doc, [camera[k] for k in ("m", "yaw", "pitch")], np.zeros((1, 2))
    )
    blocks = [guide]
    parts = []
    for cell in doc["terrain"]:
        lo, hi = np.reshape(cell["box"], (2, 3))
        if np.linalg.norm(eye - np.clip(eye, lo, hi)) > 1250:
            continue
        require(
            all(row[0] < 100 for row in cell["parts"]), "Material overlaps diagnostic"
        )
        blocks.append(trace.packet(cell))
        parts.extend(row[:3] for row in cell["parts"])
    out = node(
        raster.RASTER,
        {
            "width": width,
            "height": height,
            "mirror": None,
            "camera": camera,
            "driveSize": len(guide),
            "parts": parts + header["parts"],
        },
        [*blocks, leaves],
    )
    axes = np.frombuffer(out, "<f8", count=14)
    require(np.allclose(eye, axes[:3], atol=1e-5, rtol=0), "Eye mismatch")
    samples = np.frombuffer(out, "<f4", offset=112).reshape(height, width, 7)
    hit = samples[:, :, 1] >= 100
    y, x = np.where(hit)
    ray = (
        axes[3:6]
        + ((2 * x + 1 - width) / width * axes[12])[:, None] * axes[6:9]
        + ((height - 2 * y - 1) / height * axes[13])[:, None] * axes[9:12]
    )
    delta = ray * samples[hit, 0, None]
    return {
        "eye": eye,
        "delta": delta.astype("f4"),
        "ym": y.astype("i2"),
        "xm": x.astype("i2"),
        "model": samples[hit, 1].astype(int) - 100,
        "height": samples[hit, 2],
        "base": samples[hit, 3],
        "count": header["count"],
    }


if __name__ == "__main__":
    state = registered()
    HOME.mkdir(parents=True, exist_ok=True)
    for j in VIEWS:
        path = HOME / f"trees{j}.npz"
        data = ranges(state, j)
        with path.open("xb") as handle:
            np.savez_compressed(handle, **data)
        print(j, data["count"], len(data["xm"]), flush=True)
