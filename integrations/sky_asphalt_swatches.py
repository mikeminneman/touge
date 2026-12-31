"""Optional offline WebGL2 proof using the CPU-only SwiftShader renderer.

Run at the repository root with Node and Playwright available. No network
requests, persistent profile, GPU device or dashboard service are required.
A software context is mandatory. No page or browser profile is reused.
"""

import base64
import json
import subprocess

import numpy as np

from integrations import sky_asphalt as road
from touge.acr import _require
from touge.project import sha

# Import the real fragment function. The synthetic stripe in local metres
# is a material swatch independent of any stage geometry.
PROGRAM = r"""
const fs=require("fs"),path=require("path");
const {chromium}=require(process.env.PLAYWRIGHT_NODE||"playwright");
async function main(){
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH||undefined,
   args:["--disable-gpu","--use-gl=angle","--use-angle=swiftshader","--disable-background-networking","--disable-extensions","--disable-component-update","--disable-sync","--disable-gpu-compositing"]});
 try{
  const page=await browser.newPage();
  await page.route("**/*",route=>route.abort());
  await page.context().setOffline(true);
  const renderer=await page.evaluate(()=>{
   const canvas=document.createElement("canvas");
   canvas.width=800;canvas.height=480;
   const gl=canvas.getContext("webgl2",{preserveDrawingBuffer:true,depth:false,stencil:false,antialias:false});
   if(!gl)throw Error("No CPU WebGL2");
   const debug=gl.getExtension("WEBGL_debug_renderer_info");
   const name=gl.getParameter(debug.UNMASKED_RENDERER_WEBGL);
   if(!/SwiftShader/i.test(name))throw Error("No verified CPU renderer");
   window.g=gl;return name;
  }); console.log(renderer);
  const {noise}=await import("./site/art-pass-shaders.mjs");
  const {asphaltShader}=await import("./site/sky-asphalt.mjs");
  const {airShader,pavementWeather}=await import("./site/sky-weather.mjs");
  const {groundVertex,groundFragment}=await import("./site/growth-shaders.mjs");
  const {directional}=await import("./site/sky-shadow.mjs");
  const [vertex,fragment]=directional(groundVertex,groundFragment,"ground");
  const output=await page.evaluate(({noise,asphaltShader,airShader,pavementWeather,vertex,fragment})=>{
    const gl=window.g;
    function program(vs,fs){
      const program=gl.createProgram();
      for(const [kind,source] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]){
        const shader=gl.createShader(kind);
        gl.shaderSource(shader,source);gl.compileShader(shader);
        if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader));
        gl.attachShader(program,shader);
      }
      gl.linkProgram(program);
      if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
      return program;
    }
    const linked=fragment.includes(asphaltShader);
    if(linked)program(vertex,fragment);
    const vs="#version 300 es\nvoid main(){vec2 v=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(2.*v-1.,0.,1.);}";
    const fs=[
      "#version 300 es","precision highp float;precision highp int;",
      "int slot;vec2 uv;uniform int testSlot,viewMode;uniform float pitch,angle;",
      "out vec4 pixel;",noise,airShader,pavementWeather,asphaltShader,
      "void main(){",
      "vec2 pt=gl_FragCoord.xy;slot=testSlot;uv=vec2(.22,0.);",
      "vec2 p=vec2(127.,-512.)+pt*pitch;",
      "if(viewMode>0){",
      "  float x=pt.x-380.-.21*(pt.y-240.);",
      "  slot=(abs(x)*pitch<.075?6:(x*pitch>.27?11:2));",
      "  uv.x=clamp((x*pitch-.27)*.5,0.,.23);",
      "}",
      "vec3 pos=vec3(p,0.),norm=vec3(0.,0.,1.);mat2 px=mat2(pitch,0.,0.,pitch);",
      "vec3 inputRGB=slot==6?vec3(.946,.934,.849):vec3(.266,.267,.27);",
      "vec3 rgb=asphaltDetail(inputRGB,pos,norm,slot,5.,px);",
      "if(viewMode==1){",
      " float wear=.70*noise(p*2.51)+.3*noise(p*17.);float chip=noise(p*68.);",
      " float grain=.041*(wear-.49)+.072*(chip-.47)+.025*(noise(p*.39)-.5);",
      " rgb=slot==6?inputRGB:(vec3(.309,.322,.323)+grain)*(slot==11?.93:1.);",
      "}",
      "if(weatherMode>0){",
      " vec3 ray=5.*vec3(sqrt(max(0.,1.-angle*angle)),0.,-angle);",
      " rgb=rainSurface(rgb,pos,norm,ray,1.,px);",
      "}",
      "pixel=vec4(rgb,1.);}"
    ].join("\n");
    const p=program(vs,fs);
    gl.useProgram(p);gl.disable(gl.DITHER);
    const un=k=>gl.getUniformLocation(p,k);
    function draw(face,mode,h,angle,view=0){
      const w=view?800:128, height=view?480:96;
      gl.viewport(0,0,w,height);
      gl.uniform1i(un("testSlot"),face);
      gl.uniform1i(un("weatherMode"),mode);
      gl.uniform1i(un("viewMode"),view);
      gl.uniform1f(un("pitch"),h);
      gl.uniform1f(un("angle"),angle);
      gl.drawArrays(gl.TRIANGLES,0,3);
      if(gl.getError())throw Error("draw");
      if(view)return gl.canvas.toDataURL().split(",")[1];
      const data=new Uint8Array(w*height*4);
      gl.readPixels(0,0,w,height,gl.RGBA,gl.UNSIGNED_BYTE,data);
      if(gl.getError())throw Error("readback");
      return btoa(String.fromCharCode(...data));
    }
    const tests=[];
    for(const face of [2,6,11]){
      for(const h of [1/1024,1/256,1/32,1/4]){
        tests.push([face,0,h,1.,draw(face,0,h,1.)]);
      }
      for(const mode of [1,3])for(const angle of [.05,.4,1.]){
        tests.push([face,mode,1/128,angle,draw(face,mode,1/128,angle)]);
      }
    }
    for(const face of [1,3,7,8,9,10,12,21,38])
      tests.push([face,0,1/256,1.,draw(face,0,1/256,1.)]);
    const swatches={old:draw(2,0,.0018,1.,1),dry:draw(2,0,.0018,1.,2),
      clearing:draw(2,1,.0018,.44,2),rain:draw(2,3,.0018,.44,2)};
    return {linked,tests,swatches};
  },{noise,asphaltShader,airShader,pavementWeather,vertex,fragment});
  output.renderer=renderer;
  const root=path.join(".work","skyline","lab","asphalt");
  for(const [name,image] of Object.entries(output.swatches))
    fs.writeFileSync(path.join(root,name+".png"),Buffer.from(image,"base64"));
  delete output.swatches;
  fs.writeFileSync(path.join(root,"readback.json"),JSON.stringify(output));
 }finally{await browser.close();}
}
main().catch(e=>{console.error(e.stack);process.exitCode=1;});
"""


def expected():
    result = set()
    for face in (2, 6, 11):
        for pitch in (1 / 1024, 1 / 256, 1 / 32, 1 / 4):
            result.add((face, 0, pitch, 1.0))
        for mode in (1, 3):
            for facing in (0.05, 0.4, 1.0):
                result.add((face, mode, 1 / 128, facing))
    result.update((i, 0, 1 / 256, 1.0) for i in (1, 3, 7, 8, 9, 10, 12, 21, 38))
    return result


def compare(samples):
    cases = expected()
    _require(
        "SwiftShader" in samples["renderer"]
        and len(samples["tests"]) == len(cases)
        and {tuple(row[:4]) for row in samples["tests"]} == cases,
        "Missing software test or scene case",
    )
    delta = []
    for slot, mode, width, angle, data in samples["tests"]:
        raw = base64.b64decode(data, validate=True)
        rgba = np.frombuffer(raw, np.uint8).reshape(96, 128, 4)
        _require(np.all(rgba[:, :, 3] == 255), "Opacity changed")
        xy = np.stack(
            np.meshgrid(np.arange(128) + 0.5, np.arange(96) + 0.5), axis=-1
        ) * width + [127.0, -512.0]
        cpu = road.detail(xy, slot, width, 5.0, u=0.22)
        cpu = road.film(cpu, xy, slot, width, 5.0, mode=mode, facing=angle)
        difference = np.abs(rgba[:, :, :3] - np.rint(cpu * 255.0))
        _require(np.max(difference) <= 1.0, "Unexpected colour divergence")
        delta.append(
            {
                "slot": slot,
                "mode": mode,
                "pitch_m": width,
                "incidence": angle,
                "differing_channels": int(np.count_nonzero(difference)),
                "maximum_error": int(difference.max()),
            }
        )
    return {
        "renderer": samples["renderer"],
        "ground_linked": samples["linked"],
        "samples": len(delta) * 128 * 96,
        "maximum_error": max(x["maximum_error"] for x in delta),
        "different": sum(x["differing_channels"] for x in delta),
        "cases": delta,
    }


def main():
    road.HOME.mkdir(parents=True, exist_ok=True)
    shader = sha(road.SHADER)
    subprocess.run(["node", "-"], input=PROGRAM.encode(), check=True, timeout=90)
    _require(sha(road.SHADER) == shader, "Shader changed during readback")
    proof = compare(json.loads((road.HOME / "readback.json").read_bytes()))
    proof.update(
        {
            "shader": shader,
            "swatches": {
                name: sha(road.HOME / (name + ".png"))
                for name in ("old", "dry", "clearing", "rain")
            },
        }
    )
    target = road.HOME / "software.json"
    target.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf8")
    print(
        proof["samples"],
        "fragments, maximum channel error",
        proof["maximum_error"],
        "full runner linked",
        proof["ground_linked"],
        sha(target),
    )


if __name__ == "__main__":
    main()
