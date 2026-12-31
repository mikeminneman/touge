// A travelling, illustrative shower. Local ENU metres. Use only for the
// selected cyclic scene. Keep wind, droplets, cloud drift and camera exposure
// on their own master phase. No previous frame is needed for a seek or a wipe.
import {cycleFrame} from "./sky-cycle.mjs";
import {windFrame,windPeriod} from "./sky-wind.mjs";

// The timed stage projects to about -2,975 .. -184 m along the wind axis.
// One second of the preview is one illustrative weather minute.
const centre=-1580,metresPerMinute=6.5*60;
const smooth=x=>x*x*(3-2*x);

export function frontFrame(phase,wind,eye){
  if(eye?.length!==3||![...eye].every(Number.isFinite))
    throw new TypeError("Expected local ENU camera coordinates");
  const [master,,dx,dy]=windFrame(phase,1);
  const offset=(eye[0]*dx+eye[1]*dy-centre)/metresPerMinute;
  const lag=Math.max(-4,Math.min(4,offset));
  // Keep every camera dry at the seam, with matching derivatives. At the
  // bound the rising window has peak derivative 1.5/8, so the local clock
  // always runs forward, even in the downslope arm of a hairpin.
  const blend=master<8?smooth(master/8):
    master>42?smooth((windPeriod-master)/(windPeriod-42)):1;
  const delay=lag*blend||0;
  return {...cycleFrame(master-delay,wind),phase:master,delay};
}
