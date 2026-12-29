// Nagao, parked Peugeot 306 Maxi, bonnet view. Fixed screen-space tracks traced
// on the local 1920 x 1080 control, starting at y=457 and spaced 12 pixels apart.
// Sample coordinates never move toward brighter pixels in a newer capture.
const tracks=[
  [816,993,1138], [784,993,1164], [753,993,1190], [726,994,1218],
  [698,992,1247], [668,992,1278], [636,990,1310], [601,988,1342],
  [564,987,1374], [526,986,1406], [486,984,1439], [444,984,1472],
  [404,983,1506], [362,982,1540], [322,982,1575]
];
const top=457, step=12;
export const bottom=top+(tracks.length-1)*step;
const labels=["Left edge","Centre","Right edge","Asphalt"];
const rounded=a=>Math.round(a*10)/10;
function median(rows) {
  const values=rows.slice().sort((a,b)=>a-b);
  const i=values.length>>1;
  return values.length%2 ? values[i] : (values[i-1]+values[i])*.5;
}
export function windowAt(y) {
  if (!Number.isInteger(y)||y<top||y>bottom) throw Error("Outside the registered start view.");
  const t=(y-top)/step, k=Math.min(tracks.length-2,Math.floor(t));
  const [l,c,r]=tracks[k].map((n,i)=>Math.round(n+(tracks[k+1][i]-n)*(t-k)));
  return {centres:[l,c,r,Math.round((l+c)*.5),Math.round((r+c)*.5)],
          inset:Math.floor((y-top)/55)+1};
}

// Screen values are sRGB luma codes. JPEG compression, exposure and game lighting
// all affect them. Keep every sample, including dim paint and complete dropouts.
export function readLines(width,height,pixel) {
  if (width!==1920 || height!==1080) throw Error("Use a 1920 × 1080 bonnet view.");
  const readings=labels.map(()=>[]);
  for (let y=top;y<=bottom;y++) {
    const {centres,inset}=windowAt(y);
    const band=centres.map(x=>{
      const values=[];
      for(let i=x-inset;i<=x+inset;i++){
        const [r,g,b]=pixel(i,y);
        if (![r,g,b].every(v=>Number.isInteger(v)&&v>=0&&v<=255))
          throw Error("Invalid colour sample.");
        values.push(r*.2126+g*.7152+b*.0722);
      }
      return median(values);
    });
    band.slice(0,3).forEach((v,i)=>readings[i].push(v));
    readings[3].push(.5*(band[3]+band[4]));
  }
  const lines=readings.map((values,i)=>{
    const gaps=values.map((n,j)=>n-readings[3][j]);
    return {label:labels[i],value:rounded(median(values)),gap:rounded(median(gaps)),
            faint:i===3 ? 0 : gaps.filter(d=>d<40).length};
  });
  return {lines,count:readings[0].length};
}

export function fromImage(image){
  if (!image.complete || !image.naturalWidth) throw Error("Waiting for a local capture.");
  const canvas=document.createElement("canvas");
  canvas.width=1920; canvas.height=bottom-top+1;
  const ctx=canvas.getContext("2d",{colorSpace:"srgb"});
  ctx.drawImage(image,0,-top);
  const {data}=ctx.getImageData(0,0,canvas.width,canvas.height);
  return readLines(image.naturalWidth,image.naturalHeight,(x,y)=>{
    const offset=((y-top)*canvas.width+x)*4;
    return data.subarray(offset,offset+3);
  });
}

export function paintCheck(byId) {
  const section=byId("line-check"), guide=byId("track-guide"), body=byId("sample-rows");
  let selection=null;
  for(let i=0;i<5;i++){
    const path=document.createElementNS("http://www.w3.org/2000/svg","polyline");
    path.setAttribute("points",tracks.map((_,k)=>{
      const y=top+step*k;
      return windowAt(y).centres[i]+","+y;
    }).join(" "));
    path.setAttribute("stroke",i<3?"#3be4d0":"#f8af52");
    guide.append(path);
  }
  function render(){
    body.replaceChildren();
    guide.style.display="none";
    if (!selection||!section.open) return;
    const {left,right}=selection;
    try{
      const a=fromImage(byId("control")), b=fromImage(byId("shot"));
      byId("left-number").textContent="B"+left;
      byId("right-number").textContent="B"+right;
      const warnings=[];
      for (const [i,old] of a.lines.entries()) {
        const next=b.lines[i];
        const row=document.createElement("tr");
        const change=rounded(next.value-old.value);
        for(const value of [old.label,old.value,next.value,(change>0?"+":"")+change,
              i<3 ? old.gap+" → "+next.gap : "—"]){
          const cell=document.createElement("td");
          cell.textContent=value; row.append(cell);
        }
        body.append(row);
        for(const [line,build] of [[old,left],[next,right]]){
          if(line.faint) warnings.push("B"+build+" "+line.label.toLowerCase()+" "+line.faint+"/"+a.count);
        }
      }
      guide.style.display="block";
      byId("sample-status").textContent=warnings.length ?
        "Check camera alignment and dim lines. Rows less than 40 levels above asphalt · "+warnings.join(" · ") :
        "All three tracks stay at least 40 levels above the asphalt across "+a.count+" rows in both views.";
    } catch(error) {
      byId("sample-status").textContent="Comparison unavailable. "+error.message;
    }
  }
  section.ontoggle=render;
  return (left,right)=>{
    selection=left && right ? {left,right} : null;
    section.hidden=!selection;
    render();
  };
}
