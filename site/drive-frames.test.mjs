import assert from "node:assert/strict";
import {test} from "node:test";
import {existsSync,readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {checkedBuild,driveStudy,validRun,selectedFrames,vicinity} from "./drive-frames.mjs";
import {timingFor} from "./gate-timing.mjs";

const identity={manifest:"a".repeat(64),stage:"b".repeat(64),collision:"c".repeat(64)};
const build={number:43,...identity};
const history={builds:[build]};
const f={file:"001.jpg",sha256:"d".repeat(64),km:.6,tag:"Tolls",context:"reverse",
  clock:"00:45.000",penalty:null,note:"Wrong way."};
const second={...f,file:"002.jpg",sha256:"e".repeat(64),km:.5,clock:"00:46.000",tag:"Recovery"};
const run={id:"drive1",build:43,...identity,frame:"local",frames:[f,second]};

test("capture order survives reversing, filtering and a change of installation",()=>{
  assert.equal(checkedBuild("drive1",run,history),build);
  assert.deepEqual(selectedFrames(run.frames,"").map(f=>f.km),[.6,.5]);
  assert.equal(selectedFrames(run.frames,"Recovery")[0].number,2);
  assert.equal(checkedBuild("drive1",run,{builds:[build,{number:44,installed:true}]}),build);
});

test("reject ambiguous archives, altered frame identities and unsafe paths",()=>{
  for(const id of ["","../","/root","./abc","b?x","a#b",null,"a".repeat(65)])assert.equal(validRun(id),false);
  for(const diff of [{manifest:"d".repeat(64)},{stage:null},{collision:"e".repeat(64)},
      {frame:""},{id:"other"},{build:44},{frames:[]}])
    assert.equal(checkedBuild("drive1",{...run,...diff},history),null);
  assert.equal(checkedBuild("drive1",run,{builds:[build,build]}),null);
  for(const diff of [{file:"../002.jpg"},{sha256:f.sha256},{km:-1},{clock:f.clock},{context:"prototype"},{penalty:-1}]){
    assert.equal(checkedBuild("drive1",{...run,frames:[f,{...second,...diff}]},history),null);
  }
});

test("map only forward positions to the untouched archived stage and account for HUD rounding",()=>{
  const timing={finishKm:13.597,guideAtKm:km=>km>13.597?null:250+km*1000};
  const finish={km:13.6,context:"finish"};
  assert.match(vicinity(finish,timing,43),/layer=reference&vs=43&m=13847&map=0&tolls=0/);
  assert.equal(vicinity({...finish,km:12},timing,43),null);
  for(const context of ["reverse","off","uncertain","start"])assert.equal(vicinity({...f,context},timing,43),null);
  assert.equal(vicinity({...f,context:"lane"},null,43),null);
  assert.match(vicinity({km:9.7,context:"lane"},timing,43),/m=9950&/);
});

test("only the Nagao grass drive offers its fixed comparison cameras",()=>{
  const grass={...run,id:"nagao-grass",frames:Array(9).fill(f)};
  assert.equal(driveStudy(grass,1).href,"grass.html?pilot=nagao#driver");
  assert.equal(driveStudy(grass,3).href,"grass.html?pilot=nagao#bend");
  assert.equal(driveStudy(grass,6).href,"grass.html?pilot=nagao#close");
  assert.equal(driveStudy(grass,7),null);
  assert.equal(driveStudy(grass,9).href,"index.html#m/4/toll-approaches");
  for(const changes of [{id:"morning43"},{build:44},{frames:[f]}])
    assert.equal(driveStudy({...grass,...changes},1),null);
});

const folder=new URL("./generated/projects/skyline/",import.meta.url);
const read=name=>readFileSync(new URL(name,folder));
const data=name=>JSON.parse(read(name));
const grassPath="runs/nagao-grass/";
test("local Nagao screenshots preserve capture order and off-road viewpoints",{
  skip:!existsSync(new URL(grassPath+"index.json",folder))
},()=>{
  const set=data(grassPath+"index.json");
  const record=checkedBuild("nagao-grass",set,data("builds.json"));
  assert.equal(record.number,43);
  assert.equal(set.frames.length,9);
  assert.equal(set.frames[0].clock,"00:00.000");
  assert.equal(set.frames.at(-1).clock,"00:44.085");
  assert.deepEqual(selectedFrames(set.frames,"").filter(f=>f.context==="off").map(f=>f.number),[4,6,9]);
  for(const frame of set.frames){
    assert.equal(createHash("sha256").update(read(grassPath+frame.file)).digest("hex"),frame.sha256);
  }
});

const path="runs/morning43/";
test("local morning comparison retains all capture bytes and the finish",{
  skip:!existsSync(new URL(path+"index.json",folder))
},()=>{
  const set=data(path+"index.json");
  const record=checkedBuild("morning43",set,data("builds.json"));
  assert.equal(record.number,43);
  assert.equal(set.frames.length,69);
  assert.equal(set.frames.at(-1).clock,"11:42.957");
  assert.equal(set.frames.at(-1).penalty,113);
  const timing=existsSync(new URL("timing.json",folder))?timingFor(data("timing.json"),record,set):null;
  if(timing)assert.match(vicinity(set.frames[48],timing,43),/m=995\d&/);
  else assert.equal(vicinity(set.frames[48],timing,43),null);
  for(const frame of set.frames){
    assert.equal(createHash("sha256").update(read(path+frame.file)).digest("hex"),frame.sha256);
  }
});
