import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {canopy} from "./fuji-canopy.mjs";

const sample=[[17,-53,4,8,3],[-422,7,-12,18,1.6],[6,8,20,6,4.6]];
const close=(a,b)=>Math.abs(a-b)<1e-7;

test("placement depends on the tree, independent of batches and traversal order",()=>{
  assert.deepEqual(canopy([]),{near:[],far:[],branches:[]});
  const before=structuredClone(sample);
  const first=canopy(sample);
  assert.deepEqual(canopy(sample),first);
  const reversed=canopy([...sample].reverse());
  for(const key of Object.keys(first)){
    assert.deepEqual(first[key],sample.flatMap(t=>canopy([t])[key]));
    assert.deepEqual(reversed[key],[...sample].reverse().flatMap(t=>canopy([t])[key]));
  }
  assert.deepEqual(sample,before);
  for(const t of [[0,1,2,3,0],[0,0,0,-1,2],[0,0,NaN,3,1],[Infinity,0,0,1,1]])
    assert.throws(()=>canopy([t]),/tree envelope/);
});

function checkTree(tree) {
  const [x,y,z,h,r]=tree;
  const {near,far,branches}=canopy([tree]);
  assert.ok(near.length>=14&&near.length<=19&&far.length>=4&&far.length<=7);
  assert.equal(new Set(near).size,near.length);
  assert.ok(far.every(row=>near.includes(row)));
  for(const row of near){
    const [east,north,base,radius,rise,kind,id]=row;
    assert.ok(row.length===7&&row.every(Number.isFinite));
    assert.ok(kind===3&&Number.isSafeInteger(id)&&id>=0&&id<2**24);
    assert.ok(radius>0&&Math.hypot(east-x,north-y)+radius<=r+1e-7);
    assert.ok(rise>0&&base>=z&&base+rise<=z+h+1e-7);
  }
  assert.ok(far.some(([a,b,c,,d])=>a===x&&b===y&&c<z+.7*h&&c+d>z+.7*h));
  assert.ok(far.some(([a,b,c,,d])=>close(c+d,z+h)&&Math.hypot(a-x,b-y)>.1*r));
  assert.ok(far.some(([,,base])=>base<z+.25*h));
  for(const row of branches){
    const [a,b,base,width,rise,angle,lean,seed]=row;
    assert.ok(row.length===8&&row.every(Number.isFinite));
    assert.ok(a===x&&b===y&&base>=z&&base<z+.7*h);
    assert.ok(width>0&&rise>0&&lean>0&&seed>=0&&seed<1&&angle>=0&&angle<2*Math.PI);
    const d=rise*lean, u=x+d*Math.cos(angle), v=y+d*Math.sin(angle);
    assert.ok(d+width<=r&&base+rise<=z+h);
    assert.ok(far.some(([east,north,c,,height])=>
      close(east,u)&&close(north,v)&&c<base+rise&&base+rise<c+height));
  }
  // Conservative overlap proxy, not a pixel or alpha-coverage test.
  for(const rows of [near,far]){
    const linked=new Set([rows[0]]);
    for(const [a,b,c,w,d] of linked){
      for(const row of rows){
        const [u,v,q,radius,height]=row;
        if(Math.hypot(a-u,b-v)<.82*(w+radius)&&Math.abs(c+d*.5-q-height*.5)<.43*(d+height))
          linked.add(row);
      }
    }
    assert.equal(linked.size,rows.length,"detached spray");
  }
  return [near.length,far.length,branches.length];
}

test("short and tall trees preserve the crown, irregular limb endpoints and top tuft",()=>{
  const variants=new Set();
  for(const t of sample) checkTree(t);
  for(let i=0;i<512;i++){
    const tree=[i*2,-i*4,77,5+i%21,1.15+.5*(i%8)];
    variants.add(checkTree(tree)[2]);
  }
  assert.deepEqual([...variants].sort(),[3,4,5]);
});

const file=new URL("generated/skyline-art/v5/index.json",import.meta.url);
test("generated Skyline trees fit both LODs within the original instance budget",
  {skip:!existsSync(file)},()=>{
    const {trees}=JSON.parse(readFileSync(file));
    assert.ok(trees.length>0);
    let closeCount=0,farCount=0,wood=0;
    for(const t of trees){
      const [a,b,c]=checkTree(t);
      closeCount+=a;farCount+=b;wood+=c;
    }
    assert.ok(closeCount+wood<23*trees.length);
    assert.ok(farCount<7*trees.length);
  });
