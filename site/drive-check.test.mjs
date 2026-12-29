import assert from "node:assert/strict";
import test from "node:test";
import {links,restore,stops,summary} from "./drive-check.mjs";

test("checkpoints use increasing guide stations and preserve station in each view",()=>{
  let last=0;
  for(const [m] of stops){
    assert.ok(last<m && m<14007);
    for(const url of Object.values(links(m))){
      const u=new URL(url,"http://localhost/");
      assert.equal(u.searchParams.get("m"),String(m));
      assert.equal(u.searchParams.get("project")??u.searchParams.get("section"),"skyline");
    }
    last=m;
  }
});
test("drive notes follow stations and no static screenshot counts as a drive",()=>{
  for(const raw of [null,"bad","{}","false"])assert.match(summary(restore(raw)),/^0 \/ 10 reviewed/);
  const copy=restore(JSON.stringify([
    {guide_m:710,notes:"test",result:"flag"},{guide_m:250,result:"pass"},
    {guide_m:4915,notes:"a".repeat(3010),result:"maybe"}
  ]));
  assert.equal(copy[1].notes,"test");
  assert.equal(copy[4].notes.length,3000);
  assert.equal(summary(copy),"2 / 10 reviewed · 1 flagged");
  assert.deepEqual(restore(JSON.stringify(copy)),copy);
});
