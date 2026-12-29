import {camera, clamp} from "./stage-model.mjs";

export const shots=[
  ["Open ridge",5945,true,0,"Looking north along the curve. Watch the left shoulder of the mountain."],
  ["North end",1800,true,0,"The summit lies less than 26 km away."],
  ["Southbound glimpse",3675,false,0,"Brief view at the far right edge. Roadside cover is uncertain."],
  ["Screened bend",3725,false,0,"The bank should conceal the summit, even with the trees hidden."],
  ["Right glance",3200,false,69.41,"Side view from the road. This is not the normal forward view."],
  ["Ashinoko",9570,true,0,"Look back toward the northern end of the ridge."],
  ["Far approach",12600,true,0,"Independent check near the south end, over 31 km from Fuji."],
  ["Cable cut",1431,false,0,"The left cable runs into the bank. Its position is under review. Compare growth behind the right cable."],
  ["North toll",700.89,false,0,"The first toll approach. Check the separate low cover on the left outer bank, well beyond the hard shoulder."],
  ["South toll",12880.2,false,0,"The southern toll approach. Check the right bank and the clear opening."],
  ["Mikuni",7473.3,true,-39.2,"Approximate Mikuni viewpoint bearing from the road centre, not the parking area."],
  ["Shakushi",9982.3,true,-73.5,"Approximate Shakushi bearing from the road, looking left. The reference photograph is from the turnout."],
  ["Start bank",245.93,false,-.9,"Look at the left slope. The tree line fills in above the low grass. This camera approximates the stationary bonnet view."],
  ["Grass bank",266,false,-19,"Dense returns to the left support a second layer beneath the crowns. Watch the shallow hollow and the turn beyond it."],
  ["Start exit",346,false,0,"Check how the planting thins out on the approach to the next bend."],
];
export function readPath(buffer,index) {
  if (!Number.isFinite(index.total) || index.total<=0 || !Number.isInteger(index.pathRows)
      || buffer.byteLength!==index.pathRows*16 || index.pathRows<2) throw Error("Incomplete road path");
  const raw=new Float32Array(buffer), path=[],reverse=[];
  let last=-1;
  for(let i=0;i<raw.length;i+=4) {
    const row=Array.from(raw.subarray(i,i+4));
    if(!row.every(Number.isFinite)||row[0]<=last) throw Error("Road stations are out of order");
    path.push(row); last=row[0];
    reverse.push([index.total-row[0],...row.slice(1)]);
  }
  if(Math.abs(last-index.total)>.002||path[0][0]!==0) throw Error("Different survey length");
  return {path,reverse:reverse.reverse(),total:index.total};
}
export function direction(paths,d,reverse,settings) {
  return camera(reverse?paths.reverse:paths.path,reverse?paths.total-d:d,settings);
}
export function sightline(pose,target,fov){
  const v=target.map((x,i)=>x-pose.eye[i]);
  const dot=a=>v.reduce((s,x,i)=>s+x*a[i],0);
  const d=dot(pose.forward),a=Math.atan2(dot(pose.right),d);
  return {yaw:a*180/Math.PI,elevation:Math.atan2(v[2],Math.hypot(v[0],v[1]))*180/Math.PI,
    pitch:Math.asin(pose.forward[2])*180/Math.PI,km:Math.hypot(v[0],v[1])/1000,
    u:d<=0?null:.5+.5*Math.tan(a)/Math.tan(fov*Math.PI/360)};
}
export function frustum(pose,fov,aspect) {
  const r=Math.tan(fov*Math.PI/360),h=r/aspect;
  // A conservative sphere test for all six sides except the infinite far plane.
  const [x,y,z]=pose.eye;
  return function visible(cx,cy,cz,radius,max=Infinity) {
    const a=cx-x,b=cy-y,c=cz-z;
    const dot=w=>a*w[0]+b*w[1]+c*w[2];
    const depth=dot(pose.forward);
    return depth+radius>0 && depth-radius<max &&
      Math.abs(dot(pose.right))<=depth*r+radius*Math.hypot(1,r) &&
      Math.abs(dot(pose.up))<=depth*h+radius*Math.hypot(1,h);
  };
}
export function readSites(buffer,plants){
  if(!plants||buffer.byteLength!==plants.mixed*64) throw Error("Planting file does not match this road");
  const data=new Float64Array(buffer), sites=[];
  let count=0;
  for(let i=0;i<data.length;i+=8) {
    const r=Array.from(data.subarray(i,i+8));
    if(!r.every(Number.isFinite)||r[3]<=0||r[4]<=0||![0,1,2].includes(r[5])||![0,1].includes(r[7])) throw Error("Invalid planting");
    sites.push(r); count+=r[7];
  }
  if(count!==plants.lean) throw Error("Inconsistent planting groups");
  return sites;
}
export function start(url,total) {
  const v=new URLSearchParams(url);
  const num=(k,f,a,b)=>{const n=Number(v.get(k)??f);return Number.isFinite(n)?clamp(n,a,b):f};
  const shot=Math.floor(num("view",0,0,shots.length-1));
  const [,d,back,pan]=shots[shot];
  const bonnet=shot===12;
  return {shot,d:num("m",d,0,total),back:v.has("back")?v.get("back")==="1":back,
    yaw:num("yaw",pan,-170,170),fov:num("fov",bonnet?75:80,35,100),height:bonnet?.965:1.32,pitch:num("pitch",bonnet?-5.4:-3,-18,18),lateral:bonnet?.035:0,
    profile:["lean","balanced","refined"].includes(v.get("profile"))?v.get("profile"):"refined",
    compare:["lean","snow","control","cover"].includes(v.get("compare"))?v.get("compare"):shot>=12?"cover":"control",
    split:num("split",.28,0,1),plants:Math.floor(num("plants",shot>=12?3:1,0,3)),trees:v.get("trees")!=="0",
    shadows:v.get("shade")!=="0",air:num("air",.65,.15,1.9),speed:num("speed",20,5,35)};
}
