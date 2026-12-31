"""Matched component silhouettes immediately either side of the 65 m tree handoff."""

import json

import numpy as np

from integrations import sky_canopy as art
from integrations import sky_canopy_fine as fine
from integrations import sky_canopy_proof as proof
from integrations.growth_sites import require

PROJECT = """
import {crown} from "./site/growth-crown.mjs";
import {canopyFine} from "./site/sky-canopy-fine.mjs";
import {readFileSync} from "node:fs";
const raw=readFileSync(0),pos=raw.indexOf(10)+1;
const {dimensions,width}=JSON.parse(raw.subarray(0,pos));
const mask=raw.subarray(pos);
const w=384,h=608,mirror=null,focal=width*.5/Math.tan(81*Math.PI/360);
const out=new Float32Array(w*h*7);
let count=0;
"""
PANELS = """
for(const [s,r,height] of dimensions){
 const models=[crown(s,0),canopyFine(s),crown(s,1)];
 for(let angle=0;angle<360;angle+=30){
  const a=angle*Math.PI/180,c=Math.cos(a),d=Math.sin(a);
  const parts=models.map(({vertices:v,indices:faces},j)=>{
   out.fill(0);
   const projected=[];
   for(let i=0;i<v.length;i+=6){
    const depth=65+r*(v[i]*d+v[i+1]*c);
    const x=(w-1)*.5+focal*r*(v[i]*c-v[i+1]*d)/depth;
    const y=h-44-focal*(height*v[i+2]-1.4)/depth;
    if(x<1||x>w-2||y<1||y>h-2)throw Error("Truncated mask");
    projected.push([x,y,depth,v[i+3],v[i+4],1,0,0]);
   }
   for(let k=0;k<faces.length;k+=3)triangle(
      projected[faces[k]],projected[faces[k+1]],projected[faces[k+2]],j===1?100100:100);
   const visible=new Set();
   for(let k=1;k<out.length;k+=7)if(out[k]>0)visible.add((k-1)/7);
   return visible;
  });
  const mid=parts[2];
  for(let j=0;j<2;j++){
    let common=0;
    for(const p of mid)if(parts[j].has(p))common++;
    console.log(JSON.stringify([s,angle,j,parts[j].size,mid.size,common]));
  }
 }
}
"""


def metrics(samples, *, same_mid=True):
    counts = np.array(samples, int)
    paired = [0, 1, 4] if same_mid else [0, 1]
    require(
        counts.ndim == 2 and counts.shape[1] == 6 and len(counts) > 0,
        "Missing mask samples",
    )
    pair = counts.reshape(-1, 2, 6)
    require(
        np.all(pair[:, :, 2] == [0, 1])
        and np.array_equal(pair[:, 0, paired], pair[:, 1, paired]),
        "Unmatched handoff",
    )
    a, b, i = pair[:, :, 3:].transpose(2, 0, 1)
    require(
        np.all((a > 0) & (b > 0) & (i >= 0) & (i <= np.minimum(a, b))),
        "Bad mask intersection",
    )
    return {
        "poses": len(pair),
        "mean_iou": (i / (a + b - i)).mean(axis=0).tolist(),
        "mean_abs_area_step": np.abs(a / b - 1).mean(axis=0).tolist(),
        "mean_area_ratio": (a / b).mean(axis=0).tolist(),
        "mean_changed_pixels": (a + b - 2 * i).mean(axis=0).tolist(),
    }


def run():
    _, _, rows, _, base, _ = proof.assets()
    _, trial = fine.kit(base)
    renderer, alpha, _ = fine.sampler(base, trial)
    js = (
        PROJECT
        + renderer[renderer.index("const sizes=") : renderer.index("function screen")]
        + PANELS
    )
    shape = art.shapes(rows)
    dimensions = [
        [s] + [float(np.median(rows[key][shape == s])) for key in ("radius", "height")]
        for s in art.SHAPES
    ]
    results = {"dimensions": dimensions}
    for width in [1002, 2150]:
        header = json.dumps({"width": width, "dimensions": dimensions}).encode()
        samples = [
            json.loads(s) for s in art.node(js, header + b"\n" + alpha).splitlines()
        ]
        require(len(samples) == 144, "Missed tree orientation")
        summary = metrics(samples)
        print(width, summary)
        results[str(width)] = {
            "summary": summary,
            "shape": {
                str(s): metrics([v for v in samples if v[0] == s]) for s in art.SHAPES
            },
            "samples": samples,
        }
    (art.HOME / "fine-screened" / "switch.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    run()
