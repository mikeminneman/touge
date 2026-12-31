// V9 dirt only. Call in the candidate ground shader after the mixed-earth
// detail, with a draw-uniform toggle and flat slot. Keep the pixel-specific
// checks inside so all lanes compute gradients before a split or a hold.
export const soilfaceShader=`
vec3 soilFace(vec3 rgb,vec3 xyz,vec3 n,vec3 sun,float d){
  vec3 dx=dFdx(xyz),dy=dFdy(xyz);
  vec2 p=xyz.xy+xyz.z*vec2(.12,.11);
  vec2 st=p*.51;
  vec2 du=dFdx(st),dv=dFdy(st);
  if(slot!=13||!fields||gl_FragCoord.x<divider||d>=40.||abs(n.z)>=.88)return rgb;
  if(any(notEqual(shares,vec4(0.))))return rgb;
  float hold=bankClear(xyz.xy);
  if(hold<=0.||address(ivec2(floor(xyz.xy/128.))).x<0)return rgb;

  // The plane normal of p is (-.12,-.11,1). Its dot product with a
  // unit face normal is the signed texture area per square metre before
  // the common .51 rate. Keep the old mapping if the side views lose area.
  const vec3 top=vec3(-.12,-.11,1.);
  vec2 w=n.xy*n.xy;
  w*=w;
  w/=max(.000001,w.x+w.y);
  float room=dot(w,abs(n.xy))-abs(dot(top,n));
  if(room<=0.)return rgb;
  vec3 f=cross(dx,dy);
  float area=length(f);
  if(area<.00000001)return rgb;
  f/=area;
  float gain=dot(w,abs(f.xy))-abs(dot(top,f));
  if(gain<=0.)return rgb;
  float amount=hold*(1.-smoothstep(18.,40.,d))*(1.-smoothstep(.47,.88,abs(n.z)))
              *smoothstep(0.,.22,room)*smoothstep(0.,.08,gain);

  // Replace only the current soil contribution. The projected grass,
  // straw, regional modulation and illumination remain the caller's.
  vec3 original=textureGrad(soil,st,du,dv).rgb;
  vec3 side=textureGrad(soil,xyz.yz*.51,dx.yz*.51,dy.yz*.51).rgb*w.x
           +textureGrad(soil,xyz.xz*.51,dx.xz*.51,dy.xz*.51).rgb*w.y;
  float region=noise(p*.26)*.55+noise(p*.12)*.45;
  float speck=noise(p*2.5);
  float scale=.86*(.79+.35*region+.13*speck);
  return rgb+(side-original)*vec3(1.04,.91,.89)*(scale*amount);
}
`;

// Alternate precision study. The existing camera has a zero-origin viewport,
// square pixels, focal = (1 / tx, 1 / ty) and clip.w = forward distance.
// Reconstruct the local ray slope from the reciprocal distance gradient.
// This avoids subtracting nearly equal northings across a two-pixel quad.
export const soilfaceSoftShader=`
uniform vec3 right,up;
uniform vec2 focal;
`+soilfaceShader
  .replace("vec3 soilFace(","vec3 soilFaceSoft(")
  .replace("vec3 dx=dFdx(xyz),dy=dFdy(xyz);",
    "vec2 slopeW=vec2(dFdx(gl_FragCoord.w),dFdy(gl_FragCoord.w));")
  .replace("vec3 f=cross(dx,dy);",`
  float invZ=gl_FragCoord.w;
  vec3 relative=xyz-eye;
  vec2 uvRay=vec2(dot(relative,right),dot(relative,up))*invZ;
  vec2 pixelXY=gl_FragCoord.xy;
  float spacing=dot(uvRay+1./focal,pixelXY)/dot(pixelXY,pixelXY);
  if(spacing<=0.)return rgb;
  vec3 dx=(right*spacing-relative*slopeW.x)/invZ;
  vec3 dy=(up*spacing-relative*slopeW.y)/invZ;
  vec3 f=cross(dx,dy);`)
  .replace("smoothstep(0.,.08,gain)","smoothstep(.002,.14,gain)");

// Keep the precision study's continuous blend. Check the physical incline
// independently to veto near-flat slivers at cut edges. The second test
// admits small numerical differences between the two slope estimates.
// Insert one precision variant in the ground shader at a time.
export const soilfaceHeldShader=soilfaceSoftShader
  .replace("vec3 soilFaceSoft(","vec3 soilFaceHeld(")
  .replace("vec2 slopeW=", "vec3 physical=cross(dFdx(xyz),dFdy(xyz));\n  vec2 slopeW=")
  .replace("if(room<=0.)return rgb;",`if(room<=0.)return rgb;
  float footprint=length(physical);
  if(footprint<.00000001)return rgb;
  physical/=footprint;
  float checkGain=dot(w,abs(physical.xy))-abs(dot(top,physical));
  if(abs(physical.z)>=.86||checkGain<=-.20)return rgb;
  hold*=(1.-smoothstep(.76,.86,abs(physical.z)))*smoothstep(-.20,-.10,checkGain);`);
