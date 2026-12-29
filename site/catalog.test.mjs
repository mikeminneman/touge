import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {demoKey, matches, related, selectedDemo, taskMatch} from "./catalog.mjs";
import {tasks, milestones} from "./plan.js";

const data=JSON.parse(readFileSync(new URL("./progress.json",import.meta.url)));
const views=m=>data.demos.filter(d=>d.milestone===m);
test("every demonstration has a working name and numeric links still resolve",()=>{
  for(const milestone of milestones){
    const demos=views(milestone.id);
    assert.ok(demos.filter(d=>d.start).length<=1);
    for(const [index,demo] of demos.entries()){
      const key=demoKey(demo);
      assert.match(key,/^[a-z][a-z0-9-]*$/);
      assert.equal(selectedDemo(demos,key),index);
      assert.equal(selectedDemo(demos,String(index)),index);
      assert.equal(selectedDemo([{title:"A new demo"},...demos],key),index+1);
      for(const id of demo.tasks||[])assert.ok(tasks.some(t=>t.id===id && t.milestone===milestone.id));
    }
  }
});
test("the drive log is the default while evidence has direct links",()=>{
  const demos=views(4);
  for(const key of [undefined,"","unknown","99999"])
    assert.equal(demos[selectedDemo(demos,key)].src,"drive-check.html");
  assert.equal(related(demos,"4.43").length,2);
  assert.equal(related(demos,"4.123")[0].key,"cable-depth");
  assert.equal(selectedDemo([],undefined),0);
});
test("place, number and task searches ignore case and thousands separators",()=>{
  assert.ok(matches("Kojiri · read the worn paint","paint  KOJIRI"));
  assert.ok(matches("Ashinoko 7,495 m","7495"));
  assert.ok(matches("White centre-line","centre line"));
  assert.ok(!matches("Kojiri","Kojiri Nagao"));
  const t=tasks.find(t=>t.id==="4.43");
  for(const q of ["4.43","12,495","12495","  ","7495 ground",t.epic])
    assert.ok(taskMatch(t,q));
  assert.ok(!taskMatch(t,"<b>"));
});
