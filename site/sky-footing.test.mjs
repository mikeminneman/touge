import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {inflateSync} from "node:zlib";
import {footingProfiles,footingShader} from "./sky-footing.mjs";
import {control,groundFragment} from "./growth-shaders.mjs";
import {viewState,viewURL} from "./growth-model.mjs";
import {checkLandmark} from "./sky-landmark.mjs";

const clip=t=>Math.min(Math.max(t,0),1);
function smooth(a,b,x){
  const t=clip((x-a)/(b-a));
  return t*t*(3-2*t);
}
function loss(r,h){
  const exposed=smooth(-.035,0,h);
  h=Math.min(.37,Math.max(.018,h));
  return exposed*(1-r/Math.hypot(r,h))*(1-smooth(.55,1.05,r));
}
function world(profile,x,y,z=0){
  const {origin:[u,v,w=0],axis:[a,b]}=profile;
  return [u+x*a-y*b,v+x*b+y*a,w+z];
}
function local(profile,x,y){
  const {origin:[u,v],axis:[a,b]}=profile;
  return [(x-u)*a+(y-v)*b,(y-v)*a-(x-u)*b];
}
function distance([u,v],[x,y,a,b]){
  return Math.hypot(Math.max(0,x-u,u-a),Math.max(0,y-v,v-b));
}
function contact(profile,xyz){
  const p=local(profile,...xyz),height=xyz[2]-profile.origin[2];
  const {guard}=profile;
  let k=loss(Math.min(...profile.walls.map(r=>distance(p,r))),.37);
  for(const rect of profile.slabs){
    const [x,,u,,a,b]=rect;
    k=Math.max(k,loss(distance(p,rect),a+(b-a)*clip((p[0]-x)/(u-x))-height));
  }
  if(guard){
    const g=local(guard,...xyz);
    k*=smooth(.115,.31,Math.min(...guard.boxes.map(r=>distance(g,r))));
  }
  return k*(1-smooth(1,1.49,Math.abs(height)));
}

test("Analytic contact is local to the terrain and changes no sampler, depth or control",()=>{
  assert.doesNotMatch(control.groundFragment,/tollFooting|footingLoss/);
  assert.doesNotMatch(footingShader,/uniform|sampler|texture|discard|gl_|noise|time|plaza|paint/);
  assert.match(footingShader,/if\(\(slot!=1&&slot!=12\)\|\|dist>=55\.\)return rgb;/);
  assert.match(footingShader,/inversesqrt\(r\*r\+h\*h\)/);
  assert.match(footingShader,/mix\(\.265,\.195,clamp\(shade,0\.,1\.\)\)/);
  assert.match(footingShader,/smoothstep\(29\.,55\.,dist\)/);
  assert.match(footingShader,/smoothstep\(\.115,\.31,/);
  for(const h of [.018,.112,.213,.249,.37]){
    let prev=1;
    for(let r=0;r<2;r+=.001){
      const value=loss(r,h);
      assert.ok(value<=prev&&value>=0);
      if(r>=1.05)assert.equal(value,0);
      prev=value;
    }
  }
});

test("A grazing receiver above a landing loses the slab term, preserving the wall",()=>{
  assert.match(footingShader,/float exposed=smoothstep\(-\.035,0\.,h\);\s*h=clamp/);
  assert.match(footingShader,/return exposed\*/);
  assert.equal(loss(0,-.035),0);
  assert.equal(loss(0,-.0175),.5);
  assert.equal(loss(0,0),1);
  assert.equal(loss(0,.37),1);
  // Perspective extrapolation at the 450 m entrance, pixel (672,248).
  const profile=footingProfiles.find(p=>p.id==="N1");
  const point=[82.43155951,-408.57494453,50.24065729];
  assert.equal(distance(local(profile,...point),profile.slabs[2]),0);
  const k=contact(profile,point);
  assert.ok(k>.0072&&k<.0074);
  assert.equal(contact(profile,[point[0],point[1],point[2]-.18]),1);
});

test("Only the candidate building view can enable footing shade, before paving",()=>{
  assert.equal(viewState("footing=1",true).footing,false);
  assert.equal(viewState("landmark=1&footing=1",false).footing,false);
  const state=viewState("mode=split&landmark=1&footing=1",true);
  assert.ok(state.landmark&&state.footing);
  assert.deepEqual(viewState(viewURL(state),true),state);
  assert.ok(groundFragment.includes(footingShader));
  assert.match(groundFragment,/footingStudy&&.*gl_FragCoord\.x>=divider&&dist<55\./);
  assert.ok(groundFragment.indexOf("rgb=tollFooting(")>groundFragment.indexOf("rgb=thresholdTone("));
  assert.ok(groundFragment.indexOf("rgb=tollFooting(")<groundFragment.indexOf("rgb=forecourt("));
});

test("World axes preserve the registered local centres and handedness",()=>{
  const register=JSON.parse(readFileSync(new URL("../routes/skyline.toll-neighbours.json",import.meta.url)));
  const frame=[43072.8238889594,-82134.17447920142];
  for(const profile of footingProfiles){
    const record=register.roofs[profile.id],site=register.sites[record.site];
    const {angle_deg,centre:[x,y]}=record.original;
    for(const k of [0,1]){
      const a=site.forward_EN[k],b=site.left_EN[k];
      const origin=site.origin_EN_m[k]+x*a+y*b-frame[k];
      assert.ok(Math.abs(profile.origin[k]-origin)<1e-6);
      const theta=angle_deg*Math.PI/180;
      assert.ok(Math.abs(profile.axis[k]-(Math.cos(theta)*a+Math.sin(theta)*b))<1e-8);
    }
    assert.equal(contact(profile,world(profile,0,0,2)),0);
    assert.equal(contact(profile,world(profile,40,0)),0);
  }
});

test("N2 step and landing shade the contact line without summing overlaps or crossing holds",()=>{
  const [side,front]=footingProfiles;
  assert.deepEqual(footingProfiles.map(p=>p.id),["N2","N1","S2","S3"]);
  for(const [x,y] of [[-5.085,1.78],[.12,-5.334],[2.2,-4.735]]){
    assert.ok(contact(side,world(side,x,y,-.18))>.99999);
    assert.equal(contact(side,world(side,x-4,y-7,-.18)),0);
  }
  assert.ok(contact(side,world(side,.12,-5.45,-.18))>.52);
  assert.equal(contact(side,world(side,.12,-6.45,-.18)),0);
  const g=front.guard;
  for(const [x,y,u,v]of g.boxes)for(const a of [x,u])for(const b of [y,v]){
    // The civil allowance is radial, including at the four corners.
    for(let t=0;t<2*Math.PI;t+=Math.PI/8){
      const [e,n]=world(g,a+.112*Math.cos(t),b+.112*Math.sin(t));
      assert.equal(contact(front,[e,n,front.origin[2]]),0);
    }
  }
});

test("The packed V9 geometry contains the actual contact edges and clears all occupied parking",
  {skip:!process.env.TOUGE_GLASS_REPLAY},()=>{
    const dir=process.env.TOUGE_GLASS_REPLAY;
    const read=file=>readFileSync(join(dir,file));
    const meta=JSON.parse(read("index.json")),doc=JSON.parse(read("lab-landmark.json"));
    checkLandmark(meta,doc);
    function packet(row){
      const bytes=read(row.file);
      assert.equal(createHash("sha256").update(bytes).digest("hex"),row.file.slice(0,64));
      return row.compressed?inflateSync(bytes):bytes;
    }
    const points=[];
    for(const row of meta.terrain){
      if(!row.parts.some(([slot])=>doc.slots.includes(slot)))continue;
      const data=packet(row);
      let offset=0;
      for(const [slot,n,k] of row.parts){
        if(doc.slots.includes(slot)){
          for(let j=0;j<n;j++){
            const v=offset+28*j;
            points.push([0,4,8].map(q=>data.readFloatLE(v+q)));
          }
        }
        offset+=n*28+k*4;
      }
      assert.equal(offset,data.length);
    }
    function present([x,y,z]){
      assert.ok(points.some(([u,v,w])=>Math.abs(x-u)<.00026&&Math.abs(y-v)<.00026&&
        Math.hypot(x-u,y-v,z-w)<.00026),"Missing vertex near "+[x,y,z]);
    }
    for(const profile of footingProfiles){
      for(const [x,y,u,v,a,b]of profile.slabs){
        present(world(profile,x,y,a));
        if(profile.id==="N2"&&x< -5)present(world(profile,x,v,b));
        else present(world(profile,u,y,b));
      }
      // Only exposed corners of the union, including the rear notch.
      const xs=new Set(profile.walls.flatMap(([x,,u])=>[x,u]));
      const ys=new Set(profile.walls.flatMap(([,y,,v])=>[y,v]));
      let corners=0;
      for(const x of xs)for(const y of ys){
        let inside=0;
        for(const i of [-.001,.001])for(const j of [-.001,.001])
          if(profile.walls.some(r=>distance([x+i,y+j],r)===0))inside++;
        if(inside%2===1){
          present(world(profile,x,y,-1.35));
          corners++;
        }
      }
      assert.equal(corners,profile.id==="N1"?10:4);
    }
    const pads=JSON.parse(read("hardstanding.json"));
    assert.equal(pads.cell,.1);
    for(const {size:[w],origin:[x,y],packet:row}of pads.areas){
      const data=packet(row);
      for(let i=0;i<data.length;i++)if(data[i]){
        const xy=[x+(i%w+.5)*.1,y+(Math.floor(i/w)+.5)*.1];
        for(const p of footingProfiles){
          const q=local(p,...xy);
          assert.ok([...p.walls,...p.slabs].every(r=>distance(q,r)>1.05+.072));
        }
      }
    }
  });
