// Ground-only contact shade for the registered Detailed facades. ENU metres
// from routes/skyline.toll-neighbours.json and integrations/toll_facades.py.
// Rectangles are local [west,south,east,north] in the building's x,y frame.
// Landing rows append exposed edge height at each end relative to level.
// Walls share an effective height, since only near contact is modelled.
export const footingProfiles=[
  {id:"N2",origin:[76.773325,-393.166473,49.532678],axis:[.548936442,-.835864057],
    walls:[[-3.635,-4.735,3.635,4.735]],
    slabs:[[-5.085,.34,-3.615,3.19,-.018,-.018],[-.59,-5.334,.83,-4.724,.0485,.0485]]},
  {id:"N1",origin:[89.952633,-409.718681,50.192678],axis:[.548936442,-.835864057],
    walls:[[-15.86,-2.51,-8.59,4.735],[-9.71,-4.71,5.66,1.76],[-5.56,1.76,5.66,4.91]],
    slabs:[[-15.2,-3.90,-9.87,-2.49,-.003,-.003],[-9.35,-5.93,-6.33,-4.69,.194,.194],
      [-6.33,-6.74,-2.55,-4.69,-.067,-.059],[-2.55,-6.74,1.18,-4.69,-.059,-.001],
      [1.18,-6.74,5.08,-4.69,-.001,.086]],
    // Guide 715. Protect the obscured bank and all nearby equipment holds.
    guard:{origin:[72.844977,-405.458458],axis:[.62440847,-.78109799],
      boxes:[[12,4.13,20.65,16.85],[20,7.6,27.6,13.5],[3,4,7.1,6.1],[9,2,14.5,5.9]]}},
  // S1 is excluded because its bay overlaps a protected vehicle footprint.
  {id:"S2",origin:[3015.238125,-8090.911881,.852678],axis:[.573873758,-.818943776],
    walls:[[-7.46,-3.31,7.46,3.31]],slabs:[[-7.32,-5.33,1.24,-3.29,-.132,-.132]]},
  {id:"S3",origin:[3026.131212,-8109.605815,1.762678],axis:[.544943444,-.838472803],
    walls:[[-4.56,-2.085,4.56,2.085]],
    slabs:[[-4.35,-3.535,.3,-2.065,-.115,-.115],[.3,-3.535,2.76,-2.065,-.115,-.023]]}
];

const scalar=x=>Number.isInteger(x)?x+".":String(+x.toFixed(9));
const vec=a=>"vec"+a.length+"("+a.map(scalar).join(",")+")";
function clearance(rects,q){
  return rects.map(r=>"footingDistance("+q+","+vec(r.slice(0,4))+")")
    .reduce((a,b)=>"min("+a+","+b+")");
}
function building({origin,axis,walls,slabs,guard}){
  const all=[...walls,...slabs];
  // A square coarse reject in EN that encloses every rotated corner.
  const radius=Math.ceil(1.1+Math.max(...all.map(([x,y,u,v])=>
    Math.hypot(Math.max(-x,u),Math.max(-y,v)))));
  const terms=slabs.map(([x,y,u,v,a,b])=>{
    const height=a===b?scalar(a):
      "mix("+scalar(a)+","+scalar(b)+",clamp((p.x-("+scalar(x)+"))/"+scalar(u-x)+",0.,1.))";
    return "    occ=max(occ,footingLoss(footingDistance(p,"+vec([x,y,u,v])+"),"+height+"-d.z));";
  });
  if(guard){
    terms.push("    vec2 g=footingLocal(pos.xy-"+vec(guard.origin)+","+vec(guard.axis)+");",
      "    occ*=smoothstep(.115,.31,"+clearance(guard.boxes,"g")+");");
  }
  return `
  d=pos-${vec(origin)};
  if(max(abs(d.x),abs(d.y))<${scalar(radius)}&&abs(d.z)<1.5){
    vec2 p=footingLocal(d.xy,${vec(axis)});
    float occ=footingLoss(${clearance(walls,"p")},.37);
${terms.join("\n")}
    loss=max(loss,occ*(1.-smoothstep(1.,1.49,abs(d.z))));
  }`;
}

export const footingShader=`
vec2 footingLocal(vec2 d,vec2 axis){
  return vec2(dot(d,axis),dot(d,vec2(-axis.y,axis.x)));
}
float footingDistance(vec2 p,vec4 rect){
  return length(max(max(rect.xy-p,p-rect.zw),vec2(0.)));
}
// Projected sky fraction beside an infinite ledge in half-hemisphere units.
// Use nearest rectangle distance at corners. Limit the reach of this
// ambient approximation so existing directional shadows stay independent.
float footingLoss(float r,float h){
  // At a grazing edge a multisampled fragment can extrapolate its receiver
  // above the landing. Lose the ledge term before applying the height floor.
  float exposed=smoothstep(-.035,0.,h);
  h=clamp(h,.018,.37);
  return exposed*(1.-r*inversesqrt(r*r+h*h))*(1.-smoothstep(.55,1.05,r));
}
vec3 tollFooting(vec3 rgb,vec3 pos,float shade,float dist){
  if((slot!=1&&slot!=12)||dist>=55.)return rgb;
  float loss=0.;
  vec3 d;
${footingProfiles.map(building).join("\n")}
  if(loss<=0.)return rgb;
  float amount=mix(.265,.195,clamp(shade,0.,1.));
  return rgb*(1.-amount*loss*(1.-smoothstep(29.,55.,dist)));
}
`;
