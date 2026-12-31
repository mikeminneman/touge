// The generated Trim registration is reproducible independently. Keep all
// its holds, plus the single tree that popped at the 65 m handoff at Nagao.
import {canopyTrimIndex} from "./sky-canopy-trim.mjs";

const nearPine="0762acabe86e64fd14685ffb0055e768deb817642c5d798a3ace953becdbe373.bin";

export function driveTrimIndex(index,file,row){
  if(file===nearPine&&row===14&&index>=60&&index<=62)return -1;
  return canopyTrimIndex(index,file,row);
}
