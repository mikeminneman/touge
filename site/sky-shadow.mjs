// Opt-in solar study, ENU metres. The existing candidate depth attachment
// owns the complete local scene. The left-hand map remains untouched.
const span=120, depth=256, block=64;
const degrees=Math.PI/180;
const presets=new Map([["overhead",[150,68]],["low",[110,26]],
  // Skyline, 15 July 2025 at 16:30 JST. Grid north, geometric solar centre.
  ["july",[277.2058446741921,28.135192531766926]]]);
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];

// Clockwise azimuth from north, elevation above the horizon. Fixed axes
// avoid all map rotation or scaling under steering, pitch and zoom.
export function solarFrame(eye,mode,side=1536){
  if(!presets.has(mode))return null;
  if(eye.length!==3||!Array.from(eye).every(Number.isFinite)||
    !Number.isInteger(side)||side<1536||side%block!==0)
    throw new RangeError("Invalid solar frame");
  const [azimuth,elevation]=presets.get(mode);
  const a=azimuth*degrees,h=elevation*degrees;
  const x=Math.sin(a),y=Math.cos(a),z=Math.sin(h),p=Math.cos(h);
  const basis=[[-y,x,0],[-x*z,-y*z,p],[x*p,y*p,z]];
  const texel=span/side,step=texel*block;
  // Snap in LIGHT space. Snapping the camera's east/north coordinates
  // instead would still introduce fractional-texel motion at most bearings.
  const steps=[step,step,16];
  const grid=basis.map((v,i)=>Math.round(dot(v,eye)/steps[i]));
  const centre=grid.map((k,i)=>k*steps[i]);
  const anchor=[0,1,2].map(i=>basis.reduce((sum,v,j)=>sum+v[i]*centre[j],0));
  return {key:[mode,side,...grid].join("/"),basis:basis.flat(),anchor,texel,side,azimuth,elevation};
}

const uniforms=new WeakMap();
export function bindSolar(gl,program,frame){
  let record=uniforms.get(program);
  if(!record){
    const at=k=>gl.getUniformLocation(program,k);
    record={enabled:at("solarOn"),basis:at("solarBasis"),origin:at("solarOrigin"),offset:at("solarOffset"),last:undefined};
    uniforms.set(program,record);
  }
  const key=frame?.key??null;
  if(record.last===key)return;
  record.last=key;
  gl.uniform1i(record.enabled,+!!frame);
  if(!frame)return;
  gl.uniformMatrix3fv(record.basis,false,frame.basis);
  // Use a coarse exactly representable world origin and keep the residual
  // in light space. Rounding an absolute ENU anchor to float32 every cell
  // can shift its raster by 0.5 mm on the long southern approach.
  const origin=frame.anchor.map(v=>Math.round(v/128)*128);
  const rel=origin.map((v,i)=>v-frame.anchor[i]);
  const offset=origin.map((_,i)=>dot(rel,frame.basis.slice(i*3,i*3+3)));
  gl.uniform3fv(record.origin,origin);
  gl.uniform3fv(record.offset,offset);
}

const light=`
uniform bool solarOn;
uniform highp mat3 solarBasis;
uniform highp vec3 solarOrigin,solarOffset;
vec3 sunProject(vec3 p){
  return ((p-solarOrigin)*solarBasis+solarOffset)/vec3(${span/2}.,${span/2}.,${depth/2}.);
}
`;
const receive=`
bool solarTrial(){return solarOn&&gl_FragCoord.x>=divider;}
float sunTap(vec3 q,vec2 offset,vec2 slope,vec2 stepUV){
  return texture(trialShade,q+vec3(stepUV*offset,dot(slope,offset)));
}
// A bilinear comparison at each tap. Correct the tap's receiver depth
// along the local plane. A constant depth offset alone detaches low grass
// and becomes a striped pattern on a steep shoulder in low-angle light.
float sunVisible(vec3 p,vec3 normal,float d,bool card){
  if(!shadows||d>=57.)return 1.;
  vec3 q=.5+.5*sunProject(p);
  vec2 stepUV=1./vec2(textureSize(trialShade,0));
  float texelDepth=stepUV.x*(${span}./${depth}.);
  vec3 n=normal*solarBasis;
  vec2 slope=card?vec2(0.):-n.xy/max(.22,n.z);
  float bias=(card?1.23:.29+.99*(abs(slope.x)+abs(slope.y)));
  q.z+=texelDepth*bias;
  slope*=texelDepth;
  vec2 a=vec2(.704,.253),b=vec2(-a.y,a.x);
  float value=sunTap(q,a,slope,stepUV)+sunTap(q,-a,slope,stepUV)
             +sunTap(q,b,slope,stepUV)+sunTap(q,-b,slope,stepUV);
  return mix(value*.25,1.,smoothstep(42.,57.,d));
}
`;

const ground=`
 vec3 surfaceGain=vec3(1.);
 if(solarTrial()&&slot!=21){
   // The preview works in display RGB. Keep an ambient sky contribution
   // even when the complete disk is occluded. Preserve distant material
   // exposure while matching the direction of the terrain's light.
   float high=smoothstep(.4,.94,solarBasis[2].z);
   vec3 skyLight=mix(vec3(.558,.621,.702),vec3(.568,.633,.711),high);
   vec3 beam=mix(vec3(.986,.771,.497),vec3(.501,.452,.358),high);
   vec3 gain=skyLight+beam*(max(0.,direct)*shade);
   if(slot==38||slot==15)gain=mix(vec3(.997,1.,1.012),gain,.48);
   else if(slot>=16)gain=mix(vec3(1.),gain,.78);
   surfaceGain=gain;
   rgb*=gain;
 }else `;

// Ordered mask coverage follows the light's raster, anchored modulo 4.
// The snapped centre steps by 64 texels, preserving the same phase.
// Transparent pixels never cast. Solid bark always casts.
const alphaTest=`
   if(solarOn){
     float coverage=sward?smoothstep(.045,.265,leaf.a):
       natural?smoothstep(.08,.59,leaf.a):smoothstep(.10,.71,leaf.a);
     ivec2 ij=ivec2(gl_FragCoord.xy)&3;
     int a=((ij.x^ij.y)&1)*2+(ij.y&1);
     int b=((ij.x^ij.y)&2)+(ij.y>>1);
     if(coverage*alpha<(float(4*a+b)+.5)/16.)discard;
   }else `;

// Card normals come from the final world-space geometry, including the
// placement quaternion and any deformation. Two-sided leaf transmission
// uses a broad lobe so the individual fold planes remain inconspicuous.
const leafLighting=`
 if(solarTrial()&&!scatterLeaves){
   vec3 sun=solarBasis[2];
   float high=smoothstep(.4,.94,sun.z);
   float cosine=abs(dot(leafPlane,sun))*inversesqrt(max(dot(leafPlane,leafPlane),1.e-24));
   float wrap=mix(.54,1.15,cosine);
   vec3 ambient=mix(vec3(.519,.613,.689),vec3(.568,.654,.705),high);
   vec3 beam=mix(vec3(.642,.500,.310),vec3(.526,.453,.362),high);
   rgb*=colour*tone*solarFacing.y*(ambient+beam*(light*wrap));
 }else `;

// Remove the control proxy's baked SE-facing bias before evaluating the
// new directional light. X is direction-free for the transmission model.
// Y adds only the new sun lobe for the simpler two-sided card response.
// Per-vertex factors preserve each proxy's value gradient and root shading.
const lobes=`
   if(!natural||tile.y<.75){
     float slope=natural?.12:.17;
     float value=natural?.76+.14*point.z:.79+.26*point.z;
     float old=value+slope*facing;
     solarFacing=vec2(value,value+slope*dot(p,solarBasis[2].xy))/max(.05,old);
   }
`;
function once(source,marker,body){
  const i=source.indexOf(marker);
  if(i<0||i!==source.lastIndexOf(marker))
    throw new Error("Unexpected shadow shader hook "+marker);
  return source.slice(0,i)+body+source.slice(i+marker.length);
}
function insert(source,marker,body){return once(source,marker,body+marker);}

// Adapt the three preview programs in memory. Do not fork the existing
// geometry path, sampler allocation, or the control-side shadow receiver.
export function directional(vertex,fragment,kind,ownLeaf=true){
  if(kind==="sky"){
    const target="float day=max(.0,dot(d,normalize(vec3(.29,-.51,.805))));";
    const start="sky+=pow(day,5.)*vec3(.15,.12,.08);";
    fragment=insert(fragment,"void main(){",light+"uniform float divider;\n");
    fragment=once(fragment,target,target+`
  bool trial=solarOn&&gl_FragCoord.x>=divider;
  if(trial)day=max(0.,dot(d,solarBasis[2]));`);
    fragment=insert(fragment,start,`if(trial){
    float high=smoothstep(.4,.94,solarBasis[2].z);
    sky+=pow(day,5.)*mix(vec3(.193,.137,.065),vec3(.15,.12,.08),high);
  }else `);
    return [vertex,fragment];
  }
  if(kind!=="ground"&&kind!=="plant")throw new TypeError("Unknown sky shader "+kind);
  vertex=insert(vertex,"vec4 project(vec3 p){",light);
  vertex=insert(vertex,"vec3 rel=p-lightOrigin;","if(solarOn)return vec4(sunProject(p),1.);\n    ");
  fragment=insert(fragment,"void main(){",light+receive);
  if(kind==="ground"){
    fragment=once(fragment,"float direct=dot(norm,lightAxis);",
      "float direct=dot(norm,solarTrial()?solarBasis[2]:lightAxis);");
    fragment=insert(fragment,"visibility(xyz+norm*.058,xyz-eye)",
      "solarTrial()?sunVisible(xyz,norm,dist,false):");
    fragment=insert(fragment,"rgb*=brightness*mix(vec3(.58,.67,.78),vec3(1.),shade);",ground);
    // Reconstructed paint and asphalt must use the same incident light
    // as the adjacent road when the wet material mixes them again.
    if(fragment.includes("inkAmount"))fragment=insert(fragment,
      "inkGrey=weatherLight(", "if(solarTrial())illumination=surfaceGain;\n     ");
  }else{
    fragment=insert(fragment,"if(leaf.a<(sward?.1:natural?.29:.46))discard;",alphaTest);
    fragment=insert(fragment,"visibility(xyz+lightAxis*.095,v)",
      "solarTrial()?sunVisible(xyz,vec3(0.),length(v),true):");
    vertex=insert(vertex,"out float tone;","out vec2 solarFacing;\n");
    vertex=insert(vertex,"uv=tile;","solarFacing=vec2(1.);\n ");
    vertex=insert(vertex,"tone=weight*(.79+.26*point.z+.17*facing)",lobes);
    fragment=insert(fragment,"in float tone;","in vec2 solarFacing;\n");
    if(fragment.includes("transmitted(")){
      fragment=insert(fragment,"rgb=transmitted(","rgb*=solarFacing.x;\n   ");
    }
    if(ownLeaf){
      if(!/uniform\s+bool\s+scatterLeaves\s*;/.test(fragment))
        fragment=insert(fragment,"void main(){","uniform bool scatterLeaves;\n");
      fragment=insert(fragment,"vec3 v=xyz-eye;",
        "vec3 leafPlane=cross(dFdx(xyz),dFdy(xyz));\n ");
      fragment=insert(fragment,"rgb*=colour*tone*mix(shade,vec3(1.),light);",leafLighting);
    }
  }
  return [vertex,fragment];
}
