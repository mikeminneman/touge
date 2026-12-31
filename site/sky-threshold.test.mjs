import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import {inflateSync} from "node:zlib";
import {matching} from "./art-stream.mjs";
import {apronGLSL} from "./sky-apron.mjs";
import {control,groundFragment} from "./growth-shaders.mjs";
import {viewState,viewURL} from "./growth-model.mjs";
import {checkLines,pavingPlan,plazaShader} from "./growth-paving.mjs";
import {checkThreshold,thresholdBytes,thresholdMap,thresholdShader,thresholdDigest} from "./sky-threshold.mjs";

const meta={id:"bceeb93f22d4a11d",frame:"a4d5ebe7fbf8424ccc68",
  mesh:"6eca761091cedaaf1a2e997f371670c8fd3dfdbd7441fbdd7d38edbba4df85e2"};
const fixture={
  schema:1,...meta,base:"ad0c837655aa2505b7426f91dfc9aa2b2f54325140fc9cea3ebd15315f802521",
  south:"043087a78c1cad0dde7c70c9fe0b5dd159b74e43e627ced8dee7c9e026c0beb8.bin",cell:.1,
  layout:[[64,-423,300,340,0,600],[2970,-8084,220,240,0,940],[3015,-8126,160,240,220,940]],
  packet:{file:"f5b6502a1fcabb1785a0b1a1426fb4be1fdaae2a2c72585618148e2ab0fa5252.bin",
    bytes:6498,size:448400,compressed:true}
};

test("Reject wrong registrations, panel overlaps and wrong old plaza before drawing",async()=>{
  checkThreshold(fixture,meta);
  const overlap=structuredClone(fixture.layout);
  overlap[0][5]=599;
  for(const delta of [{id:meta.id+"a"},{frame:"old"},{mesh:"other"},{schema:2},{cell:.2},{layout:overlap},
      {base:"changed"},{south:"changed"},...["bytes","size","compressed","file"].map(k=>({packet:{...fixture.packet,[k]:0}}))])
    assert.throws(()=>checkThreshold({...fixture,...delta},meta),/Unregistered/);
  assert.throws(()=>checkThreshold(fixture,{...meta,id:"other"}));
  const study=thresholdMap({TEXTURE_2D:0},meta);
  assert.equal(study.resident,0);
  assert.throws(()=>study.bind(),/Load/);
  await assert.rejects(thresholdBytes(new ArrayBuffer(0)),/height/);
  await assert.rejects(thresholdBytes(new ArrayBuffer(448400)),/original south plaza/);
});

test("Thresholds leave apron sampling, paint, controls and independent Mikuni unit alone",()=>{
  assert.doesNotMatch(control.groundFragment,/thresholdTone|thresholdWeight/);
  assert.doesNotMatch(thresholdShader,/sampler|uniform|texture\(|plaza0|paint|gl_FragDepth|discard/);
  assert.match(thresholdShader,/!paving\|\|\(slot!=1&&slot!=12\)\|\|d>=86\./);
  assert.match(thresholdShader,/if\(amount<=0\.\)return rgb;/);
  assert.equal(thresholdShader.split("texelFetch(plaza1,").length,4);
  // The old samplers are explicitly bounded by the ORIGINAL dimensions.
  // textureSize would wrongly admit reads in the additional rows.
  assert.match(plazaShader,/size=ivec2\(box\.zw\)/);
  assert.match(plazaShader,/greaterThanEqual\(cell,size\)/);
  assert.match(apronGLSL,/roadSample\(mask,q,ivec2\(box\.zw\)\)/);
  assert.match(apronGLSL,/apronStation\(plaza1,plazaBox1,/);
  assert.doesNotMatch(apronGLSL+plazaShader,/textureSize\(plaza1|thresholdTone/);
  for(const [x,y,w,h,i,j] of fixture.layout){
    assert.ok(thresholdShader.includes("p-vec2("+x+".,"+y+".)"));
    assert.ok(thresholdShader.includes("lessThan(q,ivec2("+w+","+h+"))"));
    assert.ok(thresholdShader.includes("q+ivec2("+i+","+j+")"));
  }
});

test("Threshold review requires parking and keeps candidate-only split protection",()=>{
  assert.equal(viewState("threshold=1",true).threshold,false);
  assert.equal(viewState("threshold=1&paving=1",false).threshold,false);
  const view=viewState("threshold=1&paving=1&mikuni=1&mode=split",true);
  assert.ok(view.threshold&&view.paving&&view.mikuni);
  assert.deepEqual(viewState(viewURL(view),true),view);
  assert.ok(groundFragment.includes(thresholdShader));
  assert.match(groundFragment,/thresholdStudy.*gl_FragCoord\.x>=divider.*dist<86\./);
});

test("Loading preserves the previous texture and unpack state, including on failure",
  {skip:!process.env.TOUGE_THRESHOLD_REPLAY},async()=>{
    const calls=[];
    let active=3,alignment=8,bound="original",bad=true;
    const gl={
      ACTIVE_TEXTURE:1,TEXTURE_BINDING_2D:2,UNPACK_ALIGNMENT:3,MAX_TEXTURE_SIZE:4,TEXTURE9:9,
      getParameter:k=>[null,active,bound,alignment,2048][k],activeTexture:t=>{active=t;},
      createTexture:()=>"threshold",deleteTexture:h=>calls.push("delete-"+h),
      pixelStorei:(k,v)=>{alignment=v;},texParameteri:()=>{},
      bindTexture:(k,h)=>{assert.equal(active,9);bound=h;},
      texImage2D:(t,i,f,w,h,b,c,type,data)=>{
        assert.deepEqual([active,bound,w,h,alignment,data.byteLength],[9,"threshold",380,1180,1,448400]);
        calls.push("upload");
      },
      NO_ERROR:0,getError:()=>+bad,isContextLost:()=>false
    };
    const previous=globalThis.fetch;
    try{
      globalThis.fetch=async url=>{
        const file=url.split("/").at(-1);
        const dir=file==="hardstanding.json"?"site/generated/projects/skyline/growth":
          ".work/skyline/lab/mid-weather/threshold";
        return new Response(readFileSync(join(dir,file)));
      };
      const instance=thresholdMap(gl,meta);
      await assert.rejects(instance.load(),/texture failed/);
      assert.deepEqual([active,bound,alignment,instance.resident],[3,"original",8,0]);
      bad=false;
      const ready=instance.load();
      assert.equal(instance.load(),ready);
      assert.equal(await ready,6498);
      assert.deepEqual([active,bound,alignment,instance.resident],[3,"original",8,448400]);
      instance.bind();
      assert.deepEqual([active,bound,alignment],[9,"threshold",8]);
      assert.equal(await instance.load(),0);
      assert.deepEqual(calls,["upload","delete-threshold","upload"]);
    }finally{globalThis.fetch=previous;}
  });

test("Every old plaza byte, white centre and parking footprint survives the registered trial",
  {skip:!process.env.TOUGE_THRESHOLD_REPLAY},async()=>{
    const privateDir=".work/skyline/lab/mid-weather/threshold";
    const base="site/generated/projects/skyline/growth";
    const file=(root,name)=>new Uint8Array(readFileSync(join(root,name)));
    const binary=(root,p)=>new Uint8Array(inflateSync(file(root,p.file)));
    const docBytes=file(privateDir,"lab-threshold.json");
    await matching(docBytes,thresholdDigest,"threshold registration");
    const doc=JSON.parse(new TextDecoder().decode(docBytes));
    checkThreshold(doc,meta);
    const old=file(base,"hardstanding.json");
    await matching(old,doc.base,"parking");
    const parent=JSON.parse(new TextDecoder().decode(old));
    assert.deepEqual(pavingPlan(parent,meta,4096),[[45,-425,292,632],[2991,-8144,380,600]]);
    const [north,south]=parent.areas.map(r=>binary(base,r.packet));
    const bytes=await thresholdBytes(binary(privateDir,doc.packet));
    assert.deepEqual(bytes.slice(0,380*600),south);
    assert.deepEqual(checkLines(parent,bytes.slice(0,380*600)),parent.lines);
    const stale=bytes.slice();
    stale[380*600+1]^=1;
    await assert.rejects(thresholdBytes(stale),/threshold pages/);
    const seen=new Set();
    const live=doc.layout.map(([x,y,w,h,i,j])=>{
      let count=0;
      for(let a=0;a<h;a++)for(let b=0;b<w;b++){
        const key=(j+a)*380+i+b;
        assert.ok(key>=380*600&&key<bytes.length&&!seen.has(key));
        seen.add(key);
        if(!bytes[key])continue;
        count++;
        for(const [k,p] of parent.areas.entries()){
          const [nx,ny]=p.size;
          const u=(x-p.origin[0])*10+b,v=(y-p.origin[1])*10+a;
          if(u>=0&&u<nx&&v>=0&&v<ny)assert.equal((k?south:north)[v*nx+u],0);
        }
      }
      return count;
    });
    assert.deepEqual(live,[2944,6520,835]);
    for(let i=380*600;i<bytes.length;i++)if(!seen.has(i))assert.equal(bytes[i],0);
  });
