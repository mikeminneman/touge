import assert from "node:assert/strict";
import {test} from "node:test";
import {createHash} from "node:crypto";
import {existsSync,readFileSync} from "node:fs";
import {azimuth,digest,inspect} from "./worlddem.mjs";

test("grid bearings use the lens and wrap north",()=>{
  assert.equal(azimuth(959.5,350),350);
  assert.equal(azimuth(1919.5,350),30);
  assert.equal(azimuth(-.5,350),310);
  assert.ok(azimuth(1440,10)>30);
});

test("column inspection preserves signed differences and clamps plot edges",()=>{
  const view={mapzen:Array(1920).fill(12),glo30:Array(1920).fill(10),bearing:320};
  view.glo30[1919]=14;
  assert.equal(inspect(view,-1).column,0);
  assert.equal(inspect(view,-1).label,"-2.00 px");
  assert.equal(inspect(view,1920).label,"+2.00 px");
});

const file=new URL("./generated/projects/skyline/worlddem/index.json",import.meta.url);
test("local comparison matches the browser registration and five camera records",{
  skip:!existsSync(file)
},()=>{
  const bytes=readFileSync(file);
  assert.equal(createHash("sha256").update(bytes).digest("hex"),digest);
  const study=JSON.parse(bytes);
  assert.equal(study.width,1920);
  assert.equal(study.fov,80);
  assert.deepEqual(study.views.map(v=>v.key),["fuji","nagao","shakushi","bend","hakone"]);
  const bend=study.views.find(v=>v.key==="bend");
  assert.equal(inspect(bend,959).move,0);
  assert.equal(inspect(bend,960).move,0);
});
