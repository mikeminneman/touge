"""Small CPU camera for the growth preview. No GPU, game or browser needed.

The z-buffer and UVs come from the actual packet triangles. This deliberately
isolates landscape from plant proxies. Non-landscape surfaces are occluders.
"""

import json
import subprocess

import numpy as np
from scipy.ndimage import map_coordinates

from integrations import growth_ridge_trace as trace
from scripts.ground_survey import require

# Perspective interpolation in the camera's forward coordinate. Cut any triangles
# crossing the eye plane in camera space, including near-road occluders.
RASTER = r"""
import {readFileSync} from 'node:fs';
import {viewpoint,drive} from './site/growth-model.mjs';
const raw=readFileSync(0);
let pos=raw.indexOf(10)+1;
const {width:w,height:h,camera,parts,driveSize,mirror}=JSON.parse(raw.subarray(0,pos));
const route=drive(raw.buffer.slice(raw.byteOffset+pos,raw.byteOffset+pos+driveSize));
pos+=driveSize;
const {eye:E,forward:F,right:R,up:U,tx,ty}=viewpoint(route,camera,w/h);
const out=new Float32Array(w*h*7),near=.12;
function triangle(a,b,c,slot){
  const x0=a[0],y0=a[1],x1=b[0]-x0,y1=b[1]-y0,x2=c[0]-x0,y2=c[1]-y0;
  const area=x1*y2-x2*y1;
  if(Math.abs(area)<1e-9)return;
  const l=Math.max(0,Math.ceil(Math.min(x0,b[0],c[0]))),r=Math.min(w-1,Math.floor(Math.max(x0,b[0],c[0])));
  const t=Math.max(0,Math.ceil(Math.min(y0,b[1],c[1]))),s=Math.min(h-1,Math.floor(Math.max(y0,b[1],c[1])));
  if(l>r||t>s)return;
  for(let y=t;y<=s;y++)for(let x=l;x<=r;x++){
    const v=((x-x0)*y2-(y-y0)*x2)/area,u=((y-y0)*x1-(x-x0)*y1)/area;
    if(v< -1e-9||u< -1e-9||v+u>1.000000001)continue;
    const k=(y*w+x)*7,i=(1-v-u)/a[2],j=v/b[2],q=u/c[2],z=1/(i+j+q);
    if(out[k] && z>=out[k])continue;
    // Optional reflected terrain probe. The sight line must cross water first.
    if(mirror!==null && E[2]+z*(F[2]+(1-(2*y+1)/h)*ty*U[2])>=mirror-.01)continue;
    out[k]=z;out[k+1]=slot;
    for(let n=3;n<8;n++)out[k+n-1]=z*(i*a[n]+j*b[n]+q*c[n]);
  }
}
function screen(a){
  return [(1+a[0]/a[2])*w/2-.5,(1-a[1]/a[2])*h/2-.5,a[2],a[3],a[4],a[5],a[6],a[7]];
}
for(const [slot,n,k] of parts){
  const vertices=[],projected=[];
  for(let i=0;i<n;i++,pos+=28){
    const x=raw.readFloatLE(pos)-E[0],y=raw.readFloatLE(pos+4)-E[1],alt=raw.readFloatLE(pos+8);
    const z=(mirror===null?alt:2*mirror-alt)-E[2];
    const dot=e=>e[0]*x+e[1]*y+e[2]*z;
    const a=[dot(R)/tx,dot(U)/ty,dot(F),raw.readFloatLE(pos+16),raw.readFloatLE(pos+20),
      raw.readInt8(pos+12),raw.readInt8(pos+13),raw.readInt8(pos+14)];
    vertices.push(a);projected.push(a[2]>=near?screen(a):null);
  }
  if(mirror!==null && slot===21){pos+=4*k;continue;}
  for(let j=0;j<k;j+=3,pos+=12){
    const i=raw.readUInt32LE(pos),m=raw.readUInt32LE(pos+4),l=raw.readUInt32LE(pos+8);
    const a=projected[i],b=projected[m],c=projected[l];
    if(a&&b&&c){triangle(a,b,c,slot);continue;}
    if(!a&&!b&&!c)continue;
    const clip=[];
    let p=vertices[l];
    for(const v of [vertices[i],vertices[m],vertices[l]]){
      if((v[2]>=near)!==(p[2]>=near)){
        const f=(near-p[2])/(v[2]-p[2]);
        clip.push(screen(p.map((u,index)=>u+f*(v[index]-u))));
      }
      if(v[2]>=near)clip.push(screen(v));
      p=v;
    }
    for(let p=2;p<clip.length;p++)triangle(clip[0],clip[p-1],clip[p],slot);
  }
}
if(pos!==raw.length)throw Error("Packet alignment");
process.stdout.write(Buffer.from(new Float64Array([...E,...F,...R,...U,tx,ty]).buffer));
process.stdout.write(Buffer.from(out.buffer));
"""


def draw(drive, parts, blocks, pose, width, mirror=None):
    require(width % 16 == 0 and 16 <= width <= 1440, "Use 16:9 previews up to 1440")
    height = width * 9 // 16
    m, yaw, pitch = pose
    meta = {
        "width": width,
        "height": height,
        "camera": {
            "m": m,
            "yaw": yaw,
            "pitch": pitch,
            "fov": 81,
            "height": 1.4,
            "lateral": -1.45,
        },
        "driveSize": len(drive),
        "mirror": mirror,
        "parts": parts,
    }
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e", RASTER],
        input=b"".join([json.dumps(meta).encode(), b"\n", drive, *blocks]),
    )
    frame = np.frombuffer(raw, "<f8", count=14)
    eye, forward, right, up = frame[:12].reshape(4, 3)
    z, slot, u, v, a, b, c = np.frombuffer(raw, "<f4", offset=112).reshape(-1, 7).T
    y, x = np.indices((height, width), dtype="f4").reshape(2, -1)
    rays = forward + ((2 * x + 1 - width) / width * frame[12])[:, None] * right
    rays += ((height - 2 * y - 1) / height * frame[13])[:, None] * up
    norm = np.column_stack([a, b, c])
    norm /= np.maximum(np.linalg.norm(norm, axis=1, keepdims=True), 1e-5)
    length = np.linalg.norm(rays, axis=1)
    return {
        "eye": eye,
        "slot": slot,
        "xyz": eye + z[:, None] * rays,
        "dist": z * length,
        "norm": norm,
        "uv": np.column_stack([u, v]),
        "ray": rays / length[:, None],
    }


def raster(doc, pose, width, mirror=None):
    eye, _, _ = trace.rays(doc, pose, np.array([[0, 0]]))
    parts, blocks = [], []
    for desc in doc["terrain"]:
        lower, upper = np.reshape(desc["box"], (2, 3))
        if (
            desc["id"] != "sky"
            and np.linalg.norm(eye - np.clip(eye, lower, upper)) > 1220
        ):
            continue
        blocks.append(trace.packet(desc))
        parts.extend(row[:3] for row in desc["parts"])
    return draw(trace.packet(doc["drive"]), parts, blocks, pose, width, mirror)


def sample(image, uv, mode="nearest"):
    # scipy can read uint8 and output float directly, avoiding a 192 MiB copy.
    rc = (uv * image.shape[1::-1] - 0.5).T[::-1]
    return (
        np.column_stack(
            [
                map_coordinates(c, rc, output="f4", order=1, mode=mode)
                for c in image.transpose(2, 0, 1)
            ]
        )
        / 255.0
    )


def textures(doc):
    decode = trace.g.av.valley_trial._encoder().__globals__["decode_bc1"]
    out = {}
    for slot, n in [(38, 4096), (21, 256), (15, 512)]:
        raw = trace.packet(doc["textures"][str(slot)])
        require(
            raw[84:88] == b"DXT1" and int.from_bytes(raw[12:16], "little") == n,
            "Unexpected sky texture",
        )
        # Local patches under 1 km have magnification. The coarser regional
        # image uses full resolution in this probe, even at the summit.
        out[slot] = decode(raw[128 : 128 + n * n // 2], n, n)
    return out
