"""Measure potential crown visibility, with the local viewer's actual review poses.

No GPU, UI or game. Earlier coincident terrain can screen candidates, but
neither zooms nor tree silhouettes in this diagnostic predict a game capture.
"""

import argparse
import json
import subprocess
from pathlib import Path

from integrations import growth_hills_data as g
from scripts.ground_survey import require
from touge.project import sha

# Keep this control independent of additions to the viewer menu.
POSES = [
    [0, 0, -4],
    [105, -22, -6],
    [330, 24, -6],
    [483, 0, -4],
    [950, 10, -5],
    [2580, -25, -5],
    [3430, 33, 2],
    [5700, -16, -6],
    [6410, -22, -6],
    [6840, 20, -4],
    [8340, 0, -3],
    [10710, -60, -4],
    [11250, -39, -10],
    [11940, -66, 0],
    [12670, 0, -3],
    [13540, -50, -2],
    [13596.883177445034, 0, -3],
]

STATIONS = r"""
import {stations as menu,viewpoint} from "./site/growth-model.mjs";
const stations=control.map(([m,yaw,pitch])=>{
 const row=menu.find(p=>p[1]===m&&p[2]===yaw&&p[3]===pitch);
 if(!row)throw Error("Missing review pose");
 return row;
});
"""

CHECK = (
    r"""
import {unpack} from "./site/stage-model.mjs";
import {occluder} from "./scripts/lake_views.mjs";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
const {drive,files,pin,folder,control}=JSON.parse(readFileSync(0,"utf8"));
"""
    + STATIONS
    + r"""
function checked(f,k){
 const b=readFileSync(f);
 if(createHash("sha256").update(b).digest("hex")!==k)throw Error("Changed camera control "+f);
 return b;
}
const scene=JSON.parse(checked(folder+"/index.json",pin));
const blocks=[];
for(const spec of scene.meshes){
 const b=checked(folder+"/"+spec.file,spec.sha256);
 if(spec.kind!=="water")blocks.push(occluder(unpack(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),spec)));
}
const layers=files.map(([file,digest])=>checked(file,digest).toString().trim().split("\n").map(s=>JSON.parse(s)));
const views=[];
for(const [label,m,yaw,pitch] of stations){
 const {eye,forward,right,up,tx,ty,guide}=viewpoint(drive,{m,yaw,pitch,fov:81,height:1.4,lateral:-1.45},16/9);
 const groups=[];
 for(const batch of layers){
   let screened=0,trees=0,low=0,near=0,far=0,reach=0;
   for(const item of batch){
     const x=item[2],y=-item[4],z=item[3]-scene.origin[2]+item[13]*.76;
     const ray=[x-eye[0],y-eye[1],z-eye[2]];
     const range=Math.hypot(...ray);
     const tree=item[14]==="tree";
     if(range>(tree?700:item[14]==="grass"?155:240))continue;
     const dot=v=>ray.reduce((s,x,j)=>s+x*v[j],0);
     const a=dot(forward);
     if(Math.abs(dot(right))>a*tx||Math.abs(dot(up))>a*ty)continue;
     reach++;
     if(blocks.some(f=>f(eye,ray))){screened++;continue;}
     if(tree)trees++;else low++;
     if(range<100)near++;else far++;
   }
   groups.push({trees,low,near,far,screened,reach});
 }
 views.push({label,m,yaw,pitch,guide,groups});
}
console.log(JSON.stringify(views));
"""
)


def generate(files, out):
    require(
        out.resolve().is_relative_to(g.ROOT.resolve()) and not out.exists(),
        "Use new private output",
    )
    _, _, _, drive, _, _ = g.ar.bind()
    layers = [(str(p), sha(p)) for p in files]
    doc = {
        "pin": g.PREVIEW,
        "folder": str(g.ar.B43),
        "drive": drive.tolist(),
        "files": layers,
        "control": POSES,
    }
    result = subprocess.run(
        ["node", "--input-type=module", "-e", CHECK],
        input=json.dumps(doc),
        text=True,
        check=True,
        capture_output=True,
    )
    poses = json.loads(result.stdout)
    require(len(poses) == 17, "Unexpected review camera count")
    with out.open("x", encoding="utf-8") as file:
        json.dump({"layers": layers, "poses": poses}, file, indent=2)
    for k, row in enumerate(poses):
        print(
            k,
            round(row["guide"]),
            row["label"],
            [(x["trees"], x["low"]) for x in row["groups"]],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    generate(args.files, args.out)
