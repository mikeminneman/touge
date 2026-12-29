import {clamp} from "./stage-model.mjs";

// Distances follow the fitted road midpoint. These are review cameras only.
export const takes=[
  ["ash","Ashinoko bank",5536.7,false,-11,"cover","Look left, just above the verge. Repeated lower returns support broken clumps below the trees. The open strip alongside the road stays clear."],
  ["exit","Uphill exit",5587.6,false,-15,"cover","Follow the grass toward the brow. A few small patches are more legible in motion than the far side of the bend."],
  ["reverse","Back down",5659.5,true,13,"cover","The same survey, looking back. Check for bare roots and clumps crossing the edge."],
  ["crest","Nagao crest",245.93,false,13,"grove","Compare the right skyline with the first distant forest. The revised edge falls into the hillside more gradually. The colour uses the same spring overpass."],
  ["edge","Forest edge",405,true,-10,"grove","Watch the lower edge through gaps between the nearer trees. Even the revised forest is a continuous surface here."],
  ["start","Start bank",245.93,false,-12,"cover","Nine proposed tree centres sit above the low grass. The hollow and the approach to the bend remain open."],
  ["fuji","Fuji window",3675,false,30,"cover","Look right. The summit should be visible above the bank, then slip behind the hill about 50 m later."],
  ["north","Northbound",5945,true,0,"cover","Keep the summit and the dark layers below it separate. The trees are proxies. Haze and visibility will depend on weather in the game."],
  ["check","Shakushi holdout",9473,true,0,"cover","The survey found a second bank here. Its growth was too screened for sustained benefit, so this view retains only the corridor pass."],
  ["wall","Hakone blocks",2825,false,-19,"finish","Follow the diagonal joints beneath the pale coping. Look for repeating bright and dark bands across the broad faces."],
  ["cable","Cable detail",2059,false,17,"finish","Watch the strands against the hillside and the seam beneath each post cap. Locations, thickness and post spacing stay fixed."],
  ["farwall","Ashinoko wall",6824,false,-23,"finish","Compare the far retaining panel under the same light. The mapped wall here is shorter and lower than the northern blocks."],
  ["rail","Ashinoko cable",6190,true,18,"finish","Check the cable, the pale posts and the colour of the bank behind them from the reverse direction."],
  ["northwire","Hakone rail",3275,false,20,"finish","Follow the ropes as they recede from the nearest post. The southern comparison uses the same field of view and pan."],
  ["southwire","Ashinoko rail",7045,false,20,"finish","Compare the line against the hillside and the spacing of the pale uprights with Hakone rail."],
];

const banks=[
  ["start","Start bank",245.93,false,-12,"cover","The pale row on the left was prominent in the stationary game capture. Watch how the lower green clumps break up the line while retaining a few tall tufts."],
  ["screen","Right hillside",245.93,false,18,"cover","Follow the pale strip below the distant crowns, just above the cable fence. The extra trees are between the driver and the strip. The forest behind them is unchanged."],
  ["approach","Over the brow",295,false,7,"cover","The same stand from 49 m further up the road. Watch the tree spacing through the gaps and check the slope behind it."],
  ["return","Looking back",405,true,-10,"cover","The hardest view. Even with more growth at the edge, the higher forest still reads as one continuous surface."],
  ["ash","Ashinoko bank",5536.7,false,-11,"cover","The second bank uses the same clump rule. The greener plants are lower here too. Look for bare patches above the verge."],
  ["reverse","Back down",5659.5,true,13,"cover","Check whether the difference survives in motion on the opposite approach."],
  ["fuji","Fuji window",3675,false,30,"cover","The distant summit is a control. No new trees should interrupt the view here. Follow the snow line as the road rises."],
  ["north","Northbound",5945,true,0,"cover","A second view of Fuji through the foothills. The two sides should agree on the silhouette and haze."],
];
const leafViews=[
  ["crest","Nagao crest",245.93,false,18,"grove","Look above the cable fence. The original canopy stretches one overhead texture down a steep slope. The new texture gives more space to the foliage facing the road."],
  ["climb","Over the rise",324,false,18,"grove","Look through the foreground trees as the road rises. Check the fine patches of light and shade for flicker."],
  ["edge","Fuji beyond",404,true,-10,"grove","Look across the upper forest toward Fuji. The snow, skyline and lower edge stay fixed. The treatment changes how the foliage catches your eye on the slope."],
];
export function available(index){
  if(index.groveFinish)return leafViews;
  if(index.earlier)return banks;
  return takes.filter(t=>t[5]==="cover"||t[5]==="grove"&&index.previous||t[5]==="finish"&&index.coatings);
}
export function settings(index,query){
  const q=new URLSearchParams(query), choices=available(index);
  const [key,,m,back,yaw,compare]=choices.find(r=>r[0]===q.get("take"))??choices[0];
  const num=(k,f,lo,hi)=>{
    const n=Number(q.get(k)??f);return Number.isFinite(n)?clamp(n,lo,hi):f;
  };
  const bonnet=key==="start"||key==="crest"||key==="screen";
  const finish=Object.keys(index.coatings?.versions??{});
  return {key,d:num("m",m,0,index.total),back:q.has("back")?q.get("back")==="1":back,
    yaw:num("yaw",yaw,-130,130),pitch:num("pitch",bonnet?-5.4:-3,-18,15),
    height:bonnet?.965:1.32,lateral:bonnet?.035:0,
    fov:num("fov",bonnet?75:80,40,100),
    compare,split:num("split",key==="fuji"||key==="north"?0:compare==="grove"?.55:key==="screen"?.51:.32,0,1),trees:q.get("trees")!=="0",
    plants:3,shadows:q.get("shade")!=="0",air:num("air",.65,.2,1.8),speed:num("speed",20,5,35),
    finish:finish.includes(q.get("finish"))?q.get("finish"):finish[0]};
}
export function share(s){
  const q=new URLSearchParams({take:s.key,m:s.d.toFixed(2),back:Number(s.back),yaw:s.yaw,pitch:s.pitch,
    fov:s.fov,split:s.split.toFixed(3),air:s.air,trees:Number(s.trees),shade:Number(s.shadows),speed:s.speed});
  if(s.finish)q.set("finish",s.finish);
  return q.toString();
}
export function variant(q){
  const value=new URLSearchParams(q).get("v");
  return value==="control13"||/^v[1-9]\d?$/.test(value)?value:"v1";
}

export function motion(index,compare){
  const keys={
    cover:index.earlier?["start","screen","return","ash","fuji"]:["start","ash","reverse","north","check"],
    grove:index.groveFinish?["crest","climb","edge"]:["crest","edge"],
    finish:["wall","farwall","northwire","southwire"],
  }[compare];
  const versions=compare==="finish"?Object.keys(index.coatings.versions):["after"];
  const cases=["before",...versions],runs=[];
  for(let pass=0;pass<3;pass++){
    // Rotate presentation order. Keep distance, camera, lighting and culling fixed.
    for(let step=0;step<cases.length;step++){
      const name=cases[(step+pass)%cases.length];
      const views=keys.map(key=>{
        const pose=settings(index,"?take="+key);
        if(pose.compare!==compare)throw Error("Missing comparison camera");
        pose.split=Number(name==="before");
        if(compare==="finish"&&!pose.split)pose.finish=name;
        return pose;
      });
      runs.push({pass:pass+1,name,views});
    }
  }
  return runs;
}

export function summary(rows){
  if(!rows.length||rows.some(r=>!(r.ms>0&&Number.isFinite(r.ms))))throw Error("No valid frame intervals");
  const sorted=rows.slice().sort((a,b)=>a.ms-b.ms);
  const q=x=>sorted[Math.ceil(x*rows.length)-1].ms;
  return {median:q(.5),p95:q(.95),hitches:rows.filter(r=>r.ms>33.4).length,
    worst:sorted.at(-1),tris:Math.max(...rows.map(r=>r.triangles)),draws:Math.max(...rows.map(r=>r.calls))};
}
