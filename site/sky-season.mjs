// Plant albedo only, in the existing display-space lighting pipeline.
// Root and model rows are stable between passes, wind phases and LODs.
// The model names describe visual roles. No species assignment is implied.
const locations=new WeakMap();
export function bindSeason(gl,program,enabled){
  if(!locations.has(program))locations.set(program,gl.getUniformLocation(program,"autumnStudy"));
  const loc=locations.get(program);
  if(loc!=null)gl.uniform1i(loc,enabled?1:0);
}

// Relative to each leaf's original luminance. No absolute fill in shadow.
const pigments={
  gold:[1.87,1.13,.48],
  copper:[1.69,.78,.36],
  russet:[1.39,.72,.42],
  red:[1.69,.43,.31],
  willow:[1.32,1.03,.54],
  straw:[1.55,1.24,.73],
  oat:[1.31,1.08,.56],
  olive:[1.07,1.07,.54],
  bracken:[1.41,.96,.49]
};
const ink=k=>"vec3("+pigments[k].map(x=>x.toFixed(2)).join(",")+")";

export const seasonVertex=`
uniform bool autumnStudy;
flat out highp vec4 seasonBand;
void seasonRoot(vec4 anchor,int index){
  seasonBand=vec4(0.);
  if(!autumnStudy||depthOnly||index<0||index>28||index==15||index==16||index==28)return;
  // Interleave exposed stretches and sheltered pockets. The long, middle
  // and short wavelengths are deliberately oblique to the streaming grid.
  vec2 p=anchor.xy;
  vec4 wave=sin(vec4(dot(p,vec2(.031,.021)),dot(p,vec2(-.049,.061)),
                     dot(p,vec2(.112,-.067)),dot(p,vec2(.164,.219))));
  float stand=dot(wave,vec4(.43,.28,.18,.11));
  float clusterTone=dot(wave,vec4(-.21,.32,.31,-.16));
  float pick=fract(3.73*anchor.w+.19);
  float height=smoothstep(3.,10.,type.x);
  // Local up relative to the V9 origin at 907.927 m.
  float high=smoothstep(-76.,118.,anchor.z);
  float age=.28+.26*high+.37*stand+.31*(anchor.w-.5);
  float warm=clamp(.46+.66*clusterTone+.37*(pick-.5),0.,1.);
  if(index>=11&&index<=23){
    // 2 is the unchanged tree class. A tagged copy in the draw bin can
    // carry the community in sixteenths without changing its class tests.
    int zone=int(max(0.,type.z-2.)*16.+.5);
    if(zone==1)return;
    bool maple=index<=14;
    float turn=smoothstep(.28,.67,age+.105*height+(maple?.18:0.));
    float red=smoothstep(maple?.46:.81,maple?.85:.98,warm);
    vec3 pigment=mix(${ink("gold")},${ink("copper")},smoothstep(.22,.73,warm));
    pigment=mix(pigment,${ink("russet")},.74*smoothstep(.63,.91,age));
    if(zone==2){
      turn*=.4;
      red=0.;
      pigment=mix(pigment,vec3(1.14,1.08,.55),.56);
    }else if(zone==3){
      // Later, more subdued colours in the shorter broadleaf crowns.
      float delay=.22+.78*smoothstep(.2,.77,pick+.19*wave.w-.10*wave.y);
      float lag=delay*(1.-.77*height);
      turn=mix(turn,1.,.20)*(1.-.58*lag);
      pigment=mix(pigment,vec3(1.40,.99,.55),.55*lag);
    }else if(zone==4){
      turn*=.84;
      red*=.36;
    }else if(zone==5){
      // Open scrub contains green pockets and smaller early-turning
      // individuals. Vary the response within as well as between stands.
      float spare=smoothstep(.32,.78,pick+.24*wave.y-.15*height);
      float scarlet=smoothstep(.55,.98,red)*(maple?1.:.36+.64*height);
      turn*=1.-.46*spare*(1.-.80*scarlet);
      red*=1.-.55*spare*(1.-.94*scarlet);
    }
    seasonBand=vec4(mix(pigment,${ink("red")},red),.98*turn);
  }else if(index==10||index==25){
    // Low woody patches include evergreen undergrowth. Keep the mix cooler.
    float turn=smoothstep(.27,.82,age+(index==25?.11:0.));
    seasonBand=vec4(mix(${ink("willow")},${ink("copper")},.79*warm),.80*turn);
  }else if(index==24){
    seasonBand=vec4(${ink("olive")},.06+.19*warm);
  }else if(index==27){
    seasonBand=vec4(mix(${ink("olive")},${ink("bracken")},warm),.62*smoothstep(.23,.77,age));
  }else{
    float shortGrass=index==0||index==2||index==8||index==26?1.:0.;
    float turn=smoothstep(.04,.74,age+.07*warm);
    seasonBand=vec4(mix(${ink("oat")},${ink("straw")},warm),
                    (.41+.55*turn)*(1.-.33*shortGrass));
  }
}
`;

export const seasonFragment=`
flat in highp vec4 seasonBand;
vec3 seasonColour(vec3 rgb,vec2 texel,vec3 source){
  // Negative V denotes solid branches. The last quarter of the natural
  // atlas contains bark. Include the flat branch flag at silhouette edges.
  if(seasonBand.a<=0.||hasBark!=0||texel.y<0.||(natural&&texel.y>=.75))return rgb;
  // Ratios survive premultiplied leaf sprays. Gate on the untouched source
  // before the normal map and gloss, excluding woody twigs and pale plumes.
  float green=max(.04,source.g);
  float pigment=smoothstep(.0,.113,(source.g-source.r)/green)
               *smoothstep(.058,.27,(source.g-source.b)/green)
               *(1.-smoothstep(.56,.78,source.r));
  float y=dot(rgb,vec3(.213,.715,.072));
  float rise=smoothstep(.11,.89,bladeProfile.w);
  float weight=seasonBand.a*pigment*(.77+.23*rise);
  return mix(rgb,min(y*seasonBand.rgb,vec3(.94,.90,.84)),weight);
}
`;

// CPU counterpart for repeatable model and palette checks.
const mix=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t);
const clamp=x=>Math.min(1,Math.max(0,x));
function smooth(a,b,x){
  const t=clamp((x-a)/(b-a));
  return t*t*(3-2*t);
}
export function seasonBand([x,y,z,seed],model,height,zone=0){
  if(!Number.isInteger(model)||model<0||model>28||[15,16,28].includes(model))return [0,0,0,0];
  const a=Math.sin(.031*x+.021*y),b=Math.sin(-.049*x+.061*y);
  const c=Math.sin(.112*x-.067*y),d=Math.sin(.164*x+.219*y);
  const stand=.43*a+.28*b+.18*c+.11*d,patch=-.21*a+.32*b+.31*c-.16*d;
  const pick=(3.73*seed+.19)%1;
  const high=smooth(-76,118,z),age=.28+.26*high+.37*stand+.31*(seed-.5);
  const warm=clamp(.46+.66*patch+.37*(pick-.5)),p=pigments;
  if(model>=11&&model<=23){
    if(zone===1)return [0,0,0,0];
    const maple=model<=14;
    const tall=smooth(3,10,height);
    let turn=smooth(.28,.67,age+.105*tall+(maple?.18:0));
    let red=smooth(maple?.46:.81,maple?.85:.98,warm);
    const body=mix(p.gold,p.copper,smooth(.22,.73,warm));
    let pigment=mix(body,p.russet,.74*smooth(.63,.91,age));
    if(zone===2){
      turn*=.4;
      red=0;
      pigment=mix(pigment,[1.14,1.08,.55],.56);
    }else if(zone===3){
      const delay=.22+.78*smooth(.2,.77,pick+.19*d-.10*b);
      const lag=delay*(1-.77*tall);
      turn=(turn+.20*(1-turn))*(1-.58*lag);
      pigment=mix(pigment,[1.40,.99,.55],.55*lag);
    }else if(zone===4){
      turn*=.84;
      red*=.36;
    }else if(zone===5){
      const spare=smooth(.32,.78,pick+.24*b-.15*tall);
      const scarlet=smooth(.55,.98,red)*(maple?1:.36+.64*tall);
      turn*=1-.46*spare*(1-.80*scarlet);
      red*=1-.55*spare*(1-.94*scarlet);
    }
    return [...mix(pigment,p.red,red),.98*turn];
  }
  if(model===10||model===25){
    const turn=smooth(.27,.82,age+(model===25?.11:0));
    return [...mix(p.willow,p.copper,.79*warm),.80*turn];
  }
  if(model===24)return [...p.olive,.06+.19*warm];
  if(model===27)return [...mix(p.olive,p.bracken,warm),.62*smooth(.23,.77,age)];
  const short=[0,2,8,26].includes(model);
  const turn=smooth(.04,.74,age+.07*warm);
  return [...mix(p.oat,p.straw,warm),(.41+.55*turn)*(short?.67:1)];
}
