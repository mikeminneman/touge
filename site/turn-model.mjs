export const views={
  word:{title:"A worn stop marking",kind:"stop",u:-1.22,v:15.6,span:10.6,
    caption:"Read from the side road, the three Japanese characters mean “stop”. The generator follows the remaining strokes, including gaps and the hole in the middle character.",
    note:"Try 48% to see neighbouring strokes merge. The 65% trace keeps those gaps open. The outlines include a small amount of manual cleanup."},
  arrow:{title:"The second arrow",kind:"arrow",u:-.1,v:22.9,span:6.8,
    caption:"This arrow points toward the main road. Its narrow shaft and wider end appear in all three airborne passes and the vehicle scan.",
    note:"Only the traced arrow is included here. The nearby broken chevrons and distant partial symbols still need review."},
  line:{title:"Where the scan ends",kind:"center",u:-5,v:23,span:46,
    caption:"Vehicle coverage fades about 32 m from the main guide. The aerial view and airborne intensity support continuing the stripe to 43.65 m.",
    note:"The model uses a 15 cm line. The cut ends inside the reviewed paving. It does not mark a verified end of the real stripe."}
};
export function verify(meta, bytes){
  const checks=meta.marks.map(m=>m.id).join(",")==="stop-near,stop-middle,stop-far,branch-second,branch-center" &&
    meta.marks.every(m=>m.outline_uv.length===1 && m.outline_uv[0].length===(m.id==="stop-middle"?2:1) &&
      m.flights_bright.length===3 && m.flights_bright.reduce((n,k)=>n+k,0)===m.lp_bright &&
      m.lp_bright<=m.lp_ground && m.mobile_cells[1]<=m.mobile_cells[0] &&
      m.levels.length===101 && m.levels.every(n=>Number.isInteger(n)&&n>=0) &&
      m.levels.reduce((a,b)=>a+b,0)===m.mobile_cells[0]);
  if(meta.schema!==2 || meta.stage!=="skyline" || meta.frame!=="a4d5ebe7fbf8424ccc68" ||
    meta.station!==4973 || meta.width!==450 || meta.height!==1150 || meta.resolution!==.04 ||
    meta.origin[0]!==-14 || meta.origin[1]!==0 || bytes.length!==meta.width*meta.height*3 ||
    meta.register!=="598b750bc3470064127745d98bb8adabfc01111fd9307db6cef3a27671fc1048" ||
    !checks)throw Error("Unregistered survey");
}
export function project(view,w,h){
  const scale=Math.min(w/(view.span*.45),h/view.span);
  return {
    scale,
    xy:(u,v)=>[w/2-(u-view.u)*scale,h/2+(v-view.v)*scale],
    uv:(x,y)=>[view.u-(x-w/2)/scale,view.v+(y-h/2)/scale]
  };
}
export function cell(data,bytes,u,v){
  const [left,base]=data.origin;
  const col=Math.floor((u-left)/data.resolution),row=Math.floor((v-base)/data.resolution);
  if(col<0||col>=data.width||row<0||row>=data.height)return null;
  const i=3*(col+row*data.width);
  return {count:bytes[i],score:bytes[i+1],tone:bytes[i+2]};
}
export function totals(meta,view){
  const add=fn=>meta.marks.filter(m=>m.kind===view.kind).reduce((n,m)=>n+fn(m),0);
  return {bright:add(m=>m.mobile_cells[1]),total:add(m=>m.mobile_cells[0]),
    white:add(m=>m.lp_bright),ground:add(m=>m.lp_ground),
    flights:[0,1,2].map(i=>add(m=>m.flights_bright[i]))};
}
export function highlighted(meta,view,level){
  return meta.marks.filter(m=>m.kind===view.kind)
    .reduce((n,m)=>n+m.levels.slice(level).reduce((a,b)=>a+b,0),0);
}
