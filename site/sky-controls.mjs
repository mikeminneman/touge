// Keep each lab option and its evidence note together when filtering.
export function matchSetting(words,text){
  const lower=text.toLowerCase();
  return words.trim().toLowerCase().split(/\s+/).every(word=>lower.includes(word));
}

export function labControls(root){
  const input=root.querySelector("#lab-search");
  const expand=root.querySelector("#lab-toggle");
  const empty=root.querySelector("#lab-empty");
  const groups=Array.from(root.querySelectorAll(".lab-set"),panel=>{
    const title=panel.querySelector("summary span").textContent;
    const entries=Array.from(panel.querySelectorAll(".lab-option"),row=>({
      row,control:row.querySelector("input,select"),
      text:[title,row.textContent,row.querySelector("input,select").id].join(" ")
    }));
    return {panel,entries,count:panel.querySelector("summary small")};
  });
  let previous;
  function toggleTitle(){
    expand.textContent=groups.every(({panel})=>panel.hidden||panel.open)?"Close all":"Open all";
  }
  function find(){
    const words=input.value.trim();
    if(words&&!previous)previous=groups.map(({panel})=>panel.open);
    for(const [index,{panel,entries}] of groups.entries()){
      for(const {row,text} of entries)row.hidden=!matchSetting(words,text);
      panel.hidden=entries.every(({row})=>row.hidden);
      if(words)panel.open=!panel.hidden;
      else if(previous)panel.open=previous[index];
    }
    if(!words)previous=null;
    empty.hidden=groups.some(({panel})=>!panel.hidden);
    expand.disabled=!empty.hidden;
    toggleTitle();
  }
  for(const {panel} of groups)panel.addEventListener("toggle",toggleTitle);
  expand.onclick=()=>{
    const open=groups.some(({panel})=>!panel.hidden&&!panel.open);
    for(const {panel} of groups)if(!panel.hidden)panel.open=open;
    toggleTitle();
  };
  input.oninput=find;
  find();
  return ()=>{
    for(const {entries,count} of groups){
      const n=entries.filter(({control})=>control.type==="checkbox"?control.checked:control.selectedIndex>0).length;
      count.textContent=n?n+" on":"";
    }
  };
}
