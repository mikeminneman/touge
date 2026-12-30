import test from "node:test";
import assert from "node:assert/strict";
import {matchesReview,pavementIndices,tollPaving} from "./toll-paving.mjs";
import {drawPavedGround} from "./stage-render.js";

test("only whole, registered triangles move to the apron range",()=>{
  const input=Uint32Array.from([6,3,0, 3,1,5, 5,4,2, 8,7,0, 7,6,4]);
  const copy=input.slice();
  const after=pavementIndices(input,[[0,1],[2,4]],3);
  assert.deepEqual([...after],[3,1,5, 7,6,4, 6,3,0, 5,4,2, 8,7,0]);
  assert.deepEqual(input,copy);
  assert.equal(after.byteLength,input.byteLength);
});

test("overlaps, out-of-bounds and changed counts cannot reassign grass",()=>{
  for(const ranges of [[[1,3],[2,3]],[[-1,1]],[[2,2]],[[2,5]],[[1,2]],[[1.1,3.1]]]){
    assert.throws(()=>pavementIndices(new Uint32Array(12),ranges,2),/Toll pavement/);
  }
});

test("wing selection separates whole ground faces from the original paving",()=>{
  const input=Uint32Array.from({length:24},(_,i)=>i);
  const after=pavementIndices(input,[[1,3],[5,6]],3,[0,4,7]);
  const ids=[3,6,0,4,7,1,2,5];
  assert.deepEqual([...after],ids.flatMap(i=>[3*i,3*i+1,3*i+2]));
  assert.equal(input[0],0);
  assert.equal(input.byteLength,after.byteLength);
  for (const wrong of [[1],[2],[5],[0,3,5],[6,2],[3,3],[-1],[.5],[8],[NaN]]) {
    assert.throws(()=>pavementIndices(input,[[1,3],[5,6]],3,wrong),/Toll pavement/);
  }
});

test("paved wing hides only the original wing on the revised side of the split",()=>{
  function draw(division,wing=9) {
    let surface="grass",limit=100;
    const calls=[];
    const gl={
      enable(){},disable(){limit=100;},
      scissor(x,y,width,height){assert.deepEqual([x,y,height],[0,0,50]);limit=width;},
      uniform1i(key,value){assert.equal(key,"material");surface=value;},
      drawElements(mode,count,type,bytes){calls.push([surface,limit,bytes/4,count]);}
    };
    drawPavedGround(gl,"material","road",{count:24,paved:9,wing},division,100,50);
    return calls;
  }
  const road=["road",100,15,9];
  assert.deepEqual(draw(0),[["grass",100,0,6],road]);
  assert.deepEqual(draw(36),[["grass",100,0,6],["grass",36,6,9],road]);
  assert.deepEqual(draw(100),[["grass",100,0,15],road]);
  assert.deepEqual(draw(36,0),draw(100));
});

test("unrelated meshes keep the original, explicit stale requests fail",async()=>{
  const scene={meshes:[{name:"ground",sha256:"other"}]};
  assert.equal(await tollPaving("",scene,false),null);
  await assert.rejects(tollPaving("",scene,true),/Toll pavement/);
});

test("matching terrain alone never enables a moved or ambiguous island",()=>{
  const base={project:"skyline",frame:"f",origin:[1,2,3]};
  const data={...base,version:1,inputs:{"stage.json":"s"},layers:{ground:"g",kerb:"k"}};
  const island={name:"kerb",sha256:"k"};
  const terrain={name:"ground",sha256:"g"};
  const scene={...base,hashes:data.inputs,meshes:[terrain,island]};
  assert.equal(matchesReview(scene,data),true);
  for(const diff of [{frame:"moved"},{origin:[1,3,2]},{hashes:{}},{meshes:[terrain]},
    {meshes:[terrain,island,island]},{meshes:[terrain,{...island,sha256:"other"}]}]){
    assert.equal(matchesReview({...scene,...diff},data),false);
  }
});
