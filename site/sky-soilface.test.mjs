import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import test from "node:test";
import {inflateSync} from "node:zlib";
import {unpack} from "./growth-assets.mjs";
import {root,viewState} from "./growth-model.mjs";
import {control,groundFragment} from "./growth-shaders.mjs";
import {reserves} from "./sky-bank.mjs";
import {soilfaceShader,soilfaceSoftShader,soilfaceHeldShader} from "./sky-soilface.mjs";

const smooth=(a,b,x)=>{
  const t=Math.max(0,Math.min(1,(x-a)/(b-a)));
  return t*t*(3-2*t);
};
const normalized=v=>v.map(x=>x/Math.hypot(...v));
const old=([x,y,z])=>Math.abs(z-.12*x-.11*y);
const allowed=([x,y])=>Math.min(...reserves.map(([a,b,c,d])=>
  smooth(0,3,Math.hypot(Math.max(a-x,0,x-c),Math.max(b-y,0,y-d)))));

// Evaluate the area test independently of the soil samples, including the
// case where the interpolated normal belongs to a much steeper neighbour.
function plane(n,face,xy=[0,0],d=3){
  const [x,y,z]=n,wx=x**4/Math.max(1e-6,x**4+y**4),wy=y**4/Math.max(1e-6,x**4+y**4);
  const room=wx*Math.abs(x)+wy*Math.abs(y)-old(n);
  const gain=wx*Math.abs(face[0])+wy*Math.abs(face[1])-old(face);
  const amount=allowed(xy)*(1-smooth(18,40,d))*(1-smooth(.47,.88,Math.abs(z)))*
    smooth(0,.22,room)*smooth(0,.08,gain);
  return {amount,area:old(face)+amount*gain};
}

test("the V9 dirt projection reuses its own soil and preserves the original lighting and split",()=>{
  assert.doesNotMatch(control.groundFragment,/soilFace/);
  assert.ok([soilfaceShader,soilfaceSoftShader,soilfaceHeldShader].some(s=>groundFragment.includes(s)));
  const call=groundFragment.search(/rgb=soilFace(?:Soft|Held)?\(rgb,xyz,norm,foliageSun,dist\);/);
  assert.ok(call>groundFragment.indexOf("rgb=soilDetail(")&&call<groundFragment.indexOf("rgb=forecourt("));
  assert.match(groundFragment.slice(0,call),/soilfaceStudy&&slot==13/);
  assert.equal(viewState("?soilface=1&fields=1",false).soilface,false);
  assert.equal(viewState("?soilface=1&fields=1",true).soilface,true);
  assert.equal(viewState("?fields=1",true).soilface,false);
  assert.doesNotMatch(soilfaceShader,/discard|gl_FragDepth|gl_Position|sampler|uniform|readField|litterSupport/);
  assert.match(soilfaceShader,/slot!=13\|\|!fields\|\|gl_FragCoord.x<divider\|\|d>=40\.\|\|abs\(n.z\)>=\.88/);
  assert.match(soilfaceShader,/any\(notEqual\(shares,vec4\(0\.\)\)\)/);
  assert.match(soilfaceShader,/bankClear\(xyz.xy\)/);
  assert.match(soilfaceShader,/address\(ivec2\(floor\(xyz.xy\/128\.\)\)\).x<0/);
  assert.match(soilfaceShader,/if\(gain<=0\.\)return rgb;/);
  assert.equal((soilfaceShader.match(/textureGrad\(soil,/g)||[]).length,3);
  assert.ok(soilfaceShader.lastIndexOf("dFdy(")<soilfaceShader.indexOf("if("));
  assert.match(soilfaceShader,/return rgb\+\(side-original\)\*vec3\(1.04,.91,.89\)\*\(scale\*amount\);/);
  const original=control.groundFragment;
  for(const token of ["xyz.xy+xyz.z*vec2(.12,.11)","texture(soil,p*.51)",
    "slot==13?.86:shares.r","dark*vec3(1.04,.91,.89)",".79+.35*region+.13*speck"])
    assert.ok(original.includes(token),token);
});

test("soft soil uses the existing camera and keeps all controls before sampling",()=>{
  assert.match(soilfaceSoftShader,/vec3 soilFaceSoft\(/);
  assert.doesNotMatch(soilfaceSoftShader,/dFdx\(xyz\)|dFdy\(xyz\)|discard|gl_FragDepth|sampler/);
  assert.match(soilfaceSoftShader,/dFdx\(gl_FragCoord.w\),dFdy\(gl_FragCoord.w\)/);
  assert.match(soilfaceSoftShader,/smoothstep\(.002,.14,gain\)/);
  assert.ok(soilfaceSoftShader.lastIndexOf("dFdx(")<soilfaceSoftShader.indexOf("if("));
  assert.ok(soilfaceSoftShader.includes("vec3 dx=(right*spacing-relative*slopeW.x)/invZ;"));
  assert.ok(soilfaceSoftShader.includes("vec3 dy=(up*spacing-relative*slopeW.y)/invZ;"));
  assert.deepEqual(soilfaceSoftShader.match(/if\(.*?\)return rgb;/g).filter(k=>!k.includes("spacing")),
                   soilfaceShader.match(/if\(.*?\)return rgb;/g));
  assert.equal(soilfaceSoftShader.slice(soilfaceSoftShader.indexOf("vec3 original=")),
               soilfaceShader.slice(soilfaceShader.indexOf("vec3 original=")));
});

test("the physical veto holds even under a steep estimate from a subpixel depth gradient",()=>{
  assert.match(soilfaceHeldShader,/vec3 soilFaceHeld\(/);
  assert.ok(soilfaceHeldShader.includes("physical=cross(dFdx(xyz),dFdy(xyz))"));
  assert.ok(soilfaceHeldShader.includes("if(abs(physical.z)>=.86||checkGain<=-.20)return rgb;"));
  assert.ok(soilfaceHeldShader.lastIndexOf("dFdy(")<soilfaceHeldShader.indexOf("if("));
  assert.ok(soilfaceHeldShader.includes("smoothstep(.002,.14,gain)"));
  const veto=(z,gain)=>(1-smooth(.76,.86,Math.abs(z)))*smooth(-.2,-.1,gain);
  for(const z of [.86,.91,-.96,.994,1])assert.equal(veto(z,.50),0);
  assert.equal(veto(.41,-.45),0);
  assert.equal(veto(.35,.29),1);
  assert.ok(Math.abs(veto(.81,-.15)-.25)<1e-9);
  assert.equal(soilfaceHeldShader.slice(soilfaceHeldShader.indexOf("vec3 original=")),
               soilfaceShader.slice(soilfaceShader.indexOf("vec3 original=")));
});

test("reciprocal clip distance recovers the plane as the camera moves in metres",()=>{
  const dot=(a,b)=>a.reduce((v,x,i)=>v+x*b[i],0);
  const cross=([a,b,c],[x,y,z])=>[b*z-c*y,c*x-a*z,a*y-b*x];
  const right=normalized([-.86,.50,0]),forward=normalized([-.50,-.86,-.025]);
  const up=normalized(cross(right,forward)),normal=normalized([-.331,.691,.642]);
  for(const [width,height] of [[1002,564],[1920,1080]])for(const fov of [55,81,94]){
    const tx=Math.tan(fov*Math.PI/360),ty=tx*height/width;
    for(const [px,py] of [[4.5,18.5],[33.5,72.5],[441.5,109.5]]){
      const dir=(x,y)=>forward.map((f,i)=>f+right[i]*(2*x/width-1)*tx+up[i]*(2*y/height-1)*ty);
      const centre=dot(normal,dir(px,py));
      for(const north of [-4273,-12790]){
        const eye=[700,north,84.5];
        const w=(x,y)=>Math.fround(dot(normal,dir(x,y))/(3*centre));
        const q=w(px,py),v=dir(px,py).map((x,i)=>Math.fround(eye[i]+x/q)-eye[i]);
        const spacing=((dot(v,right)*q+tx)*px+(dot(v,up)*q+ty)*py)/(px*px+py*py);
        const dx=right.map((x,i)=>(x*spacing-v[i]*(w(px+1,py)-q))/q);
        const dy=up.map((x,i)=>(x*spacing-v[i]*(w(px,py+1)-q))/q);
        assert.ok(Math.abs(dot(normal,normalized(cross(dx,dy))))>.99998);
      }
    }
  }
});

test("near-horizontal soil, mistaken normals, cutoff, and every civil reserve stay held",()=>{
  const steep=normalized([.38,.88,.32]),level=normalized([0,.15,1]);
  assert.ok(plane(steep,steep).amount>.9);
  assert.equal(plane(steep,level).amount,0);
  assert.equal(plane(level,steep).amount,0);
  assert.equal(plane(steep,steep,[0,0],40).amount,0);
  for(const [x,y,u,v] of reserves){
    for(const p of [[x,y],[u,v],[(x+u)/2,(y+v)/2]])assert.equal(plane(steep,steep,p).amount,0);
    const t=plane(steep,steep,[x-1.5,y]).amount;
    assert.ok(t>0&&t<1);
  }
});

test("an opposing fold cannot decrease projected area even when the normal is smoothed",()=>{
  for(let i=-7;i<=7;i++)for(let j=-7;j<=7;j++)for(const slope of [0,.1,.3,.6,1,2]){
    const n=normalized([i/7,j/7,.55]);
    for(const v of [[-j,i,slope*7],[i,j,slope*7],[i,1,8],[1,j,8]]){
      if(!Math.hypot(...v))continue;
      const f=normalized(v),q=plane(n,f);
      assert.ok(q.amount>=0&&q.amount<=1&&q.area>=old(f));
      if(Math.abs(f[2])>.91)assert.equal(q.amount,0);
    }
  }
});

if(process.env.TOUGE_SOILFACE_REPLAY==="1")test("the private V9 dirt sections use pure soil masks and every vertex has a field page",()=>{
  function checked(file,sha){
    const raw=readFileSync(new URL(root+file,import.meta.url));
    assert.equal(createHash("sha256").update(raw).digest("hex"),sha);
    return raw;
  }
  const index=JSON.parse(checked("index.json","fb16ee2a6eb64389104ea90506624cf9659ac975854082bb333393a409a9ed03"));
  const surface=JSON.parse(checked("surface.json","816d8528d09363ee56717357311ccc7ab3c2060c81860e9a361fe7ef8d143d87"));
  const pages=new Set(surface.cells.map(q=>q.xy.join(",")));
  checked(index.textures.soil.file,"037df12ee3800c477d27800b35f7c9e28862a8794027dc9996ab048bc2fb2791");
  let vertices=0,faces=0,sections=0;
  for(const cell of index.terrain){
    if(!cell.parts.some(p=>p[0]===13))continue;
    const blob=checked(cell.file,cell.file.split(".")[0]);
    const raw=cell.compressed?inflateSync(blob):blob;
    const geo=unpack(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength),cell);
    const view=new DataView(geo.vertices.buffer);
    for(const part of geo.parts)if(part.slot===13){sections++;faces+=part.count/3;}
    for(let p=0;p<view.byteLength;p+=28)if(view.getUint8(p+15)===13){
      const xy=[0,4].map(k=>Math.floor(view.getFloat32(p+k,true)/128));
      assert.ok(pages.has(xy.join(",")));
      assert.equal(view.getUint32(p+24,true),0);
      vertices++;
    }
  }
  assert.deepEqual({sections,faces,vertices},{sections:75,faces:26628,vertices:49293});
});
