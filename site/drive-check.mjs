export const stops = [
  [250,"Nagao","Look right at the ridge and left at the bank. Check that the car starts above ground and the clock starts as you cross the line."],
  [710,"Hakone toll","Stay on the through lane. Check the divider, roof clearance, lane markings and shadows under the canopy."],
  [1608,"Wall face","Look for cable rails doubled over a wall on the left. Check for visible gaps around the retaining face."],
  [3675,"Fuji view","In clear conditions look down the descent. Watch for a ridge popping into view, a colour seam or a bare slope."],
  [4915,"Kojiri fork","Check whether the right fork is readable from the approach and whether the car stays settled across the join."],
  [5760,"Cable rails","Check the right shoulder and the short gap between two candidate runs. Their material and endpoints remain uncertain."],
  [7900,"Middle join","Check for a steering kick, bump or missing road surface as survey sections meet. Note any late calls."],
  [10300,"South join","Check the road edge, camber and sense of speed. Note any sudden change in grip or frame rate."],
  [12890,"South toll","Look for grass slivers across the forecourt, signs floating over the bank or a roof clipping the car."],
  [13840,"Finish","Check timing and the end call. Keep enough room to stop. Record any recovery or frame-time problems from the drive."],
];
const shots = {
  start: ["Stationary view up the climb at Nagao","The white lines and cable rail are visible. Look at the flat crest and yellow-green band on the right, and the open bank on the left."],
  intro: ["Stage introduction in Free Practice","The opening camera gives a second angle on the trees, guardrail spacing and road surface."],
  park: ["Car in the service park","The car is above ground. A large, artificial bank rises behind the service area where the game levels its pad."],
};
const key = "touge.drive.skyline.v1";
export function restore(raw) {
  let saved;
  try { saved = JSON.parse(raw); } catch { saved = {}; }
  return stops.map(([m,name]) => {
    const row = Array.isArray(saved) && saved.find(r=>r?.guide_m===m);
    const notes = typeof row?.notes==="string" ? row.notes.slice(0,3000) : "";
    const result = ["pass","flag"].includes(row?.result) ? row.result : "";
    return {guide_m:m,name,notes,result};
  });
}
export function summary(rows) {
  const count = value => rows.filter(row=>row.result===value).length;
  return (count("pass")+count("flag"))+" / "+rows.length+" reviewed · "+count("flag")+" flagged";
}
export function links(m) {
  const path = "pass.html?project=skyline&m="+m;
  const view=path+"&vs=8&map=0"+({250:"&clear=1&yaw=15&pitch=4",710:"&yaw=-12&pitch=3",3675:"&clear=1&pitch=3&yaw=30",5760:"&yaw=16"}[m]??"");
  return {
    scene:view+"&layer=stage",
    baseline:view+"&layer=reference",
    survey:path,
    aerial:"skylines.html?section=skyline&m="+m
  };
}
function init(){
  const $ = id=>document.getElementById(id);
  let raw = null, current = 0;
  $("save").textContent = "Saved in this browser. Save log exports a JSON copy.";
  try { raw = localStorage.getItem(key); }
  catch { $("save").textContent = "Browser storage unavailable. Use Save log."; }
  const rows = restore(raw);
  const controls = rows.map(({guide_m:m,name},i)=>{
    const button=document.createElement("button");
    for(const [tag,value] of [["span",m.toLocaleString("en-US")+" m"],["b",name],["i",""]]){
      const child=document.createElement(tag);
      child.textContent=value;
      button.append(child);
    }
    button.onclick=()=>choose(i);
    $("stops").append(button);
    return button;
  });
  function progress(){
    controls.forEach((button,i)=>{
      button.setAttribute("aria-pressed",String(i===current));
      const row=rows[i];
      button.dataset.result=row.result;
      const label=row.result==="pass"?"Looks right":row.result==="flag"?"Needs work":"Unreviewed";
      button.setAttribute("aria-label",row.name+", "+row.guide_m+" metres, "+label);
      button.lastElementChild.textContent=row.result==="pass"?"✓":row.result==="flag"?"!":"";
    });
    $("count").textContent=summary(rows);
  }
  function choose(i){
    current=i;
    const {guide_m:m,name,notes,result}=rows[i];
    $("where").textContent=name+" · "+m.toLocaleString("en-US")+" m";
    $("look").textContent=stops[i][2];
    for(const [id,url] of Object.entries(links(m))) $(id).href=url;
    $("notes").value=notes;
    $("result").value=result;
    progress();
  }
  function save(){
    rows[current].notes=$("notes").value;
    rows[current].result=$("result").value;
    progress();
    try {localStorage.setItem(key,JSON.stringify(rows)); $("save").textContent="Saved in this browser. Save log exports a JSON copy.";}
    catch { $("save").textContent="Changes are in memory only. Use Save log before leaving."; }
  }
  $("notes").oninput=save;
  $("result").onchange=save;
  $("export").onclick=()=>{
    const data={project:"skyline",station:"guide metres from Nagao",at:new Date().toISOString(),checkpoints:rows};
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
    a.download="skyline-drive-"+data.at.slice(0,10)+".json";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  };
  const tabs=document.querySelectorAll("[data-shot]");
  function shot(id){
    const [alt,caption]=shots[id];
    $("shot").alt=alt;
    $("caption").textContent=caption;
    $("shot").onload=()=>{$("full").hidden=false;$("absent").hidden=true;};
    $("shot").onerror=()=>{$("full").hidden=true;$("absent").hidden=false;};
    $("shot").src=$("full").href="generated/projects/skyline/drive/b8/"+id+".jpg";
    tabs.forEach(tab=>tab.setAttribute("aria-pressed",String(tab.dataset.shot===id)));
  }
  tabs.forEach(tab=>tab.onclick=()=>shot(tab.dataset.shot));
  shot("start");
  choose(0);
}
if(typeof document!=="undefined")init();
