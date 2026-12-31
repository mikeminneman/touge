import test from "node:test";
import assert from "node:assert/strict";
import {bindSolar,directional,solarFrame} from "./sky-shadow.mjs";
import {groundVertex,groundFragment,plantVertex,plantFragment} from "./growth-shaders.mjs";
import {skyVertex,skyFragment} from "./art-pass-shaders.mjs";

const point=[3004.036,-8101.117,137.5];
const modes=["overhead","low"];
const dot=(a,b)=>a.reduce((sum,v,i)=>sum+v*b[i],0);
const axis=(frame,i)=>frame.basis.slice(i*3,(i+1)*3);
const nearly=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,`${a} ≠ ${b}`);
const raster=(frame,xyz,i)=>dot(xyz.map((x,j)=>x-frame.anchor[j]),axis(frame,i))/frame.texel+frame.side/2;

test("a solar preset is explicit, validated and in local ENU",()=>{
  for(const mode of ["",undefined,"off","constructor",null,true])assert.equal(solarFrame(point,mode),null);
  assert.throws(()=>solarFrame([1,2,NaN],"low"));
  assert.throws(()=>solarFrame([1,2],"low"));
  assert.throws(()=>solarFrame(point,"low",768));
  assert.throws(()=>solarFrame(point,"low",1539));
  const high=solarFrame(point,"overhead"),low=solarFrame(point,"low");
  assert.notEqual(high.key,low.key);
  for(const frame of [high,low]){
    for(let i=0;i<3;i++)for(let j=0;j<3;j++)nearly(dot(axis(frame,i),axis(frame,j)),i===j?1:0);
    const [e,n,u]=axis(frame,2);
    nearly(Math.atan2(e,n)*180/Math.PI,frame.azimuth);
    nearly(Math.asin(u)*180/Math.PI,frame.elevation);
    nearly(raster(frame,frame.anchor,0),768);
    nearly(raster(frame,frame.anchor,1),768);
  }
});

test("a fixed leaf remains in the same texel and alpha phase through a 250 m approach",()=>{
  for(const mode of modes){
    const first=solarFrame(point,mode);
    const steps=new Set();
    for(let j=-250;j<=250;j++){
      const eye=point.map((x,i)=>x+[.38,-.31,.086][i]*j);
      const frame=solarFrame(eye,mode);
      steps.add(frame.key);
      for(let k=0;k<2;k++){
        const delta=(raster(frame,point,k)-raster(first,point,k))/64;
        nearly(delta,Math.round(delta));
        const residual=raster(frame,eye,k)-frame.side/2;
        assert.ok(Math.abs(residual)<=32.00001);
        // The full fade radius, maximum anchor error and bilinear edge
        // samples all fit within the depth texture without wrapping.
        assert.ok(Math.abs(residual)+57/frame.texel+2<frame.side/2);
      }
    }
    assert.ok(steps.size>20&&steps.size<150);
    assert.equal(solarFrame(first.anchor,mode).key,first.key);
  }
});

test("a trunk base and its projected tip are collinear in sunlight, with reverse depth",()=>{
  for(const mode of modes){
    const frame=solarFrame(point,mode),sun=axis(frame,2);
    const height=6;
    const tip=point.map((n,j)=>n+(j===2?height:0));
    const impact=tip.map((n,j)=>n-sun[j]*height/sun[2]);
    nearly(impact[2],point[2]);
    for(let i=0;i<2;i++)nearly(raster(frame,tip,i),raster(frame,impact,i));
    assert.ok(dot(tip,sun)>dot(impact,sun));
    const run=Math.hypot(impact[0]-point[0],impact[1]-point[1]);
    nearly(run,height/Math.tan(frame.elevation*Math.PI/180));
    assert.ok(mode==="low"?run>12:run<3);
  }
});

test("ordered leaf coverage has sixteen distinct thresholds and no holes in solid bark",()=>{
  const threshold=(x,y)=>{
    x&=3;y&=3;
    const a=((x^y)&1)*2+(y&1);
    const b=((x^y)&2)+(y>>1);
    return (4*a+b+.5)/16;
  };
  const values=[];
  for(let x=0;x<4;x++)for(let y=0;y<4;y++){
    values.push(threshold(x,y));
    assert.equal(threshold(x,y),threshold(x-64,y+64));
  }
  for(let i=0;i<=16;i++)assert.equal(values.filter(t=>i/16>=t).length,i);
  const fs=directional(plantVertex,plantFragment,"plant")[1];
  assert.match(fs,/4\*a\+b\)\+\.5\)\/16\./);
  assert.match(fs,/ivec2\(gl_FragCoord\.xy\)&3/);
});

test("the caster gates trial uniforms by program and clears them for control draws",()=>{
  const a={},b={},events=[];
  const gl={
    getUniformLocation:(program,name)=>({program,name}),
    uniform1i:(slot,n)=>events.push([slot.program,slot.name,n]),
    uniformMatrix3fv:(slot,transpose,matrix)=>assert.equal(!transpose&&matrix.length,9),
    uniform3fv:(slot,vec)=>assert.equal(vec.length,3)
  };
  const f=solarFrame(point,"overhead");
  bindSolar(gl,a,null);bindSolar(gl,a,f);bindSolar(gl,a,f);bindSolar(gl,b,f);
  bindSolar(gl,a,null);bindSolar(gl,b,solarFrame(point,"low"));
  assert.deepEqual(events,[[a,"solarOn",0],[a,"solarOn",1],[b,"solarOn",1],[a,"solarOn",0],[b,"solarOn",1]]);
});

test("float32 light coordinates keep their phase over register changes at Minami",()=>{
  const attrs={};
  const gl={
    getUniformLocation:(_,name)=>name,
    uniform1i(){},
    uniformMatrix3fv:(name,_,value)=>{attrs[name]=new Float32Array(value);},
    uniform3fv:(name,value)=>{attrs[name]=new Float32Array(value);}
  };
  const f32=Math.fround;
  const gpuPoint=point.map(f32),program={};
  for(const mode of modes){
    const origins=new Set();
    for(let j=-128;j<=128;j++){
      const eye=[point[0]+.71*j,point[1]-.69*j,point[2]+.1*j];
      const frame=solarFrame(eye,mode);
      bindSolar(gl,program,frame);
      origins.add(attrs.solarOrigin.join("/"));
      assert.ok(attrs.solarOrigin.every(n=>n%128===0));
      for(let k=0;k<2;k++){
        let v=0;
        for(let i=0;i<3;i++){
          const relative=f32(gpuPoint[i]-attrs.solarOrigin[i]);
          v=f32(v+f32(relative*attrs.solarBasis[k*3+i]));
        }
        const local=f32(v+attrs.solarOffset[k]);
        const ideal=(raster(frame,gpuPoint,k)-frame.side/2)*frame.texel;
        assert.ok(Math.abs(local-ideal)<.00004,"Drifting sun texel");
      }
    }
    assert.ok(origins.size>=3);
  }
});

test("receiver composes with the existing comparison and consumes no new samplers",()=>{
  for(const [kind,vs,fs] of [["sky",skyVertex,skyFragment],["ground",groundVertex,groundFragment],["plant",plantVertex,plantFragment]]){
    const [v,f]=directional(vs,fs,kind);
    assert.equal(f.match(/sampler/g)?.length,fs.match(/sampler/g)?.length);
    assert.match(f,/solarOn&&gl_FragCoord.x>=divider/);
    if(kind!=="sky"){
      assert.match(v,/if\(solarOn\)return vec4\(sunProject\(p\),1\.\)/);
      assert.match(f,/texture\(trialShade,q\+/);
      assert.match(f,/if\(!shadows\|\|d>=57\./);
    }
    assert.throws(()=>directional(vs,fs+fs,kind),/Unexpected/);
  }
  assert.throws(()=>directional("","","car"),/Unknown/);
  const [v,f]=directional(plantVertex,plantFragment,"plant");
  assert.match(f,/coverage\*alpha/);
  assert.match(f,/solarTrial\(\)&&!scatterLeaves/);
  const [v2,f2]=directional(plantVertex,plantFragment,"plant",false);
  assert.equal(v,v2);
  assert.doesNotMatch(f2,/leafPlane/);
  assert.match(f2,/solarTrial\(\)\?sunVisible/);
  const plain=plantFragment.replace("uniform bool scatterLeaves;","");
  const decorated=plain.replace("void main(){","uniform bool scatterLeaves;\nvoid main(){");
  const mixed=directional(plantVertex,decorated,"plant")[1];
  assert.equal(mixed.match(/uniform bool scatterLeaves;/g).length,1);
  assert.equal(directional(plantVertex,plain,"plant")[1].match(/uniform bool scatterLeaves;/g).length,1);
});
