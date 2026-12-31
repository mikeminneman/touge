"""Private offline replay. Test on depth-visible terrain before plant occlusion."""

import json
import os
import subprocess

import numpy as np
import pytest

from integrations.sky_distance_raster import raster
from scripts.growth_view import SITE, checked

INDEX = "fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"
VIEWS = (
    (3430, 33, 2),
    (4400, 31, -7),
    (5700, -16, -6),
    (6840, 20, -4),
    (7920, 31, -7),
    (11940, -66, 0),
    (11944, -66, 0),
    (13540, -50, -2),
    (13550, -31, -7),
)
# Keep the local textures and terrain in memory. Compare the shader's quantized
# receiver to the direct sky projection, independently for each visible pixel.
PROBE = r"""
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {inflateSync} from "node:zlib";
import assert from "node:assert/strict";
import {castFrame,castOpacity,castFold} from "./site/sky-cast.mjs";
import {cloudField,cloudDomeFrame,cloudDomeRay} from "./site/sky-cloudlight.mjs";
import {suns} from "./site/sky-cloud-bake.mjs";
const digest="6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09";
const packed=readFileSync("site/generated/projects/skyline/growth/"+digest+".bin");
assert.equal(createHash("sha256").update(packed).digest("hex"),digest);
const field=cloudField(inflateSync(packed));
const buf=readFileSync(0);
const [m,...eye]=new Float64Array(buf.buffer,buf.byteOffset,4);
const data=new Float32Array(buf.buffer,buf.byteOffset+32,(buf.byteLength-32)/4);
const options={mode:"after",cast:true,cloudDome:true,cloudLight:true,clouds:true,
  distance:true,phase:7,wind:.25};
const results=[];
for(const [id,axis] of suns.entries()){
 const frame=castFrame(field,axis,options,cloudDomeFrame(field,eye,axis,options));
 const [a,b]=frame.cast;
 const t=7*Math.PI/32,along=33*Math.sin(t),across=13*(1-Math.cos(t));
 const dx=.8*along-.6*across,dy=.6*along+.8*across;
 const bank=[],water=[],correction=[],error=[];
 for(let j=0;j<data.length;j+=8){
   const [slot,x,y,z,d,e,n,u]=data.subarray(j,j+8);
   const p=[x,y,z],side=Math.max(-.48,Math.min(.34,axis[0]*e+axis[1]*n+axis[2]*(u-1)));
   const sx=.186*Math.tanh((x-z*a-768-.65*dx)/768)-dx/13440;
   const sy=.248*Math.tanh((y-z*b+1120-.65*dy)/1024)-dy/13440;
   const ray=cloudDomeRay({sky:[sx,sy,1-sx*sx-sy*sy,2]},axis);
   const opacity=field.sample(...ray);
   if(slot===21){water.push(opacity);continue;}
   const q=castFold(frame,p,d,side);
   if(d<=640||d>=14500){assert.equal(q,0);continue;}
   error.push(Math.abs(opacity-castOpacity(frame,p)));
   if(d<5500){bank.push(opacity);correction.push(q);}
 }
 function stats(a){
   if(!a.length)return null;
   a.sort((u,v)=>u-v);
   return [a.length,...[.05,.50,.95].map(f=>a[Math.round((a.length-1)*f)])];
 }
 results.push({m,id,bank:stats(bank),water:stats(water),shift:stats(correction),
    count:error.length,sum:error.reduce((a,b)=>a+b,0),peak:Math.max(0,...error)});
}
console.log(JSON.stringify(results));
"""


@pytest.mark.skipif(
    os.getenv("TOUGE_CAST_REPLAY") != "1",
    reason="Private V9 drive, terrain and cloud packets",
)
def test_registered_sky_on_reconstructed_banks():
    doc = json.loads(checked(SITE / "index.json", INDEX))
    count, total, peak = 0, 0.0, 0.0
    for pose in VIEWS:
        view = raster(doc, pose, 320)
        select = np.isin(view["slot"], [21, 38])
        sample = np.column_stack(
            [view["slot"], view["xyz"], view["dist"], view["norm"]]
        )[select]
        raw = (
            np.array([pose[0], *view["eye"]], "<f8").tobytes()
            + sample.astype("<f4").tobytes()
        )
        result = subprocess.check_output(
            ["node", "--input-type=module", "-e", PROBE], input=raw
        )
        for row in json.loads(result):
            count += row["count"]
            total += row["sum"]
            peak = max(peak, row["peak"])
            print(
                row["m"],
                row["id"],
                "near hills",
                row["bank"],
                "water",
                row["water"],
                "fold term",
                row["shift"],
            )
            if pose[0] >= 11940:
                for layer in ("water", "bank"):
                    assert row[layer][0] > 300
                    if row["id"] == 2:
                        assert row[layer][1] > 0.98
                    else:
                        assert row[layer][3] < 0.02
            if pose[0] == 11940 and row["id"] == 0:
                assert row["shift"][1] < 0 < row["shift"][3]
            if pose[0] in (3430, 6840, 7920) and row["id"] == 0:
                assert row["bank"][1] < 0.01 and row["bank"][3] > 0.94
            if pose[0] == 5700:
                assert not row["count"]
    print("Distant samples", count, "mean opacity error", total / count, "max", peak)
    assert count > 100000 and total / count < 0.025 and peak < 0.55
