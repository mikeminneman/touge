import test from "node:test";
import assert from "node:assert/strict";
import {bindSeason,seasonVertex,seasonFragment,seasonBand} from "./sky-season.mjs";
import {control,plantVertex,plantFragment,groundVertex,groundFragment} from "./growth-shaders.mjs";
import {skyFragment} from "./art-pass-shaders.mjs";
import {directional} from "./sky-shadow.mjs";

test("autumn resets cleanly and is absent from the original, terrain and sky programs",()=>{
  const p={},q={},calls=[];
  const gl={getUniformLocation:(program,name)=>program===p?name:null,
    uniform1i:(slot,value)=>calls.push([slot,value])};
  bindSeason(gl,p,false);bindSeason(gl,p,true);bindSeason(gl,q,true);bindSeason(gl,p,false);
  assert.deepEqual(calls,[["autumnStudy",0],["autumnStudy",1],["autumnStudy",0]]);
  for(const source of [...Object.values(control),groundVertex,groundFragment,skyFragment]){
    assert.doesNotMatch(source,/seasonBand|autumnStudy|seasonColour/);
  }
  assert.doesNotMatch(seasonVertex+seasonFragment,/sampler|texture\(|discard|alpha|gl_Position|gl_FragDepth|\binout\b|\beye\b/);
  assert.match(seasonVertex,/!autumnStudy\|\|depthOnly/);
  assert.match(seasonVertex,/flat out highp vec4 seasonBand/);
  assert.match(seasonFragment,/flat in highp vec4 seasonBand/);
});

test("crown timing follows elevation, growth form and the seed, never the view",()=>{
  const root=[920,-2510,0,.72];
  const sample=(model,h=8)=>seasonBand(root,model,h);
  for(const model of [-1,15,16,28,29,1.5])assert.deepEqual(sample(model),[0,0,0,0]);
  const stages=new Set();
  for(let i=0;i<100;i++){
    const pos=[310+i*33,-1270-i*11],w=i/100;
    const low=seasonBand([...pos,-67,w],20,4),high=seasonBand([...pos,100,w],20,4);
    assert.ok(high[3]>=low[3]);
    assert.ok(high[3]<=seasonBand([...pos,100,w],20,12)[3]);
    assert.ok(low[3]<=seasonBand([...pos,-67,w],12,4)[3]);
    stages.add(Math.floor(high[3]*10));
    assert.deepEqual(high,seasonBand([...pos,100,w],20,4));
    assert.ok(seasonBand([...pos,100,w],24,1.6)[3]<=.25);
  }
  assert.ok(stages.size>=7);
  assert.ok(sample(4)[3]>sample(0)[3]);
  assert.ok(sample(10)[3]<=sample(25)[3]);
});

test("one plant colour pass protects the silhouette, twig pigments, bark and silver tips",()=>{
  const [vertex,fragment]=directional(plantVertex,plantFragment,"plant");
  assert.ok(vertex.includes(seasonVertex)&&fragment.includes(seasonFragment));
  assert.ok(vertex.indexOf("seasonRoot(root,model)")>vertex.indexOf("int model=int("));
  assert.ok(vertex.indexOf("seasonRoot(root,model)")<vertex.indexOf("xyz=skyWind("));
  const call=fragment.indexOf("rgb=seasonColour(rgb,uv,leaf.rgb)");
  assert.ok(call>fragment.indexOf("if(cover<.01"));
  assert.ok(call<fragment.indexOf("rgb=transmitted("));
  assert.ok(call<fragment.indexOf("rgb=wetTips?"));
  assert.ok(call<fragment.indexOf("pixel.rgb=weatherPath("));
  assert.match(fragment,/if\(gl_FragCoord.x>=divider\)rgb=seasonColour/);
  assert.match(seasonFragment,/hasBark!=0\|\|texel.y<0.\|\|\(natural&&texel.y>=.75\)/);
  assert.match(seasonFragment,/source.g-source.r/);
  assert.match(seasonFragment,/source.g-source.b/);
  assert.match(seasonFragment,/1.-smoothstep\(.56,.78,source.r\)/);
});

if(process.env.TOUGE_SEASON_REPLAY==="1")test("all signed control and proposal roots contribute to a mixed canopy",async t=>{
  const {readFileSync}=await import("node:fs");
  const {inflateSync}=await import("node:zlib");
  const {createHash}=await import("node:crypto");
  const {verify,roots}=await import("./growth-model.mjs");
  const base=new URL("./generated/projects/skyline/growth/",import.meta.url);
  const meta=verify(JSON.parse(readFileSync(new URL("index.json",base))));
  assert.equal(meta.id,"bceeb93f22d4a11d");
  const groups=Array.from({length:29},()=>({count:0,total:0}));
  const tree={weak:0,partial:0,strong:0,red:0},bands=[{n:0,turned:0},{n:0,turned:0}];
  for(const layer of [meta.parent,meta.proposal])for(const record of layer.cells){
    const buf=readFileSync(new URL(record.file,base));
    assert.equal(createHash("sha256").update(buf).digest("hex")+".bin",record.file);
    const data=inflateSync(buf);
    const a=roots(data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength),
      record,layer===meta.parent?0:1,true,layer.ranges,true);
    for(let i=0;i<a.length;i+=16){
      const model=a[i+13];
      const [r,g,b,w]=seasonBand(a.subarray(i,i+4),model,a[i+12]);
      assert.ok(w>=0&&w<=1&&r>=0&&g>=0&&b>=0);
      groups[model].count++;
      groups[model].total+=w;
      if(model<11||model>23)continue;
      const z=a[i+2]+meta.origin[2];
      const zone=z>=850&&z<900?bands[0]:z>=1000&&z<1050?bands[1]:null;
      if(zone){zone.n++;if(w>=.62)zone.turned++;}
      if(w<.22)tree.weak++;
      else if(w<.62)tree.partial++;
      else {tree.strong++;if(g<.60)tree.red++;}
    }
  }
  assert.equal(groups.reduce((n,b)=>n+b.count,0),1242665);
  assert.equal(tree.weak+tree.partial+tree.strong,52761);
  for(const i of [15,16,28])assert.equal(groups[i].total,0);
  assert.equal(groups[15].count+groups[16].count,1874);
  assert.ok(groups[24].total/groups[24].count<.16);
  assert.ok(tree.weak>15000&&tree.strong>23000&&tree.red<2000&&tree.red>600);
  assert.ok(bands[1].turned/bands[1].n>bands[0].turned/bands[0].n+.25);
  t.diagnostic(JSON.stringify({tree,bands,bamboo:groups[24],straw:groups[28]}));
});
