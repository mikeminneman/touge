import test from "node:test";
import assert from "node:assert/strict";
import {bearing,check,choose,fraction,partition,pathShape,projection,view} from "./fuji-drive-model.mjs";

test("3721 south can have a hidden mesh peak and a visible flank at the centre eye",()=>{
  const series=Array.from({length:3},()=>Array.from({length:241},()=>[65,0,0,0,0]));
  series[0][120]=[65,1,1,1,0];
  const clips=[{id:"S3721",series}];
  const state=choose(clips,"?view=S3721&eye=1&t=120");
  assert.equal(view(state).d,3721);
  assert.equal(bearing(state).readout,"0/65 base  ·  0/65 proposed");
  assert.doesNotMatch(bearing(state).story,/2,061/);
  state.eye=0;
  const direct=choose(clips,"?view=S3721");
  assert.deepEqual(bearing(state),bearing(direct));
  assert.equal(bearing(direct).marker,"PEAK HIDDEN");
  assert.equal(bearing(state).readout,"1/65 base  ·  1/65 proposed");
  assert.match(bearing(state).story,/10 of 2,061 pixels/);
  state.offset=124;
  assert.equal(view(state).d,3725);
  assert.equal(bearing(state).readout,"0/65 base  ·  0/65 proposed");
  assert.doesNotMatch(bearing(state).story,/2,061/);
});

function sample(){
  const arch={archive:19,frame:"test",axes:"ENU",origin:[1,2,3]};
  const model={type:"touge/fuji-drive/2",archive:"b19",frame:"test",origin:[1,2,3],peak:[4,5,6],
    total:14000,index:"abc",clips:["N6200","S3675"].map(id=>({id,
      series:[0,1,2].map(()=>Array.from({length:241},()=>[50,49,46,40,1]))}))};
  return {arch,model};
}

test("Fuji routes use forward guide stations on both approaches",()=>{
  const {model,arch}=sample();
  assert.equal(check(model,arch,"abc").type,"trackside");
  const north=view(choose(model.clips,"?view=N6200&t=0&eye=1"));
  assert.deepEqual([north.d,north.height,north.lateral,north.back],[6320,.965,-1.1,true]);
  const south=view(choose(model.clips,"?view=S3675&t=245&eye=2&air=-2"));
  assert.deepEqual([south.d,south.lateral,south.back,south.air],[3795,1.1,false,.25]);
  assert.equal(choose(model.clips,"?view=N44&t=NaN").offset,120);
});

test("Reject a stale ground, wrong eye series or impossible plant count",()=>{
  for(const change of [
    a=>a.index="other",a=>a.origin[0]+=.1,a=>a.archive="b18",a=>a.frame="new",
    a=>a.clips.push(a.clips[0]),a=>a.clips[0].series.pop(),a=>a.clips[0].series[0].pop(),
    a=>a.clips[0].series[2][120]=null,a=>a.clips[0].series[1][7][3]=48,
    a=>a.clips[0].series[2][112][4]=2,
  ]){
    const {model,arch}=sample();change(model);
    assert.throws(()=>check(model,arch,"abc"),/do not match/);
  }
});

test("Out-of-frame samples break the curve while hidden summits keep a bearing",()=>{
  const line=[[8,7,6,3,1],null,[10,0,0,0,0]];
  assert.equal(fraction(line[0]),.75);
  assert.equal(fraction(null),null);
  assert.equal(pathShape(line),"M0 8.50 M2 31.00");
  const camera={eye:[10,20,30],right:[1,0,0],up:[0,0,1],forward:[0,1,0]};
  assert.deepEqual(projection(camera,[10,1020,30]),{x:.5,y:.5,km:1});
  assert.equal(projection(camera,[10,0,30]),null);
  assert.equal(projection(camera,[10,120,91]),null);
});

test("Draw groups retain all complete faces, winding, relative order and bounds",()=>{
  const points=new Float32Array(8*9);
  for(let i=0;i<9;i++)points.set([(i%2)*800-2,i*16,(i-3)*50],i*8);
  const sets=[[0,2,4],[1,5,3],[2,4,0],[7,1,5],[8,2,6]];
  const ids=new Uint32Array(Array.from({length:1800},()=>sets).flat(2));
  const ranges=partition(points,ids,"ground");
  assert.equal(ranges.length,2);
  let next=0;
  for(const [start,len,x,y,z,r] of ranges){
    assert.equal(start,next);next+=len;
    const pieces=sets.filter(a=>a[0]%2===ids[start]%2);
    assert.deepEqual(Array.from(ids.slice(start,start+len)),Array.from({length:1800},()=>pieces).flat(2));
    for(const i of ids.slice(start,start+len))
      assert.ok(Math.hypot(points[8*i]-x,points[8*i+1]-y,points[8*i+2]-z)<r);
  }
  assert.equal(next,ids.length);
});
