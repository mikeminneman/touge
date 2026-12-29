import test from "node:test";
import assert from "node:assert/strict";
import {rideLink, scale, validate} from "./shoulders.mjs";

const spot={
  id:"bank",guide:6966.2293,side:"left",probe:2,widthReview:true,
  heightCm:[-2,-4,0].map(h=>Array.from({length:25},(_,i)=>i+h))
};

function fixture() {
  const ids=["before","after","bank","drop-a","drop-b","north","south"];
  const data={
    schema:"touge/shoulders/1",frame:"F",collision:"c",builds:[18,19],reports:["r1","r2"],
    surfaces:["a","b"],offsetCm:Array.from({length:25},(_,i)=>5+10*i),
    sections:ids.map(id=>structuredClone({...spot,id})),
  };
  const archives=[18,19].map((archive,i)=>({
    project:"skyline",archive,frame:"F",hashes:{
      report:data.reports[i],"collision.glb":"c","render/touge_surface.glb":data.surfaces[i]
    }
  }));
  return {data,archives};
}

test("only the matching archive pair and complete sampled profiles can display",()=>{
  const {data,archives}=fixture();
  assert.equal(validate(data,archives),data);
  assert.throws(()=>validate(data,archives.toReversed()));
  const wrong=structuredClone(archives);
  wrong[0].hashes["collision.glb"]="another";
  assert.throws(()=>validate(data,wrong));
  data.sections[1].heightCm[2].pop();
  assert.throws(()=>validate(data,archives));
});

test("gap mode retains the direction of the display error",()=>{
  const g=scale(spot,true,450,240);
  assert.deepEqual(g.lines.map(row=>row[2]),[0,-2,2]);
  assert.ok(g.y(-2)>g.y(0) && g.y(0)>g.y(2));
  const raw=scale(spot,false,450,240);
  assert.equal(raw.lines[0][10],8);
});

test("click selection is tied to the same offset grid across screen sizes",()=>{
  for(const width of [255,550,1200]) {
    const dims=scale(spot,true,width,220);
    for(let i=0;i<25;i++) assert.equal(dims.index(dims.x(i)),i);
    assert.equal(dims.index(-50),0);
    assert.equal(dims.index(width+20),24);
  }
});

test("links open the selected archived layer at matching poses",()=>{
  for(const side of ["left","right"]) {
    const links=[18,19].map(n=>new URL(rideLink({...spot,side},n),"http://localhost/").searchParams);
    links.forEach((params,i)=>{
      assert.equal(params.get("vs"),String(i+18));
      assert.equal(params.get("layer"),"reference");
      assert.equal(params.get("project"),"skyline");
      assert.equal(Number(params.get("m")),spot.guide-4);
      assert.equal(Number(params.get("yaw"))<0,side==="left");
      params.delete("vs");
    });
    assert.equal(links[0].toString(),links[1].toString());
  }
  assert.throws(()=>rideLink(spot,"../"));
});
