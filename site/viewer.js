const $=id=>document.getElementById(id)
const canvas=$('view'), gl=canvas.getContext('webgl2',{antialias:true,alpha:false})
const mode=$('mode'), slider=$('station'), label=$('label')
const initial=new URLSearchParams(location.search).get("layer")||"elevation"
const get=async(name,binary=false)=>{
  const res=await fetch("generated/"+name)
  if(!res.ok)throw new Error("Run touge generate --site to refresh the local survey.")
  return binary ? res.arrayBuffer() : res.json()
}
const vertex=`#version 300 es
precision highp float;
layout(location=0) in vec3 pos;
layout(location=1) in vec4 rgb;
layout(location=2) in vec3 attr;
uniform vec3 target;
uniform vec2 scale;
uniform vec2 angle;
uniform float size;
uniform int layer;
out vec3 col;
void main(){
 vec3 p=pos-target;
 float dx=p.x*cos(angle.x)-p.y*sin(angle.x), dy=p.x*sin(angle.x)+p.y*cos(angle.x);
 gl_Position=vec4(dx*scale.x,(dy*sin(angle.y)+p.z*cos(angle.y))*scale.y,
                  (dy*cos(angle.y)-p.z*sin(angle.y))*.001,1.);
 gl_PointSize=size;
 float h=clamp((pos.z+68.)/75.,0.,1.);
 vec3 heat=mix(vec3(.18,.68,.88),vec3(.47,.96,.73),min(1.,h*2.));
 heat=mix(heat,vec3(1.,.63,.29),max(0.,h*2.-1.));
 bool ground=rgb.a>.006;
 if(layer==0)col=pow(rgb.rgb,vec3(.7));
 if(layer==1)col=heat*mix(.64,1.1,rgb.g);
 if(layer==2){col=heat; if(!ground)gl_Position.w=-1.;}
 if(layer==3)col=pow(rgb.rgb,vec3(.89))*.58;
 if(layer==4)col=mix(vec3(.79,.93,.83),attr.x>0.?vec3(1.,.3,.1):vec3(.1,.6,.96),min(1.,abs(attr.x)*10.));
 if(layer==5)col=vec3(.09,.27,.27);
 if(layer==6)col=attr.y>.45?vec3(1.,.38,.18):vec3(.2,.8,.63);
 if(layer==7)col=attr.z>.5?vec3(.28,.87,.71):vec3(.51,.56,.59);
 if(layer==8)col=vec3(.44,.9,.81);
 if(layer==9)col=vec3(1.,.96,.76);
 if(layer==10)col=vec3(1.,.32,.1);
 if(layer==11)col=vec3(1.,.97,.89);
}`
const fragment=`#version 300 es
precision highp float; in vec3 col; out vec4 color;
void main(){color=vec4(col,1.);}`
function program(){
 const p=gl.createProgram()
 for(const [kind,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
  let shader=gl.createShader(kind); gl.shaderSource(shader,source);gl.compileShader(shader)
  if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader))
  gl.attachShader(p,shader)
 }
 gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p))
 gl.useProgram(p)
 return Object.fromEntries(['angle','target','scale','layer','size'].map(k=>[k,gl.getUniformLocation(p,k)]))
}
function buffer(data,target=gl.ARRAY_BUFFER){
 let b=gl.createBuffer();gl.bindBuffer(target,b);gl.bufferData(target,data,gl.STATIC_DRAW);return b
}
async function start(){
 if(!gl)throw Error("WebGL 2 is unavailable. Use the overhead map and the survey plots.")
 const [meta,cloud,road,times]=await Promise.all([get("scene.json"),get("cloud.bin",true),get("surface.bin",true),get("timing.json")])
 const {rows,cols,profile,origin,ir}=meta,positions=new Float32Array(road),last=rows-1
 const u=program(),points=buffer(cloud),mesh=buffer(road),tri=[],lines=[],border=[],attrs=[]
 const column=(i,c)=>Array.from(positions.slice(3*(i*cols+c),3*(i*cols+c)+3))
 const center=i=>column(i,Math.floor(cols/2))
 const bounds=[0,1,2].map(axis=>{
   const sequence=profile.map((_,i)=>center(i)[axis])
   return [Math.min(...sequence),Math.max(...sequence)]
 })
 const midpoint=bounds.map(([lo,hi])=>(lo+hi)/2)
 for(let i=0;i<rows;i++){
   let d=profile[i][0]
   for(let j=0;j<cols;j++){
     let a=i*cols+j,b=a+cols
     attrs.push(profile[i][3],profile[i][5],+(d>=times[0].distance&&d<=times.at(-1).distance))
     if(i<last&&j<cols-1)tri.push(a,b,b+1,a,b+1,a+1)
     if(i<last)lines.push(a,b)
     if(j<cols-1)lines.push(a,a+1)
     if(i<last && (j===0||j===cols-1||j===Math.floor(cols/2)))border.push(a,b)
   }
 }
 const attributes=buffer(new Float32Array(attrs))
 const shape=x=>({b:buffer(new Uint32Array(x),gl.ELEMENT_ARRAY_BUFFER),n:x.length})
 const triangles=shape(tri),wire=shape(lines),edge=shape(border)
 const gates=times.map(t=>Math.round(last*t.distance/profile[last][0]))
 const gateLines=shape(gates.flatMap(i=>[i*cols,(i+1)*cols-1]))
 let zoom,yaw,pitch,idx,pan,whole,context,playing=false,drag,prevTime=0
 slider.max=last
 function full(){whole=true;pan=[0,0,0];pitch=1.28;yaw=.22;zoom=Math.max(bounds[1][1]-bounds[1][0]+100,(bounds[0][1]-bounds[0][0]+110)*canvas.clientHeight/canvas.clientWidth);draw()}
 function reset(){
   mode.value=initial; idx=Math.round(295*last/profile[last][0]);pan=[0,0,0];whole=false
   yaw=-.62; pitch=.87;zoom=initial==='wire'?21:125;context=true
   if(initial==='timing')full();else draw()
 }
 const color={rgb:0,elevation:1,ground:2,mesh:4,wire:5,review:6,timing:7}
 const desc={rgb:"Orthophoto colours on airborne returns",elevation:"Low · blue     Mid · mint     High · amber",
  ground:"Ground only · LAS class 2",mesh:"Blue · left low     Orange · left high",wire:"Preview grid · every other sample",
  review:"Orange · inspect section    Mint · stronger support",timing:"Mint · timed    Grey · approach and runoff"}
 const limit=(v,min,max)=>Math.max(min,Math.min(v,max))
 const attr=(i,n,stride=0,offset=0,type=gl.FLOAT)=>{gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,type,type===gl.UNSIGNED_BYTE,stride,offset)}
 function draw(){
   const ratio=Math.min(window.devicePixelRatio,2)
   let w=Math.max(Math.round(canvas.clientWidth*ratio),1),h=Math.max(Math.round(canvas.clientHeight*ratio),1)
   if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
   gl.viewport(0,0,w,h);gl.clearColor(.046,.106,.13,1);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL)
   gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
   let focus=whole?midpoint:center(idx)
   gl.uniform3fv(u.target,focus.map((v,i)=>v+pan[i]))
   gl.uniform2f(u.scale,2*h/w/zoom,2/zoom);gl.uniform2f(u.angle,yaw,pitch)
   const layer=color[mode.value],raw=layer<=2
   $('context').disabled=raw;$('context').setAttribute("aria-pressed",String(context||raw))
   if(context||raw){
     gl.bindBuffer(gl.ARRAY_BUFFER,points);attr(0,3,16);attr(1,4,16,12,gl.UNSIGNED_BYTE);gl.disableVertexAttribArray(2)
     gl.uniform1i(u.layer,raw?layer:3);gl.uniform1f(u.size,limit((raw?1.9:1.1)*ratio*(110/zoom)**.55,1,6*ratio))
     gl.drawArrays(gl.POINTS,0,cloud.byteLength/16)
   }
   gl.bindBuffer(gl.ARRAY_BUFFER,mesh);attr(0,3);gl.disableVertexAttribArray(1)
   gl.bindBuffer(gl.ARRAY_BUFFER,attributes);attr(2,3)
   function render(s,id,type=gl.LINES){
     gl.uniform1i(u.layer,id);gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,s.b);gl.drawElements(type,s.n,gl.UNSIGNED_INT,0)
   }
   if(!raw){
      // Suppress coincident raw returns so the fitted surface remains readable.
      gl.clear(gl.DEPTH_BUFFER_BIT)
      gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1,2);render(triangles,layer,gl.TRIANGLES);gl.disable(gl.POLYGON_OFFSET_FILL)
      if(layer===5)render(wire,8)
      render(edge,9)
   }
   gl.disable(gl.DEPTH_TEST)
   if(layer===7){render(gateLines,10);gl.uniform1f(u.size,9*ratio);render(gateLines,10,gl.POINTS)}
   gl.uniform1i(u.layer,11);gl.uniform1f(u.size,3*ratio);gl.drawArrays(gl.POINTS,idx*cols,cols)
   gl.uniform1i(u.layer,10);gl.uniform1f(u.size,9*ratio);gl.drawArrays(gl.POINTS,idx*cols+Math.floor(cols/2),1)
   const [s,width,grade,bank,k,poor]=profile[idx],v=$("values")
   const left=column(idx,cols-1)[2],right=column(idx,0)[2],rise=left-right
   $('difference').textContent=Math.abs(rise)<.001?'Edges are level':(rise>0?'Left':'Right')+' edge is '+(100*Math.abs(rise)).toFixed(1)+' cm higher'
   $('span').textContent=width.toFixed(2)+' m wide'
   const path=[]
   for(let j=0;j<cols;j++){
     const x=14+252*j/(cols-1)
     const y=32-(column(idx,cols-1-j)[2]-(left+right)/2)*252/width
     path.push((j?'L':'M')+x+' '+y)
   }
   $('pavement').setAttribute('d',path.join(' '))
   const items=[["Station",s.toFixed(1)+" m"],["Elevation",(center(idx)[2]+origin[2]).toFixed(1)+" m"],
     ["Width est.",width.toFixed(2)+" m"],["Grade",(grade*100).toFixed(1)+"%"],["Crossfall",(bank*100).toFixed(1)+"%"],
     ["Radius",Math.abs(k)<.001?" >1 km":(1/Math.abs(k)).toFixed(1)+" m"]]
   v.innerHTML=items.map(([key,value])=>"<strong><span>"+key+"</span>"+value+"</strong>").join("")
   label.textContent=desc[mode.value]+"\n"+(layer===7?ir.length_m.toFixed(1)+" m timed · markers at start, splits and finish":raw?(cloud.byteLength/16).toLocaleString()+" sampled returns":poor>.45?"Inspect in Width review":"No active review triggers")
   slider.value=idx
 }
 function focus(){whole=false;pan=[0,0,0];zoom=Math.min(zoom,125);draw()}
 function magnify(factor){zoom=limit(zoom*factor,7,1100);draw()}
 function toggle(){playing=!playing;$("play").textContent=playing?"Pause":"Play";if(playing){if(idx===last)idx=0;prevTime=performance.now();requestAnimationFrame(tick)}}
 function tick(t){
   if(!playing)return
   if(t-prevTime>30){idx=Math.min(last,idx+Math.max(1,Math.round(Math.min(100,t-prevTime)*.05)));prevTime=t;draw()}
   if(idx===last)toggle();else requestAnimationFrame(tick)
 }
 $('play').onclick=toggle;$('all').onclick=full;$('follow').onclick=focus
 $('top').onclick=()=>{yaw=0;pitch=Math.PI/2;draw()}
 $('reset').onclick=()=>{if(playing)toggle();reset()}
 $('zoomIn').onclick=()=>magnify(.7);$('zoomOut').onclick=()=>magnify(1/.7)
 $('context').onclick=()=>{context=!context;draw()}
 $('showSlice').onclick=()=>{
   $('slice').hidden=!$('slice').hidden
   $('showSlice').setAttribute('aria-pressed',String(!$('slice').hidden))
 }
 if(initial==='mesh' && innerWidth>740)$('showSlice').click()
 mode.onchange=()=>{if(mode.value==='timing')full();else draw()}
 slider.oninput=()=>{idx=+slider.value;pan=[0,0,0];draw()}
 canvas.onwheel=e=>{e.preventDefault();magnify(Math.exp(limit(e.deltaY*.0015,-.4,.4)))}
 canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY]}
 canvas.onpointerup=canvas.onpointercancel=()=>{drag=null}
 canvas.onpointermove=e=>{
   if(!drag)return
   const [x,y]=drag,dx=e.clientX-x,dy=e.clientY-y
   if(e.shiftKey){
     const u=zoom/canvas.clientHeight
     pan[0]+=(-dx*Math.cos(yaw)+dy*Math.sin(yaw))*u
     pan[1]+=(dx*Math.sin(yaw)+dy*Math.cos(yaw))*u
   }else{yaw+=dx*.009;pitch=limit(pitch+dy*.008,.05,Math.PI/2)}
   drag=[e.clientX,e.clientY];draw()
 }
 reset();new ResizeObserver(draw).observe(canvas)
}
start().catch(e=>{label.textContent=e.message;console.error(e)})
