import assert from "node:assert/strict";
import test from "node:test";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {join} from "node:path";
import {inflateSync} from "node:zlib";
import {checkLandmark} from "./sky-landmark.mjs";
import {glassShader} from "./sky-glass.mjs";
import {control} from "./growth-shaders.mjs";
import {cycleFrame} from "./sky-cycle.mjs";

const sat=x=>Math.max(0,Math.min(1,x));
const linearCode=x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4;
const displayCode=x=>x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055;
function restore(x){
  if(x>.04045)return sat((x+.055)*1.1840535874-.055);
  return sat(displayCode(x*(1.5/12.92)));
}
function pane(u,v,nz=0){return u>=.5&&u<.75&&v>=.75&&v<1&&Math.abs(nz)<=.05}

test("Restore the encoder's gain before lighting, including both knees",()=>{
  assert.match(glassShader,/vec3 tollGain\(vec3 rgb\)/);
  assert.match(glassShader,/\(rgb\+\.055\)\*1\.1840535874-\.055/);
  assert.match(glassShader,/1\.5\/12\.92/);
  assert.match(glassShader,/lessThanEqual\(scaled,vec3\(\.0031308\)\)/);
  for(const c of [0,.026966624,.04045,.040451,1,...Array.from({length:4097},(_,i)=>i/4096)]){
    assert.ok(Math.abs(restore(c)-sat(displayCode(linearCode(c)*1.5)))<1e-9);
  }
  for(let x=0;x<256;x++){
    const colour=x/255;
    const encoded=displayCode(linearCode(colour)/1.5);
    assert.ok(Math.abs(restore(encoded)-colour)<1e-9);
  }
});

test("Only the vertical glass cell changes and the original renderer is untouched",()=>{
  assert.doesNotMatch(control.groundFragment,/tollLight|tollGain/);
  assert.doesNotMatch(glassShader,/uniform|sampler|texture\w*\(|discard|gl_(Position|FragDepth)|noise\(/);
  assert.match(glassShader,/uv\.x<\.5\|\|uv\.x>=\.75\|\|uv\.y<\.75\|\|uv\.y>=1\.\|\|abs\(n\.z\)>\.05/);
  assert.match(glassShader,/vec3 reflected=reflect\(incident,n\);/);
  assert.match(glassShader,/weatherMode==2\?1\.:weatherMode==3\?cloudCover\(\):0\./);
  for(let cell=0;cell<16;cell++)for(const i of [7,128,249])for(const j of [7,128,249])
    assert.equal(pane(((cell%4)*256+i)/1024,((cell>>2)*256+j)/1024),cell===14);
  assert.ok(!pane(.75,.92)&&!pane(.56,1)&&!pane(.625,.875,1));
});

test("Fresnel response stays bounded and follows the existing weather cycle",()=>{
  assert.match(glassShader,/\.048\+\.15\*edge\*edge\*edge\*edge\*edge/);
  assert.match(glassShader,/1\.-smoothstep\(49\.,110\.,rangeM\)/);
  assert.match(glassShader,/1\.-\.30\*deck/);
  const weight=(angle,phase)=>(.048+.15*(1-angle)**5)*(1-.30*cycleFrame(phase,.25).cloud);
  for(const angle of [0,.3,.6,1]){
    assert.ok(weight(angle,0)<=.198&&weight(angle,0)>=.048);
    assert.ok(weight(angle,14)<weight(angle,0));
    assert.equal(weight(angle,0),weight(angle,64));
    for(let n=1;n<=640;n++)assert.ok(Math.abs(weight(angle,n/10)-weight(angle,(n-1)/10))<.0011);
  }
  assert.ok(weight(.2,0)>weight(.9,0));
});

test("The registered facade atlas selects exactly 140 triangles and crosses no cell",
  {skip:!process.env.TOUGE_GLASS_REPLAY},()=>{
    const dir=process.env.TOUGE_GLASS_REPLAY;
    const read=file=>readFileSync(join(dir,file));
    const meta=JSON.parse(read("index.json")),doc=JSON.parse(read("lab-landmark.json"));
    checkLandmark(meta,doc);
    const counts=[0,0,0],total=[0,0,0];
    for(const r of meta.terrain){
      if(!r.parts.some(([slot])=>doc.slots.includes(slot)))continue;
      const raw=read(r.file);
      assert.equal(createHash("sha256").update(raw).digest("hex"),r.file.slice(0,64));
      const data=r.compressed?inflateSync(raw):raw;
      let offset=0;
      for(const [slot,n,k] of r.parts){
        const first=offset+n*28;
        if(doc.slots.includes(slot)){
          total[slot-22]+=k/3;
          for(let j=0;j<k;j+=3){
            const cells=[0,1,2].map(q=>{
              const i=data.readUInt32LE(first+4*(j+q));
              assert.ok(i<n);
              const v=offset+28*i;
              const u0=data.readFloatLE(v+16),v0=data.readFloatLE(v+20);
              const normalZ=data.readInt8(v+14)/127;
              const cell=Math.floor(u0*4)+4*Math.floor(v0*4);
              assert.equal(pane(u0,v0,normalZ),cell===14);
              return cell;
            });
            assert.equal(new Set(cells).size,1);
            if(cells[0]===14)counts[slot-22]++;
          }
        }
        offset=first+k*4;
      }
      assert.equal(offset,data.byteLength);
    }
    assert.deepEqual(total,[4124,2354,6076]);
    assert.deepEqual(counts,[52,24,64]);
  });
