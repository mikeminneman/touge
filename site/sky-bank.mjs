// Site-specific buffers are local east/north metres. Only the added colour
// fades across the outer 3 m. Never infer a root or rock face from this mask.
export const reserves=[
  [-221,-245,-127,-145],[23,-471,137,-353],[1880,-6798,1912,-6776],
  [2944,-8147,3036,-8049],[3588,-8365,3612,-8330],[3656,-8409,3685,-8393]
];
export const bankShader=`
uniform bool bankStudy;
float outsideReserve(vec2 p,vec4 b){
  return smoothstep(0.,3.,length(max(max(b.xy-p,p-b.zw),vec2(0.))));
}
float bankClear(vec2 p){
  float free=1.;
${reserves.map(b=>"  free=min(free,outsideReserve(p,vec4("+b.map(n=>n+".").join(",")+")));").join("\n")}
  return free;
}
vec3 bankTint(vec3 tinted,vec3 pos,vec3 normal,float rockWeight,float cover,float dist,mat2 pixelStep){
  if(cover>=.34||rockWeight>=.62||abs(normal.z)>=.925)return tinted;
  vec3 s=readField(pos.xy);
  float bank=smoothstep(.075,.24,1.-abs(normal.z))*(1.-smoothstep(.34,.62,rockWeight))*smoothstep(.14,.60,s.r);
  float gain=max(0.,.34*bank-cover)*s.r*(2.-s.r)*(1.-smoothstep(260.,540.,dist))*bankClear(pos.xy);
  if(gain<.001)return tinted;
  // Tilt the texture coordinates with the bank so that vertical profiles
  // keep some local structure without following mesh triangle boundaries.
  vec2 st=pos.xy+pos.z*vec2(-.28,.47);
  float clusterTone=noise(st*.67);
  float fleck=noise(st*4.3+vec2(clusterTone));
  float detail=1.-smoothstep(.025,.11,max(length(pixelStep[0]),length(pixelStep[1])));
  float streak=noise(st*vec2(12.,21.)+fleck)*detail;
  float dry=smoothstep(.19,.85,.43*s.g+.39*clusterTone+.32*fleck);
  vec3 loam=mix(vec3(.137,.123,.085),vec3(.394,.317,.207),dry);
  float bark=.54+.43*clusterTone+.22*fleck+.32*streak;
  vec3 target=loam*bark*(1.-.36*s.b);
  return mix(tinted,target,gain);
}
`;
