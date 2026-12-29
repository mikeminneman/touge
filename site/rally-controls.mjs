const digest="e22c38575ce83c034b3f54ba0b29b5ec43d3940afe71b90576f658d076f485c0";
const source="generated/projects/skyline/rally-controls/index.json";
const zones={start:"Timed start",finish:"Flying finish",stop:"Stop control",layby:"Lake View"};
const props={cone:"Cone",desk:"Desk",timer:"Timer",start:"Start sign",stop:"Stop sign",finish:"Finish sign",security_car:"Security car"};
const $=id=>document.getElementById(id);
const join=arr=>arr.map(p=>p.map(v=>v.toFixed(2)).join(",")).join(" ");
const metres=v=>v.toLocaleString("en-US",{maximumFractionDigits:2})+" m";
export const local=host=>["127.0.0.1","localhost","[::1]"].includes(host);
export const zone=hash=>Object.hasOwn(zones,hash.slice(1))?hash.slice(1):"start";

export function label(p){
  if(!p.person)return props[p.key];
  const [name,pose]=p.key.split("_");
  return name[0].toUpperCase()+name.slice(1)+" · "+({pockets:"relaxed",talking:"talking",standing:"standing"})[pose];
}

export function layout({road,items}){
  // A single rigid rotation and one uniform scale preserve width, curve and offsets.
  const a=road[0],b=road.at(-1),dx=b[1]-a[1],dy=b[2]-a[2],m=Math.hypot(dx,dy);
  if(!Number.isFinite(m)||!m)throw Error("Road direction missing");
  const uv=([x,y])=>[((x-a[1])*dx+(y-a[2])*dy)/m,((x-a[1])*dy-(y-a[2])*dx)/m];
  const points=road.flatMap(p=>[p.slice(3,5),p.slice(5,7)]).concat(items.flatMap(p=>[p.point,...p.outline])).map(uv);
  const x=points.map(p=>p[0]),y=points.map(p=>p[1]);
  const xmin=Math.min(...x),xmax=Math.max(...x),ymin=Math.min(...y),ymax=Math.max(...y);
  const scale=Math.min(790/(xmax-xmin),350/(ymax-ymin));
  const project=p=>{const [u,v]=uv(p);return [410+scale*(u-(xmax+xmin)/2),255+scale*(v-(ymax+ymin)/2)];};
  const pins=[];
  for(const p of items){
    const [x,y]=project(p.point);
    const sign=p.side==="left"?-1:1;
    let label;
    const rise=Math.max(36,...p.outline.map(v=>sign*(project(v)[1]-y)+25));
    for(const h of [rise,rise+22,rise+44]){
      for(const d of [0,20,-20,40,-40,60,-60]){
        const xx=x+d,yy=y+sign*h;
        if(xx<22||xx>798||yy<22||yy>488)continue;
        if(pins.every(q=>Math.hypot(q.label[0]-xx,q.label[1]-yy)>37)){
          label=[xx,yy];break;
        }
      }
      if(label)break;
    }
    pins.push({point:[x,y],outline:p.outline.map(project),label:label??[x,y]});
  }
  const lines=i=>road.map(p=>project(p.slice(i,i+2)));
  return {scale,pins,left:lines(3),right:lines(5),centre:lines(1)};
}

function diagram(plan){
  const {scale,pins,left,right,centre}=layout(plan);
  const body=[...left,...right.slice().reverse()];
  const mid=centre[Math.floor(centre.length/2)];
  const ticks=Array.from({length:Math.ceil(820/scale/2)},(_,i)=>i*scale*2);
  const grid=ticks.flatMap(x=>["M"+x+" 0v510","M0 "+x+"h820"]).join("");
  const bar=5*scale;
  const layers=pins.map((q,i)=>{
    const p=plan.items[i], [x,y]=q.point,[lx,ly]=q.label;
    return '<g class="marker '+(p.person?"human":"object")+'" data-i="'+i+'">'+
      '<title>'+label(p)+'</title><polygon fill="var(--tag)" fill-opacity=".25" stroke="var(--tag)" stroke-width="2" points="'+join(q.outline)+'"/>'+
      '<path stroke="var(--tag)" stroke-width="2" d="M'+x+' '+y+' L'+lx+' '+ly+'"/>'+
      '<circle cx="'+lx+'" cy="'+ly+'" r="16"/><text class="label" x="'+lx+'" y="'+(ly+5)+'">'+(i+1)+'</text></g>';
  });
  $("map").innerHTML='<path d="'+grid+'" stroke="#254142"/>'+
    '<polygon points="'+join(body)+'" fill="#414c56" stroke="#7d898d" stroke-width="2"/>'+
    '<polyline points="'+join(centre)+'" fill="none" stroke="#b2c2bd" stroke-opacity=".66" stroke-dasharray="9 11" stroke-width="2"/>'+
    '<path transform="translate('+mid.join(" ")+')" stroke="#deece8" stroke-width="4" fill="none" d="M-11 -8L0 0l-11 8M3 -8L14 0 3 8"/>'+
    '<path stroke="#adc0c5" stroke-width="2" fill="none" d="M22 474v8h'+bar+'v-8"/><text x="'+(22+bar/2)+'" y="464">5 m</text>'+layers.join("");
}

function render(data){
  const which=zone(location.hash),plan=data.zones[which];
  for(const a of $("zones").children){
    if(a.hash==="#"+which)a.setAttribute("aria-current","location");else a.removeAttribute("aria-current");
  }
  $("zone").textContent=zones[which];
  const people=plan.items.filter(p=>p.person).length,total=plan.items.reduce((n,p)=>n+1+p.extras.length,0);
  $("range").textContent=people+" people · "+(total-people)+(total-people===1?" prop":" props");
  diagram(plan);
  $("list").innerHTML=plan.items.map((p,i)=>'<button type="button" class="'+(p.person?"human":"object")+'" data-i="'+i+'"><b>'+(i+1)+'</b>'+label(p)+'<span>'+p.side+'</span></button>').join("");
  function select(i){
    const p=plan.items[i];
    for(const b of $("list").children)b.setAttribute("aria-pressed",String(+b.dataset.i===i));
    for(const q of $("map").querySelectorAll(".marker"))q.classList.toggle("active",+q.dataset.i===i);
    const extra=p.extras.length?" with "+p.extras.join(" and "):"";
    const info=[["Timed position",metres(p.timed)],["Road clearance",p.gap.toFixed(2)+" m"],["Ground slope",p.slope.toFixed(1)+"°"],["Ground difference",p.difference.toFixed(1)+" mm"]];
    $("readout").innerHTML='<b class="'+(p.person?"human":"object")+'">'+(i+1)+'</b><strong>'+label(p)+extra+'</strong> <span> · '+p.side+' side</span><dl>'+info.map(([k,v])=>'<div><dt>'+k+'</dt><dd>'+v+'</dd></div>').join("")+'</dl>';
  }
  for(const el of [$("map"),$("list")])el.onclick=e=>{const target=e.target.closest("[data-i]");if(target)select(+target.dataset.i);};
  select(Math.max(0,plan.items.findIndex(p=>p.key===({start:"desk",finish:"finish",stop:"stop",layby:"security_car"})[which])));
}

async function main(){
  if(!local(location.hostname))throw Error("The placement diagram is available on the local Touge dashboard only.");
  const response=await fetch(source,{cache:"no-store"});
  if(!response.ok)throw Error("Generate the local placement diagram with python -m scripts.rally_controls.");
  const bytes=await response.arrayBuffer();
  const expected=await crypto.subtle.digest("SHA-256",bytes);
  if(Array.from(new Uint8Array(expected),v=>v.toString(16).padStart(2,"0")).join("")!==digest)throw Error("This local plan differs from the reviewed placements.");
  const data=JSON.parse(new TextDecoder().decode(bytes));
  const people=Object.values(data.zones).flatMap(z=>z.items).filter(p=>p.person).length;
  $("count").textContent=people+" people · "+(data.count-people)+" props · Drive pending";
  render(data);
  window.addEventListener("hashchange",()=>render(data));
  $("notice").hidden=true;
  $("panel").hidden=false;
}

if(typeof document!=="undefined")main().catch(error=>{$("notice").textContent=error.message;});
