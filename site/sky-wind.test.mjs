import test from "node:test";
import assert from "node:assert/strict";
import {windPeriod,windFrame,windKey,bindWind,windAt,windModes,windRadius,windGLSL} from "./sky-wind.mjs";
import {windPins} from "./sky-wind-pins.mjs";
import {plantShapes} from "./growth-plants.mjs";
import {crown,speciesFirst} from "./growth-crown.mjs";

const pivot=[128,-3328,-72,.384];
const size=[1,1,1,1.2];
const type=[1.4,7,0,0];
const bud=[.1,.1,1.2],blade=[.8,.002],panicle=[.2,.502];
const add=(p,q)=>p.map((v,i)=>v+q[i]);
const distance=(p,q)=>Math.hypot(...p.map((v,i)=>v-q[i]));
const xyz=add(bud,pivot);
function wind(p,uv=blade,f=windFrame(0),kind=type){
  return windAt(add(p,pivot),pivot,p,uv,size,kind,f);
}

test("reviewed holds are unique zero-based rows in registered content-addressed packets",()=>{
  let total=0;
  for(const [key,rows] of windPins){
    assert.match(key,/^[0-9a-f]{64}\.bin$/);
    assert.ok(rows.size>0);
    let last=-1;
    for(const i of rows){assert.ok(Number.isInteger(i)&&i>last);last=i;total++;}
  }
  assert.equal(windPins.size,91);
  assert.equal(total,2518+45);
});

test("simple and enhanced silhouettes remain inside the stock motion survey boxes",()=>{
  const shapes=plantShapes([]);
  for(let i=0;i<8;i++)shapes.push([0,1,2].map(l=>crown(speciesFirst+i,l)));
  assert.equal(shapes.length,12);
  for(const [index,levels] of shapes.entries()){
    const low=index<2||index>=10;
    for(const {vertices:v} of levels)for(let i=0;i<v.length;i+=6){
      assert.ok(Math.hypot(v[i],v[i+1])<=(low?.99:1.04)+.000001);
      assert.ok(v[i+2]>=-.024001&&v[i+2]<=1.000001);
    }
  }
});

test("phase is in seconds, with an exact off position and a bounded stable clock",()=>{
  assert.equal(windPeriod,64);
  assert.deepEqual(windFrame(0),windFrame(64*38142));
  assert.deepEqual(windFrame(-.25),windFrame(63.75));
  assert.deepEqual(windFrame(1,9),windFrame(1,1));
  assert.deepEqual(windFrame(50,-1),windFrame(0,0));
  for(const frame of [null,windFrame(0,0),windFrame(194.5,0)]){
    assert.equal(windAt(xyz,pivot,bud,blade,size,type,frame),xyz);
    assert.equal(windKey(frame),"still");
  }
  assert.throws(()=>windFrame(NaN));
  assert.throws(()=>windFrame(4,Infinity));
  assert.ok(distance(wind(bud,blade,windFrame(-.00001)),wind(bud))<.00001);
});

test("10 Hz cast bucket is replayable, colour remains continuous and location is cached",()=>{
  const sent=[],p={};
  let count=0;
  const gl={getUniformLocation(program,k){
    count++;assert.equal(program,p);assert.equal(k,"skyWindClock");return 0;
  },uniform4f(...values){sent.push(values);}};
  const a=windFrame(3.411,.55),b=windFrame(3.431,.55);
  assert.equal(windKey(a),windKey(b));
  assert.notEqual(windKey(a),windKey(windFrame(3.46,.55)));
  assert.notEqual(windKey(a),windKey(windFrame(3.411,.56)));
  bindWind(gl,p,a,true);bindWind(gl,p,b,true);
  bindWind(gl,p,a);bindWind(gl,p,b);bindWind(gl,p,null,true);
  assert.equal(count,1);
  assert.deepEqual(sent[0],sent[1]);
  assert.equal(sent[0][1],3.4);
  assert.notDeepEqual(sent[2],sent[3]);
  assert.equal(sent[4][2],0);
});

test("gust phase follows a moving front across 128 m cells and survives changes of LOD",()=>{
  const a=windModes(windFrame(2),pivot);
  const b=windModes(windFrame(3),[pivot[0]+2.4,pivot[1]+1.8,pivot[2],pivot[3]]);
  assert.ok(distance(a,b)<1e-9);
  const x=windModes(windFrame(0),[127.99999,...pivot.slice(1)]);
  const y=windModes(windFrame(0),[128.00001,...pivot.slice(1)]);
  assert.ok(distance(x,y)<.0001);
  assert.deepEqual(wind(bud),wind(bud,blade,windFrame(0),[...type.slice(0,3),23]));
  assert.doesNotMatch(windGLSL,/\b(?:eye|lod|camera|texture|gl_VertexID|gl_InstanceID)\b/);
});

test("buried or tilted feet and currently oversized proxy corners stay fixed",()=>{
  for(const p of [[0,0,0],[.02,0,-.1],[.1,0,.02],[1.4,0,.5],[0,0,2]]){
    assert.deepEqual(wind(p),add(p,pivot));
  }
  const raised=add([.4,.2,.4],pivot);
  assert.strictEqual(windAt(raised,pivot,[0,0,-.1],blade,size,type,windFrame(2)),raised);
  assert.strictEqual(windAt(raised,pivot,[0,0,.03],blade,size,type,windFrame(2)),raised);
  const low=add([.4,.2,-.03],pivot);
  assert.strictEqual(windAt(low,pivot,[0,0,.4],blade,size,type,windFrame(2)),low);
  for(const [id,layer,limit] of [[8,0,.84],[10,1,.84],[15,2,.97]]){
    const info=[1.4,id,layer,0];
    for(const [r,h] of [[windRadius(id,size)+.001,.41],[.3,limit+.001]]){
      const original=add([r,0,h*info[0]],pivot);
      assert.strictEqual(windAt(original,pivot,[r/size[3],0,h],blade,size,info,windFrame(0)),original);
    }
    const original=add([.42,0,.6*info[0]],pivot);
    assert.ok(distance(windAt(original,pivot,[.35,0,.6],blade,size,info,windFrame(0)),original)>.00001);
  }
});

test("root-plane collar, broad upslope corners and signed road holds are motionless",()=>{
  for(const [id,layer,r,z] of [[3,0,.1,.1],[26,0,.32,.1],[8,0,.52,.4],[24,1,.45,.52],[18,2,.66,.85]]){
    const original=add([r,0,z],pivot);
    assert.equal(windAt(original,pivot,[0,0,z],blade,size,[1.4,id,layer,0],windFrame(2)),original);
  }
  const pin=[...size];pin[3]*=-1;
  assert.equal(windAt(xyz,pivot,bud,blade,pin,type,windFrame(1)),xyz);
});

test("flowering surfaces and wood resist rapid movement relative to the leafy tips",()=>{
  const rms=(p,uv,kind)=>Math.sqrt(Array.from({length:256},(_,j)=>{
    const x=wind(p,uv,windFrame(j*.25),kind);
    return distance(add(p,pivot),x)**2/256;
  }).reduce((a,b)=>a+b,0));
  const bladeMotion=rms(bud,blade,type);
  assert.ok(bladeMotion>.025&&bladeMotion<.115);
  assert.ok(rms(bud,panicle,type)<bladeMotion*.55);
  assert.ok(rms([.1,.1,.25],[.8,.405],type)<bladeMotion*.2);
  assert.ok(rms(bud,blade,[1.4,12,2,0])<rms(bud,blade,[1.4,24,1,0]));
  assert.ok(rms(bud,blade,[1.4,24,1,0])<bladeMotion);
});

test("all species use a non-expanding cylinder and never gain height",()=>{
  for(let model=0;model<29;model++){
    const layer=model>=11&&model<=23?2:model===10||model===24||model===25?1:0;
    const kind=[1.4,model,layer,0],cap=windRadius(model,size);
    assert.ok(cap>0&&cap<size[3]);
    for(let i=1;i<=512;i++){
      const a=i*2.39996,d=(i%51)/51*size[3],z=(i%97)/97*1.4;
      const p=[Math.cos(a)*d,Math.sin(a)*d,z];
      const q=wind(p,i%4===0?panicle:blade,windFrame(i*.037),kind);
      const [dx,dy,dz]=q.map((v,k)=>v-pivot[k]);
      assert.ok(Math.hypot(dx,dy)<=Math.max(cap,d)+1e-9);
      assert.ok(dz>=-1e-9&&dz<=z+1e-9);
      const sway=Math.hypot(dx-p[0],dy-p[1]);
      assert.ok(sway<=.16*Math.max(0,z-.035)+1e-9);
      assert.ok(dz>=Math.min(.035,z)+2*sway-1e-9);
    }
  }
});
