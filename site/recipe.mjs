// The diagram follows the declared references. An archive has to be matched
// separately by the recipe review script before it can appear as completed.
const names={
  coping_control:"Unchanged wall tops",
  chord_control:"Original cables",
  utility_camera_control:"Camera sightlines",
  flank_reference:"Road without amber bands",
  plant_from:"Ground used to place vegetation",
  south_dashes_reference:"Centre-line gaps",
  inscription_reference:"Toll lettering",
  vermilion_reference:"Red bands",
  white_reference:"Original white paint",
  grove_finish_reference:"Original forest colour",
  gutter_extension:"Drain comparison",
  minami_stand:"Hillside planting",
  park_control:"Service park",
};
const labels={
  GroveFinishReference:["Muted forest","Compare the darker forest against the same road, planted trees and camera. Judge the ridge at the start."],
  WhiteReference:["White paint","Change the pigment on the existing white lines and lettering. Keep the collision surface and paint outlines fixed."],
  VermilionReference:["Southern road paint","Place the red bands, centre-line breaks and toll warning where the aerial and laser observations support them."],
  MinamiStand:["Plant the toll hillside","Keep the earlier planting plan. Test the additional hillside trees against the extended drain layout, road and protected views."],
  GutterExtension:["Extend the gutters","Use the surveyed depressions for the surface material. Wheel contact and drainage depth stay unchanged."],
  PlantPlan:["Place vegetation","Check each proposed tree and low plant against the ground, road edges, furniture and protected views."],
  FlankReference:["Amber stripes","Restore the two coloured bands beside the centre line. Preserve the unpainted comparison."],
  TaperedMedian:["Finish the median","Taper the grass against the traffic island, check the wires and verify the replay cameras."],
  IslandFinish:["Finish the kerb","Fit the surface along the island and keep an eye on the junction openings."],
  MarkerFinish:["Roadside finishes","Compare the poles, signs, posts and striped markings on the approach."],
  UtilitySpans:["Utility lines","Compare the wiring against the untreated junction. Check the view from each replay camera."],
  CopingControl:["Retaining walls","Join the wall caps where the measured profile clears the ground and roadside posts."],
  TurnPaint:["Junction markings","Start with the surveyed access geometry and the stop marking facing the side road."],
  SlipRoad:["Access roads","Establish a new reference for the split, access paving and adjoining ground."],
};
const fmt=n=>n.toLocaleString("en-US");
const keyText=id=>/^b\d+$/.test(id)?id.toUpperCase():id;
const numberLabel=n=>(n/1048576).toFixed(1)+" MiB";
const sign=n=>(n>0?"+":n<0?"−":"")+fmt(Math.abs(n));

export function graph(data){
  if(data?.schema!==1 || !Array.isArray(data.steps) || !data.steps.length)throw Error("Missing step list.");
  const map=new Map();
  for(const row of data.steps){
    if(typeof row?.id!=="string" || !/^[a-z][a-z0-9_-]*$/.test(row.id) || map.has(row.id) || !Array.isArray(row.inputs)
      || !row.options || typeof row.options!=="object" || Array.isArray(row.options)
      || !Array.isArray(row.parents) || new Set(row.parents).size!==row.parents.length ||
      row.parents.some(p=>!map.has(p)) || row.inputs.some(x=>!row.parents.includes(x?.from) || typeof x.kind!=="string") ||
      row.parents.some(p=>!row.inputs.some(x=>x.from===p)))throw Error("Broken recipe link.");
    const a=row.review;
    if(a){
      if(typeof a.collision!=="string"||!Number.isInteger(a.number)||a.number<1||a.number>9999||!["triangles","sections","trees","ground_cover","package_bytes"].every(k=>Number.isSafeInteger(a[k]) && a[k]>=0)
        || !/^[a-f0-9]{64}$/.test(a.collision)||[...map.values()].some(x=>x.review?.number===a.number)||row.parents.some(id=>!map.get(id).review))throw Error("Broken archive link.");
    }
    const family=new Set([row.id]);
    for(const p of row.parents)for(const k of map.get(p).family)family.add(k);
    const direct=row.parents.filter(p=>!row.parents.some(k=>p!==k&&map.get(k).family.has(p)));
    const pivot=direct.find(k=>row.inputs.some(x=>x.from===k && x.kind==="flank_reference"))??direct.at(-1);
    const before=map.get(pivot)?.options??{};
    const added=Object.keys(row.options).filter(k=>!(k in before));
    const feature=Object.keys(labels).find(k=>added.includes(k));
    const [title,description]=labels[feature]??(pivot?["Compare settings","Inspect the changes relative to the selected controls."]:["Base stage","Start with the linked survey, validated road and scenery. Save a control before testing later changes."]);
    map.set(row.id,{...row,family,direct,pivot,title,description,added,feature});
  }
  return map;
}

export function groupInputs(row){
  return row.parents.map(id=>({
    id, labels:row.inputs.filter(x=>x.from===id).map(x=>names[x.kind]??x.kind.replaceAll("_"," ")),
  }));
}

export function cost(row,prior){
  if(!row.review||!prior?.review)return "";
  const a=row.review,b=prior.review;
  return "Compared with "+keyText(prior.id)+" · "+sign(a.triangles-b.triangles)+" triangles, "+
    sign(a.package_bytes-b.package_bytes)+" bytes. Collision "+(a.collision===b.collision?"unchanged.":"differs.");
}

export function liveStatus(row,history){
  const view=row.review;
  if(!view)return "Planned";
  const entry=history?.builds?.find(x=>x.number===view.number);
  const base="Build "+view.number;
  if(!entry||entry.triangles!==view.triangles||entry.trees!==view.trees||entry.plants!==view.ground_cover||entry.size!==view.package_bytes||entry.collision!==view.collision)return base+" · Archived";
  return base+(entry.installed?" · Installed at check":" · Archived")+(entry.captures?.start?" · Start captured":"");
}

const viewpoints={
  GroveFinishReference:"250&pitch=3&yaw=12",WhiteReference:"11447&pitch=-7&prior=50",
  VermilionReference:"12857&pitch=-10",MinamiStand:"12835&pitch=-2",
  GutterExtension:"12202&pitch=-10&yaw=-15",PlantPlan:"250&pitch=3",FlankReference:"424&pitch=-7",
  TaperedMedian:"4958&view=high&pitch=-73&yaw=90",IslandFinish:"4958&pitch=-12",
  MarkerFinish:"710",UtilitySpans:"710",CopingControl:"4043.75&pitch=-6",TurnPaint:"4968&view=branch",SlipRoad:"4985&pitch=-10",
};

async function start(){
  const $=id=>document.getElementById(id);
  const query=new URLSearchParams(location.search);
  const project=query.get("project")??"skyline";
  if(!/^[a-z][a-z0-9_-]*$/.test(project))throw Error("Unknown project.");
  const root="generated/projects/"+project+"/";
  const load=async file=>{
    const resp=await fetch(root+file+".json",{cache:"no-store"});
    if(!resp.ok)throw Error("Run the local recipe review first.");
    return resp.json();
  };
  const [data,log]=await Promise.all([load("recipe"),load("builds").catch(()=>null)]);
  if(data.project!==project)throw Error("Wrong project.");
  const items=graph(data);
  const rows=[...items.values()];
  const target=$("target");
  let goal=items.get(query.get("to"))??rows.at(-1);
  let current=items.get(query.get("step"))??goal;
  let all=query.get("all")==="1"||!goal.family.has(current.id);
  const make=(tag,value)=>{const el=document.createElement(tag);el.textContent=value;return el;};
  for(const row of rows.slice().reverse())target.append(new Option(keyText(row.id)+" · "+row.title,row.id));
  target.value=goal.id;
  target.disabled=false;
  target.onchange=()=>{goal=items.get(target.value);current=goal;all=false;render(true);};
  $("scope").onclick=()=>{all=!all;if(!all&&!goal.family.has(current.id))current=goal;render(true);};
  const choose=id=>{current=items.get(id);render(true);};
  const link=(title,href)=>{
    const a=make("a",title+" ↗");
    a.href=href;a.target="_blank";a.rel="noopener";$("actions").append(a);
  };
  const render=(save)=>{
    if(save){
      const url=new URL(location.href);
      url.searchParams.set("to",goal.id);
      url.searchParams.set("step",current.id);
      if(all)url.searchParams.set("all","1");else url.searchParams.delete("all");
      history.replaceState(null,"",url);
    }
    const visible=rows.filter(r=>all||goal.family.has(r.id));
    $("scope").textContent=all?"Show required steps":"Show all "+rows.length+" steps";
    $("scope").setAttribute("aria-pressed",String(all));
    $("project").textContent=project+" · "+(all?"All comparisons":"Required for "+keyText(goal.id));
    $("count").textContent=visible.filter(r=>r.review).length+" / "+visible.length+" archived";
    for(const id of ["flow","meter","actions","stats","parents","options"])$(id).replaceChildren();
    let selected;
    for(const [index,row] of visible.entries()){
      const btn=make("button","");
      btn.type="button";btn.onclick=()=>choose(row.id);
      btn.append(make("i",keyText(row.id)),make("span",row.title),make("em",row.review?numberLabel(row.review.package_bytes):"Planned"));
      const meter=make("i","");
      if(row.review)btn.className=meter.className="done";
      if(index>0&&row.pivot===visible[index-1].id)btn.classList.add("joined");
      if(current===row){btn.setAttribute("aria-current","step");selected=btn;}
      $("flow").append(btn);$("meter").append(meter);
    }
    $("key").textContent=keyText(current.id);
    $("state").textContent=liveStatus(current,log);
    $("headline").textContent=current.title;
    $("story").textContent=current.description;
    const a=current.review,prior=items.get(current.pivot);
    const stat=(value,label)=>{
      const div=make("div","");
      div.append(make("strong",value),make("span",label));
      $("stats").append(div);
    };
    if(a){
      stat(numberLabel(a.package_bytes),"Six files");
      stat(fmt(a.triangles),"Merged triangles");
      stat(fmt(a.sections),"Sections");
      stat(fmt(a.trees),"Trees");
      stat(fmt(a.ground_cover),"Low plants");
      stat(fmt(3000000-a.triangles),"To 3M target");
      if(prior)$("stats").append(make("p",cost(current,prior)));
      if(project==="skyline"){
        const m=viewpoints[current.feature]??"710";
        const view=n=>"pass.html?project=skyline&map=0&layer=reference&vs="+n+"&m="+m;
        link("View Build "+a.number,view(a.number));
        if(prior?.review)link("Earlier view · "+keyText(prior.id),view(prior.review.number));
        link("Drive log","drive-check.html?build="+a.number);
      }
    }else{
      $("stats").append(make("p",current.unsupported.length?"Builder support needed for "+current.unsupported.join(", "):current.missing?"Missing "+current.missing+" inputs.":"Waiting for a matched local archive. No package measurements yet."));
    }
    if(!current.parents.length)$("parents").append(make("p","Use the prepared survey and the reviewed route settings. No earlier package required."));
    for(const {id,labels} of groupInputs(current).sort((a,b)=>Number(current.direct.includes(b.id))-Number(current.direct.includes(a.id)))){
      const btn=make("button","");
      btn.type="button";btn.onclick=()=>choose(id);
      btn.append(make("b",keyText(id)),make("span",labels.join(" · ")||"Earlier comparison"));
      $("parents").append(btn);
    }
    const opts=Object.entries(current.options);
    $("parameters").textContent="Build options · "+opts.length;
    for(const [name,value] of opts){
      const div=make("div","");
      div.append(make("span",name),make("code",value===true?"on":String(value)));
      $("options").append(div);
    }
    $("foot").textContent="The recipe records inputs for each step. Archive checks match local reports, options and control files. The merged triangle count excludes individual tree instances. A captured start is only a stationary check. The build and installation are separate operations.";
    if(selected&&$("flow").scrollWidth>$("flow").clientWidth)$("flow").scrollLeft=selected.offsetLeft-$("flow").offsetLeft-15;
    if(save)selected?.focus({preventScroll:true});
  };
  $("board").hidden=false;
  $("message").hidden=true;
  render(false);
}
if(typeof document!=="undefined")start().catch(e=>{
  document.getElementById("message").textContent="Recipe unavailable. "+e.message;
});
