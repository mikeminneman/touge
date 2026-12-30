// Local browser regression only. Point TOUGE_PLAYWRIGHT to an existing module.
// No remote assets, media, package reads or drive control. Run from repo root.
import {createRequire} from "node:module";
import {mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {strict as assert} from "node:assert";

const require=createRequire(import.meta.url);
const {chromium}=require(process.env.TOUGE_PLAYWRIGHT||"playwright");
const base="http://127.0.0.1:8711/art-pass.html";
const job=process.argv[2]??"sweep";
const label=process.argv[3]??"trial";
assert.match(label,/^[a-zA-Z0-9_-]+$/);
const dest=join(".work/reviews/art-pass/skyline",label);
await mkdir(dest,{recursive:true});
const browser=await chromium.launch({headless:true,executablePath:process.env.TOUGE_BROWSER||undefined,
  args:["--enable-gpu","--use-angle=d3d11","--ignore-gpu-blocklist","--disable-background-timer-throttling","--disable-renderer-backgrounding"]});
const save=(name,data)=>writeFile(join(dest,name+".json"),JSON.stringify(data,null,2)+"\n");

async function ready(page,search=""){
  await page.goto(base+search,{waitUntil:"domcontentloaded",timeout:60000});
  return page.evaluate(async()=>{
    const run=await (await import("./art-pass.mjs")).ready;
    if(!run)throw Error(document.getElementById("wait").innerText);
    globalThis.review=run;
    const {app,index,loaded}=run;
    const {gl}=app,ext=gl.getExtension("WEBGL_debug_renderer_info");
    return {id:index.id,ms:loaded,cost:app.cost,gpu:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):"unavailable",
      timer:!!gl.getExtension("EXT_disjoint_timer_query_webgl2"),userAgent:navigator.userAgent};
  });
}

async function sweep(page){
  const poses=await page.evaluate(()=>{
    const {index}=review;
    const end=index.windows.at(-1).to;
    const points=[];
    for(let s=0;s<end;s+=25)points.push(s);
    points.push(end);
    return points.flatMap(guide=>[-27,27].map(yaw=>({guide,yaw,pitch:-6})));
  });
  // Four projected samples per regular 100 m interval on each side.
  const results=[];
  for(let start=0;start<poses.length;start+=24){
    const data=await page.evaluate(async views=>{
      const {app,state}=review;
      const {gl}=app;
      const w=640,h=360,canvas=gl.canvas;
      canvas.width=w;canvas.height=h;
      const sheet=document.createElement("canvas");
      sheet.width=4*320;sheet.height=6*198;
      const ctx=sheet.getContext("2d");
      ctx.fillStyle="#14221e";ctx.fillRect(0,0,sheet.width,sheet.height);
      const shots=[];
      const pixels=()=>{const bytes=new Uint8Array(w*h*4);gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,bytes);return bytes;};
      for(const [i,pose] of views.entries()){
        const props={...state,...pose,split:0,mode:"detail",plants:true,fov:81};
        app.draw({...props,split:100});
        const a=pixels();
        const submitted=app.draw(props);
        const b=pixels();
        const x=i%4*320,y=Math.floor(i/4)*198;
        ctx.drawImage(canvas,x,y,320,180);ctx.fillStyle="#e4e9e6";ctx.font="12px Segoe UI";
        ctx.fillText(Math.round(pose.guide)+" m   "+(pose.yaw<0?"L":"R"),x+7,y+193);
        app.draw({...props,audit:true});
        const mask=pixels();
        let exposed=0,affected=0,poor=0,regional=0,diff=0,shadow=0,over=0,visible=0;
        for(let j=0;j<a.length;j+=4){
          const d=Math.max(Math.abs(a[j]-b[j]),Math.abs(a[j+1]-b[j+1]),Math.abs(a[j+2]-b[j+2]));
          if(d>=4){affected++;diff+=d;}
          if(mask[j]>252&&mask[j+1]<3&&mask[j+2]<3){
            exposed++;
            if(d>=4)visible++;
            if(b[j+1]<27)shadow++;
            if(b[j+1]>155)over++;
          }
          if(mask[j]<3&&mask[j+2]>252){regional++;if(mask[j+1]>252)poor++;}
        }
        if(gl.getError()!==gl.NO_ERROR)throw Error("WebGL error");
        shots.push({...pose,exposed,affected,visible,shadow,over,regional,poor,diff,...submitted});
      }
      return {shots,sheet:sheet.toDataURL("image/jpeg",.88).split(",")[1]};
    },poses.slice(start,start+24));
    results.push(...data.shots);
    const seq=String(start/24).padStart(2,"0");
    await writeFile(join(dest,"sheet-"+seq+".jpg"),Buffer.from(data.sheet,"base64"));
    if(start%240===0)console.log("Paired views",results.length,"of",poses.length);
  }
  assert.equal(results.length,poses.length);
  return results;
}

async function distribution(page){
  const results=await page.evaluate(async()=>{
    const {app,state,index}=review;
    const {gl}=app;
    const w=640,h=360,canvas=gl.canvas;
    canvas.width=w;canvas.height=h;
    const img=new Uint8Array(w*h*4);
    gl.disable(gl.DITHER);
    const masks=[];
    const end=index.windows.at(-1).to;
    const poses=[];
    for(let s=0;s<end;s+=25)poses.push(s);
    poses.push(end);
    for(const guide of poses){
      for(const yaw of [-27,27,0]){
        const pose={guide,yaw,pitch:-6};
        app.draw({...state,...pose,heat:true,split:100,plants:true,fov:81});
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,img);
        const bins=new Map();
        for(let j=0;j<img.length;j+=4){
          const x=img[j],y=img[j+1],b=img[j+2];
          if(x<128&&y<128&&b>=240){
            const i=(y+((b>>2)&3)*128)*512+x+(b&3)*128;
            bins.set(i,(bins.get(i)||0)+1);
          }
        }
        masks.push({...pose,blocks:[...bins.entries()].filter(([,n])=>n>=4).sort((a,b)=>a[0]-b[0])});
        if(gl.getError()!==gl.NO_ERROR)throw Error("Cannot capture the regional ID register");
      }
      if(masks.length%90===0)await new Promise(requestAnimationFrame);
    }
    gl.enable(gl.DITHER);
    return {version:1,release:index.release,registration:index.registration,
      frame:index.frame,source:index.context.find(m=>m.name==="touge_vista").sha256,
      width:w,height:h,fov:81,block:4,guide_end:end,poses:masks};
  });
  console.log("Regional projections",results.poses.length);
  await writeFile(join(dest,"exposure.json"),JSON.stringify(results)+"\n");
}

async function motion(page,brief=false){
  return page.evaluate(async brief=>{
    const {app,state}=review;
    const {gl}=app;
    const ext=gl.getExtension("EXT_disjoint_timer_query_webgl2");
    const tick=()=>new Promise(requestAnimationFrame);
    const canvas=gl.canvas,w=1280,h=720;
    canvas.width=w;canvas.height=h;
    const tests=[[245,20,-5],[1194,-22,-5],[3667,30,3],[5948,-16,-6],
      [6653,-22,-5],[8311,-19,-6],[11495,-39,-10],[11968,27,-6],[12194,-66,0],[13780,-101,-6]];
    const policies=brief?["before","detail"]:["before","lean","detail","route","balanced","roadside"];
    const iterations=brief?1:3;
    const frameCount=brief?8:32;
    const samples=[],pending=[];
    // 60 km/h at a fixed 30 positions per second. No capture or readback on timed frames.
    const run=async(pass,mode,num)=>{
      const base={...state,mode,split:mode==="before"?100:0,plants:true,fov:81};
      let last=null;
      for(const [start,yaw,pitch] of tests){
        for(let i=0;i<num;i++){
          const props={...base,guide:start+i*(60/3.6/30),yaw,pitch};
          const now=await tick();
          const q=ext&&pass>=0?gl.createQuery():null;
          if(q)gl.beginQuery(ext.TIME_ELAPSED_EXT,q);
          const begin=performance.now();
          const result=app.draw(props);
          const cpu=performance.now()-begin;
          if(q)gl.endQuery(ext.TIME_ELAPSED_EXT);
          if(pass>=0){
            const row={pass,mode,start,i,submit:cpu,interval:i===0?null:now-last,...result};
            samples.push(row);
            if(q)pending.push([q,row]);
          }
          last=now;
        }
        resolve();
      }
    };
    function resolve(){
      if(!ext)return;
      if(gl.getParameter(ext.GPU_DISJOINT_EXT))throw Error("Disjoint GPU timer, discard trial");
      while(pending.length>0&&gl.getQueryParameter(pending[0][0],gl.QUERY_RESULT_AVAILABLE)){
        const [q,row]=pending.shift();
        row.gpu=gl.getQueryParameter(q,gl.QUERY_RESULT)/1e6;
        gl.deleteQuery(q);
      }
    }
    for(const mode of policies)await run(-1,mode,3);
    for(let i=0;i<iterations;i++){
      for(let j=0;j<policies.length;j++)await run(i,policies[(j+2*i)%policies.length],frameCount);
    }
    for(let j=0;pending.length&&j<180;j++){await tick();resolve();}
    if(pending.length||gl.getError()!==gl.NO_ERROR)throw Error("Invalid GPU sample");
    return {width:w,height:h,msaa:app.cost.msaa,chart:app.chart?.id,tests,policies,frameCount,samples};
  },brief);
}

async function culling(page){
  return page.evaluate(async()=>{
    const {app,state}=review;
    const {gl}=app;
    const w=1280,h=720;
    gl.canvas.width=w;gl.canvas.height=h;
    const shots=[];
    for(const [guide,yaw,pitch] of [[245,20,-5],[1194,-22,-5],[3667,30,3],[5948,-16,-6],[6653,-22,-5],[8311,-19,-6],[11495,-39,-10],[11968,27,-6],[12194,-66,0],[13780,-101,-6]]){
      const opts={...state,guide,yaw,pitch,split:0,mode:"detail"};
      app.draw(opts);
      function grab(options){
        const draw=app.draw({...opts,...options});
        const pixel=new Uint8Array(w*h*4);
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
        return {draw,pixel};
      }
      let ref=grab({fullContext:true,separate:true});
      function test(options){
        const {draw,pixel}=grab(options);
        let changed=0,peak=0,significant=0;
        for(let k=0;k<ref.pixel.length;k+=4){
          const d=Math.max(Math.abs(pixel[k]-ref.pixel[k]),Math.abs(pixel[k+1]-ref.pixel[k+1]),
           Math.abs(pixel[k+2]-ref.pixel[k+2]));
          if(d)changed++;
          if(d>4)significant++;
          peak=Math.max(peak,d);
        }
        return {changed,peak,significant,draw};
      }
      const report={guide,yaw,pitch,before:ref.draw,repeat:test({fullContext:true,separate:true}),
        tree:test({fullContext:true}),context:test({separate:true}),both:test({})};
      ref=grab({fullContext:true,separate:true,plants:false});
      report.noBrush=test({plants:false});
      shots.push(report);
      await new Promise(requestAnimationFrame);
    }
    return shots;
  });
}
async function chartUse(page){
  const pos=await page.evaluate(()=>{
    const end=review.index.windows.at(-1).to;
    const m=[];
    for(let i=0;i<end;i+=25)m.push(i);
    m.push(end);
    return m.flatMap(guide=>[-27,27,0].map(yaw=>({guide,yaw,pitch:-6})));
  });
  const results=[];
  for(let j=0;j<pos.length;j+=30){
    const data=await page.evaluate(poses=>{
      const {app,state}=review;
      const {gl}=app;
      const w=640,h=360,canvas=gl.canvas;
      canvas.width=w;canvas.height=h;
      const bytes=()=>new Uint8Array(w*h*4);
      const tag=bytes(),controls=[bytes(),bytes(),bytes()];
      const read=buffer=>gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,buffer);
      const away=Array.from({length:10},()=>new Int32Array(w*h));
      const use=new Int32Array(10);
      const light=(a,k)=>.2126*a[k]+.7152*a[k+1]+.0722*a[k+2];
      const shots=[];
      for(const pose of poses){
        const props={...state,...pose,plants:true,split:100,fov:81};
        gl.disable(gl.DITHER);
        app.draw({...props,charts:true});read(tag);
        use.fill(0);
        for(let i=0;i<tag.length;i+=4){
          if(tag[i]===255&&!tag[i+1]&&tag[i+2]%17===0){
            const n=tag[i+2]/17;
            if(n>=1&&n<=9)away[n][use[n]++]=i;
          }
        }
        const groups=[];
        if(use.some(n=>n>0)){
          app.draw(props);read(controls[0]);
          app.draw({...props,mode:"compact",split:0});read(controls[1]);
          app.draw({...props,mode:"upland",split:0});read(controls[2]);
          for(let id=1;id<10;id++){
            if(!use[id])continue;
            let diff=0,cost=0,both=0,amount=0;
            const detail=[0,0,0],luma=[0,0,0];
            for(let i=0;i<use[id];i++){
              const k=away[id][i],b=light(controls[0],k),a=light(controls[1],k),c=light(controls[2],k);
              if(Math.abs(b-c)>=4)diff++;
              if(Math.abs(b-a)>=4)cost++;
              if(Math.abs(a-c)>=4)both++;
              const off=k+4;
              if((k/4)%w!==w-1&&tag[off]===255&&tag[off+1]===0&&tag[off+2]===id*17){
                amount++;
                for(let m=0;m<3;m++){
                  const y=light(controls[m],k);
                  luma[m]+=y;
                  detail[m]+=Math.abs(y-light(controls[m],off));
                }
              }
            }
            groups.push({id,pixels:use[id],diff,cost,both,amount,luma,detail});
          }
        }
        shots.push({...pose,groups});
        if(gl.getError()!==gl.NO_ERROR)throw Error("Failed to sample chart");
      }
      gl.enable(gl.DITHER);
      return shots;
    },pos.slice(j,j+30));
    results.push(...data);
  }
  return results;
}
async function contact(page){
  // This measures screen discontinuity across the visible material boundary.
  // It is not a 3D distance check. A foreground silhouette can cross a hill.
  const results=[];
  const poses=await page.evaluate(()=>{
    const out=[];
    for(let guide=0;guide<review.index.windows.at(-1).to;guide+=25)
      for(const yaw of [-27,27])out.push({guide,yaw,pitch:-6});
    for(const yaw of [-27,27])out.push({guide:review.index.windows.at(-1).to,yaw,pitch:-6});
    for(const [guide,yaw,pitch] of [[11510,-39,-10],[11975,68,-12],[3675,30,3],[12202,-66,0],[11691,-101,-6],[13793,-101,-6],[9473,178,0]])
      out.push({guide,yaw,pitch,bookmark:true});
    return out;
  });
  for(let i=0;i<poses.length;i+=25){
    results.push(...await page.evaluate(poses=>{
      const {app,state}=review,{gl}=app,w=640,h=360;
      gl.canvas.width=w;gl.canvas.height=h;
      const data=new Uint8Array(w*h*4);
      gl.disable(gl.DITHER);
      const sample=props=>{
        app.draw(props);
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,data);
      };
      const ground=i=>data[i]===255&&data[i+2]===0;
      const region=i=>data[i]===0&&data[i+1]===0&&data[i+2]===255;
      const y=i=>.2126*data[i]+.7152*data[i+1]+.0722*data[i+2];
      const shots=[];
      for(const pose of poses){
        const base={...state,...pose,mode:"detail",split:0,plants:true,fov:81};
        sample({...base,contact:true});
        const pairs=[];
        for(let k=0;k<data.length;k+=4){
          if(!ground(k))continue;
          const x=(k/4)%w;
          for(const step of [4,-4,4*w,-4*w]){
            for(let n=1;n<=3;n++){
              const j=k+step*n;
              if(j<0||j>=data.length||(step===4&&x+n>=w)||(step===-4&&x<n))break;
              if(region(j)){
                pairs.push([k,j,data[k+1]>=240]);
                break;
              }
              if(ground(j)||Math.abs(data[j]+data[j+2]-255)>1)break;
            }
          }
        }
        const groups={};
        let local=0;
        if(pairs.length){
          sample({...base,depth:true});
          const depth=k=>(data[k]*256+data[k+1])*.25;
          // Classify only. A level change after 3 pixels at grazing incidence
          // can still move many metres along one unbroken surface.
          for(const p of pairs){
            const a=depth(p[0]),b=depth(p[1]);
            p.push(Math.max(a,b)<16383&&Math.abs(a-b)<=Math.max(4,Math.min(a,b)*.02));
            if(p[3])local++;
          }
          for(const mode of ["before","transition","air","verge","lean","detail","route","balanced"]){
            sample({...base,mode,split:mode==="before"?100:0});
            const bins=Array.from({length:4},()=>new Int32Array(256));
            for(const [a,b,full,near] of pairs)bins[+full+2*near][Math.round(Math.abs(y(a)-y(b)))]++;
            groups[mode]=bins.map(b=>Array.from(b).slice(0,b.findLastIndex(n=>n>0)+1));
          }
        }
        shots.push({...pose,count:pairs.length,local,groups});
        if(gl.getError()!==gl.NO_ERROR)throw Error("Invalid boundary sample");
      }
      gl.enable(gl.DITHER);
      return shots;
    },poses.slice(i,i+25)));
  }
  console.log("Screen edges",results.length,results.reduce((n,r)=>n+r.count,0));
  return results;
}
async function bankFaces(page){
  // Registered three-window study plus four cameras on the bamboo section.
  return page.evaluate(async()=>{
    const {app,state}=review,{gl}=app,w=640,h=360;
    gl.canvas.width=w;gl.canvas.height=h;gl.disable(gl.DITHER);
    const pixels=new Uint8Array(w*h*4);
    const read=props=>{
      app.draw(props);
      gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    };
    const lum=(v,k)=>.2126*v[k]+.7152*v[k+1]+.0722*v[k+2];
    const out=[];
    for(const [key,lo,hi] of [["foot",5935,5985],["cut1",1187,1259],["cut2",6640,6693],["sasa",11926,12022]]){
      const bamboo=key==="sasa";
      for(let guide=lo;guide<=hi;guide+=2){
        for(const yaw of bamboo?[0,27,68,133]:[-22,154]){
          const pose={guide,yaw,pitch:bamboo?-6:-8,plants:true,fov:81};
          const props={...state,...pose,mode:"detail",split:0};
          read({...props,toeAudit:true});
          const mask=pixels.slice();
          read({...props,split:100});const base=pixels.slice();
          const scores={};
          for(const mode of bamboo?["bamboo"]:["toeLight","toeTint","toe"]){
            read({...props,mode});
            let light=0,after=0,changed=0,peak=0,amount=0,sharpA=0,sharpB=0,valid=0;
            const source=k=>(mask[k]===255||mask[k+2]===255)&&(bamboo?mask[k+2]===255:mask[k+1]>=32);
            for(let k=0;k<pixels.length;k+=4){
              if(!source(k))continue;
              const a=lum(base,k),b=lum(pixels,k);
              if(Math.abs(a-b)>=4)changed++;
              light+=a;after+=b;amount++;peak=Math.max(peak,Math.abs(a-b));
              const next=k+4*w;
              if(next<pixels.length&&source(next)){
                sharpA+=Math.abs(a-lum(base,next));
                sharpB+=Math.abs(b-lum(pixels,next));
                valid++;
              }
            }
            scores[mode]={light,after,changed,amount,peak,sharpA,sharpB,valid};
          }
          if(gl.getError()!==gl.NO_ERROR)throw Error("Bank sample failed");
          out.push({key,guide,yaw,scores});
        }
        if(out.length%18===0)await new Promise(requestAnimationFrame);
      }
    }
    gl.enable(gl.DITHER);
    return out;
  });
}

// Compare both ways of enabling the lower-bank study. The unchanged views
// must match at the pixel level, with a positive control inside the target.
async function isolation(page){
  const shots=await page.evaluate(()=>{
    const {app,state}=review;
    const {gl}=app,w=960,h=540;
    gl.canvas.width=w;gl.canvas.height=h;
    function sample(view,mode,split=0){
      app.draw({...state,...view,mode,split,plants:false,fov:81});
      const px=new Uint8Array(w*h*4);
      gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,px);
      if(gl.getError()!==gl.NO_ERROR||gl.isContextLost())throw Error("Invalid bank comparison");
      return px;
    }
    function changed(a,b){
      let n=0;
      for(let j=0;j<a.length;j+=4){
        if(a[j]!==b[j]||a[j+1]!==b[j+1]||a[j+2]!==b[j+2])n++;
      }
      return n;
    }
    return [[3675,30,3],[10960,-30,-6],[11691,-101,-6],[12202,-66,0],
      [13793,-101,-6],[5948,-16,-6]].map(([guide,yaw,pitch])=>{
      const view={guide,yaw,pitch};
      return {...view,alone:changed(sample(view,"toe",100),sample(view,"toe")),
        combined:changed(sample(view,"roadside"),sample(view,"route"))};
    });
  });
  await save("isolation",shots);
  for(const {guide,alone,combined} of shots){
    if(guide===5948)assert.ok(alone>0&&combined>0,"Inactive lower-bank treatment");
    else assert.ok(alone===0&&combined===0,"Unexpected lower-bank change at "+guide+" m");
  }
  console.table(shots);
}

// Render both columns from a single mounted scene and the same pose.
// Record the lens and recipe with every local sheet for the next review.
async function pairs(page){
  const views=[
    {name:"Minami bend",guide:11510,yaw:-39,pitch:-10,fov:81,mode:"balanced"},
    {name:"Lake Ashi",guide:12202,yaw:-66,pitch:0,fov:81,mode:"balanced"},
    {name:"Lower bank",guide:5948,yaw:-16,pitch:-6,fov:81,mode:"route"},
  ];
  const sheet=await page.evaluate(views=>{
    const {app,state}=review;
    const {gl}=app,w=672,h=378,gap=8,pad=20,caption=44;
    gl.canvas.width=w;gl.canvas.height=h;
    const canvas=document.createElement("canvas");
    canvas.width=2*w+gap+2*pad;
    canvas.height=views.length*(h+caption)+pad;
    const ctx=canvas.getContext("2d");
    ctx.fillStyle="#12231f";
    ctx.fillRect(0,0,canvas.width,canvas.height);
    for(const [i,view] of views.entries()){
      const y=i*(h+caption);
      const finish=view.mode==="balanced"?"Balanced":"Roadside + bank foot";
      ctx.font="600 19px Segoe UI";
      ctx.fillStyle="#f1f4ee";
      ctx.fillText(view.name+"   ·   "+view.guide.toLocaleString("en-US")+" m",pad,y+29);
      ctx.fillStyle="#b3c5be";
      ctx.font="16px Segoe UI";
      ctx.textAlign="right";
      ctx.fillText("Before",pad+w-10,y+29);
      ctx.textAlign="left";
      ctx.fillStyle="#c6e5a4";
      ctx.fillText("After   ·   "+finish,pad+w+gap+10,y+29);
      for(const [col,split] of [100,0].entries()){
        app.draw({...state,...view,plants:true,split});
        if(gl.getError()!==gl.NO_ERROR||gl.isContextLost())throw Error("Failed paired draw");
        ctx.drawImage(gl.canvas,pad+col*(w+gap),y+caption);
      }
    }
    return canvas.toDataURL("image/jpeg",.95).split(",")[1];
  },views);
  await save("pairs",views.map(({name,guide,...settings})=>({
    name,guide,...settings,url:base+"?"+new URLSearchParams({m:guide,...settings,split:50,plants:1})
  })));
  await writeFile(join(dest,"pairs.jpg"),Buffer.from(sheet,"base64"));
}

async function interact(page){
  await page.click("#timing summary");
  await page.waitForSelector("#results tr");
  assert.equal(await page.locator("#results tr").count(),6);
  await page.click("#data summary");
  await page.locator("#mode").selectOption("balanced");
  await page.waitForFunction(()=>document.querySelector("#cost").innerText.includes("3.24 MiB"));
  await page.evaluate(()=>scrollTo(0,0));
  await page.screenshot({path:join(dest,"overview.jpg"),quality:93,fullPage:true});
  for(const index of [0,1,2,4,5,6,8,9,10,11,13,15]){
    await page.selectOption("#view",String(index));
    await page.waitForFunction(i=>review.index.views[i].guide===review.state.guide,index);
    assert.equal(await page.evaluate(()=>review.app.gl.getError()),0);
  }
  await page.locator("#mode").selectOption("toe");
  await page.click('[data-split="0"]');
  await page.waitForFunction(()=>review.state.split===0);
  await page.click('[data-split="50"]');
  await page.focus("#handle");
  await page.keyboard.press("ArrowLeft");
  assert.equal(await page.evaluate(()=>review.state.split),48);
  await page.selectOption("#pace","90");
  await page.check("#plants");
  const m=await page.evaluate(()=>review.state.guide);
  await page.click("#play");
  await page.waitForFunction(a=>review.state.guide>a+1,m);
  await page.click("#play");
  await page.fill("#jump","3675");await page.press("#jump","Enter");
  await page.click("#reset");
  await page.waitForFunction(()=>review.state.yaw===30&&review.state.pitch===3);
  await page.uncheck("#plants");
  await page.click("#lens");
  await page.waitForFunction(()=>location.search.includes("fov=48")&&location.search.includes("plants=0"));
  const saved=page.url();
  await page.reload();
  await page.waitForSelector("#wait[hidden]",{state:"attached"});
  assert.equal(page.url(),saved);
  assert.equal(await page.isChecked("#plants"),false);
  await page.setViewportSize({width:390,height:850});
  await page.waitForFunction(()=>document.body.scrollWidth<=innerWidth);
  await page.screenshot({path:join(dest,"mobile.jpg"),quality:91});
  await page.setViewportSize({width:1380,height:930});
  for(const key of ["art-pass","art-routes","art-strip"]){
    await page.goto("http://127.0.0.1:8711/index.html#m/4/"+key);
    await page.waitForFunction(k=>Array.from(document.querySelectorAll("iframe")).some(frame=>frame.src.includes(k+".html")),key,{timeout:12000});
    const frame=page.frameLocator('iframe[src*="'+key+'.html"]').first();
    await frame.locator(key==="art-pass"?"#overlay":key==="art-routes"?"#page":"#strip").waitFor({state:"visible",timeout:24000});
  }
  console.log("Checked timing, controls, replay and the three board links");
}
try{
  const page=await browser.newPage({viewport:{width:1440,height:960}});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{if(m.type()==="error")errors.push(m.text());});
  const info=await ready(page);
  console.log(info);
  await save(job+"-browser",info);
  if(job==="load"){
    const loads=[];
    await page.close();
    for(const pair of [["raw","deflate"],["deflate","raw"],["raw","deflate"]]){
      for(const kind of pair){
        const next=await browser.newPage({viewport:{width:1440,height:960}});
        const row=await ready(next,"?transport="+kind);
        assert.equal(row.cost.transport,kind);
        const time=await next.evaluate(()=>performance.now());
        loads.push({...row,time});
        console.log(kind,row.cost.loaded,Math.round(row.ms),Math.round(time));
        await next.close();
      }
    }
    await save(job,loads);
  }else if(job==="sweep"){
    const results=await sweep(page);
    await save(job,results);
    console.log("Total pairs",results.length,"changed",results.filter(r=>r.affected>0).length);
  }else if(job==="exposure")await distribution(page);
  else if(job==="ui")await interact(page);
  else if(job==="isolation")await isolation(page);
  else if(job==="pairs")await pairs(page);
  else if(job==="banks")await save(job,await bankFaces(page));
  else if(job==="contact")await save(job,await contact(page));
  else if(job==="charts")await save(job,await chartUse(page));
  else if(job==="culling")await save(job,await culling(page));
  else if(["motion","probe"].includes(job)){
    const log=await motion(page,job==="probe");
    await save(job,log);
    console.log(log.samples.length,"timed draws");
  }else throw Error("Unknown browser study");
  assert.deepEqual(errors,[]);
}finally{await browser.close();}
