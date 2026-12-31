"""Map what layer the driver actually sees at the 17 reference poses.

This is a sparse B43 depth diagnostic. Detailed clearance is queried separately.
No placement authority and no GPU usage.
"""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from integrations import growth_hills_data as g
from integrations import growth_hills_field as f
from integrations import growth_hills_review as review
from integrations import growth_limits
from scripts.ground_survey import require

SCENE = (
    r"""
import {unpack} from "./site/stage-model.mjs";
import {hierarchy} from "./scripts/fuji_hits.mjs";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
const {drive,pin,folder,control,points}=JSON.parse(readFileSync(0,"utf8"));
"""
    + review.STATIONS
    + r"""
function checked(f,k){
 const b=readFileSync(f);
 if(createHash("sha256").update(b).digest("hex")!==k)throw Error("Camera input");
 return b;
}
const scene=JSON.parse(checked(folder+"/index.json",pin));
const blocks=scene.meshes.map(spec=>{
 const b=checked(folder+"/"+spec.file,spec.sha256);
 const a=unpack(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),spec);
 return [spec.name,hierarchy(a.points,a.faces)];
});
"""
)
CAST = (
    SCENE
    + r"""
const results=[];
for (const [i,[label,m,yaw,pitch]] of stations.entries()){
 const {eye,forward,right,up,tx,ty}=viewpoint(drive,{m,yaw,pitch,fov:81,height:1.4,lateral:-1.45},16/9);
 for(let y=0;y<90;y++)for(let x=0;x<160;x++){
   const u=tx*((x+.5)/80-1),v=ty*(1-(y+.5)/45);
   const ray=forward.map((q,j)=>q+u*right[j]+v*up[j]),dir=ray.map(r=>r/Math.hypot(...ray));
   let depth=750, layer;
   for(const [name,hit] of blocks){
     const distance=hit(eye,dir,depth);
     if(distance<depth){depth=distance;layer=name;}
   }
   if(layer==="ground"||layer==="touge_vista")results.push(i,x,y,depth,...dir.map((d,j)=>eye[j]+depth*d));
 }
}
process.stdout.write(Buffer.from(new Float64Array(results).buffer));
"""
)


def rays():
    _, _, _, drive, _, _ = g.ar.bind()
    doc = {
        "pin": g.PREVIEW,
        "folder": str(g.ar.B43),
        "drive": drive.tolist(),
        "control": review.POSES,
    }
    raw = subprocess.run(
        ["node", "--input-type=module", "-e", CAST],
        input=json.dumps(doc).encode(),
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    return np.frombuffer(raw, "<f8").reshape(-1, 7)


def scan(dest):
    require(
        dest.resolve().is_relative_to(g.ROOT.resolve()) and not dest.exists(),
        "Choose private new file",
    )
    a = rays()
    xy = a[:, 4:6]
    guide = g.ac.path()
    gap, station = g.guides(xy, guide)
    en = xy + g.ORIGIN[:2]
    tiles = g.sheets()
    evidence = np.zeros((len(a), 4), "u1")
    height = np.zeros(len(a))
    for key, (code, _, obs, top) in tiles.items():
        x, y = np.floor(en - key).astype(int).T
        j = g.art_hills.owned(x, y)
        evidence[j] = obs[x[j], y[j]]
        short = np.load(g.ROOT / "strata" / (code + ".npy")) * 0.001
        height[j] = np.maximum(short, top)[x[j], y[j]]
    layers = f.zones(g.ar.pinned(g.ZONE, g.MOE)["features"], en)
    limits = growth_limits.load()
    civil = limits.allowed(xy, 1.0, 1.0)
    d = []
    for part in ("", "extra", "wings"):
        with (g.ROOT / part / "balanced.jsonl").open(encoding="utf8") as rows:
            t = np.array([json.loads(line)[2:5] for line in rows])
        d.append(cKDTree(t[:, [0, 2]] * [1, -1]).query(xy)[0])
    with dest.open("xb") as file:
        np.savez(
            file,
            frame=a[:, 0],
            x=a[:, 1],
            y=a[:, 2],
            depth=a[:, 3],
            xyz=a[:, 4:],
            station=station,
            gap=gap,
            zone=layers,
            evidence=evidence,
            height=height,
            allowed=civil,
            nearest=np.array(d).T,
        )
    return len(a)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    print(scan(parser.parse_args().out))
