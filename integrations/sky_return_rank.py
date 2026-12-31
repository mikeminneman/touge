"""Score native-position crown proxies that actually cross the registered skyline.

Run from the project root in the locked environment. No browser or GPU needed.
The original study's opaque crown geometry estimates potential contributions only.
"""

import hashlib
import json
import subprocess
import zlib

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_hills_verify as hv
from integrations import sky_relief_trace as tr
from integrations import sky_stand as st
from integrations.sky_return import RANK, check_views
from scripts.ground_survey import require

WIDTH, HEIGHT = 982, 552
CAMERAS = tuple(range(4000, 4401, 50))


def sky_pixels(doc, camera, pose):
    """Include corridor faces outside normal draw range for the returning road."""
    drive = tr.trace.packet(doc["drive"])
    parts = []
    blocks = []
    eye = np.array(pose["eye"])
    for item in doc["terrain"]:
        lo, hi = np.reshape(item["box"], (2, 3))
        if item["id"] != "sky" and np.linalg.norm(eye - np.clip(eye, lo, hi)) > 3600:
            continue
        active = tr.visible(
            pose["clip"], np.asarray([row[3:] for row in item["parts"]])
        )
        if not active.any():
            continue
        raw = tr.trace.packet(item)
        start = 0
        for keep, row in zip(active, item["parts"], strict=True):
            end = start + row[1] * 28 + row[2] * 4
            if keep:
                parts.append(row[:3])
                blocks.append(raw[start:end])
            start = end
        require(start == len(raw), "Invalid display part")
    opts = {
        "width": WIDTH,
        "height": HEIGHT,
        "camera": camera,
        "mirror": None,
        "driveSize": len(drive),
        "parts": parts,
    }
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e", st.s.camera.RASTER],
        input=b"".join([json.dumps(opts).encode(), b"\n", drive, *blocks]),
    )
    require(
        np.allclose(np.frombuffer(raw, "<f8", count=3), eye, rtol=0, atol=1e-6),
        "Camera drift",
    )
    return (
        np.frombuffer(raw, "<f4", offset=112).reshape(HEIGHT, WIDTH, 7)[:345, :, 1] == 0
    )


def roots(doc):
    groups = []
    for name in ["parent", "proposal", "habitat"]:
        layer = doc[name]
        for cell in layer["cells"]:
            if not cell["trees"]:
                continue
            a = np.frombuffer(
                tr.trace.packet(cell),
                dtype=[
                    ("pos", "<f4", (3,)),
                    ("rot", "<i2", (4,)),
                    ("env", "<f2", (5,)),
                    ("model", "u1"),
                    ("kind", "u1"),
                    ("seed", "<u4"),
                ],
            )
            require(np.all((a["kind"] & 3) == 2), "Non-tree record")
            limits = (
                np.array(layer["ranges"])[a["kind"] >> 2]
                if layer.get("ranges")
                else np.tile([500, 700], (len(a), 1))
            )
            groups.append(
                np.column_stack(
                    [
                        a["pos"],
                        a["env"][:, 3:],
                        a["seed"] / 4294967296.0,
                        a["model"],
                        a["kind"] & 3,
                        limits,
                    ]
                )
            )
    return np.vstack(groups)


def eligible(t):
    cfg = json.loads((st.P / "stand.json").read_bytes())
    raw = (st.P / cfg["packet"]["file"]).read_bytes()
    st.checked(cfg, raw)
    page = np.frombuffer(zlib.decompress(raw), "u1").reshape(*st.SHAPE, 2)
    uv = (t[:, :2] - st.ORIGIN) / st.EXTENT
    inbounds = ((uv > 0) & (uv < 1)).all(1)
    weight = st.s.camera.sample(page, uv)[:, 0]
    rows = hv.focus.parents()
    for label in ("compact", "south", "far"):
        rows.extend(hv.route.previous(label, hv.LAYERS[label]))
    rows = [r for r in rows if r[14] == "tree"]
    require(len(rows) == 32039, "Different hillside population")
    xy = np.array([[r[2], -r[4]] for r in rows])
    gap, index = cKDTree(xy).query(t[:, :2])
    allowed = (gap < 0.001) & (weight >= 0.65) & inbounds
    return allowed, rows, index


# The numerical raster is the project's original opaque plant projection.
# It reuses the same crown vertices, fixed seed orientation and LOD transitions.
PROXY = r"""
import {readFileSync} from "node:fs";
import {species,crown} from "./site/growth-crown.mjs";
import {plantShapes} from "./site/growth-plants.mjs";
import {visibleRoot} from "./site/growth-model.mjs";
const W=982,H=552;
const {view,groups}=JSON.parse(readFileSync(0));
const {eye,right,up,forward,tx,ty}=view;
const plain=plantShapes(Array(8).fill([]));
const cache=new Map(),depth=new Float64Array(W*H),id=new Uint32Array(W*H);
function mesh(model,lod,seed){
  if(model<10)return plain[model===8||model===9?8:9][lod];
  const n=species(model,seed);
  if(!cache.has(n*3+lod))cache.set(n*3+lod,crown(n,lod));
  return cache.get(n*3+lod);
}
function tri(a,b,c,tag){
  const [x0,y0,w0]=a,[x1,y1,w1]=b,[x2,y2,w2]=c;
  if(Math.min(w0,w1,w2)<=0||Math.max(w0,w1,w2)>8)return;
  const dx=x1-x0,dy=y1-y0,ex=x2-x0,ey=y2-y0,det=dx*ey-dy*ex;
  if(Math.abs(det)<1e-7)return;
  const l=Math.max(0,Math.ceil(Math.min(x0,x1,x2))),r=Math.min(W-1,Math.floor(Math.max(x0,x1,x2)));
  const t=Math.max(0,Math.ceil(Math.min(y0,y1,y2))),s=Math.min(H-1,Math.floor(Math.max(y0,y1,y2)));
  for(let j=t;j<=s;j++)for(let i=l;i<=r;i++){
    const p=((i-x0)*ey-(j-y0)*ex)/det,q=(dx*(j-y0)-dy*(i-x0))/det;
    if(p<0||q<0||p+q>1)continue;
    const w=w0+(w1-w0)*p+(w2-w0)*q;
    const u=j*W+i;
    if(w>depth[u]){depth[u]=w;id[u]=tag;}
  }
}
for(const [x,y,z,r,h,seed,model,kind,tag] of groups){
  const a=x-eye[0],b=y-eye[1],c=z-eye[2],range=Math.hypot(a,b,c);
  if(!visibleRoot(view,a,b,c,Math.hypot(r,h)))continue;
  const {vertices,indices}=mesh(model,range<65?0:range<172?1:2,seed);
  const buf=[],sn=Math.sin(6.283185*seed)*r,cs=Math.cos(6.283185*seed)*r;
  for(let k=0;k<vertices.length;k+=6){
    const dx=a+sn*vertices[k]-cs*vertices[k+1],dy=b+cs*vertices[k]+sn*vertices[k+1],dz=c+h*vertices[k+2];
    const dot=v=>v[0]*dx+v[1]*dy+v[2]*dz;
    const w=dot(forward);
    buf.push([W*.5*(1+dot(right)/(w*tx))-.5,H*.5*(1-dot(up)/(w*ty))-.5,1/w]);
  }
  for(let j=0;j<indices.length;j+=3)tri(buf[indices[j]],buf[indices[j+1]],buf[indices[j+2]],tag);
}
process.stdout.write(Buffer.from(id.buffer));
"""


def order(scores):
    """Use packet order as the tie break for the same registered display."""
    require(
        scores.ndim == 1 and np.isfinite(scores).all() and np.all(scores >= 0),
        "Invalid contribution",
    )
    winners = np.flatnonzero(scores > 0)
    return winners[np.argsort(-scores[winners].astype(np.int64), kind="stable")]


def rank():
    doc = tr.trace.control()
    t = roots(doc)
    allowed, rows, index = eligible(t)
    scores = np.zeros(len(t), int)
    cameras = [
        {"m": m, "yaw": 31, "pitch": -7, "fov": 94, "height": 1.4, "lateral": -1.45}
        for m in CAMERAS
    ]
    for camera, pose in zip(cameras, tr.poses(doc, cameras), strict=True):
        sky = sky_pixels(doc, camera, pose)
        length = np.linalg.norm(t[:, :3] - pose["eye"], axis=1)
        front = (t[:, :3] - pose["eye"]) @ pose["forward"] > 0
        old = (length <= (t[:, 8] + t[:, 9]) / 2) & front
        deep = allowed & ~old & (length < 1920) & front & (length > 1175)
        group = np.r_[
            np.c_[t[old, :8], np.zeros(old.sum())],
            np.c_[t[deep, :8], np.flatnonzero(deep) + 1],
        ]
        args = {"view": pose, "groups": group.tolist()}
        raw = subprocess.check_output(
            ["node", "--input-type=module", "-e", PROXY],
            input=json.dumps(args).encode(),
        )
        ids = np.frombuffer(raw, "<u4").reshape(HEIGHT, WIDTH)[:345]
        scores += np.minimum(3, np.bincount(ids[sky], minlength=len(t) + 1)[1:])
    winners = np.flatnonzero(scores > 0)
    require(len(winners) > 0, "Empty skyline candidates")
    check_views([rows[index[k]] for k in winners])
    ordered = order(scores)
    result = [[rows[index[k]][0], int(scores[k])] for k in ordered]
    blob = json.dumps(result).encode()
    actual = hashlib.sha256(blob).hexdigest()
    print(len(result), actual)
    require(actual == RANK, "Candidate replay drift")
    path = st.P / "candidates.json"
    if path.exists():
        require(path.read_bytes() == blob, "Stored selection drift")
    else:
        with path.open("xb") as stream:
            stream.write(blob)


if __name__ == "__main__":
    rank()
