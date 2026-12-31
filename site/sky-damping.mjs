// Optional preview camera only. Route positions, grade and bank remain authoritative.
import {conversion} from "./art-pass-model.mjs";
import {position} from "./stage-model.mjs";

const radius=3,steps=9,limit=Math.PI/180;
const weights=Array.from({length:steps-1},(_,i)=>.5+.5*Math.cos(Math.PI*(i+1)/steps));

// Match the unrotated horizontal tangent of camera() exactly. The station axis
// is timed metres, but the camera chord is -2 / +5 in guide metres.
function heading(path,m){
  const guide=conversion(path,m,4,0);
  const p=position(path,guide-2),q=position(path,guide+5);
  return Math.atan2(q[1]-p[1],q[0]-p[0]);
}
function difference(a,b){
  const d=a-b;
  return d>Math.PI?d-2*Math.PI:d< -Math.PI?d+2*Math.PI:d;
}

// Equal weights ahead and behind avoid lag, leave a constant turn rate alone
// and make a seek reproducible. The footprint contracts with a continuous
// slope at either end. Every tap stays in [0,length].
export function headingCorrection(path,m,length){
  if(!Number.isFinite(m)||!Number.isFinite(length)||length<=0||m<0||m>length)
    throw Error("Expected a station on the timed road");
  const edge=Math.min(m,length-m);
  if(!edge)return 0;
  const span=edge<2*radius?edge*(1-edge/(4*radius)):radius;
  const centre=heading(path,m);
  let offset=0;
  for(let i=1;i<steps;i++){
    const d=i*span/steps;
    offset+=weights[i-1]*(difference(heading(path,m-d),centre)+difference(heading(path,m+d),centre));
  }
  // The full symmetric window, including the centre, sums to steps.
  const delta=offset/steps;
  return Math.abs(delta)<1e-12?0:Math.max(-limit,Math.min(limit,delta));
}

// Use before computing the projection or frustum planes. All three camera
// axes rotate together about local up. Keep heading offsets set by the driver.
export function dampHeading(path,m,pose,length){
  const angle=headingCorrection(path,m,length);
  if(!angle)return pose;
  const c=Math.cos(angle),s=Math.sin(angle);
  const rotate=([x,y,z])=>[c*x-s*y,s*x+c*y,z];
  return {...pose,forward:rotate(pose.forward),right:rotate(pose.right),up:rotate(pose.up)};
}
