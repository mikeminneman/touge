// The summer atlas occupies unit zero only during the sky pass. The terrain
// rebinds its own material on the first draw, even if all other studies are off.
import {julyCloud} from "./sky-july.mjs";
import {castFrame} from "./sky-cast.mjs";
import {cloudField,cloudLightFrame,cloudSkyGLSL,cloudDomeFrame,cloudDomeGLSL} from "./sky-cloudlight.mjs";
import {radianceShader} from "./sky-radiance.mjs";
import {cloudShader} from "./sky-cloud.mjs";
import {veiledAirShader as airShader,veiledSkyWeather as skyWeather} from "./sky-veil.mjs";
import {root,check,packet} from "./growth-model.mjs";

const bake="2d7be60c07ea30d0fcebc2f67b9f0696c1b60b6bab81f80affb7adda0f032ca3";
const file="6cf29b7f4f4d3b7078230facb56919fd7b276ed1d041271adec32183d4889d09.bin";
export function checkCloud(doc,meta){
  check(meta.id==="bceeb93f22d4a11d"&&doc?.bake===bake&&doc.mask?.file===file&&
    doc.mask.bytes===960874&&doc.mask.size===4194304&&doc.mask.compressed===true,
    "Mismatched summer cloud map. Rebuild this study.");
}
export function cloudy(source){
  check(source.split("void main(){").length===2&&source.split("result=vec4(sky,1.);").length===2,
    "Unexpected sky fragment");
  return source.replace("void main(){",`
uniform bool clouds;
uniform sampler2D cloudMap;
uniform int skyMode;
${cloudShader}
${cloudSkyGLSL}
${cloudDomeGLSL}
${airShader}
${skyWeather}
${radianceShader}
void main(){`).replace("result=vec4(sky,1.);",`
  if(atmosphereStudy&&gl_FragCoord.x>=divider)sky=skyRadiance(sky,d,solarOn?solarBasis[2]:normalize(vec3(.29,-.51,.805)));
  if(clouds&&gl_FragCoord.x>=divider)sky=skyCloud(sky,cloudDomeRay(d),skyMode);
  if(weatherMode>0&&gl_FragCoord.x>=divider)sky=weatherSky(sky,d);
  result=vec4(sky,1.);`);
}
export function atmosphere(gl,meta,program){
  const enabled=gl.getUniformLocation(program,"clouds"),mode=gl.getUniformLocation(program,"skyMode");
  const t=gl.TEXTURE_2D;
  let handle,field,july,loading,loadingJuly;
  function bind(tex){gl.activeTexture(gl.TEXTURE0);gl.bindTexture(t,tex)}
  function upload(pixels,two){
    const tex=gl.createTexture();
    check(tex,"Cloud texture unavailable");
    bind(tex);
    gl.texImage2D(t,0,two?gl.RG8:gl.RGBA8,2048,512,0,two?gl.RG:gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.REPEAT);
    gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
    gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    return tex;
  }
  async function summer(){
    const response=await fetch(root+"lab-cloud.json",{cache:"no-store"});
    check(response.ok,"Missing summer sky. Rebuild this study.");
    const doc=await response.json();
    checkCloud(doc,meta);
    const bytes=new Uint8Array(await packet(doc.mask));
    field=cloudField(bytes);
    handle=upload(bytes,false);
    return doc.mask.bytes;
  }
  async function late(){
    const {data,bytes}=await julyCloud(file,field.copyAlpha());
    july=upload(data,true);
    return bytes;
  }
  async function load(sun){
    let bytes=0;
    if(!handle){
      if(loading)await loading;
      else try{bytes=await (loading=summer());}finally{loading=null;}
    }
    if(sun==="july"&&!july){
      if(loadingJuly)await loadingJuly;
      else try{bytes+=await (loadingJuly=late());}finally{loadingJuly=null;}
    }
    return bytes;
  }
  function apply(state,fallback){
    const tex=state.sun==="july"?july:handle;
    if(state.clouds){check(tex,"Missing cloud texture");bind(tex)}
    else{gl.activeTexture(gl.TEXTURE0);gl.bindTexture(t,fallback)}
    gl.uniform1i(enabled,+!!state.clouds);
    gl.uniform1i(mode,state.sun==="july"?3:state.sun==="low"?2:state.sun==="overhead"?1:0);
  }
  const frame=(eye,axis,state,cycle)=>castFrame(field,axis,state,
    (state.cloudDome?cloudDomeFrame:cloudLightFrame)(field,eye,axis,state,cycle));
  return {load,apply,frame,
    get resident(){return (handle?4194304+field.bytes:0)+(july?2097152:0);},
    dispose(){if(handle)gl.deleteTexture(handle);if(july)gl.deleteTexture(july);handle=field=july=null;}
  };
}
