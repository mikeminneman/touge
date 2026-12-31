import assert from "node:assert/strict";
import {test} from "node:test";
import {rainFrame,dropAt,shelterRanges,createRain,rainExposure,rainSurfaces} from "./sky-rain.mjs";

const pose={eye:[88.5,-436.5,52],forward:[0,1,0],right:[1,0,0],up:[0,0,1],tx:1,ty:.5};

test("Time is fixed by the viewer, including across the 64 s boundary in calm air",()=>{
  for(const wind of [0,.6,1]){
    const a=rainFrame(pose.eye,0,wind),b=rainFrame(pose.eye,64,wind);
    assert.deepEqual(a,b);
    assert.equal(rainFrame(pose.eye,-.5,wind).clock,63.5);
    assert.notEqual(rainFrame(pose.eye,4.75,wind).clock,a.clock);
    const previous=rainFrame(pose.eye,64-rainExposure,wind);
    for(let x=40;x<120;x++){
      const p=dropAt(a,x,-353,13),q=dropAt(previous,x,-353,13+dropAt(a,x,-353,13).period);
      assert.deepEqual(q.plane,p.plane);
      for(let i=0;i<3;i++)assert.ok(Math.abs(q.position[i]+rainExposure*p.velocity[i]-p.position[i])<1e-10);
    }
  }
  assert.throws(()=>rainFrame([1,NaN,0]));
  assert.throws(()=>rainFrame(pose.eye,Infinity));
});

test("A turn or shelter-map snap cannot reseed an airborne drop",()=>{
  const a=rainFrame([100.2,122,52],3,.7),b=rainFrame([105.2,121,56.7],3,.7);
  assert.notEqual(a.key,b.key);
  const p=dropAt(a,85,100,19);
  assert.deepEqual(p,dropAt(b,85,100,19));
  const total=rainFrame(pose.eye,3,1),still=rainFrame(pose.eye,3,0);
  const q=dropAt(total,85,100,19),r=dropAt(still,85,100,19);
  assert.ok(Math.abs(Math.hypot(...q.velocity.slice(0,2))/-q.velocity[2]-.24)<1e-12);
  assert.equal(q.position[2],r.position[2]);
  assert.ok(q.velocity[2]<=-7&&q.velocity[2]>=-8.5);
  assert.equal(Math.hypot(...r.velocity.slice(0,2)),0);
});

test("The sheared coordinate stays fixed on inclined rain and supports a tilted road",()=>{
  const a=rainFrame(pose.eye,1.25,.8);
  const drop=dropAt(a,78,-343,15);
  for(const dt of [0,rainExposure,.27]){
    const p=drop.position.map((v,i)=>v+drop.velocity[i]*dt);
    for(let i=0;i<2;i++)assert.ok(Math.abs(p[i]+p[2]*a.drift[i]-drop.plane[i])<1e-10);
  }
  const N=[.10,-.07,Math.sqrt(1-.01-.0049)],du=.039,dv=-.048;
  const dz=-(N[0]*du+N[1]*dv)/(N[2]-N[0]*a.drift[0]-N[1]*a.drift[1]);
  const actual=[du-a.drift[0]*dz,dv-a.drift[1]*dz,dz];
  assert.ok(Math.abs(actual.reduce((s,v,i)=>s+N[i]*v,0))<1e-10);
});

test("A moving eye and steering change projected streaks independently of gravity",()=>{
  const frame=rainFrame([0,0,1.4],0,0);
  const drop=dropAt(frame,1,5,0);
  function projected(t,drive,turn){
    const [x,y,z]=drop.position.map((v,i)=>v+drop.velocity[i]*t);
    const u=y-drive*t,c=Math.cos(turn*t),s=Math.sin(turn*t);
    const depth=x*s+u*c;
    return [(x*c-u*s)/depth,(z-1.4)/depth];
  }
  const [x,y]=projected(0,0,0);
  assert.equal(projected(-rainExposure,0,0)[0],x);
  assert.ok(projected(-rainExposure,0,0)[1]>y);
  assert.ok(projected(-rainExposure,25,0)[0]<x);
  assert.ok(projected(-rainExposure,25,.5)[0]>projected(-rainExposure,25,0)[0]);
});

const tile={geo:{vao:2,parts:[
  {first:0,count:3,slot:2,box:[0,3,80,-450,49,100,-405,55]},
  {first:3,count:6,slot:25,box:[3,6,80,-445,57,100,-412,59]},
  {first:9,count:3,slot:2,box:[9,3,80,-445,210,100,-412,215]},
  {first:12,count:3,slot:3,box:[12,3,80,-445,50,100,-412,54]}]}};

test("Posts block rain but never receive splash jets",()=>{
  assert.deepEqual(rainSurfaces,[2,6,11]);
  assert.ok(!rainSurfaces.includes(3));
  const caster={geo:{parts:[tile.geo.parts[3]]}};
  assert.deepEqual(shelterRanges(caster,rainFrame(pose.eye)),[[12,3]]);
});

test("Roof and roadside hardware stay in the caster list even if behind the camera",()=>{
  const frame=rainFrame(pose.eye,0,1);
  assert.deepEqual(shelterRanges(tile,frame),[[0,9],[12,3]]);
  assert.deepEqual(shelterRanges({...tile,sky:true},frame),[]);
  assert.deepEqual(shelterRanges(tile,rainFrame([-1,100,0])),[]);
  assert.equal(rainFrame(pose.eye,5,1).key,frame.key);
  assert.notEqual(rainFrame(pose.eye,0,.2).key,frame.key);
});

function fake(complete=true){
  const caps=new Set(["DITHER","SCISSOR_TEST","DEPTH_TEST","CULL_FACE","SAMPLE_ALPHA_TO_COVERAGE"]);
  const state={DRAW_FRAMEBUFFER_BINDING:null,RENDERBUFFER_BINDING:71,
    VIEWPORT:[0,0,982,552],COLOR_WRITEMASK:[true,true,true,false],
    CURRENT_PROGRAM:36,VERTEX_ARRAY_BINDING:70,DEPTH_WRITEMASK:true,DEPTH_FUNC:"GEQUAL",
    ACTIVE_TEXTURE:9,DEPTH_BITS:24,BLEND_SRC_RGB:1,BLEND_DST_RGB:2,BLEND_SRC_ALPHA:3,
    BLEND_DST_ALPHA:4,BLEND_EQUATION_RGB:5,BLEND_EQUATION_ALPHA:6};
  const inspect=()=>JSON.stringify([state,[...caps].sort(),[...bindings]]);
  const bindings=new Map([[0,5],[9,10]]),log=[];
  const gl={log,inspect,drawingBufferWidth:982,drawingBufferHeight:552,
    isContextLost:()=>false,getParameter:k=>k==="TEX"?bindings.get(state.ACTIVE_TEXTURE):state[k],
    isEnabled:k=>caps.has(k),enable:k=>caps.add(k),disable:k=>caps.delete(k),
    activeTexture:x=>state.ACTIVE_TEXTURE=x,bindTexture:(_,v)=>bindings.set(state.ACTIVE_TEXTURE,v),
    viewport:(...s)=>state.VIEWPORT=s,colorMask:(...s)=>state.COLOR_WRITEMASK=s,
    useProgram:id=>state.CURRENT_PROGRAM=id,bindVertexArray:id=>state.VERTEX_ARRAY_BINDING=id,
    depthMask:x=>state.DEPTH_WRITEMASK=x,depthFunc:x=>state.DEPTH_FUNC=x,
    blendEquationSeparate:(x,y)=>{state.BLEND_EQUATION_RGB=x;state.BLEND_EQUATION_ALPHA=y;},
    blendFuncSeparate:(a,b,c,d)=>{state.BLEND_SRC_RGB=a;state.BLEND_DST_RGB=b;state.BLEND_SRC_ALPHA=c;state.BLEND_DST_ALPHA=d;},
    bindFramebuffer:(_,x)=>state.DRAW_FRAMEBUFFER_BINDING=x,
    bindRenderbuffer:(_,x)=>state.RENDERBUFFER_BINDING=x,
    createShader:()=>80,createProgram:()=>81,createTexture:()=>82,createRenderbuffer:()=>83,createFramebuffer:()=>84,
    getShaderParameter:()=>true,getProgramParameter:()=>true,checkFramebufferStatus:()=>complete?1:0,
    drawElements(){
      assert.equal(state.DRAW_FRAMEBUFFER_BINDING,84);
      assert.equal(state.DEPTH_WRITEMASK,true);
      for(const name of ["DITHER","SCISSOR_TEST","BLEND","CULL_FACE"])assert.ok(!caps.has(name));
      log.push("shelter");
    },
    drawArraysInstanced(){
      assert.equal(state.DRAW_FRAMEBUFFER_BINDING,null);
      assert.equal(state.DEPTH_WRITEMASK,false);
      for(const name of ["DITHER","SCISSOR_TEST","BLEND","DEPTH_TEST"])assert.ok(caps.has(name));
      log.push("quads");
    },
    FRAMEBUFFER_COMPLETE:1,TEXTURE0:0,TEXTURE_BINDING_2D:"TEX"
  };
  for(const k of [...Object.keys(state),...caps,"BLEND","GEQUAL"])gl[k]=k;
  for(const k of ["shaderSource","compileShader","attachShader","deleteShader","linkProgram",
    "getUniformLocation","deleteProgram","uniform1i","uniform1f","uniform3fv","uniform2fv",
    "uniform2iv","uniform2f","texStorage2D","texParameteri","renderbufferStorage","clearBufferfv",
    "framebufferRenderbuffer","framebufferTexture2D","deleteTexture","deleteFramebuffer",
    "deleteRenderbuffer"])gl[k]=()=>{};
  return gl;
}

test("Restore the split, cache the roof, and rerender only for moved coverage or changed content",()=>{
  const gl=fake(),before=gl.inspect(),study=createRain(gl),report={calls:0,triangles:0,maps:0};
  study.draw(pose,[tile],report,{version:3});
  assert.deepEqual(gl.log,["shelter","shelter","quads"]);
  assert.equal(gl.inspect(),before);
  assert.equal(report.rainMaps,1);
  study.draw(pose,[tile],report,{version:3,phase:2});
  assert.equal(report.rainMaps,0);
  study.draw(pose,[tile],report,{version:3,phase:2,wind:.1});
  assert.equal(report.rainMaps,1);
  study.draw(pose,[tile],report,{version:4,phase:2,wind:.1});
  assert.equal(report.rainMaps,1);
  assert.equal(report.maps,3);
  assert.equal(gl.inspect(),before);
  assert.equal(study.resident,640*640*8);
  study.dispose();
  assert.equal(study.resident,0);
});

test("No unsheltered fallback on incomplete attachments or missing depth",()=>{
  const gl=fake(false),before=gl.inspect(),study=createRain(gl),report={};
  study.draw(pose,[tile],report,{version:1});
  assert.equal(study.resident,0);
  assert.equal(report.rain,false);
  assert.deepEqual(gl.log,[]);
  assert.equal(gl.inspect(),before);
  const empty=fake();
  empty.DEPTH_BITS="absent";
  createRain(empty).draw(pose,[tile],report);
  assert.deepEqual(empty.log,[]);
});

test("No draw when dry and no state leak on interrupted shelter generation",()=>{
  const gl=fake(),before=gl.inspect(),study=createRain(gl);
  study.draw(pose,[tile],{},{strength:0});
  assert.equal(study.resident,0);
  gl.drawElements=()=>{throw Error("test loss");};
  assert.throws(()=>study.draw(pose,[tile],{}),/test loss/);
  assert.equal(gl.inspect(),before);
  study.dispose();
});

test("rain lends the current shelter to a reflection and closes it on either exit",()=>{
  const gl=fake(),study=createRain(gl),before=gl.inspect();
  let calls=0;
  const options={version:7,wind:.65,phase:10,onShelter:({texture,frame})=>{
    assert.deepEqual(gl.inspect(),before);
    assert.ok(texture);
    assert.deepEqual(frame,rainFrame(pose.eye,10,.65));
    calls++;
  }};
  const report={maps:0,calls:0,triangles:0};
  study.draw(pose,[tile],report,options);
  assert.equal(report.rainMaps,1);
  study.draw(pose,[tile],report,options);
  assert.equal(report.rainMaps,0);
  assert.equal(calls,2);
  assert.throws(()=>study.draw(pose,[tile],report,{...options,onShelter(){throw Error("inner");}}),/inner/);
  assert.deepEqual(gl.inspect(),before);
  study.dispose();
});
