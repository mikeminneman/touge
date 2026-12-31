import {test} from "node:test";
import assert from "node:assert/strict";
import {createMirror,mirrorRanges} from "./sky-mirror.mjs";

const view={eye:[0,0,921],right:[1,0,0],up:[0,0,1],forward:[0,1,0],tx:1,ty:.5,clip:[]};
function part(slot,first,x=0){
  return {slot,first,count:3,box:[first,3,x,0,920,x+1,10,922]};
}

test("Wet pass picks only close asphalt parts without bridging a paint gap",()=>{
  const tile={dist:0,geo:{parts:[part(2,0),part(11,3),part(3,6),part(2,9),part(6,12),part(2,15,110)]}};
  assert.deepEqual(mirrorRanges(tile,view),[[0,6],[9,3]]);
  assert.deepEqual(mirrorRanges({...tile,dist:120},view),[]);
  assert.deepEqual(mirrorRanges({...tile,sky:true},view),[]);
  assert.deepEqual(mirrorRanges(tile,{...view,clip:[[1,0,0,-130,5,6,7]]}),[]);
});

test("Inactive comparison never touches the graphics context or old frame",()=>{
  const gl={drawingBufferWidth:1024,drawingBufferHeight:576};
  const mirror=createMirror(gl),report={};
  for(const strength of [0,NaN,-1,1.1]){
    mirror.draw(view,[],report,{strength});
    assert.equal(report.mirror,false);
    assert.equal(report.mirrorCalls,0);
  }
  mirror.dispose();
});

test("Clip protects a reference half and forbids sampling a partial frame",()=>{
  const gl={drawingBufferWidth:1024,drawingBufferHeight:576,
    isContextLost:()=>false,SCISSOR_TEST:3,isEnabled:k=>k===3};
  const mirror=createMirror(gl),report={};
  mirror.draw(view,[],report,{strength:.82});
  assert.equal(report.mirror,false);
  assert.equal(report.mirrorCalls,0);
});

// A strict state machine instead of an emulated rasterizer. The actual
// projection and coverage were exercised separately in WebGL 2 on the laptop.
function mock({depth=24,stencil=8,complete=true,fade,edges=false}={}){
  const active=new Set(["DEPTH_TEST","BLEND"]),bindings=new Map([[0,10],[1,11],[2,12]]);
  const parameters={CURRENT_PROGRAM:21,VERTEX_ARRAY_BINDING:22,ACTIVE_TEXTURE:9,
    DEPTH_WRITEMASK:true,DEPTH_FUNC:"GEQUAL",READ_FRAMEBUFFER_BINDING:null,
    DRAW_FRAMEBUFFER_BINDING:null,DEPTH_BITS:depth,STENCIL_BITS:stencil,
    BLEND_COLOR:[.4,.5,.6,.7],BLEND_SRC_RGB:11,BLEND_DST_RGB:12,
    BLEND_SRC_ALPHA:13,BLEND_DST_ALPHA:14,BLEND_EQUATION_RGB:15,BLEND_EQUATION_ALPHA:16};
  const calls={copies:0,blits:0,draws:0,freed:0};
  const noop=()=>{};
  const gl={
    calls,drawingBufferWidth:320,drawingBufferHeight:180,
    TEXTURE0:0,TEXTURE1:1,TEXTURE2:2,TEXTURE_BINDING_2D:"TEX",BLEND:"BLEND",
    SCISSOR_TEST:"SCISSOR_TEST",DEPTH_TEST:"DEPTH_TEST",EQUAL:"EQUAL",
    FRAMEBUFFER_COMPLETE:0,DEPTH_BUFFER_BIT:256,NEAREST:9728,
    isContextLost:()=>false,isEnabled:x=>active.has(x),
    enable:x=>active.add(x),disable:x=>active.delete(x),
    FUNC_ADD:0,ONE_MINUS_SRC_ALPHA:5,CONSTANT_ALPHA:1,ONE_MINUS_CONSTANT_ALPHA:2,ZERO:3,ONE:4,
    blendColor:(...rgba)=>parameters.BLEND_COLOR=rgba,
    blendEquationSeparate:(x,y)=>{parameters.BLEND_EQUATION_RGB=x;parameters.BLEND_EQUATION_ALPHA=y;},
    blendFuncSeparate:(x,y,z,w)=>{
      parameters.BLEND_SRC_RGB=x;parameters.BLEND_DST_RGB=y;
      parameters.BLEND_SRC_ALPHA=z;parameters.BLEND_DST_ALPHA=w;
    },
    depthMask:x=>parameters.DEPTH_WRITEMASK=x,depthFunc:x=>parameters.DEPTH_FUNC=x,
    getParameter:k=>k==="TEX"?bindings.get(parameters.ACTIVE_TEXTURE):parameters[k],
    activeTexture:x=>parameters.ACTIVE_TEXTURE=x,
    bindTexture:(_,v)=>bindings.set(parameters.ACTIVE_TEXTURE,v),
    bindFramebuffer:(_,v)=>parameters.DRAW_FRAMEBUFFER_BINDING=v,
    useProgram:x=>parameters.CURRENT_PROGRAM=x,
    bindVertexArray:x=>parameters.VERTEX_ARRAY_BINDING=x,
    createProgram:()=>25,createShader:()=>26,createTexture:()=>27,createFramebuffer:()=>28,
    getShaderParameter:()=>true,getProgramParameter:()=>true,
    checkFramebufferStatus:()=>complete?0:1,
    deleteTexture:()=>calls.freed++,
    copyTexSubImage2D:()=>calls.copies++,
    blitFramebuffer(...args){
      assert.equal(parameters.DRAW_FRAMEBUFFER_BINDING,28);
      assert.deepEqual(args.slice(0,4),args.slice(4,8));
      assert.deepEqual(args.slice(-2),[256,9728]);
      calls.blits++;
    },
    drawElements(){
      assert.equal(parameters.DRAW_FRAMEBUFFER_BINDING,null);
      assert.equal(parameters.DEPTH_WRITEMASK,false);
      assert.equal(parameters.DEPTH_FUNC,"EQUAL");
      assert.equal(active.has("BLEND"),edges||fade!==undefined);
      if(edges){
        assert.deepEqual([parameters.BLEND_SRC_RGB,parameters.BLEND_DST_RGB,
          parameters.BLEND_SRC_ALPHA,parameters.BLEND_DST_ALPHA],[4,5,3,4]);
        assert.deepEqual([parameters.BLEND_EQUATION_RGB,parameters.BLEND_EQUATION_ALPHA],[0,0]);
      }else if(fade!==undefined){
        assert.deepEqual(parameters.BLEND_COLOR,[0,0,0,fade]);
        assert.deepEqual([parameters.BLEND_SRC_RGB,parameters.BLEND_DST_RGB,
          parameters.BLEND_SRC_ALPHA,parameters.BLEND_DST_ALPHA],[1,2,3,4]);
        assert.deepEqual([parameters.BLEND_EQUATION_RGB,parameters.BLEND_EQUATION_ALPHA],[0,0]);
      }
      calls.draws++;
    },
    state:()=>JSON.stringify([parameters,[...active],[...bindings]])
  };
  for(const k of Object.keys(parameters))gl[k]=k;
  for(const k of ["shaderSource","compileShader","attachShader","deleteShader",
    "linkProgram","getUniformLocation","uniform1i","uniform3fv","uniform2f","uniform1f","uniform4f",
    "texStorage2D","texParameteri","drawBuffers","framebufferTexture2D",
    "deleteFramebuffer","deleteProgram"])gl[k]=noop;
  return gl;
}

const tile={dist:0,geo:{vao:35,parts:[part(2,0),part(11,3),part(6,6),part(2,9)]}};

test("Near zero film strength, fade back to the original MSAA samples",()=>{
  for(const stencil of [0,8])for(const enabled of [false,true]){
    const gl=mock({fade:.5,stencil}),mirror=createMirror(gl);
    if(!enabled)gl.disable(gl.BLEND);
    const before=gl.state(),report={calls:0,triangles:0};
    mirror.draw(view,[tile],report,{strength:.05});
    assert.equal(gl.calls.draws,2);
    assert.equal(report.mirror,stencil?"traced":"projected");
    assert.equal(gl.state(),before);
    gl.drawElements=()=>{throw Error("blend interrupt");};
    assert.throws(()=>mirror.draw(view,[tile],report,{strength:.05}),/blend interrupt/);
    assert.equal(gl.state(),before);
    mirror.dispose();
  }
});

test("Resolve only a confirmed D24S8 format and preserve all original bindings",()=>{
  for(const config of [{},{stencil:0},{depth:16},{complete:false},{depth:0}]){
    const gl=mock(config),mirror=createMirror(gl),before=gl.state();
    const stats={triangles:6,calls:5};
    mirror.draw(view,[tile],stats,{strength:.82});
    const trace=config.stencil!==0&&config.depth===undefined&&config.complete!==false;
    const skip=config.depth===0;
    assert.equal(stats.mirror,skip?false:trace?"traced":"projected");
    assert.equal(gl.state(),before);
    assert.equal(gl.calls.blits,+trace);
    assert.equal(gl.calls.copies,+!skip);
    assert.equal(stats.triangles,skip?6:9);
    assert.equal(stats.calls,skip?5:7);
    assert.equal(gl.calls.draws,skip?0:2);
    assert.equal(mirror.resident,skip?0:320*180*(trace?8:4));
    assert.equal(stats.mirrorBytes,mirror.resident);
    mirror.dispose();
    assert.equal(mirror.resident,0);
  }
});

test("A surface resize releases the previous pair and a failed draw restores state",()=>{
  const gl=mock(),mirror=createMirror(gl),before=gl.state();
  mirror.draw(view,[tile],{triangles:0,calls:0},{strength:.55});
  gl.drawingBufferHeight=200;
  gl.drawElements=()=>{throw Error("test draw failure");};
  assert.throws(()=>mirror.draw(view,[tile],{},{strength:.82}),/test draw failure/);
  assert.equal(gl.state(),before);
  assert.equal(gl.calls.freed,2);
  assert.equal(mirror.resident,320*200*8);
  mirror.dispose();
  assert.equal(gl.calls.freed,4);
});

test("a borrowed shelter uses unit two only inside the wet trace and survives interruption",()=>{
  const gl=mock({}),before=gl.state(),mirror=createMirror(gl);
  const options={strength:.82,impact:{texture:84,strength:.9,frame:{centre:[0,4,0],drift:[.1,.03],clock:19}}};
  const checkBinding=()=>{
    gl.activeTexture(gl.TEXTURE2);
    assert.equal(gl.getParameter(gl.TEXTURE_BINDING_2D),84);
  };
  gl.drawElements=checkBinding;
  mirror.draw(view,[tile],{triangles:0,calls:0},options);
  assert.equal(gl.state(),before);
  gl.drawElements=()=>{checkBinding();throw Error("wet draw failure");};
  assert.throws(()=>mirror.draw(view,[tile],{},options),/wet draw failure/);
  assert.equal(gl.state(),before);
  mirror.dispose();
});

test("The signed reflection change preserves sample coverage and restores the blend state",()=>{
  for(const strength of [.035,.82])for(const enabled of [false,true]){
    const gl=mock({edges:true}),mirror=createMirror(gl);
    if(!enabled)gl.disable(gl.BLEND);
    const before=gl.state(),report={calls:0,triangles:0};
    mirror.draw(view,[tile],report,{strength,edges:true});
    assert.equal(gl.calls.draws,2);
    assert.equal(gl.state(),before);
    gl.drawElements=()=>{throw Error("interrupted");};
    assert.throws(()=>mirror.draw(view,[tile],report,{strength,edges:true}),/interrupted/);
    assert.equal(gl.state(),before);
    mirror.dispose();
  }
});

test("Opposite sign channels remain representable at zero and full strength",()=>{
  for(const fade of [0,.5,1])for(const base of [[0,1,0],[.05,.49,.25],[.99,.1,.25]]){
    for(const goal of [[0,0,0],[1,1,1],[.1,.67,.5],[1,.06,.3],base]){
      const delta=goal.map((v,j)=>v-base[j]);
      const weight=Math.max(0,...delta.map((v,j)=>-v/Math.max(base[j],1/255)));
      assert.ok(weight>=0&&weight<=1);
      for(let j=0;j<3;j++){
        const src=Math.max(0,delta[j]+weight*base[j])*fade;
        assert.ok(src>=0&&src<=1);
        const result=src+(1-weight*fade)*base[j];
        assert.ok(Math.abs(result-(base[j]+fade*delta[j]))<1e-10);
        if(base===goal)assert.equal(weight,0);
      }
    }
  }
});
