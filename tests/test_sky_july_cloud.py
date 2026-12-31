"""Check the optional July cloud illumination independently of a browser or GPU."""

import os
import subprocess

import pytest


def node(source):
    subprocess.run(["node", "--input-type=module", "-e", source], check=True)


def test_even_a_buffer_input_keeps_its_original_light_and_alpha():
    node(
        r"""
import assert from "node:assert/strict";
import {replaceBlue,axis,azimuth,elevation} from "./scripts/sky_july_cloud.mjs";
const day=Buffer.from([1,2,3,4,5,6,7,8]);
const trial=replaceBlue(day,new Uint8Array([0,8]));
assert.deepEqual([...trial],[1,2,0,4,5,6,8,8]);
assert.deepEqual([...day],[1,2,3,4,5,6,7,8]);
assert.throws(()=>replaceBlue(day,new Uint8Array([0])),/dimensions/);
assert.throws(()=>replaceBlue(day,new Uint8Array([5,7])),/opacity/);
assert.equal(azimuth,277.2058446741921);
assert.equal(elevation,28.135192531766926);
assert.ok(axis[0]<0&&axis[1]>0&&axis[2]>0);
assert.ok(Math.abs(Math.hypot(...axis)-1)<1e-12);
"""
    )


def test_one_channel_matches_a_complete_small_relight():
    node(
        r"""
import assert from "node:assert/strict";
import {bake,volume,suns,illuminate,integrate} from "./site/sky-cloud-bake.mjs";
import {axis,replaceBlue} from "./scripts/sky_july_cloud.mjs";
const original=bake(923,96,32,256,40);
const single=volume(923,96,32),full=volume(923,96,32);
illuminate(single,axis,2);
[suns[0],suns[1],axis].forEach((sun,i)=>illuminate(full,sun,i));
const july=integrate(single,256,64,40),direct=integrate(full,256,64,40);
const changed=replaceBlue(original,july.filter((v,i)=>i%4===2));
assert.deepEqual(changed,direct);
assert.notDeepEqual(changed,original);
"""
    )


@pytest.mark.skipif(
    os.getenv("TOUGE_JULY_REPLAY") != "1", reason="Private cloud packets"
)
def test_full_july_light_and_registered_summer_dome():
    node(
        r"""
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {inflateSync} from "node:zlib";
import {suns,volume,illuminate,integrate,hash} from "./site/sky-cloud-bake.mjs";
import {axis,summer,replaceBlue,base} from "./scripts/sky_july_cloud.mjs";
import {cloudField,cloudDomeFrame,cloudLightFrame,cloudBeam,cloudDomeRay} from "./site/sky-cloudlight.mjs";
import {viewpoint,drive} from "./site/growth-model.mjs";
import {castFrame} from "./site/sky-cast.mjs";
const root=".work/skyline/lab/july-cloud/";
const text=readFileSync(root+"lab-july-cloud.json");
assert.equal(hash(text),"2f41db881b94e2a9cafc8448aa8d50e967132325909fb5d660cf235d50a5ec35");
const doc=JSON.parse(text);
assert.equal(doc.base,base);
assert.deepEqual(axis,doc.axis);
const packed=readFileSync(root+doc.packet.file);
assert.equal(hash(packed)+".bin",doc.packet.file);
const blue=inflateSync(packed);
assert.equal(blue.length,1048576);
assert.equal(hash(blue),doc.blueSha256);
const day=summer(),trial=replaceBlue(day,blue);
assert.equal(hash(trial),doc.mergedSha256);
const full=volume();
[suns[0],suns[1],axis].forEach((sun,i)=>illuminate(full,sun,i));
assert.equal(hash(integrate(full)),doc.mergedSha256);
const rg=new Uint8Array(2097152);
let changed=0;
for(let i=0;i<blue.length;i++){
  rg[2*i]=blue[i];
  rg[2*i+1]=day[4*i+3];
  assert.equal(rg[2*i],trial[4*i+2]);
  assert.equal(rg[2*i+1],trial[4*i+3]);
  changed+=+(trial[4*i+2]!==day[4*i+2]);
}
assert.equal(changed,281732);
assert.equal(hash(rg),"bbb50c0b066e8d7eba22e177b0a7d192dfca5e344d9e091a62108e14d3603f5e");
const a=cloudField(day),b=cloudField(trial);
for(const eye of [[0,0,0],[3850,-7110,88]]){
  for(const phase of [0,7,15,26,48,64])for(const weather of ["","mist","shower"]){
    for(const dome of [false,true]){
      const state={mode:"after",cast:true,cloudDome:dome,cloudLight:true,clouds:true,
        phase,wind:.25,weather,distance:true,cycle:true};
      const build=dome?cloudDomeFrame:cloudLightFrame;
      const frame=field=>castFrame(field,axis,state,build(field,eye,axis,state));
      assert.deepEqual(frame(a),frame(b));
    }
  }
}
const parent=readFileSync("site/generated/projects/skyline/growth/index.json");
assert.equal(hash(parent),"fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03");
const source=JSON.parse(parent).drive.file;
const body=readFileSync("site/generated/projects/skyline/growth/"+source);
assert.equal(hash(body)+".bin",source);
const path=drive(new Uint8Array(inflateSync(body)).buffer);
for(const phase of [0,7,16,32,48,63]){
  let n=0,dark=0,closed=0,last=-1,beam=0;
  for(let m=0;m<=13595;m+=5){
    const {eye}=viewpoint(path,{m,yaw:0,pitch:-4,fov:81,height:1.4,lateral:-1.45},16/9);
    const f=cloudDomeFrame(b,eye,axis,{mode:"after",cloudDome:true,clouds:true,phase,wind:.25});
    const opacity=b.sample(...cloudDomeRay(f,axis));
    const transmission=cloudBeam(f,1,eye);
    n++;dark+=+(opacity>.95);
    if((1-transmission)/.44>.95)closed++;
    else last=m;
    beam+=transmission;
  }
  if(phase===7)assert.deepEqual([n,dark,closed,last],[2720,2566,2556,815]);
  console.log({phase,n,dark,closed,last,average:beam/n});
}
"""
    )
