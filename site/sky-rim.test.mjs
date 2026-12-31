import test from "node:test";
import assert from "node:assert/strict";
import {existsSync,readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {dirname,resolve} from "node:path";
import {root,drive,packet,viewpoint} from "./growth-model.mjs";
import {unpack} from "./growth-assets.mjs";
import {checkRimParts,rimInRange,registerRim,rimStudy} from "./sky-rim.mjs";

test("The rim accepts only labelled vista geometry with valid counts and bounds",()=>{
  const row=[38,4,6,0,0,0,2,2,2];
  assert.deepEqual(checkRimParts([row,row]),{vertices:8,corners:12});
  for(const [i,v] of [[0,6],[0,2],[1,2],[1,3.1],[2,4],[3,4],[4,NaN],[8,Infinity]]){
    const changed=row.slice();changed[i]=v;
    assert.throws(()=>checkRimParts([row,changed]),/Invalid vista strip/);
  }
});

test("All four plan corners must fit inside the conservative streaming range",()=>{
  assert.ok(rimInRange([0,3,-1180,0,-99,2,0,9],[0,0,20]));
  assert.ok(!rimInRange([0,3,-1180,0,-99,2,1,9],[0,0,20]));
  assert.ok(!rimInRange([0,3,0,10,0,980,900,1],[0,0,0]));
  assert.ok(rimInRange([0,3,0,10,0,980,900,1],[500,450,0]));
});

test("A missing or damaged manifest is retryable and cannot submit geometry",async t=>{
  const previous=globalThis.fetch;
  t.after(()=>{globalThis.fetch=previous;});
  let n=0;
  globalThis.fetch=async url=>{
    assert.equal(url,root+"lab-rim.json");
    return ++n===1?new Response(null,{status:404}):new Response("{}");
  };
  const rim=rimStudy({},()=>assert.fail("Unexpected geometry"));
  assert.deepEqual(rim.near({}),[]);
  await assert.rejects(rim.load(),/Generate/);
  await assert.rejects(rim.load(),/Changed/);
  assert.equal(n,2);
  assert.equal(rim.bytes,0);
  rim.dispose();
  assert.throws(()=>rim.load(),/Disposed/);
});

const site=dirname(fileURLToPath(import.meta.url)),local=resolve(site,root);
const available=existsSync(resolve(local,"lab-rim.json"));
test("Private terrain pins, packet integrity, one-time accounting and teardown",{skip:!available},async t=>{
  const previous=globalThis.fetch;
  t.after(()=>{globalThis.fetch=previous;});
  const meta=JSON.parse(readFileSync(resolve(local,"index.json")));
  const doc=JSON.parse(readFileSync(resolve(local,"lab-rim.json")));
  const stale=structuredClone(meta);
  stale.terrain.at(-1).file="different.bin";
  await assert.rejects(registerRim(stale,doc),/Changed/);
  await assert.rejects(registerRim({...meta,mesh:"different"},doc),/Different/);
  let fail=true,uploads=0,disposed=0;
  globalThis.fetch=async url=>{
    assert.ok(url.startsWith(root)&&/^[a-z0-9-]+\.(bin|json)$/.test(url.slice(root.length)));
    const data=readFileSync(resolve(site,url));
    if(fail&&url===root+doc.packet.file){data[13]^=1;fail=false;}
    return new Response(data);
  };
  const rim=rimStudy(meta,(body,desc)=>{
    uploads++;
    return {...unpack(body,desc),record:desc,dispose(){disposed++;}};
  });
  await assert.rejects(rim.load(),/Changed/);
  assert.equal(uploads,0);
  assert.deepEqual(await Promise.all([rim.load(),rim.load()]),[169767,0]);
  assert.equal(rim.bytes,365248);
  assert.equal(await rim.load(),0);
  assert.equal(uploads,1);
  const path=drive(await packet(meta.drive));
  const camera=viewpoint(path,{m:4445,yaw:31,pitch:-7,fov:81,height:1.4,lateral:-1.45},1002/564);
  const [tile]=rim.near(camera);
  assert.ok(tile.sky);
  assert.equal(tile.geo.parts.length,68);
  assert.ok(tile.geo.parts.every(p=>p.slot===38));
  assert.equal(tile.geo.parts.reduce((s,p)=>s+p.count/3,0),1774);
  assert.deepEqual(rim.near({eye:[1e6,1e6,0]}),[]);
  rim.dispose();rim.dispose();
  assert.equal(disposed,1);
  assert.equal(rim.bytes,0);
  assert.deepEqual(rim.near(camera),[]);
});
