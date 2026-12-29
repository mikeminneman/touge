import assert from "node:assert/strict";
import {test} from "node:test";
import {existsSync,readFileSync} from "node:fs";
import {checkSites,link,matchSite,cm} from "./edge-model.mjs";

function fixture(){
  const hash="a".repeat(64),frame="route";
  return [
    {schema:1, stage:"skyline", frame, collision_sha256:hash,stage_sha256:hash,
      guide_start_m:0,guide_end_m:120,
      sites:[{side:"right",start_m:50,end_m:70,rows:9,covered_rows:7,observations:20,
        surface_median_m:.15,surface_p90_m:.35,median_m:.042,p90_m:.2,missing_sheets:[],severity:"high"}]},
    {guide:"skylines",project:"skyline",frame,path:[[0,0,0,0,0,0,0,0],[100,10,-10,0,0,0,0,120]]},
    {project:"skyline",frame,hashes:{"collision.glb":hash,"stage.json":hash}}
  ];
}

test("The map and viewer refer to guide metres, even when stripe distance differs",()=>{
  const [s]=checkSites(...fixture());
  assert.deepEqual(s.xy,[5,-5]);
  const url=new URL(link(s),"http://localhost/");
  assert.equal(url.searchParams.get("m"),"60.00");
  assert.equal(url.searchParams.get("view"),"high");
  assert.equal(matchSite([{start_m:81,end_m:89},s],67),s);
});

test("Reject stale collision, nonmonotone station and invented priority",()=>{
  const args=fixture();
  assert.throws(()=>checkSites({...args[0],collision_sha256:"b".repeat(64)},...args.slice(1)));
  const site=args[0].sites[0];
  for(const change of [{observations:19},{side:"wrong"},{missing_sheets:["missing"]},{surface_p90_m:.14},{median_m:NaN}]){
    assert.throws(()=>checkSites({...args[0],sites:[{...site,...change}]},...args.slice(1)));
  }
  args[1].path.splice(1,0,args[1].path[0]);
  assert.throws(()=>checkSites(...args));
});

test("No coverage is separate from a measured zero",()=>{
  const args=fixture();
  Object.assign(args[0].sites[0],{covered_rows:0,observations:0,severity:"no_data",surface_median_m:null,
    surface_p90_m:null,median_m:null,p90_m:null});
  const [s]=checkSites(...args);
  assert.equal(cm(s.median_m),"No data");
  assert.equal(cm(0),"0.0 cm");assert.equal(cm(-.08),"-8.0 cm");
  assert.equal(cm(.2496),"+25.0 cm");
});

const files=["edge","ride/index","history/b27/index"].map(name=>new URL("./generated/projects/skyline/"+name+".json",import.meta.url));
test("The local run keeps the seven review priorities and every other flagged section",{skip:!files.every(f=>existsSync(f))},()=>{
  const sites=checkSites(...files.map(f=>JSON.parse(readFileSync(f,"utf8"))));
  assert.equal(sites.length,22);
  assert.equal(sites.reduce((n,s)=>n+s.observations,0),1303);
  assert.equal(sites.filter(s=>s.severity==="high").length,7);
  const sel=matchSite(sites,9947.6);
  assert.equal(cm(sel.surface_median_m),"+25.0 cm");
  assert.equal(cm(sel.median_m),"+3.6 cm");
});
