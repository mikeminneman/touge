const stops = [
  [0,"Nagao","The clock starts about 250 m into the model. The hillside here was the first place I tested how much grass the ground could support."],
  [3428,"Fuji view","An opening in the trees frames Mount Fuji. The generator tests sightlines before placing plants that could block the view."],
  [5704,"Lower bank","Where the bank meets the road, steep triangles caught the light in a zigzag. I changed the shading while keeping the road edge fixed."],
  [8300,"Ridge bends","These are the bends in the opening illustration. Closely spaced contours show how quickly the land falls away from the road."],
  [9698,"Shakushi","The shoulder seemed to vanish from the driver’s seat. A cross-section revealed a steep drop even though the mesh was continuous."],
  [10711,"Lake View","Aerial imagery showed angled parking bays on the left. I used the measured slope to fit a parked car and two marshals."],
  [11943,"Lake Ashi","The nearby crest and the forested slope behind it look like one edge. Measuring the depth of each showed why changing the distant trees alone made little difference."],
  [13596.883,"Finish","The timed run ends here. The model continues past the flying finish to make room for the stop control."]
];
const find = id => document.getElementById(id);
const line = (key, d) => find(key).setAttribute("d", d);
function show({metres, points}) {
  if (!(metres>13590 && metres<13600) || points.length!==681 || !points.every(p=>p.length===3 && p.every(Number.isFinite))) throw Error("Incomplete route");
  const last=points.length-1;
  const heights=points.map(p=>p[2]);
  const low=Math.min(...heights), range=Math.max(...heights)-low;
  const path=heights.map((h,i)=>[1000*i/last,184-168*(h-low)/range]);
  const draw=i=>"M"+path.slice(0,i+1).map(p=>p.join(",")).join("L");
  line("under",draw(last)+"L1000,200H0Z");
  line("ridge",draw(last));
  const track=find("travel");
  track.max=Math.round(metres);
  const buttons=stops.map(([distance,name])=>{
    const button=document.createElement("button");
    button.type="button";
    button.textContent=name;
    document.querySelector(".stops").append(button);
    button.addEventListener("click",()=>{track.value=Math.round(distance);update()});
    return button;
  });
  let active=-1;
  function update(){
    const m=Math.min(Number(track.value),metres), sample=m*last/metres;
    const i=Math.min(last-1,Math.floor(sample)), fraction=sample-i;
    const x=1000*m/metres,y=path[i][1]+fraction*(path[i+1][1]-path[i][1]);
    const nearest=stops.reduce((a,b,k)=>Math.abs(b[0]-m)<Math.abs(stops[a][0]-m)?k:a,0);
    const [station,name,note]=stops[nearest];
    const distance=(m/1000).toFixed(2)+" km";
    const elevation=Math.round(heights[i]+fraction*(heights[i+1]-heights[i]))+" m";
    find("distance").textContent=distance;
    find("elevation").textContent=elevation;
    find("station").textContent=name;
    track.setAttribute("aria-valuetext",distance+", "+elevation+" elevation, near "+name);
    line("progress",draw(i)+"L"+x+","+y);
    for(const attr of ["x1","x2"]) find("cursor").setAttribute(attr,x);
    Object.assign(find("point").style,{left:x/10+"%",top:y/2+"%"});
    if(active!==nearest){
      active=nearest;
      buttons.forEach((button,k)=>button.setAttribute("aria-pressed",k===nearest));
      find("live").textContent=(station/1000).toFixed(2)+" km · "+note;
    }
  }
  track.addEventListener("input",update);
  find("explorer").hidden=false;
  find("fallback").hidden=true;
  buttons[3].click();
}
fetch("skyline.json").then(r=>r.json()).then(show).catch(()=>{
  find("explorer").hidden=true;
  find("fallback").hidden=false;
});
