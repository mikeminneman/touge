import {unpack} from "./stage-model.mjs";

export const gates = {
  hakone: {
    label:"Hakone Skyline", location:"North · Nagao Pass", view:"hakoneSign",
    detail:"The ridge rises above open trusses. The HAKONE SKYLINE letters follow the slopes of both gables."
  },
  minami: {
    label:"Ashinoko Skyline", location:"South · Hakone Pass", view:"southSign",
    detail:"Paired steel legs support a shallow canopy. The nine letter plates face arrivals from Hakone Pass."
  }
};
export function rideLink(key) {
  return "pass.html?project=skyline&layer=reference&vs=43&study=booths&gate=both&view="+gates[key].view+"&map=0&tolls=1";
}

const vec = (v,n) => Array.isArray(v) && v.length===n && v.every(Number.isFinite);
const dot = (a,b) => a.reduce((s,x,i)=>s+x*b[i],0);
export function checkFrame(station) {
  const {forward:x,left:y,origin,ground,cabin,cabinSize,width,length,rise,setback,clearance} = station;
  if (!vec(x,2) || !vec(y,2) || !vec(origin,3) || !vec(ground,2) || !vec(cabin,3) ||
      !vec(cabinSize,3) || !vec([width,length,rise,clearance,setback],5) ||
      Math.min(width,length,rise,...cabinSize)<=0 || Math.abs(dot(x,x)-1)>.0001 ||
      Math.abs(dot(y,y)-1)>.0001 || Math.abs(dot(x,y))>.0001 || x[0]*y[1]-x[1]*y[0]<=0)
    throw Error("Invalid station dimensions or orientation.");
}

// The survey uses Build 43's relative ENU metres. Shift once before upload so
// the GPU can resolve thin seams even at the far end of the route.
export function localMesh(bytes,{vertices,triangles},{origin,forward,left}) {
  const {points,faces} = unpack(bytes,{vertices,indices:triangles*3});
  for (let i=0; i<points.length; i+=8) {
    for (let j=0; j<6; j+=3) {
      const e = points[i+j]-(j===0 ? origin[0] : 0);
      const n = points[i+j+1]-(j===0 ? origin[1] : 0);
      points[i+j] = e*forward[0]+n*forward[1];
      points[i+j+1] = e*left[0]+n*left[1];
    }
    points[i+2] -= origin[2];
    if (!(Math.hypot(...points.subarray(i,i+3)) < 100) ||
        !(Math.hypot(...points.subarray(i+3,i+6)) > .5) ||
        !Number.isFinite(points[i+6]+points[i+7])) throw Error("Mesh outside the local toll frame.");
  }
  return {points,faces};
}

export function groundPlane([x,y]) {
  const points = new Float32Array(32);
  [[-220,-220],[220,-220],[220,220],[-220,220]].forEach(([a,b],i)=>{
    points.set([a,b,a*x+b*y,-x,-y,1,0,0],i*8);
  });
  return {points,faces:new Uint32Array([0,1,2,0,2,3])};
}

const rad = Math.PI/180;
export const tangent = Math.tan(17*rad);
export function axes(yaw,tilt) {
  const x = Math.cos(yaw*rad), y = Math.sin(yaw*rad), z = Math.sin(tilt*rad), c = Math.cos(tilt*rad);
  return {right:[-y,x,0],up:[-x*z,-y*z,c],back:[x*c,y*c,z]};
}
export const presets = {
  whole:    {yaw:29, tilt:16, label:"Overview"},
  approach: {yaw:0,  tilt:0,  label:"Approach"},
  reverse:  {yaw:180,tilt:0,  label:"Reverse"},
  side:     {yaw:90, tilt:3,  label:"Side",ortho:true},
  plan:     {yaw:0,  tilt:90, label:"Roof plan",ortho:true},
  counter:  {yaw:34, tilt:4,  label:"Counter"},
  cabin:    {yaw:58, tilt:11, label:"Cabin detail"}
};

// Fit the actual faces, not just the roof. Island noses project past it at both
// ends and the signals stand proud of the cabin. Each point contributes the
// distance needed to satisfy the four side planes of the camera frustum.
export function preset(key,station,aspect,rows) {
  const {yaw,tilt,ortho} = presets[key];
  const detail=key==="cabin", counters=key==="counter", front=key==="approach"||key==="reverse";
  const anchor=detail||counters ? station.cabin : [0,0,station.rise*.5];
  const halfY=tangent*(counters ? .66 : .79), halfX=tangent*aspect*(counters ? .74 : .86);
  function fit(elevation){
    const {right,up,back}=axes(yaw,elevation);
    let r=-Infinity,l=-Infinity,t=-Infinity,b=-Infinity,paired=false;
    for(const {group,points} of rows){
      if((detail||counters)&&group!=="booth")continue;
      for(let i=0;i<points.length;i+=8){
        const x=points[i]-anchor[0], y=points[i+1]-anchor[1], z=points[i+2]-anchor[2];
        if(Math.abs(y)>station.cabinSize[1]){
          if(detail)continue;
          if(counters)paired=true;
        }
        const u=(right[0]*x+right[1]*y)/halfX;
        const v=(up[0]*x+up[1]*y+up[2]*z)/halfY;
        const d=ortho ? 0 : back[0]*x+back[1]*y+back[2]*z;
        r=Math.max(r,d+u);l=Math.max(l,d-u);
        t=Math.max(t,d+v);b=Math.max(b,d-v);
      }
    }
    const distance=front ? Math.max(r,l,t,b) : Math.max((r+l)/2,(t+b)/2,paired ? 12.55 : 0);
    if(!Number.isFinite(distance))throw Error("Missing geometry for this camera.");
    const target=front ? anchor : anchor.map((a,i)=>a+right[i]*(r-l)*halfX/2+up[i]*(t-b)*halfY/2);
    // Include the destination panel hanging above the two southern cabins.
    if(paired)target[2]+=.25;
    return {yaw,tilt:elevation,ortho:!!ortho,target,distance};
  }
  let camera=fit(tilt);
  // Approach cameras are at standing eye height relative to the sloping apron.
  if (front) {
    const grade=station.ground[0]*(key==="approach" ? 1 : -1);
    const eye=d=>(Math.atan(grade)+Math.asin((1.65-anchor[2])/d/Math.hypot(1,grade)))/rad;
    camera=fit(eye(camera.distance));
    camera.tilt=eye(camera.distance);
  }
  return camera;
}

// Column-major matrix. With yaw zero the viewer faces back along the road,
// station left appears to screen right, and positive Z appears up.
export function projection({yaw,tilt,ortho,target,distance},aspect,halfHeight,near=.045,far=410) {
  const {right,up,back} = axes(yaw,tilt);
  const h = halfHeight ?? tangent*(ortho ? distance : 1);
  const rows = [right,up].map((axis,i)=>[...axis,-dot(target,axis)].map(v=>v/h/(i ? 1 : aspect)));
  const depth = [...back.map(v=>-v),distance+dot(target,back)];
  const scale = (ortho ? 2 : far+near)/(far-near);
  rows.push(depth.map((v,i)=>v*scale-(i===3 ? (ortho ? far+near : 2*far*near)/(far-near) : 0)));
  rows.push(ortho ? [0,0,0,1] : depth);
  return Float32Array.from({length:16},(_,i)=>rows[i%4][Math.floor(i/4)]);
}
