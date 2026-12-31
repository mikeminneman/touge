// Decorate the two candidate fragments independently. The archived material,
// reflected ray, hit test and geometry stay under their original owners.
const flag="uniform bool wetGrain;";

function insert(source,anchor,addition){
  if(typeof source!=="string"||source.split(anchor).length!==2)
    throw Error("Unexpected wet grain anchor: "+anchor);
  return source.replace(anchor,()=>anchor+addition);
}

function declare(source,anchor){
  if(typeof source!=="string"||source.includes(flag))
    throw Error("Expected an unmodified wet surface");
  return insert(source,anchor,"\n"+flag);
}

// Share the existing noise and derivatives. A fresh grit term at distance
// would be undersampled during a drive. Let the broad film carry it there.
export function wetGrainPavement(source){
  if(typeof source!=="string"||!source.includes("bool asphalt=slot==2||slot==11;")||
      !source.includes("if(weatherMode==0||damp<=0.)return rgb;"))
    throw Error("Unexpected pavement gating");
  const header="vec3 rainSurface(";
  if(source.split(header).length!==2||source.includes(flag))
    throw Error("Expected one unmodified wet surface");
  const declared=source.replace(header,flag+"\n"+header);
  return insert(declared,"if(runoffStudy)reflection*=1.+.27*pocket;",`
  if(wetGrain&&asphalt){
    float detail=1.-smoothstep(.009,.036,footprint);
    float roughLane=(1.-pocket)*(1.-smoothstep(22.,57.,d));
    // Keep the dark binder and restore only the local variation.
    diffuse+=rgb*(.175*aggregate*detail*damp*roughLane);
    // Damp the sky wash only once a sizeable glancing highlight forms.
    reflection*=1.-.12*roughLane*smoothstep(.045,.23,reflection);
  }`);
}

// Roughen only the broad non-pool response, with no additional colour taps.
// Full pools, negative ray hits, screen edges and the tail retain their rules.
export function wetGrainMirror(source){
  let shader=declare(source,"uniform float strength;");
  shader=insert(shader,"if(runoffStudy)rough*=1.-.69*pocket;",`
  float softLane=0.;
  if(wetGrain){
    softLane=wet*(1.-pocket)*smoothstep(.20,.76,strength)*(1.-smoothstep(22.,57.,dist));
    rough*=1.+.18*softLane;
  }`);
  return insert(shader,"vec3 reference=mix(base,vec3(.55,.60,.64),.25+.39*f);",`
  if(wetGrain){
    float contrast=abs(dot(c-reference,vec3(.21,.72,.07)));
    factor*=1.-softLane*(.08+.26*smoothstep(.064,.33,contrast));
  }`);
}
