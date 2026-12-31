import {test} from "node:test";
import assert from "node:assert/strict";
import {understoryGLSL,understoryFine} from "./sky-understory.mjs";
import {cycleFrame} from "./sky-cycle.mjs";
import {solarFrame} from "./sky-shadow.mjs";
import {viewState,viewURL} from "./growth-model.mjs";
import {plantFragment,plantVertex,groundFragment,control} from "./growth-shaders.mjs";

const clamp=(n,lo=0,hi=1)=>Math.max(lo,Math.min(hi,n));
const soft=(a,b,x)=>{const t=clamp((x-a)/(b-a));return t*t*(3-2*t);};
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const sun=mode=>solarFrame([0,0,0],mode).basis.slice(6);

// Reference equations for the response bounds and timing. The browser
// image comparisons additionally exercise actual materials and GLSL.
function film(c,direct){
  return .10*c.rain+.33*c.film+.57*c.damp+.06*(1-direct)*c.damp*(1-c.rain);
}
function apply({rgb=[.12,.2,.07],p=[0,0,.9],v=[0,2,-1],fold=0,direct=1,
    fine=false,c=cycleFrame(15),L=sun("low"),short=false}={}){
  const d=dot(v,v);
  if(d>=625)return rgb;
  const u=soft(.035,short?.52:.79,p[2]),tip=short?soft(.07,.47,p[2]):soft(.18,.80,p[2]),wet=film(c,direct);
  const rib=clamp(fold,-1,1)*(1-soft(36,324,d));
  const normal=[.84*p[0]+.31*rib,.84*p[1]-.23*rib,.58+.32*u];
  const k=2*dot(v,normal)/dot(normal,normal);
  const reflection=v.map((x,i)=>(x-k*normal[i])/Math.sqrt(Math.max(.0001,d)));
  const sky=clamp(.14+.86*reflection[2]);
  const glint=Math.max(0,dot(reflection,L))**(fine?8:16);
  const beam=.124*direct*(1-.94*c.cloud)*glint;
  const veil=(short?.024+.074*sky:.013+.049*sky)*(.64+.36*direct);
  const base=short?1-.068*(1-u)**2+.056*u-.041*wet:1-.102*(1-u)**2+.048*u-.069*wet;
  return rgb.map((x,i)=>{
    const extra=wet*tip*(fine?.84:1)*(veil*[.78,.91,1][i]+beam*[1,.947,.817][i]);
    const adjusted=x*base+[.004,.008,.013][i]*u*(1-direct)+extra;
    return x+(adjusted-x)*(1-soft(100,625,d));
  });
}

test("One opt-in RGB function reuses the existing profile and folded detail",()=>{
  const body=(understoryGLSL+understoryFine).replace(/\/\/[^\n]*/g,"");
  assert.deepEqual(body.match(/uniform .+;/g),["uniform bool understoryStudy;"]);
  assert.match(body,/vec3 understory\(vec3 rgb,vec3 v,float direct,float wrinkle,bool fine\)/);
  assert.match(body,/vec3 understoryFine\(vec3 rgb,vec3 v,float direct,float wrinkle,bool fine\)/);
  assert.match(understoryFine,/leafFilmFine\(direct\)/);
  assert.doesNotMatch(understoryFine,/\b(?:leafFilm|understory|uniform)\b/);
  assert.match(body,/bladeProfile\.xy/);
  assert.match(body,/if\(d2>=625\.\)return rgb/);
  assert.doesNotMatch(body,/discard|sampler|texture|texelFetch|gl_|\b(?:for|while|pow|sin|cos|alpha|cover|pixel|inout|out)\b/);
});

test("Keep stock trees, terrain, depth and V9 shaders outside the response",()=>{
  for(const shader of [plantVertex,groundFragment,...Object.values(control)])
    assert.doesNotMatch(shader,/understoryStudy|leafFilm/);
  assert.equal(plantFragment.split(understoryGLSL).length,2);
  assert.equal(plantFragment.split(understoryFine).length,2);
  assert.match(plantFragment,/float direct=light;\s+light=coveredSun\(light\);/);
  const gate=plantFragment.indexOf("if(understoryStudy&&sward&&!natural&&gl_FragCoord.x>=divider)");
  assert.ok(gate>plantFragment.lastIndexOf("discard;"));
  assert.match(plantFragment.slice(gate),/wetTips\?understoryFine\(rgb,v,direct,wrinkle,fineBlades\)/);
  assert.match(plantFragment.slice(gate),/understory\(rgb,v,direct,wrinkle,fineBlades\)/);
  assert.ok(gate<plantFragment.indexOf("pixel=vec4(atmosphere("));
  assert.match(plantFragment.slice(gate),/aa\?cover:1\./);
});

test("The toggle requires a candidate and keeps rain, tufts and timing independent",()=>{
  assert.equal(viewState("",true).understory,false);
  assert.equal(viewState("?understory=1",false).understory,false);
  const tips=viewState("?wetTips=1",true);
  assert.ok(tips.understory&&tips.wetTips);
  assert.equal(viewState("?wetTips=1",false).wetTips,false);
  assert.deepEqual(viewState(viewURL(tips),true),tips);
  for(const options of ["","&tufts=1","&blades=1","&weather=shower&cycle=1&phase=34&wind=.7"]){
    const url="?mode=after&understory=1"+options;
    const state=viewState(url,true);
    assert.equal(state.understory,true);
    assert.deepEqual(viewState(viewURL(state),true),state);
    assert.deepEqual({...state,understory:false},viewState(url.replace("understory=1","understory=0"),true));
  }
});

test("An exposed tip stays wet after rain and dries without jumping at the clock seam",()=>{
  for(const wind of [0,.45,1]){
    const response=t=>film(cycleFrame(t,wind),1);
    assert.equal(response(0),0);
    assert.equal(response(64),0);
    assert.ok(Math.abs(response(15)-1)<1e-6);
    assert.ok(Math.abs(response(22)-.90)<1e-6);
    assert.ok(response(34)>.41);
    assert.ok(response(42)>.20);
    let last=1;
    for(let n=15*16;n<=64*16;n++){
      const c=cycleFrame(n/16,wind);
      const a=film(c,1),b=film(c,0);
      assert.ok(a>=0&&b>=a&&b<=1.000001);
      assert.ok(a<=last+1e-10);
      last=a;
    }
  }
});

test("Directional highlights need visibility, with no sun under canopy or at the roots",()=>{
  const L=sun("low"),v=L.map((x,i)=>i===2?-x:x);
  const other=sun("overhead");
  const p={v,c:cycleFrame(34),L},q={...p,L:other};
  assert.ok(apply(p)[0]>apply(q)[0]+.035);
  assert.deepEqual(apply({...p,direct:0}),apply({...q,direct:0}));
  assert.deepEqual(apply({...p,p:[0,0,0]}),apply({...q,p:[0,0,0]}));
  assert.deepEqual(apply({...p,c:cycleFrame(0)}),apply({...q,c:cycleFrame(0)}));
  const root=apply({p:[0,0,0],direct:0}),tip=apply({direct:0});
  assert.ok(tip.every((x,i)=>x>root[i]));
});

test("The near response stays bounded for both sun angles, low blades and wet folded leaves",()=>{
  for(const mode of ["low","overhead"]){
    const L=sun(mode);
    for(const short of [false,true])for(const direct of [0,.4,1])for(const fine of [true,false])
    for(const phase of [0,5,10,15,22,27,34,42,55,64])
    for(const v of [[0,0,0],[1,1,-2],[-.01,-.4,-.01],[.1,-12,-3],[.1,19,-2]])
    for(const p of [[0,0,0],[.42,-.83,.23],[-1.1,.6,.95],[0,0,1]]){
      const c=cycleFrame(phase),a=apply({p,v,L,fine,direct,c,fold:-1.41,short});
      assert.ok(a.every(x=>Number.isFinite(x)&&x>=0&&x<.40));
    }
  }
});

test("The shorter response raises a wet tip without a false sun or a shiny root",()=>{
  const plant={p:[.1,-.2,.43],direct:0,v:[2,3,-1]};
  for(const c of [cycleFrame(15),cycleFrame(34)]){
    const a=apply({...plant,c}),b=apply({...plant,c,short:true});
    assert.ok(b.every((x,i)=>x>a[i]));
    assert.deepEqual(b,apply({...plant,c,short:true,L:sun("overhead")}));
    const root={...plant,p:[0,0,0],c,short:true};
    assert.deepEqual(apply(root),apply({...root,v:[-3,1,-1]}));
  }
});

test("Texture response fades before range cutoff and never creates a travelling boundary",()=>{
  const a={rgb:[.12,.23,.071]};
  assert.deepEqual(apply({...a,v:[0,25,0]}),a.rgb);
  const b=apply({...a,v:[0,24.999,0]});
  assert.ok(b.every((x,i)=>Math.abs(x-a.rgb[i])<1e-7));
  assert.deepEqual(apply({v:[0,18,0],fold:-1}),apply({v:[0,18,0],fold:1}));
});
