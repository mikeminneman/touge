import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {existsSync,readFileSync} from "node:fs";
import {checkMikuni,mikuniMap,mikuniShader,nearMikuni} from "./sky-mikuni.mjs";

const meta={id:"bceeb93f22d4a11d",frame:"a4d5ebe7fbf8424ccc68",
  mesh:"6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"};
const doc={...meta,version:1,cell:.1,origin:[500,-4651],size:[896,1280],cells:206854,
  radius:3.9,island:[519.576111040602,-4608.025520798576],
  raw:"c5ae5ed00963741bb52fb366fb7a3e102b3b7b4d5beceb6d037db557a33bcf41",
  mask:{compressed:true,size:896*1280,bytes:14702,
    file:"4f66ef8df8ecdf799abf72ce532498981c07c308412d5f71544b7dad6fa77562.bin"}};
const here={eye:[540,-4590,30]},away={eye:[540,-5001,0]};

test("a shifted, mirrored, stale or different Mikuni registration fails closed",()=>{
  checkMikuni(doc,meta);
  for(const change of [{origin:[500,-4651.1]},{size:[1280,896]},{cell:.2},{cells:206855},
      {raw:"stale"},{mask:{...doc.mask,bytes:14701}},{island:[519,-4608]},{radius:3.8},
      {mesh:"bad"},{id:"bad"},{frame:"bad"}]){
    assert.throws(()=>checkMikuni({...doc,...change},meta));
  }
  assert.throws(()=>checkMikuni(doc,{...meta,id:"replaced"}));
});
test("Mikuni never borrows the plaza unit outside the local active pass",()=>{
  assert.ok(nearMikuni(here));
  assert.ok(nearMikuni({eye:[150.001,-4580,999]}));
  assert.ok(!nearMikuni({eye:[150,-4580,0]}));
  assert.ok(!nearMikuni({eye:[200,-4900,0]}));
  const map=mikuniMap({},meta);
  assert.equal(map.bind(here,false),false);
  assert.equal(map.bind(away,true),false);
  assert.throws(()=>map.bind(here,true),/Load/);
});
test("shader consults only underlying terrain with bounded unfiltered local coverage",()=>{
  assert.match(mikuniShader,/if\(slot!=1&&slot!=12\)return base;/);
  assert.match(mikuniShader,/vec2\(500\.,-4651\.\)/);
  assert.match(mikuniShader,/texelFetch\(mask,q,0\)/);
  assert.match(mikuniShader,/smoothstep\(185\.,300\.,length\(p-eye\.xy\)\)/);
  assert.doesNotMatch(mikuniShader,/uniform|discard|FragDepth|gl_Position|plaza1/);
});
test("the independent chip variant leaves the original function and reservation intact",()=>{
  const [first,chip]=mikuniShader.split("// Alternate");
  assert.equal(createHash("sha256").update(first).digest("hex"),
    "5983b7da64dcbb72e0785a5d0fdfe475db35afae1ae56909b1d0d43b83ea8c7b");
  assert.match(chip,/mikuniChipSurface\(sampler2D mask,vec3 base,vec3 world,mat2 pixelStep\)/);
  assert.match(chip,/if\(slot!=1&&slot!=12\)return base;/);
  assert.match(chip,/range>=300\.\|\|material<=0\./);
  assert.match(chip,/smoothstep\(185\.,300\.,range\)/);
  assert.match(chip,/vec2\(519\.576111,-4608\.025521\)/);
  assert.match(chip,/texelFetch\(mask,q,0\)/);
});

// A clean checkout has no geographic packets. Check both signed local files,
// the real stream reader and an isolated GL binding record on a study host.
const root=new URL("./generated/projects/skyline/growth/",import.meta.url);
test("Mikuni signed pair and binding restoration",{skip:!existsSync(new URL("lab-mikuni.json",root))},async t=>{
  let unit=9;
  const bound=["","","","","","","","","Hakone","Minami"];
  const gl={ACTIVE_TEXTURE:1,MAX_TEXTURE_SIZE:2,TEXTURE_BINDING_2D:3,TEXTURE8:8,NO_ERROR:0,
    getParameter:key=>[null,unit,2048,bound[unit]][key],activeTexture:u=>unit=u,
    createTexture:()=>"Mikuni",bindTexture:(target,obj)=>bound[unit]=obj,
    texParameteri(){},isContextLost:()=>false,getError:()=>0,deleteTexture(){},
    texImage2D(target,lvl,fmt,w,h,border,f,type,bytes){
      assert.deepEqual([w,h],[896,1280]);
      assert.equal(bytes.reduce((s,x)=>s+(x>0),0),doc.cells);
    }};
  t.mock.method(globalThis,"fetch",async name=>new Response(readFileSync(new URL(name,import.meta.url))));
  const map=mikuniMap(gl,meta);
  assert.equal(await map.load(),14702);
  assert.equal(await map.load(),0);
  assert.equal(unit,9);
  assert.deepEqual(bound.slice(8),["Hakone","Minami"]);
  assert.equal(map.bind(here,true),true);
  assert.deepEqual(bound.slice(8),["Mikuni","Minami"]);
  bound[8]="Hakone"; // stations.bind() precedes every subsequent ground pass.
  assert.equal(map.bind(away,true),false);
  assert.equal(map.bind(here,false),false);
  assert.deepEqual(bound.slice(8),["Hakone","Minami"]);
});
